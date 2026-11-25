"""Evaluate the pinned causal model's final vocabulary projection only at requested token positions."""
import hashlib
from pathlib import Path

import numpy as np


def prepare_model(source_path):
    import onnx
    from onnx import TensorProto, helper
    import fluency_gate
    if hashlib.sha256(Path(source_path).read_bytes()).hexdigest() != fluency_gate.MODEL_SHA:
        raise ValueError("Expected the original pinned Japanese causal model")
    graph = onnx.load(source_path)
    head = graph.graph.node[-1]
    if (head.op_type != "MatMul" or head.name != "/lm_head/MatMul" or list(head.output) != ["logits"]
            or len(head.input) != 2):
        raise ValueError("Unexpected vocabulary projection in the pinned model")
    hidden, weights = head.input
    del graph.graph.node[-1]
    graph.graph.input.append(helper.make_tensor_value_info("positions",TensorProto.INT64,["points",2]))
    graph.graph.node.extend([
        helper.make_node("GatherND",[hidden,"positions"],["requested_hidden"],name="requested_hidden"),
        helper.make_node("MatMul",["requested_hidden",weights],["requested_logits"],name="requested_logits")])
    del graph.graph.output[:]
    graph.graph.output.append(helper.make_tensor_value_info("requested_logits",TensorProto.FLOAT,["points","vocabulary"]))
    onnx.checker.check_model(graph)
    return graph.SerializeToString()


class ProjectedModel:
    def __init__(self, directory, *, allow_spinning=True):
        import fluency_gate
        import onnxruntime as ort
        from tokenizers import Tokenizer
        directory = Path(directory)
        fluency_gate.configuration(directory)
        payload = prepare_model(directory/"decoder_model_quantized.onnx")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.inter_op_num_threads = 1
        if not allow_spinning:
            for pool in ("intra_op", "inter_op"):
                opts.add_session_config_entry(f"session.{pool}.allow_spinning", "0")
        self.session = ort.InferenceSession(payload,opts,providers=["CPUExecutionProvider"])
        self.tokenizer = Tokenizer.from_file(str(directory/"tokenizer.json"))
        self.bos = self.tokenizer.token_to_id("<s>")
        self.pad = self.tokenizer.token_to_id("[PAD]")

    def losses_at(self, seqs, starts, widths):
        output = []
        for i in range(0,len(seqs),3):
            chunk = seqs[i:i+3]
            ids = np.full((len(chunk),max(map(len,chunk))),self.pad,np.int64)
            mask = np.zeros_like(ids)
            points,targets = [], []
            for j,seq in enumerate(chunk):
                ids[j,:len(seq)] = seq
                mask[j,:len(seq)] = 1
                for k in range(starts[i+j],starts[i+j]+widths[i+j]):
                    points.append((j,k))
                    targets.append(seq[k+1])
            logits, = self.session.run(["requested_logits"],{"input_ids":ids,"attention_mask":mask,
                                       "positions":np.array(points,np.int64)})
            maxima = logits.max(axis=1)
            norm = np.log(np.exp(logits-maxima[:,None]).sum(axis=1))+maxima
            losses = norm-logits[np.arange(len(targets)),targets]
            offset = 0
            for width in widths[i:i+len(chunk)]:
                output.append(losses[offset:offset+width])
                offset += width
        return output

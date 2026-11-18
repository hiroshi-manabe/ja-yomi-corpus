"""Evaluate the two body-passage grades on a fresh, uncapped source frame."""

import argparse
import concurrent.futures
import hashlib
import json
import random
from collections import Counter
from pathlib import Path

import body_selection
from compare_selection import evaluate_row, spellings
from fineweb_pilot import REVISION
from privacy_screen import private_spans, public_fragment_mask
from review_selection_sample import audit_frame
from source_snapshot import selected_rows

FRAME = 20261119421
DRAW = 20261119422
SAMPLES = {"strict": 48, "wider_only": 30, "rejected": 36, "near": 12, "unpunctuated": 16, "technical": 12}
def policy_id(module):
    return hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()


def read_frame(seed=FRAME):
    frame = audit_frame(seed, 16, 24)
    blocks = [frame[i:i+24] for i in range(0,len(frame),24)]
    def fetch(rows):
        return list(selected_rows(rows, columns=("text",)))
    with concurrent.futures.ThreadPoolExecutor(4) as workers:
        return dict(pair for batch in workers.map(fetch, blocks) for pair in batch)


def compare(records, module=body_selection, frame_seed=FRAME, draw_seed=DRAW):
    details = {}
    sample_sizes = dict(SAMPLES)
    if module is not body_selection:
        sample_sizes["structure_removed"] = 24
    rescue = module.__name__ == "body_recovery"
    if rescue:
        sample_sizes = {"final":64, "wider_only":20, "rejected":36, "near":12,
                        "unpunctuated":16, "technical":12, "dialogue":8, "technical_recovery":8, "cap3":48}
    pools = {name: [] for name in sample_sizes}
    controls = {t: Counter() for t in ("再度お試しください", "メールアドレスが公開されることはありません。", "そうですよね。")}
    coverage = {}
    forms = {}
    for row, record in sorted(records.items()):
        parts, reviewed = module.evaluate_document(record["text"])
        baseline_parts, base = evaluate_row(record)
        assert parts == baseline_parts
        public = public_fragment_mask(parts, private_spans(record["text"]))
        if module is not body_selection:
            from privacy_context import withheld_fragment_indices
            public.difference_update(withheld_fragment_indices(record["text"], parts))
        ids = [(row, i) for i in range(len(parts))]
        wide, strict = reviewed["body"], reviewed["body_strict"]
        assert strict <= wide <= public
        masks = {"previous": base["keyword_screened"], **reviewed}
        if module is not body_selection:
            _, older = body_selection.evaluate_document(record["text"])
            masks["structure_strict_same_public"] = older["body_strict"] & public
        for i in public:
            if parts[i].text in controls:
                counter = controls[parts[i].text]
                counter["occurrences"] += 1
                counter["body_selected"] += int(i in wide)
                counter["strict_selected"] += int(i in strict)
        for name, indices in masks.items():
            report = coverage.setdefault(name, Counter())
            report["documents"] += bool(indices)
            report["sentences"] += len(indices)
            text = [parts[i].text for i in indices]
            report["no_terminal_punctuation"] += sum(not has_end(t) for t in text)
            report["technical_or_latin_proxy"] += sum(bool(body_selection.TECHNICAL.search(t)) for t in text)
            by_doc = [set() for _ in range(3)]
            for t in text:
                for a, b in zip(by_doc, spellings(t)):
                    a.update(b)
            all_docs = forms.setdefault(name, [Counter() for _ in range(3)])
            for a, b in zip(all_docs, by_doc):
                a.update(b)
        subsets = {"strict": strict, "wider_only": wide-strict, "rejected": public-wide,
                   "near": (base["keyword_screened"] & public)-wide,
                   "unpunctuated": {i for i in wide if not has_end(parts[i].text)},
                   "technical": {i for i in wide if body_selection.TECHNICAL.search(parts[i].text)}}
        if module is not body_selection:
            subsets["structure_removed"] = masks["structure_strict_same_public"] - strict
        if rescue:
            from collect_selection import _cap_spans
            selected = set(_cap_spans(row, [(parts[i].start, parts[i].end) for i in sorted(wide)], 3, 2026111927))
            capped = {i for i in wide if (parts[i].start, parts[i].end) in selected}
            subsets.update(final=wide, dialogue=reviewed["recovery_dialogue"],
                           technical_recovery=reviewed["recovery_technical"], cap3=capped)
        for name in sample_sizes:
            indices = subsets[name]
            pools[name].extend(ids[i] for i in sorted(indices))
        details[row] = parts, public
    samples = {name: random.Random(f"{draw_seed}:{name}").sample(pool,min(sample_sizes[name],len(pool)))
               for name, pool in pools.items()}
    form_counts = {}
    for name in ("previous","body","body_strict"):
        form_counts[name] = {}
        for family, before, after in zip(("kanji","pairs","katakana"), forms["previous"],forms[name]):
            supported = {f for f,n in before.items() if n >= 5}
            form_counts[name][family] = {"reference": len(supported), "retained": len(supported & after.keys())}
    info = {"revision": REVISION, "policy_sha256": policy_id(module), "frame": frame_seed, "draw": draw_seed, "documents": len(records),
            "blocks": 16, "width": 24, "coverage": coverage, "spelling": form_counts,
            "pool_sizes": {k:len(v) for k,v in pools.items()}, "control_occurrences": controls,
            "sample_documents": {k:len(set(row for row,_ in observations)) for k, observations in samples.items()}}
    return info, details, samples


def has_end(text):
    return bool(body_selection.END.search(body_selection.FORM.sub("",text).rstrip(body_selection.CLOSING).rstrip()))


def show(details, samples, name, start=0, end=None):
    for rank,(row,i) in enumerate(samples[name][start:end],start+1):
        parts, public = details[row]
        left = parts[i-1].text[-32:] if i-1 in public else ""
        right = parts[i+1].text[:32] if i+1 in public else ""
        middle = parts[i].text
        print(rank, json.dumps([left,middle[:160],right],ensure_ascii=False))


def receipts(details, samples, labels):
    result = {}
    for name, records in samples.items():
        verdicts = labels[name]
        assert len(verdicts) == len(records)
        receipt = []
        for verdict, (row,i) in zip(verdicts, records):
            if verdict == "privacy":
                receipt.append({"verdict":verdict})
                continue
            p = details[row][0][i]
            fingerprint = hashlib.sha256(f"{REVISION}:{row}:{p.start}:{p.end}:".encode() + p.text.encode()).hexdigest()
            receipt.append({"verdict":verdict, "id_sha256":fingerprint})
        result[name] = receipt
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile",choices=("body","coherence","recovery"),default="body")
    parser.add_argument("--output",type=Path)
    parser.add_argument("--review",type=Path)
    parser.add_argument("--show-context",choices=(*SAMPLES, "structure_removed", "final", "dialogue", "technical_recovery", "cap3"))
    args = parser.parse_args()
    if args.profile == "recovery":
        import body_recovery
        info, details, samples = compare(read_frame(20261119441), body_recovery, 20261119441, 20261119442)
    elif args.profile == "coherence":
        import body_coherence
        info, details, samples = compare(read_frame(20261119431), body_coherence, 20261119431, 20261119432)
    else:
        info, details, samples = compare(read_frame())
    if args.show_context:
        show(details, samples, args.show_context)
    if args.review:
        reference = json.loads(args.review.read_bytes())
        labels = {k:[entry["verdict"] for entry in v] for k,v in reference["review"].items()}
        info["review"] = receipts(details,samples,labels)
        if info != reference:
            raise ValueError("Replay differs from saved source, code, membership, or review")
    if args.output:
        args.output.write_text(json.dumps(info,indent=2,ensure_ascii=False)+"\n")


if __name__ == "__main__":
    main()

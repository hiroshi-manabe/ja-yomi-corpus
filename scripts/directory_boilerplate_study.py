"""Count corroborated listing patterns and draw random contexts from eligible public pages."""
import argparse
import hashlib
import json
import random
import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

import directory_boilerplate as rule
import passage_methods
import privacy_context
import refine_selection
import source_qualification
import source_snapshot as source

SEED = 20261119687
SCREEN = "相見積|発注先業者|類似サービス|自社の情報を編集|ビジネスマッチングサイト|比較されている会社|比較されたサービス"


def scan(shard):
    import pyarrow.compute as pc
    number = random.Random(f"directories:{SEED}:{source.REVISION}:{shard.number}").randrange(shard.groups)
    stats = Counter()
    gathered = []
    with source.open_shard(shard,read_ahead=0) as reader:
        for row, record in reader.rows(number,columns=("text",),text_mask=lambda x:pc.match_substring_regex(x,SCREEN)):
            stats["documents"] += 1
            if not record:
                continue
            text=record["text"]
            stats["prefilter"] += 1
            if not source_qualification.qualifies_source(text) or refine_selection.final_source_hold(text):
                continue
            parts=list(passage_methods.source_fragments(text))
            if privacy_context.withheld_fragment_indices(text,parts):
                continue
            indices=rule.boilerplate_indices(text,parts)
            stats["public_marker_documents"] += 1
            stats["documents_flagged"] += bool(indices)
            stats["fragments_flagged"] += len(indices)
            priority=hashlib.sha256(f"{SEED}:{row}".encode()).hexdigest()
            label = "flagged" if indices else "unflagged"
            markers=[i for i,p in enumerate(parts) if re.search(SCREEN,p.text)]
            if not markers:
                continue
            i=min(indices or markers,key=lambda j:hashlib.sha256(f"{priority}:{j}".encode()).digest())
            example=[parts[j].text[:160] for j in range(max(0,i-1),min(i+2,len(parts)))]
            # A source ID is not needed for this aggregate comparison.
            gathered.append((label,priority,example))
    return stats,gathered


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--show",action="store_true")
    args=p.parse_args()
    counts=Counter(); pool={"flagged":[],"unflagged":[]}
    with ThreadPoolExecutor(max_workers=6) as workers:
        for tally,items in workers.map(scan,source.shards()):
            counts.update(tally)
            for label,priority,example in items: pool[label].append((priority,example))
    print(json.dumps(dict(counts)),flush=True)
    if args.show:
        for label,examples in pool.items():
            for i,(priority,example) in enumerate(sorted(examples)[:16],1):
                print(json.dumps([label,i,example],ensure_ascii=False),flush=True)

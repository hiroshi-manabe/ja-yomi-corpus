# Publisher ratings on Hoshizora works in the remaining production shards

**One work in FineWeb2 was verified as independently authored adult-rated fiction. Reading the entire story established a relationship drama about former spouses, family plans and a chance meeting. It contains no erotic scene or erotic literary subject.** There were complete, reading-useful sentences in the story. This search found zero confirmed examples of erotic fiction among the 34 works whose ratings could be verified. The ratings of 42 further eligible works remain unresolved.

| Result in shards 20–174 | Count |
| --- | ---: |
| Source pages across 5,469 production groups | 5,467,929 |
| Numeric Hoshizora work pages | 130 |
| Pages omitted by source privacy checks | 49 |
| Pages omitted for prior review or reserved QA | 5 |
| Eligible pages and distinct numeric works | 76 |
| Works with age rating and matching chapter text | 34 |
| Rated 全年齢対象 / 青年向け / 成人向け | 30 / 3 / 1 |
| Eligible works with unresolved age rating | 42 |

The single 成人向け work is classified as 小説 in a publisher capture from the **same UTC day** as the FineWeb2 crawl. The current publisher edition contains the identical chapter. All 1,917 normalized characters of that chapter occur contiguously in the pinned document. Only five additional normalized characters follow it in FineWeb2. The source tells the entire story and includes neutral narration with unambiguous sentence boundaries. The publisher account differs from the author of the earlier external Hoshizora work.

Among the 34 verified ratings, the best available evidence came from 32 current publisher pages, one publisher EPUB and the same-day archival copy of the adult-rated work. The EPUB fallback examined 43 eligible works whose HTML did not establish a rating and recovered one additional rating. Only one work warranted archival follow-up. These counts describe the eligible, mapped pages. They cannot determine the genre of the unresolved works, privacy holds, or unexamined publishers.

The external inventory records the previously reviewed contemporary adult romance as one separate source and one selected sentence. This in-source story is an observation from the FineWeb2 input frame. Its precision shard had no completion receipt at the time of review, so selection membership remains pending. A private, text-free four-field receipt identifies one individually checked sentence for a later lookup in the completed shard. That one lookup can report both whether the work contributed any sentence and whether the exact reviewed sentence survived. The published rating and the form-coverage totals alone cannot establish either result. [External source review](contemporary-literary-selection.md) · [Separate web and external coverage](reference-spelling-survey.md)

The original URL study identified numeric Hoshizora work pages in the FineWeb2 Japanese production frame. We checked shards 20 through 174 separately from the first 20. Eligible pages from the same numeric work were pooled in memory before consulting the publisher. A reserved quality-review group and earlier contextual review rows were omitted before reading page text. The whole-source eligibility, privacy and passage-context checks ran before any publisher lookup. [Earlier five-work check](literary-ratings-first20.md)

The publisher’s age category attaches to a work’s information panel or the official EPUB colophon. To bind the label to FineWeb2, we required matching Japanese chapter text and the original numeric work URL. A title and one normalized 24-character span, or two distinct nonoverlapping 24-character spans, established the body match. The EPUB fallback compared its own chapter paragraphs with FineWeb2 and read the fields for work type and age rating from its colophon. A romance tag or the presence of adult characters did not trigger historical lookup. [Matching rules and publisher editions](../scripts/hoshizora_rating_check.py) · [Positive reference](contemporary-literary-selection.md)

For an attached adult label, an unattached adult age or genre cue, or a passage combining sexual activity and desire terms, we tried the original Common Crawl capture and then a dated copy within a year if necessary. Live and historical ratings that disagreed were treated as inconclusive. Adult-rated fiction was referred for reading only after a matching body and an explicit fiction designation. A public author's account at the same publisher counts as a separate author only when its identifier differs from the earlier reviewed one. Both remain one publisher site.

Replay the finite diagnostic at revision `9a221be` in the project selection environment. The default output consists of aggregate counts and a checksum of the 155 ordered URL checkpoints. The optional contextual review is limited to qualifying works.

```sh
python -B scripts/find_hoshizora_adult_work.py "$HOME/Library/Application Support/ja-yomi-corpus"
```

The ordered baseline-checkpoint digest was `71f6467d5b8adb5f70b74c2f8e9b4159a7a480b75bd0f0acf65da5f6bc1f6f8b`. The known external adult work was also recovered as a positive control using both its archived story text and its publisher EPUB. No source pages or publisher editions were saved by this study.

## Read-only check against the final assembly

From the project root, run this once the final selection has an `assembly.json` completion receipt. It opens shard 133 read-only, verifies the selected group’s checksum, and prints the number of retained sentences from the story and whether the exact reviewed sentence is among them. It needs no network connection.

```sh
python -B - <<'PY'
import json
import sys
from pathlib import Path

sys.path.insert(0, "scripts")
import audit_final_selection as audit
import selection_manifest as manifest
import source_snapshot as source

state = Path.home() / "Library/Application Support/ja-yomi-corpus"
final = state / "release-candidate-02/candidates"
receipt = state / "literary-frame/expanded-v2/reviewed-ordinary-fiction.json"
entry = json.loads(receipt.read_bytes())
settings, policy = audit.policy(final)
completed = json.loads((final / "assembly.json").read_bytes())
if (settings.get("method") != "limit_identical_surfaces"
        or completed.get("policy_sha256") != policy or completed.get("complete_shards") != 175):
    raise ValueError("Expected the completed final occurrence-capped assembly")
row = entry["row"]
shard = source.shards()[133]
if not shard.first_row <= row < shard.first_row + shard.rows:
    raise ValueError("Private receipt does not belong to shard 133")
with manifest.ShardManifest(final, shard, policy, readonly=True) as handle:
    group, = handle.db.execute(
        "SELECT group_id FROM groups WHERE first_row <= ? AND first_row + rows > ?", (row, row)
    ).fetchone()
    _, selected = audit.block(handle, group)
found = [e for e in selected if e.row == row]
target = manifest.Entry(row, entry["start"], entry["end"], bytes.fromhex(entry["digest"]))
print(json.dumps({"selected_from_story": len(found), "reviewed_sentence_selected": target in found}))
PY
```

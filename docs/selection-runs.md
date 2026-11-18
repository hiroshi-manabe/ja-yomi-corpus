# Selection runs before annotation

Both runs use the 175 original shards of the pinned Japanese training split. The sampling frame assigns every source row group either to the selected frame or outside it. Only groups in the frame have their text assessed. Source text is streamed in bounded batches. A candidate record stores source coordinates and a digest. The `frame.json` used by the optional geographic experiment is independent of these runs. [Source catalog and replay](streaming-and-freeze.md)

| Run | Code revision | Rows included in the frame | Eligibility and draw | Policy SHA-256 |
| --- | --- | --- | --- | --- |
| Passage survey | `9b073fc` | One randomly selected row group per shard, 175,000 documents in total | Combined passage rules, all eligible sentences | `5396b9fa015d67278fdb3a1d993cf3b62e0f52ebca5a66b3da2d206eeee1356c` |
| First large candidate | `4b82eef` | One randomly selected row group from each consecutive block of 64 in each shard, including the last partial block, 6,349 groups | Additional boundary checks, screen strongly repetitive keyword pages, up to three eligible sentences per document | `cea07cfecb44002fa7379ec549da93dfb45247b87eb916a5c3b5a4a7628103f4` |

The survey produced **4,005,443 candidate spans**. The larger candidate is undergoing collection and quality review. It uses the same frame seed, `2026111917`, and uses `2026111927` for the within-document draw. Both configurations use `--templates none`. In the paired geographic test, one of the two additional removals was genuine institutional reporting. Limiting how many sentences a long page can contribute had a larger measured effect on exposure to confirmed keyword spam. Some individual written forms also became rarer under that cap. [Geographic comparison](passage-comparison.md) · [Effect of the cap](document-cap-pilot.md) · [Independent keyword and coverage comparisons](keyword-risk-pilot.json)

## What the survey revealed

A uniform draw of 32 of the 4,005,443 saved spans used seed `2026111931`. All 32 resolved to their exact text and digest in the upstream snapshot. One reviewer read each selection with adjacent fragments. Five clear quality problems remained: a price-list bullet with a word broken by a space, a celebrity-news heading, a clause continuing a remark across a punctuation boundary, damaged wording in an affiliate pitch, and a parliamentary turn identifier attached to otherwise readable speech. Four further selections were borderline because of formatting or boilerplate. Two needed privacy assessment of the surrounding account. None of those two passages is reproduced here. The other 21 included technical explanation, conversation, travel and product writing. This is an audit of the original uncapped passage survey. It does not measure the larger candidate's quality.

The complete survey manifest bundle was uploaded to private R2 and downloaded again. Its 81,435,560 bytes have SHA-256 `6ca7bc36fdfb2493645fc36f78466899fd2f1a6ffa42c16a7b5567fbeb3e32dc`. In the project bucket the object key is `surveys/5396b9fa015d67278fdb3a1d993cf3b62e0f52ebca5a66b3da2d206eeee1356c/6ca7bc36fdfb2493645fc36f78466899fd2f1a6ffa42c16a7b5567fbeb3e32dc/survey-candidates.tar.gz`. It contains candidate coordinates and policy metadata. No candidate has been approved for release.

## First check of the larger candidate

An early review sampled 675 documents in nine completed groups of the first three shards. Replaying the pinned policy agreed with all 1,912 saved selections in those documents. Of 36 randomly drawn retained fragments, the context review judged 27 usable and found two boundary problems, two instances of spam and three fragments of interface text. Two were uncertain. All 36 came from this early frame. This result calls for a stricter passage test before accepting a sentence list.

The privacy screen still needs a separate review before release. A second draw also separated sentences omitted only to meet the three-per-document cap from sentences that narrowly failed a quality check. Of 36 drawn from each group, reviewers judged 26 cap-only omissions usable and 11 near-misses usable. These are expected to have different meanings: a cap deliberately leaves out many eligible sentences, while near-misses expose the writing that a stronger quality rule might systematically lose. The first candidate stays available as a wider pool to find replacements when a stricter policy loses a genre or written form.

## Replay the larger candidate

Use the recorded code revision and Python 3.11. Supply paths to private working directories. The input is the upstream pinned source. Re-running the command with the same output directory resumes its committed group decisions.

```sh
uv run --python 3.11 --with pyarrow==18.1.0 --with requests==2.34.2 python -B \
  scripts/collect_selection.py select "$FRAME_DIR" --output "$CANDIDATE_DIR" \
  --method keyword_screened --per-document 3 --sample-seed 2026111927 \
  --seed 2026111917 --stride 64 --templates none --workers 3
python3 -B scripts/selection_manifest.py status "$CANDIDATE_DIR"
```

For the survey, use its code revision, `--method hybrid --stride 1000000 --seed 2026111917 --templates none`, and omit the cap options. A random sample of actual retained spans can be drawn and checked against the source with `scripts/review_manifest_sample.py DIRECTORY --seed 2026111931 --count 32 --display-context` from revision `f679f02` or later. Use a private terminal when displaying context. The full source corpus can still supply replacement passages outside the candidate frame when audits find gaps.

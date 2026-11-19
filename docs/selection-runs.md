# Selection runs before annotation

These experiments used earlier selection policies. The [current selector and comparison](selection-privacy-timing.md) start from the original pages and defer personal disclosure decisions to reading annotation.

The runs use the 175 original shards of the pinned Japanese training split. The sampling frame assigns every source row group either to the selected frame or outside it. Only groups in the frame have their text assessed. Source text is streamed in bounded batches. A candidate record stores source coordinates and a digest. The `frame.json` used by the optional geographic experiment is independent of these runs. [Source catalog and replay](streaming-and-freeze.md)

| Run | Code revision | Rows included in the frame | Eligibility and draw | Policy SHA-256 |
| --- | --- | --- | --- | --- |
| Passage survey | `9b073fc` | One randomly selected row group per shard, 175,000 documents in total | Combined passage rules, all eligible sentences | `5396b9fa015d67278fdb3a1d993cf3b62e0f52ebca5a66b3da2d206eeee1356c` |
| First large candidate | `4b82eef` | One randomly selected row group from each consecutive block of 64 in each shard, including the last partial block, 6,349 groups | Additional boundary checks, screen strongly repetitive keyword pages, up to three eligible sentences per document | `cea07cfecb44002fa7379ec549da93dfb45247b87eb916a5c3b5a4a7628103f4` |
| Second large candidate | `5d67c86` | Same 6,349 groups | Require complete neighboring prose or a contextual route for dialogue, informal writing and technical passages. Apply further guards at quotations and lists. Retain at most three per document, including long documents. | `0ba57edd3cd41e23d5c22c6afd62268532e8c952ed8ded0c1aa961cca3343d81` |

The survey produced **4,005,443 candidate spans**. Collection of the first large candidate stopped after its early audit. The second large candidate uses the same source frame and a stricter passage rule. It uses the same frame seed, `2026111917`, and uses `2026111927` for the within-document draw. All three source selections use `--templates none`. In the paired geographic test, one of the two additional removals was genuine institutional reporting. Limiting how many sentences a long page can contribute had a larger measured effect on exposure to confirmed keyword spam. Some individual written forms also became rarer under that cap. [Geographic comparison](passage-comparison.md) · [Effect of the cap](document-cap-pilot.md) · [Independent keyword and coverage comparisons](keyword-risk-pilot.json)

## What the survey revealed

A uniform draw of 32 of the 4,005,443 saved spans used seed `2026111931`. All 32 resolved to their exact text and digest in the upstream snapshot. One reviewer read each selection with adjacent fragments. Five clear quality problems remained: a price-list bullet with a word broken by a space, a celebrity-news heading, a clause continuing a remark across a punctuation boundary, damaged wording in an affiliate pitch, and a parliamentary turn identifier attached to otherwise readable speech. Four further selections were borderline because of formatting or boilerplate. Two needed privacy assessment of the surrounding account. None of those two passages is reproduced here. The other 21 included technical explanation, conversation, travel and product writing. This is an audit of the original uncapped passage survey. It does not measure the larger candidate's quality.

The complete survey manifest bundle was uploaded to private R2 and downloaded again. Its 81,435,560 bytes have SHA-256 `6ca7bc36fdfb2493645fc36f78466899fd2f1a6ffa42c16a7b5567fbeb3e32dc`. In the project bucket the object key is `surveys/5396b9fa015d67278fdb3a1d993cf3b62e0f52ebca5a66b3da2d206eeee1356c/6ca7bc36fdfb2493645fc36f78466899fd2f1a6ffa42c16a7b5567fbeb3e32dc/survey-candidates.tar.gz`. It contains candidate coordinates and policy metadata. No candidate has been approved for release.

## First check of the larger candidate

An early review sampled 675 documents in nine completed groups of the first three shards. Replaying the pinned policy agreed with all 1,912 saved selections in those documents. Of 36 randomly drawn retained fragments, the context review judged 27 usable and found two boundary problems, two instances of spam and three fragments of interface text. Two were uncertain. All 36 came from this early frame. This result calls for a stricter passage test before accepting a sentence list.

The privacy screen still needs a separate review before release. A second draw also separated sentences omitted only to meet the three-per-document cap from sentences that narrowly failed a quality check. Of 36 drawn from each group, reviewers judged 26 cap-only omissions usable and 11 near-misses usable. These are expected to have different meanings: a cap deliberately leaves out many eligible sentences, while near-misses expose the writing that a stronger quality rule might systematically lose. The saved portion of the first candidate is available as a wider comparison pool. The independent survey covers all 175 shards.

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

## Refine the second large candidate

Repeat the selection command from revision `5d67c86` with `--method guarded`. The second candidate and its subsequent refinement have separate output directories. Revision `c54147b` reopens the pinned source, verifies the base checksums, applies the revised contextual privacy rules and checks a lending-spam layout identified in five separate source pages. The lending check requires the reviewed publisher, its quoted-line layout and credit-related wording across several fragments. Some of the place names in the five pages differed. Their role was to uncover the campaign. Genuine local reporting and finance writing remain eligible. [Independent genre and spelling audit](register-coverage-audit.md) · [Length comparison](body-length-study.md)

The privacy pass can remove a whole identifying source. If only part of a document is withheld, it checks whether the retained sentence still has adequate support from its remaining neighbors. It follows completed base shards and records a source fingerprint for each before moving on. The two stages preserve the original Unicode coordinates and avoid writing page text to disk.

```sh
uv run --python 3.11.13 --with pyarrow==18.1.0 --with requests==2.34.2 python -B \
  scripts/refine_selection.py "$CANDIDATE_DIR" "$REFINED_DIR" --follow --workers 2
```

The next steps for this candidate are to validate coverage and any additions, limit exact repeats across all shards, audit the retained and rejected populations, and freeze the approved version.

## Whole-page qualification for automatic selection

The narrower follow-up at `c54147b` was stopped after a blinded audit found identifiable medical accounts it could miss. The replacement uses the same complete base frame from `5d67c86`. It replays newly completed base shards with the stronger, source-wide qualification rule at `d0b69fe`. Its policy fingerprint is `830cdfedeb009c8e473b2d0bb845609847f4edf08a3e443fcb8a8eab72fc2404`. Against the development observations, this gate withheld all five clear and all three uncertain private cases. In an independent sample from the qualifying sources the reviewer found zero clear or unresolved cases in 48 uniform draws, as well as zero in 16 additional draws with sensitive-topic markers. The audit found meaningful losses in medical, legal and intimate topics. Supplement review therefore covers both the chosen sentence and its full original page. [Privacy assessment](source-qualification.md) · [Whole-source-reviewed register additions](genre-supplements.json)

Five pages on one publisher used the same lending layout and varied the municipality. The narrow campaign rule flagged four before adding the observed word `金融` and five after it. There were zero flags in the 138 distinct comparison pages with public text. Eight additional pages were withheld from contextual review. This case establishes recognition of one campaign on its observed publisher. A separate two-stage search uses lexical matches followed by a local Japanese semantic model. Its implementation independently recovered both verified paraphrase families and flagged zero of the 24 genuine same-topic controls. [Independent paraphrase comparison and pinned model assets](semantic-spam-study.md)

To resume this candidate from its exact source revision, use the following command at `d0b69fe`. The input directory holds the completed or growing guard-based candidate. The model directory holds the verified `model_int8.onnx` and `tokenizer.json` files.

```sh
uv run --python 3.11.13 --with pyarrow==18.1.0 --with requests==2.34.2 \
  --with numpy==1.26.4 --with onnxruntime==1.23.2 --with tokenizers==0.21.4 \
  --with ahocorasick-rs==1.0.3 python -B scripts/refine_selection.py \
  "$CANDIDATE_DIR" "$QUALIFIED_DIR" --qualify-sources --semantic-model "$MODEL_DIR" --follow --workers 2
```

The annotation input is frozen only after the cross-shard repetition cap, coverage checks, supplements and final contextual review.

## Final quality checks on the guarded frame

The next candidate replays the same base frame and capped input from `5d67c86`. It applies whole-source qualification, the tested lending and semantic campaign rules, two narrow source-level privacy holds, and a reversible encoding diagnostic. Fourteen manually adjudicated public spam sources are matched by exact page fingerprints. An unchanged copy can be recognized on a different URL. This list describes known cases and supplies no estimate of future spam recall. Place names are eligible throughout the corpus. [Encoding study](reversible-encoding-study.md) · [Source privacy checks](personal-source-review.md) · [Sentence boundary comparison](surface-polish-study.md)

The two additional boundary checks mask fragments that split a quotation from its reporting clause or fuse two utterances at an informal ending. The surrounding passage is assessed again with defective fragments hidden. Each resulting occurrence still has the original Unicode offsets and sentence fingerprint. A source referral leaves no selected occurrence for that page.

Reproduce this stage in a separate candidate directory with the preceding qualified-stage command, adding `--final-checks`. Its policy fingerprint is `0d611c12eb4a380c646fee01ee07a08bcd7b572a8ebda8324e206e27d518195d`. The complete frame, final selection and quality-review evidence have different fingerprints.

## Compare quality and source diversity before the last pass

A separate prospective review of the polished rule found 75 clearly usable centers in 90 retained occurrences. Four occurrences came from three public spam pages. Some errors also involved mistranslation, typing and broken sentence boundaries. Two occurrences prompted unresolved privacy referrals. The 40 randomly sampled quality omissions included 22 usable sentences. These draws used new source rows in all 175 shards. [Prospective quality and scope](final-selection-audit.md)

The next pass adds two youth-correspondence checks and one check for a signed or profiled account of consequential physical impairment, which can make an otherwise ordinary passage point to a sensitive disclosure. In the independent trials the original youth check added zero exclusions among 15,849 already-qualified pages. After correcting a false match on a conversational verb ending, the injury check added zero among 12,511 already-qualified pages, while still detecting the known signed personal account. Neither sample estimates privacy recall. [Youth comparison](correspondence-review.md) · [Linked medical history](linked-health-review.md)

For spam, a cheap repetition check decides which pages need the local Japanese language model. The model compares a sentence with its real predecessor and a different passage on the same page. Under the selected setting, 91 of 383 prospective sources required inference and 38 of those were declined. In the 87 previously judged occurrences on sources remaining after the two precautionary referrals, clear defects moved from 12/87 to 6/69 and obvious spam from four to zero. The improvement estimate is uncertain, and these judgments come from one bounded panel. Withholding all high-repetition pages or sampling just some of them lost additional usable medical, technical and informal material without removing any further clear defect in that panel. [Language-model comparison](general-fluency-study.md) · [Verified model execution](projected-lm-trial.md)

Six confirmed poor-quality public pages, one isolated grammatical error and repeated sales copy on supplier-directory pages are covered by separate evidence. Each of four source-reviewed additions that the language model would decline is accepted at its exact original sentence offsets. They cover a clinical definition, an aggregate survey, a literary synopsis and a historical public figure. All individual privacy and known-source checks also apply to these occurrences. [Commercial text audit](commercial-context-sample.md)

This precision policy has fingerprint `b65df807d14dd4d41db997a87cb410fc665e5edb2c5a5a7193391e0f76e654d6`. It follows completed shards of the polished source, verifies their receipts and produces a subset at original coordinates. Each source group is committed atomically. The language model requires Python 3.11.13 with ONNX 1.17.0, ONNX Runtime 1.23.2, NumPy 1.26.4 and Tokenizers 0.21.4. The source reader uses PyArrow 18.1.0 and Requests 2.34.2. The model directory holds the pinned Japanese GPT-2 x-small export and tokenizer.

```sh
python -B scripts/collect_precision.py "$POLISHED_DIR" "$PRECISION_DIR" \
  --model-directory "$FLUENCY_MODEL_DIR" --follow --workers 3
```

For a new collector process on the tested M2, the optional launcher lets CPU threads sleep between operations. Give it the archived precision scripts directory followed by the usual collector arguments. An isolated startup produced a byte-identical policy file with the fingerprint above.

```sh
python -B scripts/collect_precision_nospin.py "$ARCHIVED_PRECISION_SCRIPTS" \
  "$POLISHED_DIR" "$PRECISION_DIR" --model-directory "$FLUENCY_MODEL_DIR" --follow --workers 3
```

In a two-worker comparison using the archived collector, eight reviewed public pages produced 960 identical token losses, identical medians and the same three rejections in every round. With both thread pools sleeping, warm model throughput rose from 1.82 to 2.18 pages per second and CPU time fell from 0.685 to 0.483 seconds per page. This timing excludes network access and model initialization. To repeat the comparison, run `scripts/benchmark_precision_nospin.py` with the archived scripts directory, precision policy JSON and language-model directory. [Three rounds per setting](projected-cpu-trial.json)

## Completed guarded and polished selections

The guarded pass assessed **6,347,929 documents** in the predetermined 6,349 source groups and selected **4,665,040 sentence occurrences**. The polished pass retained **3,497,082** of those occurrences (74.96%). All 175 shards of the Japanese split participate. The remaining rows of the 400,138,563-document snapshot were accounted for outside the sampling frame.

A separate read of both stored inventories reproduced their logical digests and every per-shard parent/child receipt. The two stages agreed on source row and group counts in each shard. These totals precede the precision pass, final repetition and boundary checks, and reviewed additions. [Full-frame counts and inventory hashes](guarded-polished-frame.json) · [Reproduction commands](reproduce-selection.md)

# Reproduce the historical privacy-screened selection

This recipe reconstructs the earlier experiment. It applied disclosure checks before reading annotation. Use the [current local selector](select-documents.md) for new candidates. The model environment below also supports the current selector.

The selection starts from a pinned FineWeb2 Japanese snapshot and a predetermined frame of 6,349 row groups spanning all 175 shards. The commands below reconstruct the candidate configured for assembly and final review at revision `82027b49b763c0e8c85b7855d23be3f9404f86e8`. They replay the three upstream policies, check sentence boundaries at line breaks, remove corroborated locality-template occurrences, omit two individually reviewed sentences, add approved web passages and limit each identical web sentence to three contexts. The complete guarded and polished inventories contain 4,665,040 and 3,497,082 sentence occurrences respectively. The assembled inventory supplies the final count. Private publication after review and freeze produces the release key. [Upstream census](guarded-polished-frame.json)

| Stage | Code revision | Expected policy SHA-256 |
| --- | --- | --- |
| Guarded passage selection | `5d67c86` | `0ba57edd3cd41e23d5c22c6afd62268532e8c952ed8ded0c1aa961cca3343d81` |
| Polished source and sentence checks | `f0b91db` | `0d611c12eb4a380c646fee01ee07a08bcd7b572a8ebda8324e206e27d518195d` |
| Precision checks | `47ee5f1` | `b65df807d14dd4d41db997a87cb410fc665e5edb2c5a5a7193391e0f76e654d6` |

## Prepare the environment

Run the following shell blocks in order from this Git checkout on macOS with Git, curl and uv. Use a new private working directory for an independent replay. The default below is separate from the live run. The scripts stream source groups and save sentence coordinates and checksums. The production machine uses an Apple M2, macOS 27.2.1, arm64 CPython 3.11.13 with Unicode 14.0.0, and ONNX Runtime’s CPU provider. Compare the resulting logical shard hashes when reproducing on different hardware.

```bash
set -euo pipefail
repo=$(git rev-parse --show-toplevel)
work="${YOMI_REPLAY_DIR:-${YOMI_DATA_DIR:-$repo/local-data}/replay}"
mkdir -p "$work"
guard="$work/code/5d67c86"
polish="$work/code/f0b91db"
precision="$work/code/47ee5f1"
boundary="$work/code/ab55520"
campaign="$work/code/437eab3"
release="$work/code/82027b4"
review="$release"
chapters="$work/code/c775fe3"
matched="$work/code/5e923f0"
publisher="$work/code/54420ff"
coverage_code="$work/code/8afdb82"
glyph_code="$work/code/7d19d86"
timecode="$work/code/b142730"
early_years="$work/code/44f5418"
for revision in 5d67c86 f0b91db 47ee5f1 5e923f0 ab55520 437eab3 82027b4 c775fe3 54420ff 8afdb82 7d19d86 b142730 44f5418; do
  mkdir -p "$work/code/$revision"
  git -C "$repo" archive "$revision" scripts docs | tar -x -C "$work/code/$revision"
done
py="$work/py311/bin/python"
if [ ! -x "$py" ]; then uv venv --python 3.11.13 "$work/py311"; fi
uv pip install --python "$py" 'pyarrow==18.1.0' 'requests==2.34.2' 'numpy==1.26.4' \
  'tokenizers==0.21.4' 'onnxruntime==1.23.2' 'onnx==1.17.0' 'ahocorasick-rs==1.0.3' \
  'SudachiPy==0.6.11' 'SudachiDict-core==20260428'
```

Fetch the four model assets. Together the four verified assets use 85,117,717 bytes. The runners check their recorded hashes. The polished stage also recovers six reference documents from the pinned FineWeb2 snapshot to initialize its campaign detector. [Ruri model export](https://huggingface.co/onnx-community/ruri-v3-30m-ONNX/tree/1b41a27f31213fc55a9c4653c067770e39406408/onnx) · [Ruri tokenizer](https://huggingface.co/cl-nagoya/ruri-v3-30m/tree/24899e5de370b56d179604a007c0d727bf144504) · [Rinna model export and tokenizer](https://huggingface.co/saldra/rinna-japanese-gpt2-xsmall-onnx/tree/4180cde312d4f516e375e069320c8d163985d991)

```bash
ruri="$work/models/ruri-v3-30m"
rinna="$work/models/rinna-gpt2-xsmall-int8"
mkdir -p "$ruri" "$rinna"
hub=https://huggingface.co
rinna_url="$hub/saldra/rinna-japanese-gpt2-xsmall-onnx/resolve/4180cde312d4f516e375e069320c8d163985d991"
fetch_asset() {
  curl --fail --location --retry 4 --output "$2.part" "$1"
  mv "$2.part" "$2"
}
fetch_asset "$hub/onnx-community/ruri-v3-30m-ONNX/resolve/1b41a27f31213fc55a9c4653c067770e39406408/onnx/model_int8.onnx" "$ruri/model_int8.onnx"
fetch_asset "$hub/cl-nagoya/ruri-v3-30m/resolve/24899e5de370b56d179604a007c0d727bf144504/tokenizer.json" "$ruri/tokenizer.json"
fetch_asset "$rinna_url/onnx/decoder_model_quantized.onnx" "$rinna/decoder_model_quantized.onnx"
fetch_asset "$rinna_url/tokenizer.json" "$rinna/tokenizer.json"
```

## Select and assemble the sentences

Each completed group is independently resumable. Repeating a stage with its original arguments checks existing decisions and continues the work. The commands use the reference implementation. The optional cached and sleeping-thread implementations used to accelerate the production run were checked against the reference. [Guarded collector comparison](guarded-cache-benchmark.md) · [Full precision-group comparison](live-precision-group-parity.json)

```bash
base="$work/guarded"
polished="$work/candidate-04-polished/candidates"
precise="$work/candidate-05-precision/candidates"
final="$work/assembled"
masks="$work/line-wrap-masks"
locality="$work/locality-mask-01/ledger"
"$py" -B "$guard/scripts/collect_selection.py" select "$work/frame" --output "$base" \
  --method guarded --per-document 3 --sample-seed 2026111927 \
  --seed 2026111917 --stride 64 --templates none --workers 3
"$py" -B "$polish/scripts/refine_selection.py" "$base" "$polished" \
  --qualify-sources --semantic-model "$ruri" --final-checks --workers 3
"$py" -B "$precision/scripts/collect_precision.py" "$polished" "$precise" \
  --model-directory "$rinna" --workers 3
"$py" -B "$boundary/scripts/line_wrap_mask.py" "$precise" "$masks" --workers 1
"$py" -B "$campaign/scripts/audit_tutoring_inventory.py" "$work" --shards 175 --include-reserved \
  --directory "$locality"
"$py" -B "$release/scripts/assemble_selection.py" "$precise" "$final" \
  --line-wrap-mask "$masks" --locality-mask "$locality" \
  --reviewed-omissions "$release/docs/reviewed-malformed-omissions.json" \
  --max-identical 3 --seed 2026111947 --model-directory "$rinna" \
  --supplements "$release/docs/genre-supplements.json" \
  --supplements "$release/docs/qualified-topic-supplements.json" \
  --supplements "$release/docs/spelling-supplements.json" \
  --supplements "$release/docs/expressive-ending-supplements.json" \
  --supplements "$release/docs/rare-terminal-vowel-candidates.json" \
  --external-selection "$release/docs/external-selection-v4.json"
```

For a quick setup check in a separate replay directory, add `--shards 0:1 --limit-per-shard 1` to the guarded command and run the first three stages. From a clean checkout, the guarded check assessed 1,000 source rows and selected 616 occurrences. The polished and precision commands wrote the policy fingerprints listed above and reported incomplete upstream inputs. The campaign verifier finds the polished and precision inventories at the two named paths under the working directory. On first use it reconstructs its index from the bundled postal labels and the pinned FineWeb2 source. The full scan includes the groups set aside for blind review and emits the private evidence used at assembly. [Campaign study and nine-shard replay](tutoring-reuse.md)

Assembly applies the line-wrap mask first and the locality mask second, counting their overlap once. The line-wrap profile has SHA-256 `2de73536f1dfe985cbfb997a11e0f2b41dbc6f7f6c20efb492107cc9758abb89`. From the survivors, assembly omits two exact occurrences that both blinded readers judged malformed. The canonical omission evidence has SHA-256 `3efd9cb64be825171372023531c62a1b817fe768de1114af605a7f97295ba049`. Check that `assembly.json` records this digest in `reviewed_omissions_sha256`, reports `reviewed_occurrences_excluded` as 2, and gives `q5_after_reviewed_omissions` equal to `q5_after_pre_cap_filters` minus 2. On the six-shard replay, the original and revised assemblies differed on exactly those two occurrences. [Blinded judgments](precision-production-preflight.md) · [Six-shard comparison](reviewed-omission-prefix.md)

Assembly then adds the approved web spans and applies the global three-context limit. The five web files merge into **65 reviewed occurrences from 63 documents on 53 sites**, with canonical SHA-256 `52cdd52f632da9fe1db5f70c2b1cf23e535e0c97a4dbbab8f2fc8259b7e5f733`. The first three contribute 23. The fourth contributes 34 of 36 previously proposed expressive endings. All eight independently reviewed entries from `rare-terminal-vowel-candidates.json` are selected in their own fifth file (SHA-256 `5f3b69543d3ee71e6a6e4f34faccbf223e61b333d5d86e60d532a754f0b95165`). The 42 expressive additions come from 40 documents on 34 sites. Before the global identical-surface cap, fourteen of these pages can contribute a fourth sentence. The four-work external companion has SHA-256 `9c6bfa082188538cd5024f4448ea68cf894132f214d7000f57023147c4353b8c`. Assembly independently verifies the web spans and four external editions. [Current input files, counts and fingerprints](reviewed-web-additions.json) · [Earlier 34 decisions](expressive-ending-selection.md) · [Eight rare-vowel checks](rare-terminal-vowel-replay.json)

To reproduce the supplement check independently, the following command rebuilds the merged input, recovers the 42 expressive centers from the pinned source, checks their absence from the precision inventory, and reports the resulting document counts. The printed JSON can be compared with the committed record. It uses the precision inventory and model directory established above. [Replay program](../scripts/verify_selected_supplements.py)

```bash
"$py" -B "$release/scripts/verify_selected_supplements.py" "$work"
```

## Measure coverage and review the candidate

Set `YOMI_BCCWJ_CORE` to the licensed 2011 `core_SUW.zip`. The production archive has SHA-256 `3e36a37557d62b5ff1d8d2b5a68dfc6da0b805139f0be6591d1153b38b2aca51`. Its uncompressed `core_SUW.txt` is 193,283,551 bytes with SHA-256 `c684ba32de6ce87989fc7826ef9a9caaf5d2ffe2bda335af079f319d1ad9de3b`. The comparison gives white papers and newspapers half weight. The web survey and its supplements can be replayed independently of the licensed reference.

```bash
"$py" -B "$coverage_code/scripts/coverage_final.py" "$final" --bccwj-core "${YOMI_BCCWJ_CORE:?Set the path to core_SUW.zip}" \
  --workers 7 --coalesce --checkpoints "$work/coverage-checkpoints" --output "$work/coverage.json"
"$py" -B "$glyph_code/scripts/verify_reference_glyph_contexts.py" final "$final" \
  --checkpoints "$work/coverage-checkpoints" --coverage-report "$work/coverage.json" \
  --output "$work/reference-glyph-contexts.json"
"$py" -B "$matched/scripts/compare_precision_coverage.py" "$polished" "$precise" \
  --output "$work/matched-coverage.json"
"$py" -B "$release/scripts/site_concentration.py" \
  --selection guarded "$base" --selection polished "$polished" --selection precision "$precise" \
  --selection assembled "$final" --host-detail fc2.com --host-detail hatenablog.com --output "$work/sites-final.json"
"$py" -B "$timecode/scripts/crawl_period_coverage.py" "$base" "$polished" "$precise" \
  --assembled "$final" --workers 2 --output "$work/crawl-final.json"
chapter_cache="$work/chapter-cache"
"$py" -B "$chapters/scripts/chapter_frame.py" "$precise/policy.json" "$chapter_cache" \
  --workers 3 --output "$work/production-frame.json"
"$py" -B "$chapters/scripts/chapter_frame.py" "$precise/policy.json" "$chapter_cache" \
  --selection "$final" --workers 3 --output "$work/final-chapter-counts.json"
"$py" -B "$publisher/scripts/publisher_witness_retention.py" "$final" > "$work/final-story-passages.json"
```

The final story-passage check uses only the local inventory. It counts how many of eight Éverystar passages found in the current reader's story body and one independently reviewed Kakuyomu passage survived assembly. Record the counts for each publisher alongside the final inventory fingerprint. This small set can establish the presence of particular passages. Estimating the proportion of fiction requires broader sampling. [How story passages were identified](literary-publisher-body-coverage.md)

For the exact spelling ユーザーエクスペリエンス, six occurrence IDs from six sites passed the complete duplicate-cap check. One already reserved sentence also received a contextual review. Compare these IDs with the assembled inventory when recording the final coverage findings. [Spelling evidence and replay](reviewed-omission-spellings.md)

The crawl-period comparison follows the same 175,000 source pages through each selection stage. For each capture year and Common Crawl campaign, compare the share of original pages, pages that contributed a sentence, and selected sentences. Separate tables for the first 45 shards and the remaining 130 show how well results from early in the run generalize. These dates measure when the crawler retrieved a page. The page may have been written much earlier. [Fields in the pinned FineWeb2 edition](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2/raw/af9c13333eb981300149d5ca60a8e9d659b276b9/README.md)

All 71 campaigns observed among those 175,000 pages contributed polished sentences. Pages crawled in 2017 accounted for 25.47% of that sample and supplied 29.25% of the polished sentences. For 2022 the shares were 13.15% and 11.50%. The first 45 groups included only 37 campaigns. They missed 2013, 2016 and 2024, all of which were present in the other 130 groups. Even all 175 groups missed 2014 and 2015, although the regular production frame contains at least 4,000 and 1,000 pages from those years respectively. [Measured distributions and group counts](crawl-period-matched-first45.json)

Checking the original capture date on each of those 5,000 pages resolves the two apparent gaps. Precision retained **2,089 sentences from 944 pages** in four 2014 groups and **594 from 255 pages** in one 2015 group. The matched sample missed all five groups. Other groups span year boundaries and may contain more examples. Use the same five groups to check retention after assembly. [Dates, document counts and selection commitments](crawl-period-2014-2015.json)

```bash
"$py" -B "$early_years/scripts/rare_crawl_year_coverage.py" "$base" "$polished" "$precise" \
  --assembled "$final" --output "$work/crawl-2014-2015-final.json"
```

If the capture-period or glyph findings inform acceptance, include their counts and the matching assembled-inventory fingerprint in the saved decision.

The coverage pass also counts ten narrower expressions chosen after the contextual review of precision losses. They cover local finance and elections, character encoding and chip design, and film or literary criticism. Compare each spelling’s sentence, document and site support in the web and combined inventories. `セル・ライブラリ` and `セルライブラリ` have separate counts. These figures can identify terms needing investigation. The selections and the earlier equal-volume comparison retain their original rules. [Context and scope of the exploratory check](matched-precision-coverage.md)

The final glyph report uses the verified coverage counts to revisit only the shards that contain 摑 or 鉉. It counts the forms of 摑 with common verb endings and distinguishes the two BCCWJ given-name spellings with 鉉 from explicit kettle-handle expressions such as `鉄瓶の鉉`. It also reports selected sentences with a less specific vessel cue and occurrences it could not classify. Check ambiguous uses in context after the blind review before concluding that the reading つる is missing. Web and external results are reported separately. In the three-shard positive control, a given-name occurrence dropped at the precision stage and returned when only its fluency check was disabled. [Control counts](reference-glyph-context-controls.json) · [Reference uses and attested alternatives](reference-glyph-gaps.md)

After assembly and coverage checks, use the same source and mask arguments for the blind review and for replaying its saved verdicts. The two invocations below open the final review and verify the recorded ratings respectively. A canceled review can be repeated before writing the report.

```bash
final_audit() {
  "$py" -B "$review/scripts/audit_final_selection.py" --base "$base" --base-rules "$guard/scripts" \
    --pre-cap "$polished" --stage-rules "$polish/scripts" --model "$ruri" --stage-python "$py" \
    --precision "$precise" --precision-rules "$precision/scripts" --precision-model "$rinna" \
    --precision-python "$py" --final "$final" --line-wrap-masks "$masks" --locality-mask "$locality" "$@"
}
final_audit --blind-review --registers --output "$work/context-review.json"
final_audit --review "$work/context-review.json"
```

Lexical coverage replays every assembled center and counts the original spellings. The 42 expressive additions alone support nine clipped っ endings on nine sites, fifteen length marks on fifteen sites and eighteen small vowels on fifteen sites. The four-stage site comparison uses one predetermined group per shard, covering 175,000 original pages. It records aggregate concentration with anonymous site ranks, plus counts of distinct hostnames within FC2 and Hatena Blog. The chapter comparison covers the regular 6,349-group frame and uses the same baseline and final recognizer. Its URL matches identify possible literary pages. Contextual review establishes their subject. [Rare-vowel review](rare-terminal-vowels.md) · [Complete upstream site comparison](site-concentration.md) · [Conversational spelling study](colloquial-spelling-audit.md) · [Chapter-frame coverage](literary-production-frame.md)

The blinded web review uses the same `82027b4` checkout as assembly. The auditor reads the reviewed-omission evidence from the assembled policy and replays the already inspected 768-document preflight. In `context-review.json`, check that `prior_reviewed_occurrence_omissions` records two original retained occurrences, two absences from the assembled inventory and zero overlap with the earlier masks. These historical checks have their own counts, and all 768 pages are reserved from the fresh review. The auditor goes on to draw from eligible occurrences across the full assembled inventory and compare them with several kinds of rejected occurrence. Both draws reserve the same prior review pages, including all 63 sources for the 65 supplementary web sentences. The report gives the full and eligible retained counts. [Independent check on 3,497,082 upstream occurrences](fresh-review-frame-preflight.json) The audit checks every corroborated campaign removal against the original source. It includes up to 36 fresh occurrences from that group and records how many were eligible for a new judgment. After assigning quality verdicts, the reviewer classifies the usable passages by writing form and subject. A separate contextual review covered all four external passages. Its evidence applies to the companion with the matching content digest. The accepted review records the exact policy and inventory digests, quality findings, coverage and remaining gaps. Embed the completed audit and coverage reports in the acceptance record so their findings and aggregate verdicts survive private archive recovery. The packer accepts the contextual, lexical, external and optional matched-coverage reports. If site concentration or literary-platform counts inform the decision, include their aggregate findings in the decision JSON together with the ordered group or baseline digest from each report. The private release preserves the entire decision. [Package and recover the review](portable-review-evidence.md) · [Six-shard review](precision-production-preflight.md) · [External context verdicts](external-context-review.json) · [Final audit and review scope](final-selection-audit.md) · [Chapter-page coverage on the production frame](literary-production-frame.md) · [Freeze and R2 recovery](streaming-and-freeze.md#review-freeze-and-replay)

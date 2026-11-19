# From a pinned source to a reviewed sentence list

The checkpoints and release procedures on this page refer to the historical privacy-screened experiment. The current filter reselects from original source pages and defers disclosure judgments to reading annotation. [Current selector](select-documents.md)

The Japanese FineWeb2 training split at revision `af9c13333eb981300149d5ca60a8e9d659b276b9` contains **400,138,563 documents in 400,154 Parquet row groups and 175 files**. The [local catalog](../scripts/jpn_train_shards.json) records the upstream file paths, lengths, SHA-256 identities, row counts, footer lengths and row-group counts. Those counts and identities were checked across all 175 files. The source files total 716,653,211,753 bytes. Global row numbers follow lexical file order and the original row order within a file. [Pinned source](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2/tree/af9c13333eb981300149d5ca60a8e9d659b276b9/data/jpn_Jpan/train)

## Select a frame

Before reading the articles, the default frame divides each shard into strata of 64 consecutive row groups and chooses one group uniformly per stratum (including the last, possibly shorter stratum). Seed `2026111917` gives 6,349 groups across all 175 shards. Documents in the same group are sampled together. Last, incomplete strata have different selection probabilities. Use group-aware weights for a representative population estimate. A row outside this frame is accounted for as **outside the frame**. Each row in a sampled group is **assessed** for sentence eligibility. The checked guarded and polished inventories both account for 6,347,929 assessed source documents and record outside-frame groups separately. [Verified counts](guarded-polished-frame.json)

The example below is an early hybrid-passage experiment. For the guarded, polished and precision stages used by the production candidate, use the [pinned reproduction commands](reproduce-selection.md). The experiment builds its own candidate using the hybrid passage rule. The method is a research choice and can be changed in a new candidate directory. A separate versioned directory is appropriate whenever the policy, privacy rules, seed, model or filter changes. The selection operates independently of any geographic evidence collection.

```sh
uv run --with pyarrow==18.1.0 --with requests==2.34.2 python -B \
  scripts/collect_selection.py select "$INVENTORY_DIR" --output "$CANDIDATE_DIR" \
  --method hybrid --templates none --workers 3
python3 -B scripts/selection_manifest.py status "$CANDIDATE_DIR"
```

The runner prints the policy SHA-256. Its per-shard transactions allow interrupted work to resume with the same command. Use, for example, `--shards 0:20` for the first twenty shards and `--limit-per-shard 1` to visit at most one further group in each during an invocation. `--method fluency --fluency-model PATH` binds a fitted model by its content digest. Selection finishes in candidate state, ready to evaluate. [Selection runner](../scripts/collect_selection.py)

To limit how much a single page contributes, add `--per-document 3 --sample-seed 2026111927` and choose a new candidate directory. The default has no cap. The cap samples from each document’s eligible spans after privacy and passage checks. It keeps all spans up to the requested limit. Longer documents contribute the spans with the lowest SHA-256 ranks, then return them in source order. The rank input is the ASCII string `ja-yomi-document-cap-v1:REVISION:SEED:ROW:START:END` using decimal integers and original code-point offsets. Ties use the coordinate order. With the same seed, a smaller cap selects a subset of a larger cap. Replaying the same options reproduces the selection across worker counts and shard order. The sample seed defaults to `2026111927` and operates independently of the row-group frame seed.

## Optional search for geographic templates

This experiment looks for an identical sentence skeleton with an observed place-name replacement. Presence of a place name alone supplies no evidence. `target` collects privacy-screened skeleton digests from the sampling frame. `witness` explicitly starts the expensive pass through **all 400,138,563 documents**, looking only for evidence relevant to those skeletons. The complete-pass receipts and a merged digest index are required only if selecting with `--templates corpus`. Run the stages in the same inventory directory with the same seed and stride. Select into a separate candidate directory for comparison. Neither evidence stage selects or freezes any sentence.

```sh
uv run --with pyarrow==18.1.0 --with requests==2.34.2 python -B \
  scripts/collect_selection.py target "$INVENTORY_DIR" --workers 3
python3 -B scripts/collect_selection.py status "$INVENTORY_DIR"
# Only for an experiment requiring source-wide substitution evidence:
uv run --with pyarrow==18.1.0 --with requests==2.34.2 python -B \
  scripts/collect_selection.py witness "$INVENTORY_DIR" --workers 3
uv run --with pyarrow==18.1.0 --with requests==2.34.2 python -B \
  scripts/collect_selection.py select "$INVENTORY_DIR" --output "$GEOGRAPHIC_CANDIDATE_DIR" \
  --method hybrid --templates corpus --workers 3
```

Source text stays in memory during processing. The reader checks exact HTTP ranges and validates the remote footer and every group's geometry on opening. It fetches only the projected columns. Sequential scanning uses two 16 MiB forward-cache blocks per reader, plus footer objects and decoded batches. Sparse frame access fetches exact column chunks. Checkpoints retain compact evidence digests and coordinates. A sequential transport check visited 24,000 documents in 15.92 seconds including setup, receiving 61,619,365 bytes. At that one observed rate, a single reader would take roughly 58 hours for a whole-source pass before filtering costs. A separate single-group hybrid extraction on shard 174 assessed 1,000 documents, received 2.48 MB and produced about 448 KiB of SQLite span data. Neither figure is a full-run forecast. To validate the filenames, sizes and upstream content identities again, run `scripts/source_snapshot.py --verify-tree` in the same environment. [Source reader](../scripts/source_snapshot.py)

## Review, freeze and replay

For the production assembly, first check that `assembly.json` records two reviewed omissions after the line-wrap and locality checks. The final auditor from revision `82027b49b763c0e8c85b7855d23be3f9404f86e8` verifies their original precision occurrences, absence from the assembled inventory and reservation from the fresh review. The contextual report records these checks under `prior_reviewed_occurrence_omissions`. Use the same archived revision to pack and extract the review evidence. [Production audit commands](reproduce-selection.md#measure-coverage-and-review-the-candidate)

Review a fresh sample of retained sentences and plausible rejected sentences with context. Evaluate coverage of the relevant genres and spellings against the source and adjusted BCCWJ reference. Record the findings and unresolved limitations in an aggregate review JSON. For an assembled candidate, copy both `policy_sha256` and `inventory_sha256` from the final audit report. Include `retained_review`, `rejected_review` and `coverage_review` with the findings. Embedding the reviewed reports also preserves their panel verdicts, register counts and scope after loss of the working directory. See the [portable review evidence recipe](portable-review-evidence.md). Set `decision` to `accept` only after the findings support using the candidate. The frozen decision can carry an aggregate account of site concentration and literary coverage together with the reports’ provenance digests. Exclude private source details from these findings.

```sh
python3 -B scripts/selection_manifest.py freeze "$CANDIDATE_DIR" "$POLICY_DIGEST" --review "$QA_JSON"
python3 -B scripts/selection_manifest.py verify "$CANDIDATE_DIR" "$POLICY_DIGEST"
uv run --with pyarrow==18.1.0 --with requests==2.34.2 python -B \
  scripts/selection_manifest.py verify "$CANDIDATE_DIR" "$POLICY_DIGEST" --replay
```

Freeze validates the policy, all 175 shard inventories, row continuity, frame membership, span ordering and checksums. A logical SHA-256 per shard covers the policy, source identity, group boundaries, assessment status and selections. A frozen inventory also binds the accepted review by SHA-256. Each FineWeb2 sentence ID carries the source revision, global document row, zero-based Unicode code-point start, exclusive end and a 16-byte BLAKE2b digest of the exact UTF-8 substring. Replay recovers each selection from its pinned source and verifies its digest. The FineWeb2 coordinate manifest stores no sentence text, URL or surrounding passage. The external companion carries separately approved attribution and source links. A technical check independently confirmed the selected source text and document IDs in the first, middle and last shard through the Dataset Viewer. [Manifest operations](../scripts/selection_manifest.py)

## Archive completed candidate shards to private R2

Run this command while selection is in progress or after it finishes. The limit applies to newly archived shards in this invocation. Omit it to process every complete shard currently available.

```sh
python3 -B scripts/archive_candidate.py "$CANDIDATE_DIR" --limit 1
```

The first completed shard also uploads the selection policy. The archive rebuilds each SQLite shard from validated sentence coordinates and digests, checks the logical hash and frame membership, uploads to the private `ja-yomi-corpus` bucket, then downloads the object and verifies its byte checksum. It writes receipts under `$CANDIDATE_DIR/r2-archive/<policy-sha256>/`. Each shard receipt identifies the source policy, logical shard digest, R2 key, byte count and object SHA-256. Repeat the command to resume after interruption or as more shards finish. The candidate and its selection checkpoints stay on disk.

To restore, download the policy and shard objects named in the receipts into one directory using their original filenames. Check their SHA-256 values against the receipts. If the local receipts are unavailable, the R2 object keys under `candidates/<policy-sha256>/` carry the object SHA-256 and the shard paths also include the logical digest. Run `scripts/selection_manifest.py status` on the restored candidate directory. An archive can contain a partial selection while the remaining shards are still being processed. [Archive command](../scripts/archive_candidate.py)

### Resume the precision pass from R2

The precision collector needs a checked receipt connecting each completed shard to its input. The recovery index keeps these receipts with the private R2 object keys. It also identifies the complete polished input by its inventory digest. Supply that input locally or rebuild it using the guarded and polished steps in the [production recipe](reproduce-selection.md). The archive contains the precision selection and aggregate counts for its ancestors. A fresh restore recomputes work beyond the indexed prefix from the polished input.

On 19 November 2026 we restored shards 0–47 from private R2 into an empty working directory. Their 32,276,480 bytes of coordinate data cover 1,056,441 selected occurrences from 2,086,000 assessed pages. The production worker accepted every restored shard with source and model access disabled. We then ran it on the next shard, interrupted it after the first group and restarted it in a fresh process. It skipped the saved group and committed the next one. The 450 and 396 resulting occurrences matched the uninterrupted production run exactly. The receipt supplies `recovery_index.key` and `recovery_index.sha256` for the restore commands below. [Verified private checkpoint and recovery key](precision-recovery-first48.json)

A second restore from private R2 read all 96 shards of the next checkpoint, including 63,549,440 bytes of sentence-coordinate data. Across 4,150,000 assessed pages, all 2,070,925 selected occurrences matched the live inventory. The original worker accepted all 96 shards as complete with source and model access disabled. To recover this checkpoint, use the `recovery_index.key` and `recovery_index.sha256` from its receipt with the matching polished input described above. [96-shard recovery key and verification](precision-recovery-first96.json)

To checkpoint a later prefix, run `archive_candidate.py` on the current precision directory, then run the commands below with the number of consecutive completed shards starting at zero. Revision `3aac3c3` contains the recovery tool. The checkpoint uploader downloads the index again and prints its object key and SHA-256. Save both for recovery.

```sh
"$py" -B scripts/precision_recovery.py build --q5 "$precise" --q4 "$polished" \
  --prefix "$count" --output "$work/precision-prefix.json"
"$py" -B scripts/archive_checkpoint.py "$work/precision-prefix.json" \
  --prefix checkpoints/precision-resume --wrangler "$wrangler"
```

Given the saved key and digest, restore into a new directory. The restore verifies each downloaded object, checks that its selected occurrences were present in the matching polished input, and exercises the precision collector’s completed-shard check. The last command continues model inference from the recovered selection using the pinned production rules.

```sh
"$wrangler" r2 object get "ja-yomi-corpus/$index_key" --remote --file "$work/recovered-index.json"
"$py" -B scripts/precision_recovery.py restore "$work/recovered-index.json" \
  --expect-sha256 "$index_sha" --q4 "$polished" --destination "$work/recovered-precision" --wrangler "$wrangler"
"$py" -B "$precision/scripts/collect_precision.py" "$polished" "$work/recovered-precision" \
  --model-directory "$rinna" --workers 3
```

### Final private R2 release and recovery

Publish the frozen, accepted selection from its project checkout. For the current assembly, supply the precision candidate (05), the polished candidate (04) and the guarded candidate (02). Use the Python interpreter, archived release code (`82027b4`) and directory variables from the [production recipe](reproduce-selection.md). For other releases, follow the chain of `base_policy` fields to its source.

```sh
"$py" -B "$release/scripts/archive_release.py" publish "$final" \
  --base "$precise" --base "$polished" --base "$base"
```

The publisher checks the local freeze, review, source catalog, ancestor inventories, assembly totals and each refinement receipt before uploading. It reuses verified snapshots of the final selection, checks their remote bytes and logical contents, and writes the release index last. A retry uses the same content-addressed keys. Local disk space for verification includes one compact shard at a time. The JSON receipt is saved as `$final/r2-archive/<final-policy>/release.receipt.json`. Keep its full `key` independently of the selection directory.

To recover into a new directory using that exact key:

```sh
"$py" -B "$release/scripts/archive_release.py" restore "$RELEASE_KEY" "$DESTINATION"
```

Recovery verifies the index hash, every object's byte count and SHA-256, the complete shard inventory and the review. The destination appears after verification. It contains the final sentence coordinates, content fingerprints, policy, review and assembly or supplementation evidence. Ancestor settings, aggregate inventories and per-shard provenance are under `bases/<ancestor-policy>/`. Intermediate sentence coordinates and source documents are omitted. To additionally check the restored offsets against the pinned FineWeb2 revision, run `scripts/selection_manifest.py verify` with `--replay` as described above. Both archive commands accept `--wrangler /path/to/wrangler`.

## Freeze web and literary selections together

Run assembly after the precision pass over the polished FineWeb2 candidate has completed. The production release checkout `82027b4` supplies five FineWeb2 supplement files with **65 reviewed occurrences** in the original coordinate system. The original three contribute 23. Two expressive-ending files contribute 42 occurrences from 40 pages on 34 sites. The fourth file contains the earlier 34 accepted centers. The separate fifth input, `rare-terminal-vowel-candidates.json`, contains all eight subsequently accepted examples of ぃ, ぅ and ぉ. Before the global duplicate cap, 14 of these 40 pages can contain four selected sentences. [Five verified files and their fingerprint](reviewed-web-additions.json) · [Rare-vowel replay](rare-terminal-vowel-replay.json) · [Earlier 34 decisions](expressive-ending-selection.md)

The external selection contains four sentences from four authors on two sites. Its sources are a 1921 short story, a 1946 essay with the multiplier 六倍, a 2019 adult romance released under CC0, and a 2013 novel released under CC BY 4.0. The manifest carries the editions, offsets and publisher credits, including the attribution and change notice for the 2013 work. [Spelling search](reference-spelling-survey.md) · [Historical literary source](external-literary-selection.md) · [2019 literary source](contemporary-literary-selection.md) · [2013 literary source](independent-fiction-selection.md)

```sh
"$py" -B "$release/scripts/assemble_selection.py" "$precise" "$final" --max-identical 3 --seed 2026111947 \
  --line-wrap-mask "$masks" --locality-mask "$locality" --model-directory "$rinna" \
  --reviewed-omissions "$release/docs/reviewed-malformed-omissions.json" \
  --supplements "$release/docs/genre-supplements.json" \
  --supplements "$release/docs/qualified-topic-supplements.json" \
  --supplements "$release/docs/spelling-supplements.json" \
  --supplements "$release/docs/expressive-ending-supplements.json" \
  --supplements "$release/docs/rare-terminal-vowel-candidates.json" \
  --external-selection "$release/docs/external-selection-v4.json"
```

The production recipe builds the two mask directories before assembly and fixes the duplicate-selection seed. Assembly first removes line-wrap omissions, then corroborated campaign occurrences still present. It removes the two exact reviewed occurrences from those survivors, adds the approved web spans and applies the three-context limit on identical web sentences. The reviewed omission file has canonical SHA-256 `3efd9cb64be825171372023531c62a1b817fe768de1114af605a7f97295ba049`. The assembly receipt records `q5_after_pre_cap_filters` after the first two masks and `q5_after_reviewed_omissions` after the two further removals. [Production recipe](reproduce-selection.md) · [Six-shard verification](reviewed-omission-prefix.md)

The merged web supplement digest is `52cdd52f632da9fe1db5f70c2b1cf23e535e0c97a4dbbab8f2fc8259b7e5f733`. Use the pinned Python environment and local precision model from the recipe. Each in-source addition must still have the approved original text, publisher, sentence boundaries and whole-source review. Assembly checks the Aozora archive and both contemporary works’ archived publications against their source and rights receipts. The policy includes a content digest for the entire external selection, and the same file travels with the private release. The inventory records the FineWeb2 occurrence count in `sentences`, the external count in `external_sentences`, and their sum in `total_sentences`. The quality review binds the combined inventory. A new, complete source replay rechecks both source families with `selection_manifest.py verify --replay`.

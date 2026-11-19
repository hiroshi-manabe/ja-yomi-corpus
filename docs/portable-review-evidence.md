# Recovering the judgments behind a frozen selection

The private release carries the accepted `quality-review.json` and binds its complete contents by SHA-256. A local path inside that file survives as a string. To recover the findings after losing that local directory, put the reviewed reports themselves in the record. The optional packer uses the existing release format. It works with the completed FineWeb2 audit and separately reviewed external companion. [Freeze code](../scripts/selection_manifest.py) · [Archive and recovery](../scripts/archive_release.py)

### Before freezing

1. Finish the blind quality review, optional register classification, coverage measurement and external review. Run the final audit again with the original arguments and `--review "$work/context-review.json"` to verify the recorded draw and visible occurrence receipts. [Pinned commands](reproduce-selection.md) · [What the judgment labels mean](final-selection-audit.md)
2. Write your own decision JSON after examining those results. Include the exact `policy_sha256` and `inventory_sha256` from the completed contextual audit, `retained_review`, `rejected_review`, `coverage_review`, and any unresolved issues that affected your judgment. Under `reviewers`, record the role of each contributor. State who rated the contexts and who accepted the candidate. For model assistance, include the model identifier or version if known and how it participated. Record the audit checkout revision, review date and any adjudication. Use aggregate findings and omit identifying or quoted source material. Choose `"decision": "accept"` only if that is your explicit decision. The packer takes an existing decision and never issues one.
3. From a checkout containing the evidence helper, run the commands below using the paths from the reproduction guide. The optional matched-coverage argument is for the upstream Q4/Q5 comparison when it informed the decision. The packer checks the retained draw against its eligible and excluded occurrence counts and the number of previously reviewed supplement pages. It also verifies policy and inventory identities, web and companion counts, the two exclusion-proof bindings, privacy-panel suppression and the coverage report’s ordered shard digest. [Evidence helper](../scripts/review_evidence.py)

```sh
"$py" -B "$review/scripts/review_evidence.py" pack "$final" "$work/decision.json" "$work/acceptance-with-evidence.json" \
  --context-review "$work/context-review.json" --coverage "$work/coverage.json" \
  --external-review "$release/docs/external-context-review.json" --matched-coverage "$work/matched-coverage.json"
policy=$("$py" -c 'import json,sys;print(json.load(open(sys.argv[1]))["policy_sha256"])' "$work/decision.json")
"$py" -B "$release/scripts/selection_manifest.py" freeze "$final" "$policy" --review "$work/acceptance-with-evidence.json"
```

Four works by four authors receive a separate exhaustive literary review. Its first three passages were shown without titles or author names. The fourth was rated with the work identity known. The FineWeb2 evidence includes the actual sampling frame, seeds, size of each sample, decision counts, ordered draw commitments, the auditor’s source fingerprints, and register aggregates when collected. Every panel containing a privacy referral keeps its whole-draw commitment and aggregate labels only. For other panels, the saved per-occurrence fingerprints associate the source identities with the reviewer’s judgments. The text, excluded coordinates and context displayed to the reviewer do not belong in the evidence file. [External findings](external-context-review.json) · [Final contextual audit](../scripts/audit_final_selection.py)

### Recover the reviewed reports from R2

For the production policy with two individually reviewed omissions, packing and extracting the evidence also verify the historical review counts. The saved final audit keeps these counts outside the fresh random panels. [Review evidence and replay](precision-production-preflight.md)

After [publishing the frozen selection](streaming-and-freeze.md#final-private-r2-release-and-recovery), read the key from its publication receipt and keep a copy with the project records. That key identifies the exact release even if a newer selection is published later.

```sh
receipt="$final/r2-archive/$policy/release.receipt.json"
RELEASE_KEY=$("$py" -c 'import json, sys; from pathlib import Path; print(json.loads(Path(sys.argv[1]).read_bytes())["key"])' "$receipt")
```

On recovery, use the saved key, the pinned code from the reproduction guide and a new destination directory. These commands also work on a machine that has only the key and that checkout after preparing its Python environment and private R2 access.

```sh
restored="$work/restored-selection"
"$py" -B "$release/scripts/archive_release.py" restore "$RELEASE_KEY" "$restored"
"$py" -B "$review/scripts/review_evidence.py" extract "$restored" "$work/recovered-reports"
```

The second command verifies the frozen selection and exports the original JSON values as `context-review.json`, `coverage.json`, `external-context-review.json`, and, when supplied, `matched-coverage.json`. The decision narrative, contributor descriptions and unresolved issues stay in `$restored/quality-review.json`. JSON whitespace may differ from the input reports. Their values and recorded verdicts are preserved.

Recovering the judgments and independently repeating the draw have different input requirements. Restore supplies final coordinates, ancestor policies, per-shard aggregate evidence and the accepted judgments. To reproduce every display, use the original or rebuilt guarded, polished and precision **coordinate inventories**, both private exclusion ledgers, the pinned rules and models, the original FineWeb2 snapshot and the same audit arguments. The `bases/<policy>` directories in a restored release provide ancestor metadata only. Compare the rebuilt audit with the extracted report using `--review`. Recomputing the weighted reference measurement also needs the licensed BCCWJ core. A redraw checks population and source bindings. Another rater can reach a different judgment, and no individual verdict can be recovered from a privacy-suppressed panel. [Upstream reconstruction](reproduce-selection.md) · [Private restore layout](streaming-and-freeze.md#final-private-r2-release-and-recovery)

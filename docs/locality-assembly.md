# Pre-cap check for the reviewed locality campaign

Two neighborhoods can share an introductory template while the rest of their pages differs. The assembly checks an occurrence against the verified campaign ledger on its original FineWeb2 document and span. Repeated introductions and individually confirmed later sentences qualify for removal. A tutoring question with no matching evidence remains eligible. The same surface on an unaffected document can still occupy a place under the global duplicate limit. [Reviewed signatures](tutoring-reuse-registry.json) · [Source matcher](../scripts/tutoring_reuse.py)

The locality and boundary rules each use the original Q5 group order. Boundary exclusions take precedence. The assembly reports the gross locality matches, the intersection with the boundary rule, the resulting additional omissions, and the number of surviving Q5 occurrences. It then merges individually reviewed additions and caps identical text. The two passes must produce identical per-shard intersection counts. The final policy carries shard counts and hashes. The private ledger holds the omitted coordinates. [Assembly and offline checks](../scripts/assemble_selection.py)

On a bounded preflight, **23 of 23 approved FineWeb2 additions passed both rules**. The regular supplement resolver reloaded all 23 original documents, verified their checksums, spans, privacy, source reviews and Q5 model decisions, and tested each center’s actual visible left boundary and campaign membership. The documents occupied 23 groups in 21 shards. While Q5 was running, the check used source geometry from three Q5 groups, eleven Q4 groups and nine completed survey groups. Each geometry record was checked against the pinned Parquet group during source replay. The three supplement lists, Q5 configuration and model, and registry digest matched the intended assembly inputs. This preflight establishes supplement eligibility. The complete Q5 ledger and final assembly determine the eventual omission counts.

Once both private proof sets and the complete Q5 inventory are available, use a fresh destination. The following command assumes the checkout contains the combined consumer. The variables identify the Python environment, private input/output directories, model and two verified evidence directories.

```bash
"$py" -B scripts/assemble_selection.py "$q5" "$fresh_destination" \
  --max-identical 3 --seed 2026111947 --model-directory "$rinna" \
  --line-wrap-mask "$boundary_masks" --locality-mask "$locality_ledger" \
  --supplements docs/genre-supplements.json \
  --supplements docs/qualified-topic-supplements.json \
  --supplements docs/spelling-supplements.json \
  --external-selection docs/external-selection-v4.json
```

Supplying only `--line-wrap-mask` preserves the previous boundary-only selection and policy identity. Both options can also be omitted. A locality-only run uses `--locality-mask` by itself. Release verification checks the exact registry/software evidence, Q5 ancestry, shard order, range of overlap counts and final arithmetic using the public aggregate proofs. Reproducing individual omissions takes the private ledger. [Earlier boundary check](line-wrap-mask.md) · [Literary companion and attribution](independent-fiction-selection.md)

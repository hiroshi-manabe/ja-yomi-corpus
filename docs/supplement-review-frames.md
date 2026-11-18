# Keeping the original supplement reviews out of the final audit

Whole-page review included sources beyond the 23 early approved additions. The register and topic readers stored aggregate results and approved excerpts' fingerprints. A complete log of every page displayed by the private readers is unavailable. Reserving the complete discovery frames covers those exposures without recording rejected, potentially sensitive locations.

| Discovery frame | Original rows | Rows in assessed Q5 groups | Rows in final rejection groups |
|---|---:|---:|---:|
| Register search, 48 blocks of 500 | 24,000 | 0 | 0 |
| Expanded register search, 64 blocks of 1,250 | 79,999 | 1,000 | 0 |
| Six topic draws, 16 blocks of 32 each | 3,072 | 64 | 0 |
| Union | 107,071 | 1,064 | 0 |

Both register searches omitted the previous comparison rows. The topic reader used the three development and three independent qualification seeds. The counts above use the local group geometry for all 175 shards and the recorded Q5 regular frame. The 1,064 are source rows in assessed groups; some may have contributed no selected sentences. The earlier 4,200-row primary register panel already has its own historical reservation. [Register sampling](../scripts/register_audit.py) · [Topic sampling](../scripts/audit_source_qualification.py)

The separate spelling shortlist displayed 12 term matches across 11 distinct source documents. All 11 were outside the Q5 regular frame. The subsequent sixfold review also found both previously cleared original pages outside that frame. The 350,000-row automated spelling scan therefore needs no additional reservation for these displays. Approved supplement rows are handled separately using the assembled evidence. [Spelling search and counts](reference-spelling-survey.md) · [Sixfold review](sixfold-coverage.md)

`supplement_review_frames.reserved_rows()` reconstructs the union from the original random seeds and returns an immutable set. Its SHA-256 over the canonical sorted row list is `0fa78ee2e05dd12077e49e36b7cf00bb1a35f8e41f2cafbc48daf3079ecf8a80`. The tests reproduce both intersections using the pinned local shard catalog. [Reservation helper](../scripts/supplement_review_frames.py) · [Aggregate checks](../scripts/test_supplement_review_frames.py)

# BCCWJ core alignment pilot

The kana-enriched BCCWJ 1.1 core NT yields **37,506 distinct candidate sentences** with directly transferable kana for every kanji-bearing Sudachi B unit. This supports the [provisional 7,000-sentence core allocation](bccwj-and-benchmark.md#assemble-about-10000-benchmark-sentences) by volume.

| Register | Source blocks | Distinct candidates |
| --- | ---: | ---: |
| Books | 10,075 | 7,680 |
| Magazines | 12,953 | 8,524 |
| Newspapers | 17,050 | 9,441 |
| White papers | 6,037 | 3,119 |
| Yahoo! Chiebukuro | 6,413 | 4,844 |
| Yahoo! blogs | 7,455 | 3,898 |
| Total | 59,983 | 37,506 |

The pilot reads the 26-column source directly and reconstructs the original text from the original offsets. It requires an explicit BCCWJ sentence-start marker, a sentence-final punctuation heuristic, at least one kanji-bearing unit, and complete direct reading transfer on all such units. 44,215 blocks passed the marker and punctuation checks after reconstruction. 37,876 passed all candidate checks before exact-text deduplication. Within the distinct pool, 261,445 kanji-bearing units map directly to one source unit and 19,544 concatenate source kana across complete source units. 12,252 sentences contain at least one such join.

A join now requires the B unit’s dictionary A decomposition to match the source surfaces, boundaries, and kana, with the same whole-unit reading. This flagged 4,053 blocks with at least one unsupported join. A B boundary cutting through an original span with kanji goes to review. Other review reasons include missing kana, ambiguous original/normalized number alignments. Across all source blocks, 6,234 had alignment flags, including 696 with a split kanji unit. Counts can overlap. The pilot assigns readings only to units containing kanji. Digits alone and pure kana or symbols do not receive a reading label at this stage.

Final allocation should keep excerpts and near duplicates together across development and test. The punctuation check can admit fragments. The supplied kana, including the source's `formBase` fallbacks, need a spot check, especially for joined units. The pilot supplies B spans and kana for prefilling. Scored kanji correction units, project number rules, and any alternative valid readings still need editorial decisions. Target-web and challenge examples cover material that the conservative core import leaves out.

## Replay

Use SudachiPy 0.6.11 with SudachiDict-core 20260428. The command checks the enriched TSV SHA-256. Omit `--private-output` to produce only aggregate counts. The optional file contains licensed text and is created with owner-only permissions.

```sh
python -B scripts/bccwj_benchmark_alignment.py /path/to/enriched-core.zip \
  --private-output /path/to/private/candidates.jsonl
```

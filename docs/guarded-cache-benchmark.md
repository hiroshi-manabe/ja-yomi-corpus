# Running the guarded selector with document-scoped evidence reuse

The original guarded selector and the cached selector returned identical source fragments and identical membership in every output mask on four full row groups of the declared FineWeb2 frame. The groups came from different quartiles of the 175 source shards. The comparison alternated which evaluator ran first on each of 4,000 documents. They contained 192,058 fragments, 6,668 eligible spans and 2,951 spans after the cap of three per document. The comparison includes documents with no selections.

| Measured time, summed across the four groups | Original | Cached |
| --- | ---: | ---: |
| CPU, first comparison | 37.28 s | 25.25 s |
| CPU, repeat comparison | 35.84 s | 24.09 s |
| Elapsed computation, repeat comparison | 42.32 s | 28.27 s |

A separate scratch run performed two bounded invocations through the production collector. The first committed 616 spans in group 37 of shard 0. The resumed process committed 756 in group 79. Row counts, selection counts and both payload SHA-256 digests matched the previous collector’s actual checkpoints. All 2,718 outside-frame group records for that shard also matched.

The repeat comparison reduced compute time by about a third. Network waits and concurrent workloads also affect end-to-end speed. Each document is split once. Repeated privacy checks reuse the result for that same document. Keyword evidence is reused only for the same ordered sequence of visible strings. The cache is discarded after that document. The archived evaluator still applies all eligibility rules. The archived collector still draws the same sample, writes the same geometry and records groups outside the frame. [Per-group mask and checkpoint payload hashes](guarded-cache-benchmark.json)

To process pending groups, use the archived scripts from Git commit `5d67c860405d6630a9f5aa07cf94f5239a65ff80` and the original candidate directory. The command checks the archived rule files and recomputes the original policy fingerprint before writing. Run one owner of each shard at a time. When switching from the original runner, finish or stop its workers cleanly first. Each committed group is sufficient to resume. The default run covers all 175 shards in the existing frame.

```sh
uv run --python 3.11.13 --with pyarrow==18.1.0 --with requests==2.34.2 \
  python -B scripts/collect_guarded_cached.py --rules-dir "$ARCHIVED_SCRIPTS" \
  --output "$CANDIDATE_DIR" --workers 4
```

Use `--shards FIRST:LAST` for a disjoint half-open shard range or `--limit-per-shard N` for a bounded pass over unfinished groups. The output directory uses the original SQLite schema. The original collector can also resume a directory written by this runner.

The four-group comparison can be repeated independently. The optional final argument reads available original candidate checkpoints and checks the exact stored group payload hashes.

```sh
uv run --python 3.11.13 --with pyarrow==18.1.0 --with requests==2.34.2 \
  python -B scripts/benchmark_guarded_cache.py --rules-dir "$ARCHIVED_SCRIPTS" \
  --check-existing "$CANDIDATE_DIR"
```

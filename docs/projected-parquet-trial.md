# Sparse coverage replay with a combined Parquet range

The optional reader requests the projected Parquet column chunks together when they are close in the file. On four actual candidate-frame groups in two disjoint Japanese FineWeb2 shards, ordered digests of all **4,000 distinct source rows** agreed with the existing sparse reader. Those digests cover the global row number and the byte length and UTF-8 bytes of both text and URL.

| Data-read measurement | Existing sparse reader | Combined projection |
|---|---:|---:|
| First pass, four paired groups, alternating method order | 6.887 s | 5.606 s |
| Warm repeat, same groups twice per method, balanced order | 8.475 s | 6.048 s |
| Validated range bodies, warm repeat | 16 | 8 |
| HTTP responses including redirects, warm repeat | 32 | 16 |
| Downloaded range payload, warm repeat | 13,555,944 bytes | 13,723,666 bytes |

The warm repeat alternated ABBA and BAAB across groups. All four groups took less time with coalescing when each method's two readings were summed. The first pass favored whichever method ran second in each individual group. The warm aggregate saved 28.6% of the measured time with a 1.24% increase in payload. Wall times include decoding and computing the parity digests. Remote caching, network load and the small frame limit extrapolation to an entire coverage pass.

The sparse reader opens each shard using the pinned revision, source size and expected footer length. Both paths use the same footer, page decoder, row geometry checks and retry policy. In the initial pass, the two complete footers required one range and one redirect each, with payloads of 10,901,895 and 10,339,242 bytes and open times of 3.054 and 2.228 seconds. Those times are separate from data reads. A single open was shared by both transports per shard. This comparison did not test reuse across processes.

A combined window is bounded at 8 MiB, at most 96 KiB extra, and at most 6.25% additional bytes over the projected chunks. Unsupported projections and malformed or expensive chunk windows fall back to the ordinary sparse reads. Every request still requires HTTP 206, the exact requested Content-Range and byte count. The existing transport retries failures up to five attempts and raises on exhaustion. A failed group yields no completed group receipt. The one-window source buffer is discarded on exhaustion, early close and error. It is never written to disk or reused across shards.

[Optional reader](../scripts/projected_parquet.py) · [Failure and replay tests](../scripts/test_projected_parquet.py) · [Raw timing and digest totals](projected-parquet-trial.json)

Run the [four-group benchmark](../scripts/benchmark_projected_parquet.py) once normally, then again with `--balanced-repeat` for the warm pass. It requires PyArrow and requests. It keeps source text transient and writes only counters and digests if an output file is requested.

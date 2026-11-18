# Which kinds of writing survive the precision pass?

The first two production shards provide an early check on 2,000 source documents. The preceding selection supplied 1,234 sentence occurrences from 591 pages. The precision pass kept 1,075 occurrences from 521 pages. Before the final duplicate cap, 127 of the 149 sentences with a dialogue cue remained, across 75 sites. All 37 with an informal cue remained, across the same 22 sites. Technical cues fell from nine sentences on seven sites to five on four sites. These small samples motivate inspecting the actual losses and comparing more sources.

| Cue in the sentence | Before, sentences / sites | After, sentences / sites | Uniform control, median sentences / sites |
| --- | ---: | ---: | ---: |
| Dialogue | 149 / 90 | 127 / 75 | 131.5 / 80.5 |
| Informal writing | 37 / 22 | 37 / 22 | 33 / 20 |
| Technical writing | 9 / 7 | 5 / 4 | 9 / 7 |
| News | 5 / 4 | 3 / 2 | 5 / 4 |
| Commercial writing | 37 / 27 | 28 / 19 | 31 / 23 |
| Adult topic | 1 / 1 | 1 / 1 | 1 / 1 |
| 東京 | 7 / 6 | 6 / 5 | 6 / 5 |

Each cue is a spelling or phrase, so its presence alone cannot classify the whole passage. The 16 control selections held the number of documents and sentences exactly equal to the production result within each sampled group. Among comparable pages with the same number of candidate sentences, each control shuffled how many sentences to keep, then chose those sentences uniformly within each page. This accounts for losses expected simply from selecting fewer pages and sentences. The reported min and max in the result describe those 16 draws. Site counts group related hostnames and approximate independent sources.

The group in each shard is determined by a fixed seed and source geometry, before examining its contents. All arms use the same original occurrences and discard any whole page withheld for privacy by the later pass. The check uses only aggregate counts and can be extended to all 175 shards. The first two shards became available earliest, so these figures describe those two groups only. The final coverage audit separately measures the actual assembled selection against the BCCWJ core and accounts for the added sources. [All markers and control ranges](matched-precision-coverage.json) · [Comparison tool](../scripts/compare_precision_coverage.py) · [Final selection audit](final-selection-audit.md)

### What the six lost technical and news matches contained

We checked all four removed technical matches and both removed news matches in their neighboring sentences. They came from five fully rejected, privacy-cleared pages outside the reserved rejection-review group. The policy rejected each whole page after its repeated vocabulary and low sentence-continuity score triggered the model. The five pages passed the checks for known spam and commercial directory copying.

Three technical sentences were intact. They discussed how installed software affects desktop icons, how much programming knowledge a website plugin requires, and how to configure Japanese input and wireless access on a small computer. A fourth made a useful comparison between storage-card formatting and operating-system installation times, although its opening parenthesis referred to a download in the preceding sentence. Both news matches were coherent commentary, one about how reporting on monetary policy affects markets and one about a political official's limited visibility in the media. Neither passage was straight event reporting. All six losses therefore included useful content. The full-corpus audit should check the surviving support for such writing across sources even when the filter improves overall spam rates.

A follow-up checked 28,844 retained occurrences from other sites and read 26 in context. It found genuine writing about plugins, Japanese input and monetary-policy reporting. The specific Raspberry Pi installation context remains unverified in that early frame. [Reviewed substitutes and bounded search results](technical-news-survivors.md)

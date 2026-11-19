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

## Comparison on 33,000 source pages

The first 33 complete production shards made it possible to repeat the same comparison on one predetermined group per shard. The polished selection supplied 19,108 occurrences from 9,068 pages. The precision selection and each of the 16 random controls kept 16,958 occurrences from 8,050 pages. The shards entered in processing order. These results describe the 33 sampled groups. [Counts for every cue and both policies](matched-precision-first33.json)

| Cue in selected text | Polished occurrences | Precision occurrences | Range in 16 random controls | Precision sites | Site range in controls |
| --- | ---: | ---: | ---: | ---: | ---: |
| Dialogue | 2,430 | 2,177 | 2,129–2,190 | 1,308 | 1,291–1,324 |
| Informal writing | 587 | 564 | 513–537 | 308 | 280–296 |
| Technical writing | 91 | 66 | 76–85 | 56 | 60–67 |
| Public affairs | 135 | 103 | 110–124 | 78 | 83–92 |
| Fiction-related vocabulary | 53 | 41 | 45–51 | 31 | 34–39 |
| Commercial vocabulary | 536 | 447 | 465–485 | 308 | 324–339 |
| 東京 | 74 | 61 | 58–69 | 51 | 49–58 |

For example, the technical cue includes インストール and 手順, and the fiction cue includes 小説 and 登場人物. A tutorial can contain useful instructions using everyday vocabulary. A book review can mention fictional characters. The table measures what happened to those expressions. The earlier contextual review of six technical and news losses found useful prose, and a separate check found selected story text at two fiction publishers. [Technical and news examples](technical-news-survivors.md) · [Story passages verified in context or on publisher pages](literary-publisher-body-coverage.md)

The page-level fluency check accounted for **all 67 distinct lost occurrences** containing technical, public-affairs or fiction cues. We replayed the actual decisions on all 127 polished occurrences on the 51 affected pages. Each decision matched the stored precision inventory. Running the same rules with only the fluency check disabled restored 25 technical, 32 public-affairs and 12 fiction-related occurrences. The categories overlap. Of the original 201 coarse sites with at least one of these cues, 157 still contributed a marked sentence. This comparison identifies which rule caused the loss. The blind contextual review assesses the quality of retained and rejected writing. [Counterfactual counts](matched-precision-fluency-losses-first33.json) · [Replay script](../scripts/explain_matched_precision_losses.py)

Two independent AI readers then reviewed a random sample of 24 removed sentences in context. **Both judged the same 23 usable for reading annotation.** They classified the remaining sentence as malformed and uncertain respectively. The 24 came from 21 sites. The eligible population comprised 52 of the 67 losses after earlier review pages, the sealed final rejection group, and privacy and display checks were taken into account. Twelve retained controls from previously reserved pages were mixed into each reader’s independently shuffled presentation. Both readers accepted all twelve. These results demonstrate a cost to applying the rule to entire pages. Estimating the usefulness of other kinds of rejected passages requires the separate final review. [Draw, scope and replay](matched-precision-loss-context-review.md) · [Verdicts and sample fingerprints](matched-precision-loss-context-first33.json)

For public affairs, earlier contextual checks confirmed automatically retained commentary on election headlines, legislative voting, interest-rate expectations and central-bank purchases. Ten previously reviewed additions from nine sites provide other kinds of public-affairs prose, including ministry white papers, a municipal vaccination notice, a river-monitoring report and diplomatic reporting. They were selected individually from outside the ordinary frame. [Automatic survivors in context](technical-news-survivors.md) · [Institutional and literary additions](genre-supplements.json) · [Public health and other topics](qualified-topic-supplements.json) · [Reporting and specialist vocabulary](spelling-supplements.json)

Two spellings, standalone `API` and 熟女, each occurred on just one retained site in the 33 groups. We checked the larger, already verified inventory of **all 267,747 selected sentences in the first twelve shards**. It contains 39 API occurrences on 35 pages and 34 熟女 occurrences on 29 pages. Each reaches at least four sites, where that census stops counting. The same census found only one page containing エロゲー or 成人向けゲーム and one containing 官能小説 or 官能文学. The reviewed additions supply a cultural essay on games, a game review and two separately reviewed works of adult fiction. Their roles as criticism and narrative are recorded separately. [Full twelve-shard replay command](expressive-ending-reference.md) · [Reviewed web passages](genre-supplements.json) · [External literary passages](external-context-review.json)

### Narrower terminology in the final coverage check

We chose ten exact spellings after the blinded review to learn whether specialist vocabulary survives elsewhere. In public affairs we track 地方交付税 and 選挙権. In computing and chip design we track 文字コード, データベース監査, 半導体, セル・ライブラリ and セルライブラリ. In film and literary commentary we track 脚本, 映画祭 and 時代考証. These terms describe subjects encountered across the mixed review. A word in a neighboring sentence does not count toward the selected center’s coverage. The final check counts web and external centers separately and together. [Coverage measurement and reproduction](reproduce-selection.md)

In the original 33,000-page discovery frame, three forms disappeared specifically at the precision step. 地方交付税 occurred on seven raw pages and in one polished center. 文字コード occurred on eight raw pages and in two polished centers on the same page. 時代考証 occurred on four raw pages and in one polished center. All 16 random controls retained that last center. In contrast, none of the 33,000 original pages contained データベース監査 or either spelling of セルライブラリ. The mixed contextual review used a separate source frame for its retained controls. The discoveries in these 33 groups are retrospective. [Stage counts, distinct sites and matched random controls for all ten spellings](matched-specialist-spellings-first33.json) · [Replay script](../scripts/matched_specialist_spellings.py)

In the original BCCWJ core, 半導体 occurred 45 times across four samples, with 37 occurrences in one book. 脚本 occurred 22 times across thirteen samples. 地方交付税 occurred ten times across five samples, all in white papers or newspapers, yielding five weighted occurrences. 文字コード and both spellings of セルライブラリ had zero occurrences. In a replay of all 22,350 precision-selected centers in shard 0, 半導体 appeared on five pages and 脚本 on six. Each reached at least four sites. The other eight forms had no hits in that shard. The BCCWJ figures count every occurrence, and the web figures count selected sentences containing a form. Site and document support give the more informative comparison for terms concentrated in a single work. [All ten BCCWJ counts and register breakdowns](bccwj-exploratory-spellings.json) · [Licensed-table replay](../scripts/bccwj_exploratory_spellings.py)

The first twelve complete precision shards establish that **地方交付税 survived in exactly two selected sentences on two sites**, across 267,747 centers. We checked the stored frequencies of its necessary character pair 付税 in all twelve shards. Only three could contain the full term, and replaying all 66,188 selected centers in those three resolved both matches. The same replay found 文字コード in three selected sentences on two sites. 時代考証 had no match in those three shards. Only the result for 地方交付税 covers all twelve. [Per-shard evidence and counts](local-allocation-tax-first12.json) · [Reproduction](../scripts/verify_local_allocation_tax.py)

An independent check of 3,616 selected sentences on 1,734 pages found one substantive use each of データベース監査 and セル・ライブラリ. The first sentence describes database safeguards and the second explains why finer semiconductor process nodes make cell libraries more complex. Both passed a reading in context. This sample also contained two uses of 脚本 on different sites. [Source counts and contextual review](reserved-specialist-spellings.md)

時代考証 also had no match in that independent sample. We verified a complete sentence in which 野村胡堂 discusses historical accuracy in his own detective fiction. The sentence is available as a potential supplement pending the full count. [Reviewed passage and original source](aozora-period-authenticity-candidate.md)

To reproduce the equal-volume comparison and the single-shard spelling check, use the pinned versions and directories from the production recipe. Omitting the shard argument in the first command applies the original procedure to all 175 shards once the precision pass is complete.

```bash
"$py" -B "$matched/scripts/compare_precision_coverage.py" "$polished" "$precise" \
  --shards {0..32} --output "$work/matched-first-33.json"
"$py" -B "$coverage_code/scripts/coverage_final.py" "$precise" --bccwj-core "$YOMI_BCCWJ_CORE" \
  --workers 1 --shards 0:1 --coalesce --output "$work/precision-shard000-specialist-spellings.json"
```

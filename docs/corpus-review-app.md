# Corpus reader and review app

The reader displays selected FineWeb2 documents with ruby and gives reviewers two paths. **In progress** contains bulk reading review and detailed repair. **Completed** contains the growing, searchable set of reviewed documents. The same generator produces the local preview and the assets for either hosting option.

Both modes can be publicly readable, including the in-progress queue. Reviewers can propose edits through Issues. Save the submitting account, issue reference, revision and applied operations in the edit history so changes can be traced and ordinary mistakes reverted.

## Generated documents and identifiers

Build a static HTML, CSS and JavaScript bundle from versioned annotation data. Use the current four-document pilot as the first input fixture. Join the reading assignments, accepted rendaku decisions and saved boundary changes by document, sentence and source span before projecting ruby. Reuse the [Sudachi-derived ruby projection](reading-and-review.md#candidate-ranking). Give a unit without kana one ruby span across the whole unit, as in `Ｗ杯（わーるどかっぷ）`, while honoring explicit reviewed placements. For mixed units, leave visible kana in the text, as in `割（わ）り振（ふ）る`. Prefer an exact saved alignment that still fits, then use readings recorded for the individual bases to rank the remaining placements. If these placements tie, show whole-unit ruby with an alignment flag. Reading uncertainty remains independent.

Assign each document a permanent display number when it enters the review collection. A manifest maps document 1, document 2 and subsequent numbers to stable source IDs. The current pilot happened to take the first rows from the FineWeb2 preflight. Future manifests can assign numbers to any selected documents in any order. Store the pinned FineWeb2 revision and row or the equivalent identity for another source, stable sentence IDs, original spans and the annotation revision. Retain source offsets in Unicode code points. A document never gets a new display number because of reordering, reprocessing, Skip or Exclude.

Generate a compact document index and load text and candidate readings for the selected documents on demand. The same document data can supply a read-only view and an editable view. Preserve original source surfaces and record raw Sudachi B boundaries, postprocessing, API changes and accepted human changes as separate evidence. Issue submissions refer to the displayed annotation revision so stale edits can be detected.

## Display and navigation

Use larger Japanese text than the pilot preview, with Mincho as the initial typeface. Identify sections by document number. Stack selected documents in one continuous reading view with modest document separators. Keep the document selector small above the reader. A reviewer can toggle individual documents, select the next N unselected documents in the current order, or clear the selection. Apply the same interaction to bulk review, detailed review and completed documents.

Remember display settings, the next-document count, preview selections, mode, queue, and completed-document search locally. A first visit opens with no documents selected.

| Control | Behavior |
| --- | --- |
| Text size | Scale body text with ruby alongside it. |
| Typeface | Mincho, Gothic, or Mincho kana with Gothic on non-kana. |
| Non-kana scale | Adjust non-kana size independently while keeping ruby aligned. |
| Boundary spaces | Show short, muted ticks at annotation-unit boundaries. Source spaces stay part of the original text. |
| Highlight changes | Use Sudachi B with deterministic postprocessing as the baseline, including inflection joins such as `行って`. Mark subsequent boundary and reading changes. Always highlight `行って` and joined kana forms of `はいる`, including `はいりません` and `はいって`. Keep those rows visible when unchanged rows are hidden. Highlight `方` until its reading is settled by the honorific or compound check. Fresh Astra checks still count as changes. Expose the reason and offsets on focus or inspection. |
| Changed sentences only | Show sentences with at least one marked span in the selected documents. Keep document selection and pending edits. |
| スキップ文を隠す | Hide skipped sentences when checked. |
| 除外された文・文書を隠す | Hide excluded sentence placeholders and excluded documents when checked. |

In bulk review, an ordinary reading difference from Sudachi loses its highlight when the assigned reading agrees with completed examples. The surface and its left or right neighbor must have the same reading in every eligible occurrence across at least two distinct documents. Sentence edges count as neighbors. Conflicting supported neighbors leave the highlight in place. If neither neighbor qualifies, the same unanimity rule applies to the surface alone. Skipped documents and sentences, unresolved units, and unreviewed documents contribute no training examples. Publication refreshes this comparison when new documents arrive or a review is imported. The saved readings, document revisions, and independent review points are preserved.

Display original horizontal spaces as `␣`. Spaces between Japanese characters have a pale red background and keep their sentence visible under the unchanged-lines filter. The text, clipboard and submitted edits retain the original whitespace characters.

For completed documents, paginate or virtualize the number list and load selected text lazily. Allow jumping to a document number. Use search results to populate the same selector, with the matching sentences visibly marked in their documents.

## Review sessions

Use **次の N 件** to add the next available documents to the preview. To resume farther along, enter a display number in **N から** and select the shared count of documents. This replaces the preview selection, starts at the specified number when available, and skips excluded or reserved documents. The start field initially shows the first available document in the current queue. The preview lists its selected document numbers before work starts.

Document selection starts in a read-only preview. **作業開始** fixes the selected documents and their revisions for the session. The **作業中** header shows that scope, and the reading and correction controls become available. Changing the scope or switching queues prompts the reviewer to continue, pause with **作業を中断**, or discard the session.

For joined kana forms such as `はいりません`, Sol checks whether a spelling such as `入りません` preserves the intended word and meaning. YES keeps the unit together. NO splits after `は`. UNSURE shows `は?いりません` in bulk review, and the reviewer must explicitly choose `=` to keep it together or `/` to split it before submitting. The choice applies to that occurrence and preserves its kana reading. Skipped and excluded material does not require a choice unless restored for review. [Kana boundary runbook](kana-boundary-runbook.md)

When a bulk-review split suggestion has multiple boundaries, each `=` or `/` can be toggled independently. For example, `南=めぐ=りん` can become `南/めぐ=りん`, preserving the readings of `南` and `めぐりん`. The submitted issue records the chosen cuts.

An active session survives a reload. Pausing saves the scope, changes, inline drafts and reading position, even when there are no changes. Multiple paused sessions can coexist. **保存した作業** lists each session with **再開** and **破棄**. A document in a paused session remains available in preview and is reserved against starting another session.

Use **中断** in the sticky document header to pause at the current line. Each session remembers its three visibility filters, expanded documents, and the first sentence visible below the header with its screen offset. Resuming falls back to the nearest visible sentence in the same document when the original line is unavailable. The browser also saves progress after scrolling stops and when the tab is hidden.

Preparing an issue sends the whole active review session. In bulk and detailed review it includes approvals for untouched documents. A session on completed documents sends any corrections made in that session. **イシュー準備済み** keeps the exact payload, submission ID and editor state while the issue is being filed. Choose **未提出** to return to the same review scope, edits and reading position. Use **イシューを準備** to try again. Choose **提出済み** after filing the GitHub issue.

This state lives in the current browser. On browsers with Web Locks, one tab at a time can manage review sessions for this site. When an active or paused session encounters updated documents, the browser replays compatible edits against the new revisions and reports **文書が更新されています**. **適用失敗：N件** counts edits and drafts that failed validation. A new issue uses the updated revisions. An issue payload already prepared for GitHub stays bound to the revisions it was prepared against.

## In progress

| State | When it appears | What advances it |
| --- | --- | --- |
| Bulk review | Automated annotation has produced a reviewable document. Keep roughly 1,000 ready documents in the queue and refill it as submissions are applied. | Apply selected readings and skip decisions. Send cleared readings to contextual model review. A document with no unresolved items becomes completed. |
| Awaiting model review | A bulk submission cleared readings, or a detailed submission sent reviewer comments for another model pass. | The model returns per-span readings and Japanese notes. |
| Detailed review | Model review has returned for at least one span. | Approve or edit the returned items. A reviewer comment sends its item back for another pass. The document becomes completed when its detailed items are resolved. |

Returning from the GitHub issue tab opens the submission confirmation. Choosing **提出済み** locks the submitted document IDs until the Pages index supplies a receipt for that submission. A successful receipt clears the saved submission and exposes the current queue for those documents. A rejection removes the lock and leaves the reason and draft available for recovery. Keep candidate snapshots on completion so the same interactions remain available later.

### Bulk review

Tap or click a ruby group to cycle through its reading candidates. Show the current reading first. Obtain candidates from the ruby dictionary, the annotation result and accepted correction history. Rank the remaining candidates by the count for that spelling and reading in completed documents. Keep initial voicing variants adjacent. Skipped sentences, unresolved readings and pending documents do not contribute to the counts.

Keep corresponding voiced and unvoiced candidates adjacent even when their ordinary ranks differ. If the current reading is the voiced member, put its unvoiced counterpart next. Otherwise place the voiced form next to the corresponding unvoiced one. Keep a semivoiced option in that group when present. Use a non-color-only cue for the differing initial kana, such as a slightly larger initial kana plus a marked underline. Show the full candidate and its position in the cycle on focus. The exact visual treatment can be tuned with the pilot.

After the last candidate, one more click clears the reading. Long-press clears it directly, and the release from a long-press does not trigger a second action. Make the clear action available to keyboard users. A clear is a request for another opinion. Preserve the reading that was shown before the clear and the exact target span for the model.

Each repeated-expression group has a muted number such as ①, shared by its occurrences within that document. Tap the number to detach that occurrence while retaining its current reading and boundaries. The number is struck through while detached. Tap it again to rejoin. If rejoining would change the detached reading, boundaries or review mark, confirm the replacement first.

In bulk review, mark individual units inside a linked expression just as you would elsewhere. Tap kana, a number or a symbol, cycle past the last ordinary reading, or long-press the ruby. Clearing `種` in `かぼちゃ｜の｜種｜オイル` selects only `種` at every linked occurrence. Tap `かぼちゃ` and `の` to extend the range to `かぼちゃの種`. Tap a marked ruby to restart its reading cycle. Detach with the circled number to edit just one occurrence. To merge across the edge of a marked range, remove the mark first.

The issue carries one `mark_group` per marked occurrence, including the displayed units and the marked units’ sentence offsets. The importer verifies the expression and unit boundaries, preserves other edits and combines adjacent marks. Older issues without these fields still request the entire expression. An independent dictionary candidate split stays separate.

Show icon toggles for **Skip** (⏭︎) and **Exclude** (⊘) on each document and sentence during a review session. A solid border and filled dot mark an active toggle. The Skip icon also restores a previously skipped sentence and its saved annotation. Confirm the scope whenever the Exclude toggle is turned on. Skip retains the original and the reason, and can be undone from the document list. Exclude is intended for sensitive material. A committed Exclude is irreversible through the app. An excluded sentence and its associated readings, notes and identifying context leave the corpus, exported bundles, search indexes and reviewer-facing history. Keep only the opaque exclusion record needed to prevent reimport. A document-level exclusion covers all its sentences. Prioritize Exclude over any reading edits in the same scope, and keep ordinary clear or Skip actions reversible before submission. [Sensitive disclosures and Skip](reading-and-review.md#sensitive-disclosures-at-annotation-time)

### Model review and detailed repair

Send the stronger model the cleared span, its previous reading and enough nearby context to resolve it. The reviewer may have cleared a correct reading because they lacked context. For example, if a reviewer questions `南風` in the context of a train name, the model must decide from context and can keep the previous reading. The request should explicitly invite that outcome. The model supplies its reading or proposed span changes and a short Japanese explanation for every result, including when it keeps the reading. Record whether web search was used and attach source references when available.

Detailed review defaults to `修正対象`, which shows the sentences sent from bulk review. The sticky document bar switches to `全部表示` for the whole document. Surrounding sentences retain their ruby and are read-only. The toggle preserves edits and the scope of the submission. Display the returned reading and Japanese explanation at the exact span. Apply ordinary reading selections and run dictionary preflight for approved candidates outside pending review ranges when the bulk submission is imported. Carry approved candidates that overlap pending ranges forward with their original spelling and reading.

Each detailed item remembers valid readings by character range and the position of each boundary in the combined reading. Reopening a boundary restores its previous split, even after several merges in a different order. The editor keeps unaffected units fixed and prefers compatible reviewer edits, then the original readings, then dictionary matches. For example, `露天（ロテン）/風呂（ブロ）` survives a merge and split with an empty dictionary. If the reviewer changes the combined reading to `ロテンフロ`, the editor can keep `露天（ロテン）` and assign the remainder to `風呂（フロ）`. A tie or invalid allocation requires manual confirmation.

This history stays in the browser draft through reloads and pauses. **元に戻す** clears it along with the edits on that line. Only the final edits and explicit registration choices go into the issue.

Each detailed item has a reviewer comment field for a follow-up request. On explicit submission, approve untouched items in the loaded review set, apply direct edits, and resubmit items with a new comment to the model with the current proposal and context. Approved items disappear from the detailed queue. Commented items return when the model supplies its next result. Navigation away from a document only saves the local draft.

## Completed documents

The completed list supports multiselect, the shared display settings and search. It keeps the accepted boundaries, readings, candidate snapshot and change history. If a reviewer starts another bulk pass and submits changes, reopen those documents for processing. Apply the same cycle, clear and escalation rules used in the bulk queue. Skip can be undone from the list. Excluded rows contain no text and have no restore action.

### Direct reading audit checkpoint

**Checked through display document 4700.** The next general reading audit starts at **4701**. Check the current index for completed documents and record any gaps so they can be picked up later.

| Date (JST) | Scope | Corpus-data snapshot | Follow-up |
| --- | --- | --- | --- |
| 2026-12-09 | Completed documents 1201–1400 after review issues #51–56. The audit covered 2,572 annotated sentences, including edited and untouched rows. | `c3c1f1b` | Joined the two split `100均` occurrences in this range (sentences 24232 and 24249, live in `4c607ea`). Corrected 安曇野 (22064), 国清寺 (23841), and 御年 (24421), verified live in `a83ced4`. |
| 2026-12-10 | Completed documents 1401–1600 after issues #57–62. Screened 2,702 annotated sentences, including 45 whose saved status or annotation changed since the pre-review snapshot. | `87a43d0` | Added the missing ノ in three readings and skipped four source-error rows in `a3391e4`. |
| 2026-12-11 | Completed documents 1601–1800. Screened 2,723 annotated sentences, including 95 whose saved status or annotation changed since the pre-review snapshot, and checked flagged cases in context. | `668279e8` | Corrected 28300 and skipped 27561, 29901, and 29912 in `13142fd`. |
| 2026-12-14 | Documents 1801–1900 after issues #73–77. 99 completed documents, 1811 excluded at screening. Checked 1,349 retained sentences, including 41 with changed status, boundaries or readings since `5bab03b`. | `cc23487` | Updated 31340 and 30731, skipped document 1828 and six individual sentences in `355c1bb`. Sentence boundaries stayed unchanged. |
| 2026-12-15 | Documents 1901–2000 after issues #78–81. Screened 1,388 retained sentences, 45 changed and 1,343 unchanged since `e5fb8f5`. | `9d53efd` | Findings recorded below. |
| 2026-12-17 | Documents 2001–2200 after issues #82–87. Document 2024 was excluded at screening. Screened 2,727 retained sentences in 199 completed documents, 82 changed and 2,645 unchanged since `4c250f4`. | `8bcff90` | Corrected 33506 and 34554, fixed the 一部始終 registration and skipped 35615 in `13538d6`. |
| 2026-12-19 | Documents 2201–2600 after issues #88–100. Screened 5,207 retained sentences in 398 completed documents. Document 2542 was excluded and 2583 skipped as a whole. | `318a164` | Corrected 36200 and 37234, skipped 36169 and 40693, and archived document 2586 as skipped in `b9b8671`. Sentence boundaries and document 2443 remain unchanged. |
| 2026-12-19 | Documents 2601–2800 after issues #101–106. Screened 2,703 retained sentences in 199 completed documents. Document 2607 was pre-screened out. | `360d2d0b` | Reported two name readings in 41332 and a digit allocation error in 41398. No corpus changes. |
| 2026-12-19 | Follow-up for documents 2615 and 2620. | `dde5ad3a` | Corrected 大出（オオイデ）, 優希（ユウキ） and DV（ディーブイ）｜8. Disabled 大出（オオデ） from issue #101. |
| 2026-12-20 | Documents 2801–3000 after issues #107–113. Screened 2,574 retained sentences in 197 completed documents. Documents 2897 and 2919 were excluded and 2973 skipped. | `322de59d` | Reported two AF1 allocation errors, a likely surname error and source issues. No corpus changes. |
| 2026-12-24 | Documents 3001–3300 after issues #114–123. Screened 3,993 retained sentences in 299 completed documents. Document 3273 was skipped as a whole. | `7467c6af` | Reported 浜名湖畔, 八脈交会穴, an unrecognized face and source issues. No corpus changes. |
| 2026-12-24 | Follow-up for documents 3001–3300. | `bc0cc85c` | Verified live corrections to 畔（ハン） in 47935, 交会（コウエ） in 50526 and the kaomoji in 49812. Skipped 47173, 48949, 48955, 49295 and 49847. Sentence boundaries unchanged. |
| 2026-12-27 | Documents 3301–3500 after issues #124–127. Screened 2,594 retained sentences in 198 completed documents. Documents 3398 and 3407 were excluded at screening. | `38122f9e` | Reported 那波（ナナミ） in 52245, source problems in 50680, 51030 and 53123, and possible sentence breaks. No corpus changes. |
| 2026-12-27 | Follow-up for documents 3301–3500. | `80c2f344` | Verified 那波（ナナミ） in 52245 and human skips for 50680, 51030 and 53123 on live Pages. Sentence boundaries unchanged. |
| 2026-12-28 | Documents 3501–4000 after issues #128–145. Screened 6,741 retained sentences in 499 completed documents. Document 3572 was skipped as a whole. | `a9e73ea3` | Reported a likely reading error in 59607, a kaomoji boundary in 54931 and source issues. No corpus changes. |
| 2026-12-28 | Follow-up for documents 3501–4000. | `19379981` | Verified both 方（カタ） in 59607 and the full ヾ(≧▽≦)ﾉ in 54931 on live Pages. Marked 56654, 57586, 57609, 57982, 59240 and 60020 as human skips. Source text and sentence boundaries stayed unchanged. |
| 2026-12-31 | Documents 4001–4700 through issue #163. Screened 9,014 retained sentences in 692 completed documents. Eight documents were skipped as a whole. | `5ec1494c` | Flagged 16 likely reading or ruby corrections, 13 source rows worth skipping and several sentence fragments. No corpus changes. |
| 2026-12-31 | Follow-up for documents 4001–4700. | `b4b46edd` | Verified 14 reading and ruby corrections and 13 reversible human skips on live Pages. Both instances of 善根 retain ゼコン. Its dictionary entry, 鈴木鋭 and all sentence boundaries are unchanged. |
| 2027-01-01 | Targeted replay of 主 and 種 across 64,041 retained sentences from 4,816 completed documents through 4850. | `5f553ba0` | [Local tuning](offline-analyzer.md#contextual-defaults-for-主-and-種) improved agreement from 89/113 to 104/113 aligned spans. No annotation changes. The next general audit still starts at 4701. |

#### Reading audit for 4001–4700

Compared 52,131 reading targets with local analysis and inspected selected cases in context. Relative to each document before its first review issue, 192 retained sentences changed status, boundaries or readings and 8,822 were unchanged. The total includes 21 rows with provisional boundaries. The six empty target readings were five laughter markers and 五二 in 五二型. The skipped documents were 4016, 4121, 4242, 4262, 4294, 4304, 4367 and 4501. No completed documents were left outstanding in this range.

| Document | Sentence | Recommended correction |
| --- | --- | --- |
| 4225 | 63174 | 金子柱憲, ハシラノリ → ヨシノリ for 柱憲. The known-name pass overrode the correct Sudachi reading. [Japan Golf Tour](https://www.jgto.org/player/279/result/289) |
| 4330 | 64537 | Remove キゴウ from the decorative ☆彡 between the sentences. Keep the source characters. |
| 4352 | 64855, 64865, 64870 | 山丹さん, サンタン → ヤマタン. The references to 八木社長 and しずく媛 point to [山丹正宗](https://www.ehime-syuzou.com/kuramoto/9/). |
| 4437 | 65935 | 菅原道真公, スガワラ → スガワラノ. [Dazaifu City](https://www.city.dazaifu.lg.jp/site/bunkazai/34082.html) |
| 4502 | 66745, 66747, 66749, 66750 | 黄金, オウゴン → ゴールド in [黄金聖闘士](https://lineup.toei-anim.co.jp/ja/movie/seiya_sanctuary/) and [黄金聖衣](https://lineup.toei-anim.co.jp/ja/tv/seiya/episode/36/). The other ranks already use ブロンズ and シルバー. |
| 4520 | 66979 | 源賴朝, ミナモト → ミナモトノ. Compare 源頼朝 in 66983 and [Kamakura City](https://www.city.kamakura.kanagawa.jp/kids/sc/overview2.html). |
| 4524 | 67043 | Supply ターンエー on ∀ in [∀ガンダム](https://www.bandaispirits.co.jp/products/search/detail.php?grp_id=5325&prd_id=4543112505361000). The symbol was outside the reading targets. |
| 4527 | 67078, 67079 | Retained ゼコン for 善根 in 善根冬城 and kept the issue #160 registration. Both [ぜこん](https://tjniigata.jp/outing/202107drive/) and [ぜごん](https://www.pref.niigata.lg.jp/site/kashiwazaki/zegon-taki.html) are attested locally. |
| 4635 | 68501, 68512 | Moto｜1, モトワン → モト on Moto. Leave the separate digit without ruby. Sentence 68501 changed from one unit to two. |

Only 66979 and 68501 had changed at sentence level. The edit in 66979 was to 八幡宮. In 66453, 鈴木鋭 may be スズキ ルイ. The evidence for 鈴木 in 66461 cites a [dancer named Rui Suzuki](https://www.shenyun.org/news/view/article/e/fSjdj4vv3-I/.html), but the given name is unverified. In 66163, 関ジャニ∞ has the correct reading with whole-unit fallback. In 4148, マツダ3 is joined in 62103 and split in 62092, 62096, 62102 and 62108. Only the joined form supplies スリー. It was registered through issue #149.

**Source rows skipped in the 4001–4700 follow-up**

| Document | Sentence | Source concern |
| --- | --- | --- |
| 4049 | 60780 | `Assetlt` with a lowercase L where 60775 uses `AssetIt` with a capital I. |
| 4077 | 61171 | 下側をを切り詰める |
| 4186 | 62609 | というの事は |
| 4301 | 64169 | 三菱一号美術館 drops 館 from 三菱一号館美術館 in 64166. |
| 4349 | 64808 | バナーで炙ります. Compare バーナー in 64804 and 64809. |
| 4427 | 65802 | 近いの味 |
| 4432 | 65870 | 鉄分の含む野菜 |
| 4494 | 66629 | The coupon code and purchase threshold appear to run together in `21aut_10003000円以上`. |
| 4502 | 66746 | 昇格してしますが. If retained, [海蛇座](https://www.toei-anim.co.jp/tv/seiya/character/ichi/index.html) here is ヒドラ. |
| 4527 | 67080 | 土塁を設け、と周囲は |
| 4574 | 67689 | ところがが上がります |
| 4665 | 69002 | メルマガを購読をしませんか |
| 4695 | 69414 | ブルーベーリー. Compare ブルーベリー in 69416 and 69419. |

Possible sentence breaks include 62016–62017, 62641–62642, 63063–63064, 64748–64749, 65322–65323, 65563–65564 and 68469–68470. Document 4251 contains several fragments, particularly 63512, 63514–63516 and 63519–63521.

#### Earlier reading audits

The 3501–4000 audit compared 38,745 targets with local analysis and inspected outliers in context. Compared with the version before each document’s first review issue in this range, 118 retained sentences changed status, boundaries or readings and 6,623 were unchanged. The 13 empty readings were two laughter markers and eleven numeral sequences.

- 3955, 59607 (unchanged). Prefer カタ for both instances of 方 in この方はまだ戦っている方だって. The surrounding interview describes a senior actor still working on his craft. The blind pass confirmed ホウ for the second 方, suppressing the difference from the カタ baseline.
- 3618, 54931 (unchanged). Include ﾉ in ヾ(≧▽≦)ﾉ and keep ﾔｯﾀｰ！ outside. The current detector already finds that span.
- 3907, 58918. The itinerary describes calendar dates, but ４〜５｜日（ニチ） follows the [range policy](numbers-and-repair.md). No correction proposed.
- Source errors worth skipping in 56654, 57586, 57609, 57982, 59240 and 60020. Less certain omissions in 53556, 53936, 55322 and 56329. The last three were restored from source skips.
- Possible sentence fragments in 53560, 53564, 53566, 54427 and 57398. Punctuation splits a list of television titles in 57933–57936 and a passage in 59540–59541.

The 3301–3500 audit compared 13,836 targets with local analysis and inspected flagged cases in context. Relative to each document’s version before its first review issue, 60 retained sentences changed status, boundaries or readings and 2,534 were unchanged. Only five laughter markers lacked readings.

The 3001–3300 audit compared 22,845 targets with local analysis and inspected selected cases in context. Against each document’s version immediately before its first review issue in this range, 104 retained rows changed status, boundaries or readings and 3,889 were unchanged. No target lacked a reading.

- 3099, 47935. Prefer 浜名湖｜畔（ハン） over ホトリ. The local baseline already gives ハン.
- 3291, 50526. Prefer 交会（コウエ） in 八脈交会穴 per [せんねん灸](https://sennenkyu.co.jp/tubo/naikan/). Both the saved reading and baseline are コウカイ.
- 3240, 49812. The snapshot still reads ω as オメガ in the opening face. The updated detector covers the full waving gesture.
- Source checks include 47173, 48949, 48955, 49295 and 49847. The title boundary in 50231–50232 breaks after ハイキュー!!.

The 2801–3000 audit compared 14,869 reading targets against local analysis and inspected selected differences in context. Against the parent of `bcc8f4f5` (using `e3479bbe` for restored document 2883), 35 retained sentences changed and 2,539 were unchanged. No required reading was missing.

- 2874, 44953 and 44958 (changed). AF carries エーエフワン despite the separate digit. Keep AF（エーエフ）｜1.
- 2955, 45943 (unchanged). 藤兼己家 likely reads フジガネミケ given [the creator profile](https://www.c-c-c.or.jp/hub/archives/creator/805) linking to fujiganemike. Direct kana confirmation remains unavailable.
- 2879, 45009. [Sophia University](https://redb.cc.sophia.ac.jp/cvclients/researchers/read0082952?frame_id=108) confirms 竹内修一（タケウチ オサム）.
- Source typos worth skipping in 44612, 45166 and 45921. Fragments in 44573, 45902, 45938 and 46298.

The 2601–2800 audit compared 14,709 reading targets against local analysis and inspected selected differences in context. Against `b9b86713`, 53 retained sentences changed status, boundaries or readings and 2,650 were unchanged. No target lacked a reading.

- 41332 (2615, unchanged) has 大出（オオデ） and 優希（ユキ）. The JLPGA lists [大出瑞月](https://www.lpga.or.jp/members/search_alphabet/1011) as オオイデ ミヅキ and [一ノ瀬優希](https://www.lpga.or.jp/members/search/?search_birthday_month=01&search_place=%E7%86%8A%E6%9C%AC&search_terms=2) as イチノセ ユウキ.
- 41398 (2620, changed) split DV8 but left ディーブイエイト on DV. Keep the split with ディーブイ on DV and no ruby on 8.

The 2201–2600 audit compared 29,540 reading targets against local analysis and inspected flagged examples in context. Of the retained sentences, 195 had changed status, boundaries or readings since `8bcff90` and 5,012 were unchanged. The four empty target readings were laughter. The dictionary publication after `7676292` did not change the audited text, statuses, boundaries or readings.

- 36200 (2235) split １LDK but retained イチエルディーケー on LDK alone. Suggest エルディーケー with the number left unannotated.
- 37234 (2306) changed 一 from イッ to イチ when splitting 期生 in 第一期生. Restore イッ. Compare [Soka University’s ruby for 21期生](https://www.soka.ac.jp/edu/document/spot/joukyuuslope/).
- 36169 (2232) has プレセント immediately after プレゼント in 36168. 40693 (2566) has ことがができます. Consider skipping both sentences and document 2586, whose nine retained sentences include garbled translation throughout.
- 40545 (2556) and 41014 (2592) are fragments. Document 2443 mostly contains news headlines. In 39954 (2512), 波多ゑ lacks ruby alignment but the [shop’s spelling HATAE](https://yakuin-yubiwa.com/guide.html) supports the reading.

The 2001–2200 audit compared 16,381 target units with the local analysis and checked suspicious readings in context. The two empty readings were laughter ｗ (34312) and masking ○○ (34523). Both reading errors below were already flagged before review and both produced active dictionary entries.

- 33506 (2039): 女男｜白浪 reads メオ｜シラナミ. [Shochiku](https://www.kabuki-bito.jp/special/more/kabukinokuni/post-kabukinokuni-01/) gives めおのしらなみ for the title. The missing ノ belongs to the title, not a general replacement for 女男 (issue #82).
- 34554 (2112): 一部始終 is イブシジュウ in the sentence and the issue #85 registration. [Dictionary reading](https://kotobank.jp/word/一部始終-433641) is イチブシジュウ.
- 35615 (2188): the source has 可愛いかった. Consider skipping the sentence.

The 1901–2000 scan covered 8,488 reading targets. No required readings were missing. Context checks found the following issues.

- In `1af9824`, corrected 忍介 in 32666 and 32669 to ニンスケ, matching 32655, 32660 and 32674 in document 1977. The [author's article URL](https://ftk-gift.com/letter-about-ninsuke18/) supports ニンスケ.
- In 32895 (1993), `(*v.v)` now forms one emoticon with no letter readings.
- Skipped 32267 (1949) because the source has 受け継いた for 受け継いだ. Possible sentence breaks include 31883–31884, 32244–32245 and 32903–32904.

The 1801–1900 audit covered 7,783 reading targets. All required readings were present.

- In 31340 (1881), corrected 勧仁 in 北海道勧仁塾道場 from カンジン to カンニン. The [dojo's own site](https://www7b.biglobe.ne.jp/~asadan/hokkaidokanninzyuku/top.html) uses Kanninjuku and its [teacher list](https://www7b.biglobe.ne.jp/~asadan/hokkaidokanninzyuku/teacher.html) matches 山村弘一 in the sentence. 勧仁 already had a boundary flag. The reading was unchanged during review.
- In 30731 (1839), replaced 真っ｜二つ (マッ｜フタツ) with the single [reviewed B entry](../lexicon/sudachi-reviewed-b.tsv) 真っ二つ (マップタツ) at the reviewer’s request. [精選版 日本国語大辞典](https://kotobank.jp/word/%E7%9C%9F%E4%BA%8C-2083953) also accepts まっふたつ.
- The standalone digit rule leaves two names without ruby, [92 (クニ)](https://www.oricon.co.jp/news/53353/) in 30378 (1813) and [00 (ダブルオー)](https://www.bandainamco.co.jp/releases/images/3/38101.pdf) in 30895 (1850).
- Skipped 1828 as a whole, preserving the earlier source skip on 30567. Repeated garbling includes 調べようというしました (30565), 書屋をめぐって正規を探して (30568), and 胃腸のステップがずっと低いはボルテージも滅入ります (30572).
- Skipped six sentences for likely source errors. They contain GFAP養成組織 in 30367 (1812, compare GFAP陽性腫瘍 in 30368), 取り入れていています and いくつが置かれ in 30421–30422 (1818), するになってので in 30676 (1835), アフターザービス in 31069 (1861), and などがが in 31484 (1893).
- Extraction issues include detached continuations in 30225 and 30227 (1803), 30934 and 30946 (1852), 31210 (1872), and 31285 (1877). Punctuation breaks split phrases across 30328–30329, 30713–30714, 31464–31465, 31495–31496, 31497–31498, and 31562–31563.

The 1601–1800 audit flagged one likely reading error and six source or extraction issues. The reading was corrected and the three source-error sentences were skipped at the reviewer’s request.

- In 28300 (1661), `3頭｜犬` has イヌ. The passage refers to Fluffy, the three-headed dog, so ケン is the better-supported reading of 犬 here. [Character guide](https://startingharrypotter.jp/explore/characters/firenze-the-centaur/) · [Source with the reading さんとうけん](https://renote.net/articles/220563/page/11)
- In 27561 (1609), the source says 埼玉県滑川市 for 国営武蔵丘陵森林公園. The park is in 滑川町 and 熊谷市. [Saitama tourism listing](https://chocotabi-saitama.jp/spot/18873/)
- Two original typos in document 1778 survived selection. Sentence 29901 has `辺りをを涼しくする`, and 29912 has `復興に励んた人々`.
- The archived sources confirm that 27941 (1636) and 28014 (1641) lose their endings at a source line break, and 28896 (1703) starts with `の４校で` after the list of schools was omitted.
- The prefecture's reading for 224porcelain supports the saved ポーセリン in 29675, 29677, and 29680 (1761). [Saga Prefecture profile](https://www.sagajikan.com/yomimono/5088/)

The 1401–1600 audit recorded the following findings.

- Restored the missing ノ in 大国主命 (1473, 25773 and 25774) and 浅間大神 (1593, 27340). The neighboring shrine name 浅間大社 in 27338 uses センゲン. [Tottori Prefecture on 大国主命](https://www.pref.tottori.lg.jp/item/767377.htm) · [Fujinomiya festival guide on 浅間大神](https://akimiya.com/taisya)
- Skipped three sentences with apparent source typos. オフ会上 (1439, 25289) appears to mean オフ会場. 尾頭 and 尾尻 in the eyebrow instructions (1574, 27109 and 27110) appear to mean 眉頭 and 眉尻.
- Source context confirmed incomplete sentence boundaries at 24967, 25362, 25524, 25614, 25765, 26335, 26484, and 27238. Skipped 26484, where the archived text has a line break between 22 and 日間. The other fragments remain in the corpus.
- Redmi has one レッドミー and three レッドミ readings in document 1483. Both forms are reported in use. Any change here is for consistency within the document. [Pronunciation comparison](https://telektlist.com/redmi-xiaomi-lineup-series/)

After each general audit, append the completed display ranges checked, the corpus-data commit audited, and any findings still awaiting a decision or publication. Advance the checkpoint only through a contiguous range that has been checked. Record focused checks separately so they do not advance the general checkpoint.

### Direct sentence editing

A subtle wrench beside each completed sentence opens an inline editor underneath the original line. Show a compact editing string such as `処理/ショリ 済み/ズミ`. Confirm with **OK** or **Enter**. Keep the original rendered line visible and display the confirmed editing string beneath it. Subsequent edits start from the latest confirmed edit. **Cancel** discards the current unsubmitted change. The provisional **Revert** behavior restores the pre-edit annotation for that line and records the revert in history. A subdued badge can show how many direct edits have been saved. A direct edit leaves the document completed.

In the editor, unescaped spaces separate units, the first unescaped slash in each unit separates its surface from its reading, and backslash escapes a literal space, slash or backslash. A unit with no assigned reading can show its surface alone. Parse before comparing surfaces. Require the reconstructed text to equal the original character-for-character, including real spaces, slash characters, width and variation selectors. A mismatch blocks confirmation.

Normalize received readings to katakana. The ordinary validator checks that visible kana occur in order and that each reading-bearing ruby base receives at least one kana, while respecting approved grouped readings and intentional no-ruby classes. A Latin word takes a single reading as a whole, as in `NEO（ネオ）` or `MEN’S（メンズ）`. Show a prominent warning when a reading violates the ordinary alignment. Allow a deliberate override with a reason and an explicit ruby range, for readings such as the stylized title `その着せ替え人形は恋をする`. Record the override and keep the original surface validation mandatory. [Reading targets and visible kana](reading-and-review.md#reading-targets-and-visible-kana)

Mark missing required readings as `読み未取得`. The browser checks the effective edits before preparing an issue. Supply a reading, send the span to detailed review, or skip or exclude the item to proceed. Intentional omissions and whole-unit ruby satisfy this check. If an older or manually prepared issue still contains a missing required reading, import the other edits and move the affected document to detailed review with the missing span marked. A digit in a reading-bearing unit does not require a separate spoken digit.

### Search

| Query | Match |
| --- | --- |
| `処理済み` | Contiguous surface text, including across annotation boundaries. |
| `処理 済み` | Adjacent units with those surfaces in order. |
| `処理/しょり 済み/ずみ` | Adjacent units with those surfaces and readings in order. |

Use the same literal-space and slash escapes for tokenized queries. Search readings in hiragana or katakana against normalized katakana. Index the latest confirmed annotation when a direct edit is applied. Surface searches preserve the original spelling. An excluded occurrence contributes no searchable text.

The Pages bundle generates two content-addressed search layers from the published completed-document JSON. Literal searches download the surface-text shards. Token and reading queries download the token shards, which hold exact unit surfaces and their stored readings. The reader fetches full annotations for the visible result page. A shard groups documents by internal number so unchanged groups keep their cache keys, and each publication drops shards that its index no longer references. After editing a publication bundle by hand, run `python scripts/yomi_pages_search.py PATH_TO_PAGES` before publishing it.

Search automatically previews the matching sentences on the current results page. Clicking a document number jumps to its result. The control beside each document number switches that document between **全文** and **検索結果のみ**. Matches remain highlighted in both views. Search takes precedence over the three sentence visibility filters, whose controls are dimmed during search. Typography and other display preferences still apply.

Results update after a 200 ms typing pause and after Japanese IME composition finishes. A search preview leaves the review selection intact and has its own pagination. Emptying the field immediately returns to the prior selection, page and visibility filters. The search controls are disabled during an active review session.

Use **この文書の作業を開始** beside a result to edit that document, or **検索結果で作業開始（N文書）** to start work on the results on the current page. Both use the ordinary document-level work scope and revision checks. The session saves the query and the matching sentence IDs, so an edited match remains visible and the same matches return after a reload or pause. **全文** reveals the rest of an in-scope document for context.

## Submissions and hosting

Use one versioned submission format for both hosts. Include the submission ID, document and sentence IDs, base revisions, original offsets or stable span IDs, and the operations. The importer validates the source offsets and original text, checks the base revisions, and applies the submission once. Edits to the same span from an older revision need conflict review. Review comments go in the issue body. Exclusions use opaque IDs so the removed text stays out of issue bodies and logs.

| Host | Submission path |
| --- | --- |
| GitHub Pages | **Prepare issue** copies a paste-ready payload to the clipboard and opens the configured repository's new-issue form in a new tab with a meaningful title. The reviewer pastes the body and files the issue. If the clipboard is unavailable, show the payload in a selectable box. A local importer or later automated worker reads the issue and republishes the generated state. |
| Self-hosted review app | Serve the same generated reader on the existing Lightsail host behind authentication. A server endpoint can validate and submit an issue directly, using server-held credentials scoped to the configured repository, and return a link and application status. Keep the current conversion API independent of this service. The server can enqueue model work and refresh queues without waiting for a static rebuild. |

GitHub Pages can serve the public in-progress and completed views. Apply the corpus's disclosure and distribution rules before generating public bundles. A static site's search shards, candidate lists and embedded JSON have the same audience as its HTML. If a private fixture still needs to be served, use a local copy or an authenticated host. GitHub's private Pages visibility requires an Enterprise Cloud organization. GitHub supports issue form titles via URL query parameters and direct issue creation via its REST API. [GitHub Pages](https://docs.github.com/en/pages/getting-started-with-github-pages/what-is-github-pages) · [Pages visibility](https://docs.github.com/en/enterprise-cloud@latest/pages/getting-started-with-github-pages/changing-the-visibility-of-your-github-pages-site) · [Issue form URL](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/creating-an-issue#creating-an-issue-from-a-url-query) · [Issues API](https://docs.github.com/en/rest/issues/issues#create-an-issue)

Keep the generator, review app source and annotation pipeline in `ja-yomi-corpus`. Use the separate public repository `ja-yomi-corpus-data` for approved corpus snapshots, generated GitHub Pages assets and correction Issues. Private review state continues to feed the generator. Configure the issue destination and deployment path independently, and keep the authoritative annotation history and document-number manifest independent of the host.

## Running the Pages pilot

Generate a fresh bundle from the final reviewed readings, draft readings, cleared source rows and stable numbering manifest. Draft receipts store the prepared Sudachi baseline taken before API edits. The editor comparison includes deterministic numeric processing, such as `7日（ナノカ）` and the split of an accepted `1日（イチニチ）` into `1｜日（ニチ）`. For older receipts, supply the corresponding prepared units and Sudachi metadata in the source rows. Publish only the resulting bundle.

Line badges show entries used from the reviewed Sudachi dictionary (`辞書登録済み`) and new additions proposed by the dictionary-candidate stage (`辞書候補`). A candidate badge shows the proposed dictionary form and reading. The ⓘ details show the form and reading found in the sentence when they differ. Add the candidate receipt when building the bundle to include proposals. If the name pass separates a known full name into parts, a surname whose spelling already exists as a surname can get a `読み追加` candidate when the assigned reading is missing from the dictionary. Its ⓘ details include the full name and existing dictionary entries. The candidate uses Sudachi’s surname part of speech and follows the usual review and registration flow.

The browser checks stored `辞書にない読み` warnings against the same active spelling and reading pairs used for `辞書登録済み`. A matching registration removes the warning and its contribution to the review filter on the next dictionary refresh. Disabling that entry restores the original warning. The Sudachi comparison and other footnotes remain independent.

For a new reading of an existing spelling, the pipeline can inherit a supported headword POS. If only an ordinary stem or an unsupported form is available, Sol evaluates it as a dictionary candidate even without a boundary change. Regular verb forms still pass through the usual local filter.

In bulk review, open ⓘ on a `読み追加` badge and select `別品詞で登録` to replace the inherited vote. On import, Sol proposes a POS and lemma from the approved reading and sentence. Detailed review shows the proposal and reason. Only checking the registration box and submitting sends it to the dictionary worker. Leaving it unchecked preserves the annotation without registering the proposal.

When an unchanged Sudachi B unit receives a different reading absent from the dictionary for that spelling, offer a split if two dictionary-backed readings concatenate to it and Sudachi A supports the boundary or the dictionary lists the right part as a suffix with that reading. Rank Sudachi A boundaries first. The inline toggle starts at `=` to retain the original unit. Switching it to `/` previews separate ruby and submits the split for that occurrence only.

When the API proposes a join across an explicit Sudachi B split, bulk review offers `/` as the default and `=` as an optional join for that occurrence. Reading assignment continues with the split. A submitted `=` joins just the selected occurrence and preserves its readings and ruby. The importer also saves a rule in `lexicon/dictionary-boundary-joins.json` keyed by the complete Sudachi token sequence, its readings and parts of speech, and the selected boundary. Postprocessing applies that rule to future matching analyses.

Lines with a join toggle carry ruby on the tentative split. Choosing `=` previews one joined unit with both saved readings and keeps the marker between the original parts. Importing the issue retains the split for `/` or concatenates the saved readings and ruby ranges for `=`. Older review bundles without saved readings still run reading assignment on import.

Reading changes and clears belong to the selected layout. A joined unit has one reading picker, and split units each have their own picker. Toggling the boundary preserves both sets of local edits. Issue preparation sends the boundary selection first and includes reading edits only for the selected layout. A clear requests escalation for the unit at that boundary.

Once a tentative line has saved readings, show ordinary ruby with short, muted boundary ticks. During review, keep the note, the subtle underline on the flagged span, and any split or join control. Completed documents retain the boundary ticks on any tentative line and use the ordinary reading display.

Skipped sentences show saved ruby in the dimmed row, including provisional ruby alongside any tentative boundaries and reading flags. Unskip makes the saved annotation editable in the current session and activates any saved dictionary proposals. Restoring or re-skipping a sentence requires no new annotation calls. The same issue restores the sentence before applying edits to it. Undoing Unskip asks before discarding any pending edits to that sentence. Unskip counts as a change both in the working session and after issue import.

An excluded document keeps its display number and shows `この文書は除外されました。` in place of its contents. An excluded sentence in an otherwise visible document leaves a neutral marker in its original position. These placeholders contain no source text, reading, source link, or exclusion reason. They are unavailable for search and correction. An unresolved private hold remains outside the public index. The same display rules apply to intake decisions and later issue-based exclusions.

```sh
umask 077
python scripts/build_yomi_pages.py receipts/06-reading-review.json receipts/04-reading.json \
    publication-source.json numbering.json pages --dictionary-candidates receipts/07-dictionary-candidates.json
```

Apply issues on the Mac after reviewing them. The importer validates the document revision, span and previous reading, then stages a new bundle. Reusing the same submission is a no-op. A stale revision requires review. Keep the local ledger alongside the latest bundle. It stores issue attribution, applied submission identifiers, reversible direct edits and opaque exclusion markers. The issue form offers a supplemental download for explicit reading overrides.

```sh
gh issue view ISSUE_NUMBER --repo hiroshi-manabe/ja-yomi-corpus-data --json body,number,author > issue.json
python scripts/apply_yomi_review_issue.py pages issue.json next-pages private-review-state.json
```

Republish manually staged bundles after review. The index carries public receipts with a submission UUID and status, plus the issue number when available. Stale document revisions stage a rejected receipt during manual import. For other final rejections, use `--reject 'Short public reason'` and publish the resulting bundle. Use a reason suitable for the public site. Exclusion removes an item from subsequent bundles, including search and candidate data. Earlier public revisions and third-party copies can persist, so run the disclosure check before the first publication.

Dictionary proposals preserve the spelling and reading of the reviewed unit. For non-inflecting words, the model decides eligibility and part of speech only. For example, a mention of スペースポート alongside 宙港（チュウコウ） cannot change the proposed reading of 宙港. For 五段動詞, 一段動詞 and 形容詞, the proposed dictionary form must reproduce the spelling and reading through Sudachi inflection and any joined endings. The importer checks each occurrence again, including saved votes. A mismatch defers that registration and leaves the rest of the issue eligible for import.

### Mac issue worker

The `com.ja-yomi-corpus.issue-worker` LaunchAgent runs at login and every two minutes while the Mac is awake. It runs one tick of `scripts/run_yomi_issue_worker.py` with a private work directory and one or more `--reviewer` GitHub logins. The Mac currently auto-imports review payloads from `hiroshi-manabe`. Review issues from other accounts remain available for manual import. The worker uses the Mac's GitHub CLI credentials and the regular annotation API credentials.

Scheduled workers retry temporary GitHub network failures twice, waiting one and then two seconds. Git commands time out after 120 seconds. After repeated failures or a rate limit, the worker logs the deferral and exits successfully so the scheduler can try again. Issue closure and deployment reruns wait for a fresh state check on the next tick if the response was lost. Authentication failures, rejected pushes and data conflicts still need attention.

The worker processes one issue at a time in its own Pages checkout. When a run confirms a pending issue or dictionary release on live Pages, it immediately checks for the next issue. While publication is unconfirmed it waits for the next run. Each run starts at most one new import. If a document revision changed, it compares the submitted snapshot in Pages Git history with the current one. It updates compatible references locally and carries forward already fulfilled unskips when the issue also approves the document. It imports compatible documents and returns conflicting documents independently. Dictionary choices in a partial import must be supported by an eligible candidate in the documents being imported. The original issue body and submission ID stay intact.

The worker accepts detailed approvals when only dictionary badges outside the review targets have changed. This includes badges on context sentences and badges with spans disjoint from all reviewed ranges on a target sentence. Edits to an exact detail range and comments about the row's review targets can still be applied. Overlapping badges, whole-sentence changes and explicit dictionary votes retain the usual conflict checks.

Pages polls the index for returns, including when the local draft is gone. Under **差し戻し**, choose **文書 N を編集** to open a single returned document in its current bulk, detail or completed editor. The browser verifies the original GitHub issue body against its saved digest and restores compatible edits on the revision checked by the worker. It lists any edits that need to be made again. Review the current document, then use **イシューを準備** to submit just that document with a link to the original submission. The session supports pause, reload and resume. **差し戻しを確認** also offers a comparison form for handling multiple returns or keeping the latest version unchanged.

Returning from GitHub opens the usual submission confirmation. **未提出** restores the editor or the comparison form used to prepare the issue. **提出済み** moves the submitted documents to a muted waiting row in the current browser while the other documents remain available for review. The waiting row clears on receipt. Any documents returned again appear under the new issue. The worker closes the original issue after all returned documents are resolved and the result is live.

The worker saves the staged bundle and private state before publishing. Later ticks resume the pending release without re-running the importer. The worker retries a failed Pages deployment up to two times. It closes the issue as completed once the live Pages index shows an applied receipt for the exact submission. If Pages advances independently during an import, inspect the pending bundle before continuing.

New dictionary registrations are queued in the same private ledger commit as the corpus edits. Issue closure follows the corpus receipt, and **辞書登録履歴** shows **登録待ち** while validation runs. The separate `com.ja-yomi-corpus.dictionary-worker` LaunchAgent runs `scripts/run_yomi_dictionary_worker.py` against the same private worker directory. It takes submissions in order, checks for an existing surface and reading, and runs POS classification when needed and the Sudachi comparison outside the shared publication lock. It checks the dictionary and source documents again before publishing. A failed call leaves the request queued for retry.

When the trial analysis produces the exact internal split approved by the reviewer, the worker hides boundaries inside that span on both sides of the comparison. It skips the API call if no other differences remain. Changes to neighboring tokens and unexpected splits still go to Sol. The registration history retains the original token arrays for any flagged example.

The dictionary worker publishes accepted entries and refreshes reading-preserving joins in waiting documents. An explicit rejection or a held Sudachi comparison adds an unread badge to **辞書登録履歴**. Opening the history shows the reason and any comparison. **OK** clears the browser's notification and lets the reviewer prepare an acknowledgment-only issue. A dictionary history issue records the notices present when it was prepared, so importing it clears those notices across browsers. Later notices stay unread. A held entry with valid dictionary forms can still be re-enabled by submitting a history issue.

Dictionary history also tracks which versions of its rows were visible when the latest history issue was prepared. Submitting the issue marks that snapshot as read in the current browser. Importing it shares the read state across browsers. This includes successful registrations and works without a dictionary action. A read-only history issue leaves **OK** warnings in place. History opens at the oldest unread item, and **未読までジャンプ** returns to that item without marking it read. Background updates preserve the position of the row being viewed.

Local worker output is in `local-data/review-import/worker/worker.log` and `worker-error.log`. Import diagnostics are in `issue-N-error.log` in the same directory. Use `launchctl print gui/$(id -u)/com.ja-yomi-corpus.issue-worker` to inspect the agent and `launchctl bootout gui/$(id -u)/com.ja-yomi-corpus.issue-worker` to stop it. The main private review ledger and lexicon files stay in their existing locations.

### Background annotation batches

The スキップ・除外 tab lists whole skipped documents and excluded placeholders. A document skip preserves the review stage. The スキップ解除 action prepares an issue containing only the document revision and an unskip operation. Import restores the saved stage and annotations. Exclusions cannot be restored. Skipped documents stay out of the editable queue count and completed search. Individual skipped sentences stay in their parent documents.

Sol marks repeated semantic breakdowns or obvious autogenerated filler as `WORD_SALAD`. The document starts skipped with a short Japanese reason. It retains its text and receives the full annotation pipeline so a reviewer can restore it immediately. Independent reviews, lists, changes of topic and missing context alone are insufficient. Content exclusions still take precedence.

The `com.ja-yomi-corpus.batch-201-300` LaunchAgent advances the selected batch every two minutes while the Mac is awake. The batch directory under `local-data/diagnostics/reading-api-pilot/` holds the source selection, a detached pipeline worktree, the input hashes in `pipeline-pin.json`, API jobs and per-document receipts. The pipeline worktree supplies the fixed prompts and Sudachi lexicon. The worker reuses the project's API cache and submits each new wave as its inputs become ready.

When all 100 documents are ready, the batch worker acquires the same publication lock as the issue worker. It fetches the latest Pages commit into its dedicated checkout, appends the new documents and preserves the existing reviews, receipts and site assets. It writes `published.json` after it verifies the documents on the live site. The worker exits without further API calls once that receipt exists.

The `com.ja-yomi-corpus.rolling-annotation-queue` LaunchAgent runs every two minutes. The live worker advances up to six 10-document groups through the Batch API and starts more work when the number of documents available for bulk review on Pages falls below `ready_target` in the private queue configuration. The live queue is set to 500. Groups already in flight reserve space toward that target. A group is ready once all its documents are processed and published. Documents that screening excludes do not count toward the target. Later groups can publish first, with their selected display numbers intact.

For a one-time extension, set `prefetch_through` in the private `queue.json` to the last display number of a group. The worker prioritizes unstarted groups wholly within that range even when the queue is full. They share the usual concurrency limit and count toward the usual target. Beyond that number, only ordinary replenishment applies.

The worker reads a local queue manifest, a dedicated Pages checkout and one input directory per group. The reselected corpus has fresh internal IDs and starts with an empty Pages index. Old issue receipts and Git history remain available. Each finished group appends to the new queue under the shared publication lock. The selected source pool is finite, so the worker logs when it runs out of groups.

### Automatic source selection

Run `scripts/run_yomi_reserve.py QUEUE_ROOT --target 1000` periodically with the selection Python environment, including the local spam classifier dependencies on PYTHONPATH. On the review Mac the per-user LaunchAgent `com.ja-yomi-corpus.selection-reserve` runs at login and every ten minutes. Its working directory is the project root. Include /usr/sbin on PATH for joblib's CPU detection. Logs are in `selection.log` and `selection-error.log` under the queue root.

The reserve counts only unstarted ten-document groups. The selector verifies live numbering, includes the historical prefetch spool when allocating IDs, resumes after the highest selected FineWeb2 ID, and uses the existing quality filters and fixed-seed 5–20 sentence windows. It writes each complete group by atomic rename under the queue lock. An interruption leaves previous groups usable. Each new group's selection.json records the quality policy hash.

Selection uses the local frame pinned by `sudachi-segmentation-preflight-100000/draw.json`. If fewer than ten eligible documents remain, extend that source frame before more groups can be added. The selector never raises `prefetch_through`, invokes an annotation API, or publishes to Pages. The separate annotation worker uses `ready_target` to decide when to start queued groups.

## Review ranges and comments

In bulk review, click or tap kana-only units, standalone Arabic numerals, or standalone punctuation and symbols to mark them directly. Punctuation and symbols can also be marked while editing a completed document. Touching marks and cleared ruby are reviewed together. The API proposes boundaries and readings for the exact marked text, and the importer checks that the units cover the original range. Detailed review shows the portion returned for review, its explanation, and any verified search sources.

A reviewer mark favors search when a source could improve confidence in the reading. This includes plausible guesses for names, quotations, abbreviations, and slang. Search for an abbreviation's spelling before adding a guessed reading, and check case and width variants and longer expressions. Exact-spelling evidence can confirm a shorthand reading. An inconclusive search can update a single unit when its proposed reading aligns to the source, with a review flag retained.

Marked ranges consisting only of kana and length marks, such as `あま〜い`, go through detailed boundary review without web search.

In bulk review, a dictionary candidate can be split at any internal character boundary. A split that preserves the candidate reading keeps the dictionary toggle available and shows **内部分割あり**. If enabled, the importer stores the reviewed pieces and their readings with the matching dictionary form. Sudachi recognizes the whole in C mode and returns the pieces in B mode, including during the usual pre-registration comparison. An explicit split takes precedence over untouched occurrences. Conflicting explicit partitions defer registration. Splitting a **読み追加** candidate still withdraws that occurrence's vote. When the browser can uniquely distribute the original reading using visible kana and dictionary readings, it submits the split directly. An unresolved split sends the whole range, original reading, and chosen boundaries to detailed review. After a successful split, tap each reading to cycle through its allocated reading, available dictionary alternatives, and detailed review. Long-press to clear directly. Changing a reading withdraws the original dictionary vote until the allocated readings are restored. Adjacent cleared parts form one review range. While any part is marked, that occurrence contributes no dictionary vote.

For verbs and adjectives, registration carries the split across inflections when all reviewed forms agree on the spelling, reading and boundaries before the last part. The last part must retain some of the stem in both spelling and reading. For example, 思慮｜深い（ぶかい） also gives 思慮｜深く（ぶかく）. A cut inside the ending applies only to the exact form reviewed. If Sudachi has no row for that form and cannot preserve the cut, the importer defers registration.

The detailed range editor can join or split at every character boundary. It uses visible kana, the existing reading, and source-specific dictionary candidates to distribute readings. Reviewers can type readings directly when there is no reliable distribution. A row can be edited or commented on. Adding a comment after editing asks for confirmation, then suspends the edits. **クリア** removes the comment and restores suspended edits. **元に戻す** restores the published segmentation and reading. The issue includes the active edits or the comment. The importer uses the comment to request another API review of that row's published ranges and returns the row to detailed review.

## Build sequence

1. The public `ja-yomi-corpus-data` repository is initialized with a README and Issues enabled. Publish the first Pages bundle after its contents are approved for public display. [Corpus repository](https://github.com/hiroshi-manabe/ja-yomi-corpus-data)
2. Generate a local bundle from the existing pilot and verify group ruby, document numbers, display controls, candidate order and bulk issue export.
3. Run submission import and state updates on the Mac. Verify that preparing an issue, importing it and regenerating the reader preserves the expected revision, including when the same issue is replayed. Connect detailed editing and Japanese model notes to the same local store. Test that exclusion survives regeneration from the source.
4. Add completed-document search, direct inline edits and revision history. Check exact source round-trips for literal spaces, slashes and width variants.
5. Publish the approved bundle. The Mac worker imports new review issues and closes them after deployment. A future Lightsail deployment can reuse the worker after moving the private review state and configuring its credentials.

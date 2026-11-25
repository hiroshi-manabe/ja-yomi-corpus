# Spam coverage validation

The experimental filter runs ahead of the existing sentence selector. It also compares source pages for substituted or rewritten promotional copy and can remove independently corroborated passages by their original offsets. The broader reference index uses earlier samples and never uses the evaluated labels as inputs. The optional local fluency screen uses the already installed Japanese causal model. Every evaluation records the pinned dataset revision, selection-policy hash, local rule hashes, reviewed witness hash and sample plan. All text and review receipts stay in the local project data directory.

## Acceptance criteria

- Recall on held-out campaigns is at least 95% overall and 90% for each major mechanism. The audit requires at least 20 examples and two campaigns for each major mechanism and reports one-sided exact 95% lower bounds. Groups that share a campaign may produce dependent examples. Keep the campaign counts visible when interpreting the intervals.
- Every page of a frozen 1,500-page random draw has a review verdict on the material that would be annotated. A single clear miss fails the zero-miss condition. A 0/1,500 result yields an upper bound of about 0.2% for detectable misses in the sampled frame, under independent sampling assumptions.
- Complete independent fluency and cross-page discovery passes on disjoint groups, with no newly established recurring mechanism. Record the inspected leads and the decisions that resolve them.
- Inspect rejected and retained examples for specialist, informal, adult and locality-heavy material. Count usable retained controls separately for each genre.

## First frozen round

The source plan visited 15,120 pages in 54 groups and yielded a random draw of 1,500 pages from the survivors. The draw spans 42 Common Crawl dumps between 2016 and 2024. The structural and Latin-script checks and later quality-selection rules are included. The 1,500 pages are a sample of the pooled retained frame.

Initial visual screening of the first 44 randomly ordered pages found a clear miss at position 38, row 151857392. Three selected sentences contain bad substitutions or broken grammar inside an article about hair removal. A local fluency ranking of 637 additional retained sentences surfaced more candidates, including a book title inserted into a stock definition of buying ebooks and a likely translation defect replacing an industrial term with a skateboard reference. High scores also included genuine medical, historical and specialist prose.

An independent template scan visited 36,000 raw pages. In a purposive 11-page panel with paired witnesses, the first filter removed all selected material on seven pages. It removed three of four geographic examples, all three query and lender variants, and one of four spun-reuse examples. The panel supplies neither a representative recall estimate nor enough positives to accept any of the three mechanisms. The sharpest gap is superficially fluent text that distributes lexical replacements across a page.

## Iteration

The second version adds a check for generic promotional prose under a prefecture/city route when the corresponding location is absent from the body. A valid administrative pair and several different commercial cues are required. It also trials median causal-model loss over 6–12 distributed passages. The first-round miss scored below the trial model threshold, so language-model loss alone would have missed it.

The third version adds long cross-page alignments from separate reference groups, including pairs where the unchanged copy sits only at one end. It looks for multiple nearby rewrites, rather than requiring an individually obvious marketing sentence in every pair. It also recognizes a recurring template in which the name of a specific book appears inside a generic description of buying electronic text. Reuse-based rules omit witnessed spans. These changes are evaluated independently of the local fluency screen so their contribution can be measured.

| Frozen version | Raw pages screened | Random retained draw prepared | First confirmed miss in draw order |
| --- | ---: | ---: | --- |
| Contextual and paired rules | 15,120 | 1,500 | Position 38, row 151857392 |
| Added locality and fluency screens | 11,500 | 1,500 | Position 46, row 186546369 |
| Larger template reference and broader rewrite matching | 12,760 | 1,500 | Position 66, row 117635090 |

The three frames are disjoint. The positions are where a clear miss was observed during the initial screening, not comparative failure-rate estimates. The second-round model removed 900 of 3,614 pages that would otherwise have had at least one selected sentence before the cross-page overlays. A random check of 18 rejections found coherent technical descriptions, informal conversation, and locality-heavy prose. The cross-page overlays found candidates in all three frames, though none of their omitted spans overlapped a sentence still selected after the other checks. The three confirmed misses are variants of the known lexical-rewriting mechanism. Both the zero-miss requirement and the full independent recall evaluation remain open.

## Local contextual review

I tested the Qwen3 4B instruction model in an isolated MLX environment with inference offline. The local model is the 4-bit conversion at revision 50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b. Its weight file is 2,263,022,417 bytes and has SHA-256 2a73c6c248601ab904e035548abd8e6abb65ea27dcb5f342fb0a8910eb44173f. [Original model](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507) · [MLX conversion](https://huggingface.co/mlx-community/Qwen3-4B-Instruct-2507-4bit/tree/50d427756c6b1b2fe0c0a10f67fbda1fc8e82c1b)

The 47-case diagnostic panel combined 24 visually confirmed positives with 23 usable controls. It included cases already inspected during development or follow-up. The first prompt flagged or deferred 16/24 positives and 6/23 controls. A second prompt that asked whether the words in the center actually fit flagged or deferred 19/24 positives and 10/23 controls. Flagging any case deferred or rejected by either prompt increased detection to 20/24 and flagged 11/23 controls. Both prompts accepted 160938727 and the retained misses from rounds one and two. Promoting the local context model to a filter needs separate validation. Its labels are candidate review evidence.

The fourth frame screened 6,600 raw pages on 22 further source groups and again prepared 1,500 randomly sampled survivors. I screened the first 96 before comparing model labels and verified two clear cases against the full source, one spun product article and one garbled translation-like instruction article. A focused local-model replay used those two pages and 11 usable controls. The union of the two prompts routed the first case and two controls to review. Both prompts accepted the second corruption case, row 321106247. The slow initial 96-page model batch was replaced by this focused replay. The independent review confirms a concrete miss. The replay supplies no estimate of the overall error rate.

## GPT-5.4 contextual review

The pilot used the pinned GPT-5.4 snapshot `gpt-5.4-2026-03-05`. Each request contained short selected excerpts and immediate context. The indexed response format used in the main trial requires a label for each input. The first array-based pilot returned two incomplete batches. Its scores are superseded by the indexed replay. Model labels distinguish usable excerpts, clear defects and uncertainty. For the high-recall trial, both clear defects and uncertainty count as flagged. See the [official model and price reference](https://developers.openai.com/api/docs/models/gpt-5.4).

| Pilot prompt | Known defects flagged | Usable controls flagged |
| --- | ---: | ---: |
| Broad, indexed | 24/24 | 1/23 |
| Narrow, indexed | 23/24 | 6/23 |

These 47 cases were used during development. The broad pilot using the initial format also flagged both reviewed defects and two of eleven usable controls from round four. This included the insulation guide missed by the local model.

| Round | Raw pages | Pages sampled after local selection | Broad screen passed | Both screens passed |
| --- | ---: | ---: | ---: | ---: |
| 5 | 11,115 | 1,500 | 1,249 | 1,131 |
| 6 | 11,115 | 2,100 | 1,742 | 1,579 |
| 7 | 9,405 | 1,500 | 1,237 | — |
| 8 | 8,835 | 1,080 | 882 | — |

The second prompt reran on first-pass survivors. It reviewed the opposite end of long selections and, in round six, received paired excerpts when a local comparison overlapped a selected sentence. These are model screening counts. Full-source inspection and campaign comparison can overturn either label.

- Round five recovered selected fragments of a spun hair-removal guide, a corrupted hair-growth guide and a shoe listing interleaved with travel prose. The broad screen passed the shoe listing. The narrow screen rejected it after seeing the excerpts in a different order.
- Several round-five templates passed both prompts. One reused erotic dating pitches with different platform names and target groups. Another inserted book titles and prices into a repeated storefront pitch. One independently paired page reused ebook marketing in a selected sentence and used different wording in its counterpart.
- Round six repeated the ebook result on a different sampled page, row 108868042. Both prompts passed its selected sentence about declining manga sales. Local pairing corroborated title substitution across sibling pages. The broad screen also caught a fresh spin campaign that inserted contextually unrelated terms into otherwise intact sentences, including row 397487246.
- Round seven verified two further ebook pages that passed the broad screen, rows 295851550 and 295851637. Each substituted a different title into a recurring pitch. The local comparison found 35 and 36 page-pair leads respectively, with repeated replacement of the same title evidenced at a common offset.
- Usable informal dialogue, specialist prose, place-heavy writing and adult material survived the broad screen. Spot checks also found rejections of usable material, including colloquial product reviews, a discussion of local rail connections and Kyoto City Zoo's account of a conservation-breeding programme. These inspections do not yield genre-specific error rates.

The local gate now checks relatively short pages for multiple independent corroborating peers, and for repeated book-title slots across distinct page variants on one site. It also rejects identical long testimonials attributed to different names within one page. These rules use source evidence and preserve ordinary location mentions in the absence of template evidence. Version 6 of the local gate also accepts a twice-repeated slot with five replacement values across five other sites in an aligned promotional passage. It removed both round-seven ebook misses on replay. Some rewritten marketing, including row 204238677, still lacks enough corroborating evidence for that rule. A successful replay against a failure already found in that frame is a regression check.

## Earlier GPT-5.4 frozen result

The repeated-slot revision ran on 31 additional, disjoint source groups in round eight. The 1,080 pages sent to GPT-5.4 were the prefix of the frozen 1,500-page draw after local selection. GPT-5.4 flagged 198 pages. The flag examples include multiple distortions in machine-translated hotel reviews and incoherent dating promotions verified against related pages.

The broad screen retained row 344928653 at position 401. Its price and title fields mirror those in two other sampled ebook pages and its selected promotional copy parallels the other pages. The title and price differ on each source. The version 6 local rules also passed this page. That source comparison establishes a miss even though the selected sentences are relatively fluent. The necessary evidence was found by inspecting page metadata and the full source together. Earlier cases show that original local and specialist prose may appear next to conventional boilerplate, so the presence of a price, locality or affiliate link is insufficient evidence on its own.

The GPT-5.4 work screened 6,180 sampled pages once and repeated the check on 2,991 first-pass survivors in rounds five and six. The four rounds scanned 40,470 raw pages. Across these runs and the pilots, usage at the published rates was $7.11. The zero-miss criterion failed. The collection has insufficient campaign-separated positive examples to establish 95% overall and 90% per-major-mechanism recall. The genre checks are qualitative and the independent-discovery stopping condition remains open.

## Expanded pattern audit

The follow-up started with archived documents and a fresh 20,400-page development frame. It expanded the inventory to 41 patterns in 12 families. The newest entries include ordered rewrites on municipality routes, multilingual query strings inserted into prose, copied dating introductions followed by variable profiles, literal translation that loses a joke, and unexpanded numeric placeholders. [Expanded inventory](spam-pattern-inventory.md)

The structural trial groups book offers by their field layout and requires different titles, prices and sites. The locality and clinic checks compare corroborating text at source offsets. A further check aligns the order of long clauses across different verified municipality routes. It requires at least six matching clauses, at least four with changed wording, and enough shared phrases across the page. A page-wide omission requires broader overlap with peers on two distinct sites. Malformed numeric placeholders and inserted headings mark affected passages.

An independent 36,000-page frame retained 11,144 pages after the old local gate and ordinary sentence selection. Replaying the fourth structural trial removed 56 originally selected spans on 27 pages. It left 17 of those pages with at least one eligible span. Of the 56 spans, 55 came from ordered regional rewrites, and one came from a book-title-and-price campaign. This comparison verifies the additional removals on that frame. It does not measure every surviving campaign. The threshold trial used the same source frame. At clause minima of four, five, six and eight the same 26 pages were affected. The first three settings marked 55 selected spans and the eight-clause setting marked 54.

From this frame, 48 manually reviewed usable passages survived the fourth structural replay. There were 12 each from specialist, informal, adult and locality-heavy writing. I sampled candidates for those controls with category-specific search terms, then inspected the passages. This panel tests preservation of these examples, with the usual limits of purposive genre controls.

The local semantic ranking compared each selected center with its adjacent excerpts on 1,500 retained pages from the 20,400-page development frame. It scored 1,930 passages and exposed confirmed examples of mixed English search terms, unrelated catalog text, and repeated lexical substitution. Some of the strongest leads were genuine topic changes, so the scores are used to prioritize inspection. A separate transfer test built long-text anchors from 15 known corrupt pages. Its existing strong-match rule produced zero escalations on the 11,149 pages eligible before pair overlays in the 36,000-page frame. Ordered comparison within the fresh frame found recurring paraphrases across many more pages.

I compared two local Qwen3 prompts on a 40-page diagnostic panel from the 36,000-page frame. The labels route either a rejection or uncertainty to review.

| Prompt | Visible defects flagged | Source-corroborated campaigns flagged | Usable controls flagged |
| --- | ---: | ---: | ---: |
| Grammar | 2/5 | 11/14 | 5/21 |
| Focused on clause continuity | 4/5 | 11/14 | 5/21 |
| Flagged by either | 4/5 | 13/14 | 8/21 |

The panel included examples chosen through semantic ranking and source comparison. It measures behavior on those examples. The wider prompts can aid review and the additional usable pages flagged make automatic exclusion costly. No paid API was used in the follow-up.

### Fresh scans and remaining misses

The five scans visited **210,065 raw pages in 450 disjoint row groups**. The versions below share the original version 6 local gate and normal sentence selection. Later revisions add corroborating structural evidence. The first frame supplied development examples. In the subsequent frames, counts exclude changes the original gate already made.

| Round | Raw pages | Structural check | Candidate pages before it | Pages affected | Selected spans omitted | Pages with no selected spans left |
| --- | ---: | --- | ---: | ---: | ---: | ---: |
| 9 | 20,400 | Development frame | — | — | — | — |
| 10 | 36,000 | Version 4 replay | 11,144 | 27 | 56 | 10 |
| 11 | 78,080 | Version 3 | 23,496 | 1 | 3 | 1 |
| 12 | 49,785 | Version 4 | 15,790 | 39 | 83 | 20 |
| 13 | 25,800 | Version 5 | 8,077 | 26 | 56 | 10 |

Round twelve removed 78 spans of ordered regional rewrites and five from ebook offers. Round thirteen removed 51 spans of regional rewrites, three from an ebook offer, and two containing raw numeric placeholders. I reviewed the comparison or numeric evidence for all 26 pages marked in round thirteen. Each had the stated evidence, including 23 ordered rewrites, one ebook offer and two pages with unexpanded quantities. Across the trials, I verified the affected span offsets against the cached source and original selection. The totals combine trials of different versions, so each row reports its own effect.

A spot check of the first 55 pages in the final retained draw confirmed five misses. A translated food-tour review at position 12 used a mistranslated phrase about the guide's pitch. Positions 25 and 28 retained repeated affiliate promotions with different audience or title slots. Position 27 contained a fruit listing spliced with fashion copy, and position 40 had extensive keyword substitutions in a fortune-telling page. The comparison confirms that several residual patterns remain in the selected material. The zero-miss check failed and the held-out recall target still needs campaign-separated labels.

## Replay

Use the pinned selection environment and separate private directories for each frozen scan. Use `--structural` to add the structural trial and `--structural-offers` to add previously recorded book-offer signatures. The sampler can exclude earlier row-group receipts and plan files. The `score` command takes the review ledger and original random draw. Partially reviewed and uncertain pages do not count as cleared.

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
py="$state/runtime/selection-py311/bin/python"
bench="$state/benchmark-fineweb2"
out="$bench/spam-coverage/replay-new"
mkdir -m 700 "$out"
"$py" -B scripts/validate_spam_coverage.py plan "$out/plan.json" \
  --previous "$bench/word-salad-1000" --seed 202611205308
"$py" -B scripts/validate_spam_coverage.py scan "$out/plan.json" "$out/scan" \
  --models "$state/models" --review "$bench/word-salad-1000/reviewed-selection.json" --fluency
"$py" -B scripts/validate_spam_coverage.py score "$out/scan/review-labels.json" \
  --draw "$out/scan/survivor-review.json"
```

The optional paid trial takes the frozen local draw. Use private output directories and set the budget for each invocation to the remaining authorized amount. The second screen consumes a first-pass receipt and can add local paired evidence.

```sh
"$py" -B scripts/review_spam_context_api.py "$out/scan/survivor-review.json" \
  "$out/api-broad" --rubric broad --budget 4.80
"$py" -B scripts/review_spam_context_api.py "$out/scan/survivor-review.json" \
  "$out/api-narrow" --rubric narrow --budget 4.00 \
  --retained-from "$out/api-broad/summary.json" --pairs "$out/scan/discovery-pairs.json"
```

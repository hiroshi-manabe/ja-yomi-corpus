# FineWeb2 Japanese random pilot

The 384 randomly drawn web documents covered 379 hostnames and produced **17,173 candidate fragments**. The median fragment was 24 characters on the web and 34 in the adjusted BCCWJ core. Removing the three narrow boilerplate signals left the web median at 24. Digit incidence was similar across sources. The largest difference was how often a fragment ended at a newline or the end of a document without terminal punctuation.

| Per candidate fragment | Adjusted BCCWJ | FineWeb2 as released | FineWeb2 with three signals omitted |
| --- | ---: | ---: | ---: |
| Median length, characters | 34 | 24 | 24 |
| 90th percentile length, characters | 80 | 59 | 59 |
| Mean length, characters | 42.29 | 31.09 | 31.18 |
| Mean kanji occurrences | 13.55 | 8.34 | 8.38 |
| Contains an ASCII or full-width digit | 18.47% | 19.07% | 19.04% |
| Contains an ASCII or full-width Latin letter | 9.55% | 14.68% | 14.51% |
| Ends without a recognized sentence mark | 1.42% | 34.41% | 33.93% |

For the released web pool, the approximate 95% intervals are 7.68–9.00 for mean kanji, 17.00–21.15% for digit incidence and 12.62–16.74% for Latin letters. Kanji occurrences count Unicode unified and compatibility ideographs. A correction-unit count requires assigned reading spans. The core’s own sentence markers give a median length of 26 and a mean of 10.49 kanji. Reconstructing the core removes the layout signal available on the web, so the common splitter gives only a partial control for segmentation. [Aggregate counts and uncertainty](fineweb2-random-pilot.json)

## What cleaning changes in this draw

| Signal | Documents affected, out of 384 | Fragments affected, out of 17,173 |
| --- | ---: | ---: |
| Repeated line after its first occurrence | 58 | 187 |
| Exact interface label | 1 | 1 |
| URL-only line | 12 | 13 |
| Any of those three | **71** | **201 (1.17%)** |
| LLM-jp sparse punctuation, whole document | 10 | 592 (3.45%) |
| HojiChar default sparse punctuation, whole document | 58 | 2,530 (14.73%) |

Short, kanji-light writing remains common after the narrow rules. At target selection, some usable passages can be left out if their loss has little effect on the intended coverage. An uncertain line break in common prose can make a candidate ineligible without requiring someone to reconstruct it. To evaluate a selection rule, sample candidates on both sides of the filter with their neighboring lines and count the useful examples lost in each genre. Check adult writing and other sparse categories separately. Retain the original and the filter reason so a later selection can recover an underrepresented category. Privacy exclusion still takes precedence.

### How do stricter selection filters change coverage?

The paired test below uses the same 384 documents. Each percentage is the **fraction of the column’s original candidate fragments that the rule would filter out before the target list is frozen**. Annotation Skip rates are measured later among selected sentences. The denominators are shown in the column headings. The groups can overlap. Each alternative starts from the same three narrow signals. The two whole-document rows include their overlap with the narrow rules only once.

| Candidate selection filter | All (17,173) | Mixed Latin/Japanese (2,265) | Japanese quotation marks (1,597) | Digit + counter or calendar unit (1,059) | Unpunctuated physical line break (5,733) | Whole documents lost |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Three narrow signals | 1.17% | 1.46% | 0.69% | 0.38% | 2.39% | 0 |
| Narrow + isolated labels, numbers and brackets | 1.32% | 1.46% | 0.69% | 0.38% | 2.84% | 0 |
| Narrow + LLM-jp whole-document rule | 4.58% | 7.86% | 6.51% | 2.93% | 9.52% | 10 |
| Narrow + HojiChar whole-document rule | 15.61% | 26.89% | 22.10% | 15.96% | 27.40% | 58 |
| Narrow + every unpunctuated line break | 33.76% | 38.32% | 21.73% | 33.43% | 100.00% | 0 |

The targeted extension filtered out 26 additional candidates. One contained only brackets, 21 came from stand-alone numeric lines and four were exact whole-line labels (`無料` or `更新日`). The numeric rule accepts ASCII or full-width digits with at most one internal colon or decimal point. The bracket rule accepts only whitespace and characters from `[]【】()（）「」『』`. All 384 documents still contributed material. The extension kept as many mixed-script and digit-plus-unit fragments as the narrow rules alone.

The LLM-jp variant is a candidate for a broader trial. The HojiChar variant retained 1,656 of 2,265 mixed-script fragments and 240 of the 289 documents that contained them. Mixed-script fragments went from 13.19% of the input to 11.43% of its retained material. A surviving fragment can contain useful technical vocabulary, an incidental Latin label, or both. Inspect a stratified sample before interpreting that loss as a change in technical coverage. Filtering out every unpunctuated line break also disproportionately reduced digit-bearing fragments (43.54% filtered out against 33.76% overall).

The mixed-script check requires an ASCII or full-width Latin letter plus kana or a kanji. The quotation check looks for any of `「」『』` and includes titles as well as dialogue. The digit-plus-unit check looks for Arabic digits immediately followed by one of `人本匹枚冊台回個歳年月日`. A line break counts only if the final fragment on that physical line lacks a recognized sentence mark and more nonblank text follows. These are observable properties. The prevalence of proper names, rendaku, dialogue, and adult writing needs separate evidence. Before freezing the corpus, compare both remaining counts and distinct supporting documents for those categories in the full inventory, then revisit candidates filtered out wherever coverage is thin.

## What the genre check can establish

On the first 48 randomly drawn web documents, the local classifier labeled 16 as product or service pages, 10 as personal blogs, six as mixed, four as news, four as literary, two as editorial features, and one each as a review, Q&A and other. Three failed. It called zero excerpts white papers. It marked adult subject matter absent from the excerpts in the 45 completed classifications. The results identify web categories to inspect. A small excerpt sample and an unvalidated subject detector leave the prevalence of adult and erotic writing unresolved.

As a check, the same classifier read eight local BCCWJ excerpts from each of the six known source registers. For a reproducible draw, use one Python random generator with seed 20261118 and sample eight from each sorted sample-ID list in OC, OW, OY, PB, PM, PN order. It labeled five of eight white-paper excerpts as white papers, two of eight newspaper excerpts as news and zero of eight Q&A excerpts as Q&A. Two magazine excerpts also received a news label. Publication source and the style of an excerpt can differ. These results do not support setting web genre quotas from automatic counts. Verify genres and cross-cutting subjects in a human-reviewed random sample before setting those quotas.

## Population and comparison

The sampling frame was the released `jpn_Jpan/train` split at revision `af9c13333eb981300149d5ca60a8e9d659b276b9`. Sort the 175 original Parquet files by path and concatenate them in row order. From 400,138,563 document positions, Python’s `random.Random(20261118).sample(range(400138563), 384)` chose 384 distinct positions across 152 files. The draw preceded all project cleaning and sentence selection. Read only the required byte ranges, process document text in memory, and retain aggregate results. No paid API calls were involved. [Pinned Japanese training split](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2/tree/af9c13333eb981300149d5ca60a8e9d659b276b9/data/jpn_Jpan/train)

All nonempty fragments in each drawn document contribute to the sentence statistics, so longer documents contribute more observations. Percentages use the pooled fragment counts. Approximate 95% intervals for means and proportions use the document as the sampling unit and a linearized standard error for the ratio of totals. Headlines, lists, interface labels and paragraphs ending without punctuation remain observable. These are candidate boundaries for comparison.

Both sources use the same splitting rule. Split on newlines or a run of `。！？!?` followed by any immediately adjacent closing characters from `」』）)】”’`. Keep the punctuation, trim outside whitespace, and keep a nonempty tail. An ASCII period stays inside the fragment, including in decimal numbers. In the core, reconstruct one source sample at a time from sorted unique original offset ranges. The source fields preserve no line breaks. The half-weight reference uses 45,198 observed fragments with a weighted total of 37,227. White papers and newspapers have weight 0.5 throughout. Other core registers have weight 1.0. [Core weighting and original BCCWJ boundaries](bccwj-and-benchmark.md#a-weighted-reference-for-fineweb2)

## Cleaning methods

FineWeb2 has already applied language identification, deduplication, Japanese-specific quality filters and URL-level adult-content filtering. The released text is the starting point for this comparison. Its upstream filters can affect coverage of adult material and writing with unconventional punctuation. [FineWeb2 data card](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2) · [Upstream Japanese filter settings](https://github.com/huggingface/fineweb-2/blob/main/configs/jpn_Jpan.yml)

The paired fragment comparison temporarily omits three narrow signals. Count any second or subsequent occurrence of an identical trimmed line of at least eight characters within a document. Also flag a line consisting solely of an HTTP(S) URL and a fragment exactly matching one of nine Japanese interface labels such as `ログイン` or `カートに入れる` after trimming terminal punctuation. Each fragment counts once in the combined rate. Match on the original surface. The same passage can be a deliberate refrain, quotation or example in context. Swallow’s treatment of recurrent Japanese footers informed this choice. [Swallow corpus cleaning](https://github.com/swallow-llm/swallow-corpus#phase-4-modification)

The document-level comparison uses the published LLM-jp test `count("。") < len(document) / 250` on the full original text, including whitespace. HojiChar’s default uses a divisor of 100. A document flag includes every fragment in that document. Those flags are measured separately from the three fragment signals. Neither threshold recognizes questions ending in `？` or dialogue ending in `！` as evidence of sentence structure. [LLM-jp threshold](https://github.com/llm-jp/llm-jp-corpus/blob/9815fc53b6be5a6de714fb2858f23a011358f05e/scripts/filters.py#L154-L165) · [HojiChar implementation](https://github.com/HojiChar/HojiChar/blob/33c74033d1f12b0fd082bc2fe7ee19190cb459f9/hojichar/filters/document_filters.py#L699-L716)

For a contextual cleaning comparison, hotchpotch provides a span tagger trained on Japanese FineWeb2. Its author documents a 512-token limit and possible removal of genuine text. A follow-up can run the tagger locally on windows from these same documents and review both flagged and unflagged spans, including meaningful Latin terms, dialogue, kaomoji and adult writing. The published cleaned educational subset already has selection and length filters. This pilot tested the explicit rules above. [Japanese FineWeb2 span cleaner](https://huggingface.co/hotchpotch/fineweb-2-japanese-text-cleaner) · [Educational subset construction](https://huggingface.co/datasets/hotchpotch/fineweb-2-edu-japanese)

## Reproduction

Run `python3 scripts/fineweb_pilot.py` from the repository root for the aggregate web statistics. This portable version requests the same row positions from the Hugging Face Dataset Viewer and verifies the revision, population, returned row number and absence of truncation. For direct access to the immutable source, map those positions through the cumulative row counts of the sorted files and their Parquet row groups, then read the text and URL columns. We checked that all 175 files in Viewer order match the pinned originals in size and content identifier. The complete text and URL also matched via both paths on the first four draws. [Viewer row API](https://huggingface.co/docs/dataset-viewer/en/rows)

The optional genre check uses the first 48 draws and the local Apple system language model with greedy generation. Compile `scripts/label_genre.swift` with `swiftc` and pass its executable as `--genre-helper`. Up to 300 characters each from the start, middle and end are shown for a long document, or the entire document for at most 900 characters. It predicts the main writing style and separately whether the excerpts show adult subject matter. The prompt is versioned in the source. Results depend on the installed on-device model. [Apple Foundation Models](https://developer.apple.com/documentation/FoundationModels/generating-content-and-performing-tasks-with-foundation-models)

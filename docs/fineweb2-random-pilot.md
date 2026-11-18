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

Short, kanji-light writing remains common after the narrow rules. A useful next human check would sample flagged and unflagged fragments together with surrounding lines and distinguish headings, navigation, dialogue, and prose broken by layout. Check the two punctuation thresholds on the same passages before enabling automatic Skip. The flags quantify how many candidates a policy would affect. Their precision and the total amount of noise in the released material remain unmeasured. Keep ordinary cleaning separate from the project's privacy exclusion decision.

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

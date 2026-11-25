# Existing Japanese web quality filters

## What can be reproduced on FineWeb2

The published Uzushio pipeline first does extraction and structural cleanup, including DOM-based paragraph cleanup and repeated-paragraph rules. It then applies Japanese language-model checks at paragraph and document level. Its configuration contains paragraph rules with run lengths of three at perplexity 1,000,000 and two at 5,000,000. Both request 10% token-outlier handling. The whole-document check computes the arithmetic mean of paragraph perplexity weighted by paragraph length, with two configured upper bounds of 1,000,000 and 500,000 and lower bounds of 5 and 7. These are settings in the published configuration, not independently established settings for the v3 mirror. The paper reports removals by stage, without a labeled word-salad ablation that attributes the outcome to a single stage. [Paper](https://www.anlp.jp/proceedings/annual_meeting/2024/pdf_dir/P3-25.pdf) · [Pinned configuration](https://github.com/WorksApplications/uzushio/blob/23dc7b28f2f9ab643ba085a1cd0446a77f24cfc9/scripts/pipeline_03a.conf)

The public implementation has two behaviors worth testing explicitly. The paragraph scorer iterates over chunks delimited by punctuation, including the Japanese comma, and clears the KenLM input buffer on each iteration. As written, it returns the last chunk's buffer. In addition, the high-perplexity run checks clip their windows at document edges, so a short run can qualify there. A faithful code replay and a whole-paragraph adaptation should be treated as separate variants. [Document scorer](https://github.com/WorksApplications/uzushio/blob/23dc7b28f2f9ab643ba085a1cd0446a77f24cfc9/lib/src/main/scala/com/worksap/nlp/uzushio/lib/filters/KenLMDocAvgPerplexity.scala) · [Chunk iterator](https://github.com/WorksApplications/uzushio/blob/23dc7b28f2f9ab643ba085a1cd0446a77f24cfc9/lib/src/main/scala/com/worksap/nlp/uzushio/lib/utils/SentenceIterator.scala) · [Run checks](https://github.com/WorksApplications/uzushio/blob/23dc7b28f2f9ab643ba085a1cd0446a77f24cfc9/lib/src/main/scala/com/worksap/nlp/uzushio/lib/filters/KenLMParagraphPerplexity.scala)

Two inputs prevent an exact replay from the published FineWeb2 text alone. First, the public configuration supplies the KenLM binary and Sudachi dictionary externally. The exact artifacts and revisions used for the v3 mirror have not been verified. Released Japanese KenLM alternatives use their own tokenization and training data, so their score scales need local calibration. Second, FineWeb2 starts from Trafilatura-extracted text. Its dataset card says original paragraphs were not kept for paragraph-based repetition filters. Uzushio's DOM, link-span, paragraph and corpus-frequency signals cannot all be recovered from this text. To separate extraction effects from scoring effects, retrieve a small matched set of original WARC records and compare both text extractions on the same pages. [Japanese KenLM alternatives](https://huggingface.co/lighttransport/japanese-scoring-model) · [FineWeb2 processing](https://huggingface.co/datasets/HuggingFaceFW/fineweb-2#dataset-processing-steps)

For FineWeb2, implement and calibrate the transferable part on released text first. Score consecutive prose windows independently of the existing repetition prerequisite, then compare the document score and runs of high-loss windows against the current policy on the same archived pages. Retain the upper-tail score for short keyword insertions and use contextual evidence for locally fluent stitching. Evaluate both flagged and passed examples on unseen hosts. Include erotic, technical and conversational prose in the usable controls, with no adult-keyword exclusions in this experiment. A successful local filter is a separate deliverable from the direct LLM-jp intake.

## What to reuse

- **Uzushio / LLM-jp Corpus v2.** Sudachi and KenLM score paragraphs and whole documents. The published configuration has two run-length rules for successive high-perplexity paragraphs and trims the 10% most surprising tokens when scoring. The trimming is especially worth testing on our scientific and game-discussion controls. The run-length rule is close to the neighboring-fragment signal in our pilot. Compare the two at their respective paragraph and sentence scales. [Paper](https://www.anlp.jp/proceedings/annual_meeting/2024/pdf_dir/P3-25.pdf) · [Configuration](https://github.com/WorksApplications/uzushio/blob/HEAD/scripts/pipeline_03a.conf)
- **Enomoto et al.** On 500 manually labeled Japanese mC4 documents, 3-gram perplexity was nearly as effective as 5-gram perplexity and ran faster. The paper also gives an out-of-context example with low perplexity and reports topic shifts under filtering. Use their labeled set for general quality checks and the FineWeb2 examples for the narrower word-salad failure mode. [Paper](https://aclanthology.org/2024.naacl-srw.18/) · [WCQEB dataset](https://github.com/llm-jp/llm-jp-corpus/tree/main/benchmark)
- **Swallow v1 and HojiChar.** Swallow exposes inexpensive Japanese character, sentence-length, repetition, and ellipsis rules. HojiChar and LLM-jp provide additional punctuation, ad and language screens. These are useful baselines for structural noise. [Swallow quality code](https://github.com/swallow-llm/swallow-corpus/blob/main/quality.py) · [LLM-jp filters](https://github.com/llm-jp/llm-jp-corpus/blob/main/scripts/filters.py)
- **FineWeb2 Japanese text cleaner.** The released model tags web noise spans such as menus and ads. Test it on the stitched-content cases and use its span predictions without rewriting benchmark sentences. Its published examples establish boilerplate removal. [Dataset card](https://huggingface.co/datasets/hotchpotch/fineweb-2-edu-japanese/blob/main/README.md#removal-of-web-specific-noise)

## Comparison for this corpus

An isolated LZ4 replay on the same 14 archived FineWeb2 pages used UTF-8, concatenated extracted lines, the upstream 1 MiB input cap and raw fast LZ4 compression. All ten pages with confirmed word salad fell inside the tightest published band, 0.50–0.75. One of four pages containing usable controls, the school report at row 84188166, exceeded 0.75. These results apply to FineWeb2's extracted page text before Uzushio's upstream paragraph cleanup. They argue against prioritizing whole-document compression as a standalone word-salad check on our source. [Uzushio implementation](https://github.com/WorksApplications/uzushio/blob/main/lib/src/main/scala/com/worksap/nlp/uzushio/lib/filters/CompressionRate.scala) · [Pipeline settings](https://github.com/WorksApplications/uzushio/blob/main/scripts/pipeline_03a.conf)

A replay of Swallow v1's `quality.py` on 14 archived FineWeb2 pages rejected six of ten pages with a clear word-salad example and two of four pages containing usable controls. It rejected 160938727 and accepted 106837880, 148933885, 131836026 and 19871041. This applies the quality rules to FineWeb2's extracted page text. It covers neither Swallow's extraction and later processing stages nor a representative sample of pages. Replay source SHA-256 is `ecf103b607b8d6890896428b07cbec952cfd253a8676e7e8f818f5c25dbc2cb6`. [Swallow quality code](https://github.com/swallow-llm/swallow-corpus/blob/main/quality.py)

Compare a frozen Uzushio-style score with the existing local neural shortlist, using matched flag rates, a held-out host split and the same source context. Compare trimmed and untrimmed loss to see whether trimming protects good technical and informal writing and whether it hides short keyword insertions. Use the same tokenizer and normalization as the selected KenLM model and calibrate thresholds locally. The published Japanese Wikipedia KenLM files from Light Transport are 3.27 GB for the character model and 9.44 GB for the Fugashi model, which makes a bounded experiment preferable to downloading both. [Model files](https://huggingface.co/lighttransport/japanese-scoring-model/tree/main)

### Token-loss trimming pilot

Use the existing pinned Japanese GPT-2 model and the original 2,000-sentence draw to isolate the effect of trimming. Drop the highest-loss 10% of interior tokens in each fragment, rounded down, for the mean only. Keep the untrimmed five-token peak screen fixed. Rank eligible triplets by the second-highest position-specific percentile of their trimmed means and take the same 122 candidates as the untrimmed shortlist. This is a test of Uzushio's trimming idea with our existing model. The released Uzushio implementation scores paragraphs with Sudachi and KenLM. [Uzushio filter settings](https://github.com/WorksApplications/uzushio/blob/main/scripts/pipeline_03a.conf)

Both versions flagged all ten previously identified word-salad cases and the same three of four usable controls. They shared 117 of their 122 flags. Context review of all ten changed rows found no clear word salad. One row dropped by trimming had an apparent typo in the candidate and an editing error in the next fragment. Trimming made no clear improvement on this draw. These are development-sample results and do not establish recall or false-positive rates on unseen hosts.

### Local Sudachi and KenLM replay

Build KenLM from the locally available revision `bdf3c71a34a874de11ab02f23ebe0a0b877c27ef`. The preinstalled executables referenced obsolete Boost library filenames. A private build against the installed Boost succeeded after dropping the CMake requirement for the separate Boost.System library. Use SudachiPy core mode C to tokenize the source surfaces of 59,983 local BCCWJ core records for training and the three FineWeb2 fragments for inference. Then train with `lmplz -o 3 -S 512M`. The private model occupies about 38 MB in ARPA format and the experiment used no paid API.

Use KenLM token losses excluding the end marker. Rank each triplet by the second-highest of its position-specific loss percentiles, and flag 122 of the 2,000 FineWeb2 candidates to match the previous neural shortlist workload. The untrimmed KenLM variant flagged 2 of 10 known word-salad cases and 1 of 4 usable controls. Trimming the worst 10% per fragment, rounded down, gave 1 of 10 and 2 of 4 respectively. The earlier neural shortlist flagged 10 of 10 and 3 of 4. Both KenLM variants missed row 160938727. The labels are development examples, some originally discovered with the neural model.

This replay verifies the feasibility of running KenLM locally, with a compact training corpus and matched tokenization. It uses three released FineWeb2 fragments in place of Uzushio's original paragraphs and a locally trained model in place of the unverified production artifact. The experiment does not establish the performance of a larger, more diverse KenLM model or the original Uzushio pipeline. Keep these results as a baseline and retain the production policy while testing stronger sources for fluency scoring.

### Training on cleaned FineWeb2

Train the same Sudachi core mode C trigram estimator on the quality-filtered 100,000-sentence draw (`local-sample/retained-100000-v2.txt`). Deduplicate sentences after NFKC and whitespace normalization, and remove exact normalized matches to each evaluation center and neighbor. This leaves 97,211 training sentences. The training draw and the original 2,000-candidate evaluation share a source frame. Exact-match removal protects against direct sentence reuse, with same-page, host and near-duplicate leakage still possible.

At the same 122 flags on the original 2,000 candidates, the untrimmed FineWeb2 model caught three of ten known word-salad cases and flagged two of four usable controls. The trimmed variant caught two of ten and flagged two of four. Both missed 160938727. The same estimator trained on BCCWJ caught two of ten untrimmed and one of ten trimmed. Training set size and source both changed. This development test supports training feasibility, with limited evidence of improvement. A stricter comparison would train on a larger cleaned draw with per-site caps and hold out complete host and near-duplicate groups. Local trigram loss can catch rare broken phrases, while common phrases stitched together may receive ordinary scores.

### FineWeb2 replay with complete site holdout

Sample 380 assessed groups from the historical precision checkpoint, seed 20261125, and recover only its already-selected source spans. Verify the manifest block digest and the recovered spans against the pinned FineWeb2 snapshot. Use the project's grouped-site definition and exclude every site appearing anywhere in the original 2,000-sentence evaluation draw or the two later FineWeb2 comparison draws. Shuffle candidate training spans with seed 20261126, then keep at most 12 per site. Normalize width and whitespace for duplicate detection. Remove exact matches and pairs with character-trigram set Jaccard similarity of at least 0.80, against both retained training text and all evaluation centers and neighbors. Tokenize original surfaces in Sudachi core mode C. The checkpoint reflects the historical precision policy and differs from the corrected 100,000-sentence training source above. [Precision checkpoint](selection-runs.md)

From 188,032 recovered eligible spans, exclude 53,896 from the 1,901 evaluation sites, 5,996 at the site cap, 937 exact duplicates and 156 near-duplicates. The final training set has 127,047 sentences from 48,015 sites. Train KenLM trigram and five-gram models on the same token stream. Rank the 2,000 evaluation triplets by the second-highest of their position-specific mean-loss percentiles and fix the workload at 122 flags.

The two model orders produced identical benchmark counts. Both flagged 3 of 10 known word-salad cases and missed 160938727. Without trimming they flagged 3 of 4 usable controls, and trimming the worst 10% of tokens reduced that count to 1 of 4 for both. The trimmed models shared 115 of their 122 flags. Applying the trigram cutoffs to the two later samples caught the coconut-oil example and missed the knitting/dating-keyword example. A separate context audit of 16 randomly flagged and 16 passed records for the trimmed trigram, excluding the labeled benchmark cases, found no clear word salad among the flags and a suspicious skincare passage among the passes. Flags included coherent technical writing, informal dialogue, and short text next to headings or layout fragments. This evidence does not support automatically dropping flagged sentences.

### OpenAI word-salad pilot

Give each model the same 29 context triplets, shuffled and batched in groups of up to six. Pass anonymous IDs, the candidate, and both neighbors. Ask for one of four labels, salad, keep, other defect, or unsure, and a short explanation anchored to the passage. The manually selected pilot contains 12 known positive cases, 15 usable controls, one suspected case, and one sentence-boundary defect. Reference labels are withheld from the requests.

GPT-5 mini (2025-08-07) labeled 11 of 12 positives as salad and one unsure. GPT-5.4 nano (2026-03-17) labeled 8 of 12 as salad, one as another defect, and three keep. Both kept all 15 usable controls and caught 160938727. Both also missed the separate sentence-boundary control. The mini model's unsure case is a locally interpretable sentence inside a clearly garbled passage. Use passage-level judgments as a separate input if screening whole passages. Require reasons to support the decision. One mini explanation cited words from a neighboring fragment as if they belonged to the candidate, and another contained unrelated trailing text.

Successful runs cost approximately $0.0084 for mini and $0.0039 for nano at standard uncached token rates. Two nano client attempts failed to save the returned results, so their usage is absent from this estimate. The hand-selected case mix can establish a useful comparison on these examples. It cannot estimate corpus-wide recall or false-positive rates. [Mini pricing](https://developers.openai.com/api/docs/models/gpt-5-mini) · [Nano pricing](https://developers.openai.com/api/docs/models/gpt-5.4-nano)

### Page sampling and API cost

The page-level development pilot used GPT-5 mini for all decisions on 24 archived FineWeb2 pages. Ten contained known word salad and 14 contained usable controls. Recovered page text stayed local. API input was limited to windows capped at 250 characters, positioned by eligible prose fragment rather than by byte offset. The original bad sentence was not used to center windows. The 95% position was added after the first pass missed 160938727, so evaluate this configuration on a fresh sample before adoption.

| Windows and response | Word salad flagged | Controls kept | Measured API cost for 24 |
| --- | ---: | ---: | ---: |
| Middle only, with reasons | 9/10 | 14/14 | $0.00575 |
| 20%, 50%, 80%, with reasons | 8/10, two unsure | 14/14 | $0.00642 |
| One locally ranked window, with reasons | 8/10, one unsure | 13/14 | $0.00558 |
| 95% only, with reasons | 7/10, two unsure | 14/14 | $0.00510 |
| Middle only, labels only | 9/10 | 14/14 | $0.00136 |
| Middle and 95%, labels only | 10/10 | 14/14 | $0.00199 |

The two-window label-only variant used minimal reasoning and sent 6,316 of 119,436 page characters. It caught 160938727. The result demonstrates cost reduction on this set. It does not establish that corruption is usually page-wide or justify automatic whole-page exclusion on a fresh corpus. Review random accepted pages and pages with mixed-quality passages before assigning a page-level action. The six variants cost about $0.026 in total at published rates. [Mini pricing](https://developers.openai.com/api/docs/models/gpt-5-mini)

### Fresh two-window evaluation

Freeze the GPT-5 mini label-only prompt, minimal reasoning and the 50% and 95% window positions. Draw eight pages with eligible sentences from each of 15 randomly sampled row groups across 15 different pinned FineWeb2 shards, seed 20261129. Use the structural candidate gate and require different grouped sites, excluding sites in the earlier development and comparison draws. This is a clustered sample of eligible pages. The first-pass decisions were 89 keep, 26 salad and five unsure.

Audit all 31 salad or unsure pages and 36 randomly selected keep pages using five additional excerpts of up to 400 characters at 5%, 20%, 35%, 65% and 80%. The same model labeled the additional excerpts independently. Human-readable inspection of the original windows, audit excerpts and longer source context for doubtful cases confirmed clear word salad on three of the 26 salad pages and one of the 36 sampled keep pages. It found no clear case among the five unsure pages. The other 23 salad decisions lacked clear confirmation in the reviewed excerpts, including cases with technical XML prose, bilingual examples, ordinary adult reviews and related-article lists. These are excerpt-audit counts, with some page content unexamined. The second model pass alone flagged six reviewed keep pages, demonstrating why those flags need adjudication.

Rows 276379635 and 32515443 show mixed quality. Row 276379635 contains a coherent passage about studying with digital devices and taking notes, with an unrelated sticker phrase injected inside it. The screen caught this page. Row 32515443 contains readable guitar-storage and gear discussion mixed with irrelevant clauses and repeated inserted keywords. The original screen passed it. Review such cases by passage before deciding whether to omit the whole page.

The initial screen sent 26,255 of 219,422 source characters and used 24,810 input tokens and 1,271 output tokens. The additional audit used 30,378 input and 722 output tokens. At standard GPT-5 mini rates this was $0.00874 for screening and $0.00904 for auditing, about $0.0178 total. [Pricing](https://developers.openai.com/api/docs/models/gpt-5-mini)

### Selection trade-off

Optimize for complete Japanese sentences that are useful for reading annotation, with useful vocabulary, readings and genre coverage. A mistaken word-salad label is a classifier error. Its cost to the corpus depends on the value of the omitted sentences and whether equally useful examples are available elsewhere. Bilingual drills, references dominated by markup, lists and pages with stitched content can be reasonable omissions when they would add annotation work and comparable Japanese examples remain available.

Evaluate the two-window screen as an aggressive candidate-selection policy as well as a classifier. On the fresh draw, omitting all 26 salad-labeled pages would omit 21.7% of sampled eligible pages. Measure the effects on retained sentence quality, annotation effort and coverage before choosing a production cutoff. Pay particular attention to erotic writing, specialist terminology and rare reading patterns. Exclude low-value pages where suitable replacements exist, and recover or supplement examples when a useful category would otherwise become sparse. The sampled pass with garbled guitar prose still matters because corruption can survive page screening.

### Prompt and model comparison

Compare GPT-5 mini and GPT-5.4 on the same two excerpts with low reasoning effort. Require a verbatim quote and a reason showing corruption inside a sentence. Treat headings, bilingual text, adult prose, specialist language and a topic shift between separate entries as insufficient by themselves. The older baseline used minimal reasoning and labels only, so that comparison changes more than the prompt. The model-to-model comparison uses the same prompt and excerpts.

| Variant | Reject on the 120-page draw | Review | Confirmed cases rejected out of four |
| --- | ---: | ---: | ---: |
| Prior GPT-5 mini labels only | 26 | 5 | 3 |
| GPT-5 mini, two excerpts with evidence | 7 | 0 | 1 |
| GPT-5 mini, additional yield request | 4 | 2 | 1 |
| GPT-5.4, two excerpts with evidence | 5 | 5 | 3 |
| GPT-5.4, seven excerpts with evidence | 8 | 9 | 2, with the other two in review |

GPT-5.4 with two excerpts also rejected all ten known positives in the older challenge set and retained 13 of 14 controls, routing the other to review. It retained the XML, bilingual, and adult review examples flagged by the old prompt. One of its fresh rejections was an apparent song parody. The mini yield-output trial failed to return its separate yield field. The dedicated scope prompt returned a usable-sentence quote that matched a source window on 112 of 120 pages. This checks traceability, not sentence quality. Several quotes were normalized or did not match exactly.

The seven-excerpt scope prompt classified one page as widespread, eight as local, seven as uncertain, and 104 as none. It occasionally treated an isolated typo as local corruption, and it missed the guitar case. A targeted longer-text run on 19 pages identified that case as widespread and preserved most of the borderline examples. Its evidence combined multiple excerpts with delimiters, so the combined string failed exact substring verification even though the corruption is confirmed in the source. That longer run missed or demoted other known cases. These trials support passage-level decisions with verified evidence and selective escalation. A positive page label alone is insufficient to erase coherent passages.

The completed prompt and model runs cost about $1.14 at published rates. These are reused development draws, with only four confirmed clear cases located in the 120-page excerpt audit. Counts are comparisons on those cases, not estimates of corpus-wide recall. [GPT-5 mini pricing](https://developers.openai.com/api/docs/models/gpt-5-mini) · [GPT-5.4 pricing](https://developers.openai.com/api/docs/models/gpt-5.4)

### Larger replay after the Latin-prose filter

Draw 800 structurally eligible FineWeb2 pages from 40 shards and grouped sites absent from the earlier audits. Four additional pages lost all their candidates at the Latin stage and were replaced before the API pass. Apply the mechanical rule to candidate selection, then give the original two-window GPT-5.4 quote-and-reason prompt excerpts from the surviving source pages. Excerpts retain the original neighboring text. Use the 50% and 95% positions and cap each excerpt at 250 characters.

GPT-5.4 returned 687 keep, 37 review and 76 reject. A verbatim evidence quote was verified for 73 rejects. Only 15 of the reject pages had a verified quote overlapping a sentence eligible under the structural and Latin gates. Manual inspection of those 15 found eight clearly corrupted Japanese candidates, one readable candidate with a qualification-name mismatch in nearby text and six readable candidates. Only one of the 15 contained Latin-script text in an overlapping candidate, a coherent motorcycle passage with VT250F and VENTURA. The eight clearly corrupted candidates contain no Latin-script letters. The overlap check measures direct evidence about selected sentences. Pages without overlap may still contain unexamined defects, and all results precede the later selection cap and quality gates.

A separate GPT-5.4 commentary pass on 113 flagged pages, including the 37 review pages, classified the 76 reject excerpts as 30 corruption, 25 local defects and 21 coherent. It labeled eight of the 76 as having uncommon Latin-script material. These are second-model-pass judgments, not an independent human gold set. The screening cost about $1.14 and the audit about $0.33. Exact candidate overlap and manual adjudication are more relevant here than the model's page-level rejection count. This experiment did not audit accepted pages for recall. [GPT-5.4 pricing](https://developers.openai.com/api/docs/models/gpt-5.4)

To evaluate the source itself, draw a small sample from LLM-jp's Uzushio-processed Japanese Common Crawl subset and a matched FineWeb2 sample. Judge both with the same sentence-and-context rubric and track genre. The published downstream evaluations cannot establish the relative word-salad rates. [LLM-jp Corpus v2](https://gitlab.llm-jp.nii.ac.jp/datasets/llm-jp-corpus-v2/-/blob/main/README-ja.md)

## Direct-source pilot

Two draws used identical eligibility rules for LLM-jp v3 Japanese Common Crawl level2 and pinned FineWeb2 Japanese. A candidate had 25–160 characters, at least five hiragana characters, terminal punctuation and both adjacent fragments. Each draw used four randomly selected row groups per corpus and six candidates per group. The 96 candidates have distinct hostnames after removing the www prefix. The crawl mixes differ. The LLM-jp sample was read from the public Parquet mirror at revision `cf9633dfd6d8090f1431687de68d41d4216cc565` using bounded range reads. This verified that small direct-source draws are practical without staging an entire shard.

Context review found **0/48** clear word-salad candidates in LLM-jp and **1/48** in FineWeb2. The FineWeb2 case was in the 2020-29 crawl and repeated bizarre word substitutions across adjacent skincare fragments. These counts motivate checking a larger, crawl-matched sample. Equivalence remains unverified. Keep both a direct LLM-jp source and a FineWeb2 filter in the comparison, and measure residual word salad and coverage on previously unseen hosts before choosing the production source. [Official LLM-jp v3 distribution](https://gitlab.llm-jp.nii.ac.jp/datasets/llm-jp-corpus-v3)

The two LLM-jp draws now run through the local reading annotator. Starting with the two local comparison JSON draws, prepare the source-aware input and run the annotator in the pinned environment.

```sh
python -B scripts/prepare_llm_jp_readings.py OUTPUT DRAW_1.json DRAW_2.json --revision cf9633dfd6d8090f1431687de68d41d4216cc565
python -B scripts/annotate_fineweb2_benchmark.py OUTPUT/llm-jp-input.jsonl.gz OUTPUT --source llm-jp --expected-count 48 --preview-ids OUTPUT/llm-jp-preview-ids.json
```

The replay produced 411 ruby spans and flagged ten spans in ten sentences for reading review. All 48 candidates preserved their original text and context, shard and group, URL, crawl and source revision. These are draft readings from an experimental draw, which includes known sentence-boundary defects. The ruby preview is local and read-only. Review issue export and production source selection still require separate verification.

### Same-crawl selection pilot

A fresh pilot took 36 sentences from each source in `CC-MAIN-2023-40`, with distinct hostnames and no hostnames reused from the earlier draws. Both sources passed through `quality_passages.Document.candidates()` and the same length, hiragana, punctuation and context requirements. This uses the structural part of our selection policy. LLM-jp used one row group in each of the six mirror shards. FineWeb2 used three row groups from the same shard, since the crawl was concentrated within that shard. Page row-group ordinal and original character offsets are kept in the local manifest.

Review found one clear word-salad passage among the 36 FineWeb2 candidates and none among the 36 LLM-jp candidates. The FineWeb2 passage repeatedly interleaves dating-site terms into text about knitted toys. A separate FineWeb2 candidate still split a quoted question incorrectly. The shared structural filter is insufficient for these cases. The small draw and FineWeb2's clustered sampling limit source-wide inference. Existing genre heuristics assigned 69 of 72 cases to Other or unclear when supplied with snippet context only, so this pilot cannot establish genre coverage from those labels.

### Direct batch at 960 sentences

Use the direct LLM-jp route for new private web candidates where word-salad resistance is the priority. Run these commands from the repository root with the pinned selection environment. Replace `OUTPUT` with a local directory for the private corpus text.

```sh
python -B scripts/sample_llm_jp_benchmark.py OUTPUT
python -B scripts/prepare_llm_jp_readings.py OUTPUT OUTPUT/draw.json --revision cf9633dfd6d8090f1431687de68d41d4216cc565
python -B scripts/annotate_fineweb2_benchmark.py OUTPUT/llm-jp-input.jsonl.gz OUTPUT --source llm-jp --expected-count 960
```

The sampler draws 60 structurally eligible sentences per group from 16 pinned mirror shards across four crawls. It keeps one sentence per normalized hostname, de-duplicates exact surfaces and verifies offsets against the original page. The pilot read 61,016,922 bytes by range and staged no complete shard. It passed all 960 records through the source-aware reading workflow and verified exact preservation of the source metadata and passage text. The annotator produced 7,904 ruby spans and flagged 216 sentences for reading review.

Context review of six randomly sampled candidates per crawl found no clear word salad among the 24 checked. It did find occasional editing or segmentation problems, including a mistyped particle and a curly quotation mark that split a continuing sentence. This is a sampled quality check. All 960 candidates have draft readings, with privacy assessment and review pending. The genre heuristic left 846 of 960 candidates unclassified even with full-page input, so observed crawl and hostname diversity cannot establish genre balance.

### Fluency stress test and source decision

Apply the untrimmed FineWeb2 shortlist thresholds unchanged to all 960 LLM-jp passages. The local model flagged 76 candidates (7.9%). Review of the flagged centers and context for doubtful cases found no clear word salad. It found usable specialist writing and dialogue as well as an apparent typo, a leading quotation marker, an awkward translation and a sentence that continued from the preceding fragment. The shortlist is an audit aid. Its flag rate is not an estimate of the prevalence of word salad.

The project supports the direct `level2` route for new local candidate batches. This inherits upstream filtering. Uzushio's published pipeline includes two document filters for distinct matches against HojiChar's Japanese adult-keyword list, with thresholds of 6 and 9. The filters count substring matches, so they can also affect non-erotic documents that use this vocabulary. The evaluation has not measured how much erotic writing is missing in the pinned mirror. Treat LLM-jp as one source, measure erotic-writing coverage explicitly, and supplement gaps using appropriately sourced text screened for prose quality. The sampler preserves provenance and context through annotation. [Uzushio configuration](https://github.com/WorksApplications/uzushio/blob/main/scripts/pipeline_03a.conf) · [Uzushio paper](https://www.anlp.jp/proceedings/annual_meeting/2024/pdf_dir/P3-25.pdf)


### Larger comparison after the latest FineWeb2 screen

I reviewed 120 candidates from each source, mixed in random order with source labels hidden during the first reading. The FineWeb2 population was the 882 pages that passed the latest local gate and broad GPT-5.4 screen in round eight. The LLM-jp population was the pinned level2 direct draw of 960 structurally eligible sentences. Both samples required a 25–160-character sentence, final punctuation, at least five hiragana characters, and text on both sides. The draw uses one sentence per hostname across both sources after removing the www prefix. Per source, 51 sentences were matched by exact Common Crawl release and 69 by year. I read all 240 centers and inspected nearby context and cached source text for questionable cases. The comparison incurred no additional API cost.

| Clear finding | Latest FineWeb2 | LLM-jp level2 |
| --- | ---: | ---: |
| Severe lexical word salad | 0 | 0 |
| Stitched snippets or substantially distorted translation | 2 | 0 |
| Broken sentence boundary or flattened ruby | 1 | 3 |
| Total clear exclusions | 3/120 | 3/120 |

FineWeb2 retained a search-snippet compilation and a literal translation of a postgraduate programme description. LLM-jp retained a literary passage whose original ruby was flattened into running text, such as 間あいだ, and two sentences split incorrectly at quotation punctuation. Isolated typos and ordinary promotional wording were considered separately. This audit did not systematically search for cross-page substitution witnesses, so it cannot estimate the residual rate of fluent template spam. The observed rates apply to these two sampled candidate pools. This comparison shows no clear overall quality difference at this scale, and the error types differ.

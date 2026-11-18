# Finding paraphrases of verified spam pages

A small Japanese embedding model found two independently checked families that a long exact-string matcher missed. It recovered one held-out page about consumer loans and another about affiliate work. The six reference pages did little to recognize unrelated kinds of corruption.

The challenge panel contained 16 previously inspected spam pages and 24 controls chosen after reading coherent passages on the same subjects, including lending, credit checks, golf, SEO, skin care, and renovation. A separate group had 24 source pages with all three or fewer centers marked usable in an earlier audit. The additional labels describe those centers. They do not certify every sentence on the page. The population prevalence of any of these groups is unknown.

The trial sampled up to 24 disjoint, privacy-screened windows per page, keeping neighboring windows together. Each window contains one or two contiguous original fragments. Six reference pages were indexed. Each score is the mean cosine similarity of the three best distinct window pairs from one reference page. The references and candidate rows are disjoint. Fourteen of the 16 spam pages, all same-topic controls, and 22 of the 24 other controls supplied at least three windows.

| Minimum cosine, original text | Verified spam alerted / 16 | Same-topic controls alerted / 24 | Previously usable controls alerted / 24 |
| ---: | ---: | ---: | ---: |
| 0.86 | 9 | 5 | 1 |
| 0.87 | 5 | 1 | 0 |
| 0.88 | 4 | 0 | 0 |
| 0.90 | 2 | 0 | 0 |

At 0.90 the original five references found the affiliate-work family alone. Adding one loan reference found the second family. Two source-level matches were verified by reading three pairs of passages for each.

| Family | Reference row | Held-out row | Mean cosine | Shared evidence |
| --- | ---: | ---: | ---: | --- |
| Affiliate and home-based work | 352333357 | 52180453 | 0.9311 | Both juxtapose affiliate blogging, concealing secondary earnings, and the economics of home-based jobs, with closely corresponding clauses and conspicuous word substitutions. |
| Consumer-loan paraphrases | 52180446 | 167492779 | 0.9562 | Both contrast loans with mortgages and car financing, give an online-only interest promotion, and describe credit screening using employment and income in corresponding clauses. |

The closest same-topic control at 0.8712 was a genuine mortgage guide. The actual passages discuss credit history and lenders' financial conditions. Replacing the four commonest topic words within each page with one neutral noun gave 5/16 spam alerts at 0.88 and one alert among the 24 same-topic controls. At 0.90 this masked variant recovered the same two families. Out-of-family golf/clothing, renovation, and beauty substitutions remained below 0.90. Some geographically stuffed financial pages approached the loan reference without matching those same three passages. The median adjacent-window cosine was 0.859 on scored spam and 0.865 on same-topic controls, with considerable overlap. Local topical continuity supplies little evidence of genuine prose here.

The quantized Ruri-v3-30m model encoded 1,868 distinct windows in 12.1 seconds on this machine's CPU. This timing covers inference after document retrieval. We used mean pooling across unmasked tokens, L2 normalization, no topic prefix, a 160-token bound and the model and tokenizer hashes recorded with the scores. The inference assets occupy 43.8 MB in total. The runtime used ONNX Runtime 1.23.2, tokenizers 0.21.4 and NumPy 1.26.4. [Original model and tokenizer](https://huggingface.co/cl-nagoya/ruri-v3-30m/tree/24899e5de370b56d179604a007c0d727bf144504) · [Quantized export](https://huggingface.co/onnx-community/ruri-v3-30m-ONNX/tree/1b41a27f31213fc55a9c4653c067770e39406408/onnx) · [Scores](semantic-spam-trial.json) · [Reproducible trial](../scripts/semantic_spam_study.py)

## A cheaper shortlist

A six-character anchor must contain at least two kanji or katakana characters and occur in exactly one indexed seed window. A source reaches the model only when it matches at least three different windows of the same seed, at source positions separated by at least 20 characters. Candidate-window privacy screening runs again before embedding. A single term, trade name or place has insufficient evidence to trigger a verdict.

The two verified paraphrases had 15 and 13 independently positioned lexical witnesses respectively. On a fresh 12-block sample of 384 documents (691,649 characters), the fixed six-character, three-window shortlist sent 7/384 pages (1.82%) for encoding. None of the seven reached 0.86. Among the challenge sources, it shortlisted 7/16 known spam, 3/24 same-topic controls and 2/24 previously usable sources. Applying 0.90 after this first pass recovered both verified families and flagged none of those controls. The other nine spam pages never reached the model. Four of the 16 historical spam or 24 prior usable sources in total supplied no public windows and retain only counts in the score file.

The six-character scan across 454 documents, including the references and controls, took 0.273 seconds in memory. The seven shortlisted random pages and the reference windows required 229 distinct encodings and 2.56 seconds. Source fetching, previous filters and privacy checks take additional time. The traffic estimate comes from 384 original pages and could differ among already selected candidate pages. The true risk of losing good writing remains uncertain with only 24 same-topic controls.

For an additional experiment on an already selected corpus, scan each represented source once, cache reference vectors and encode only shortlisted public windows. Preserve the winning three pairs for local review of a new family. There are only two independently verified families in this trial. The effect on the overall error rate, and on new unseen families, remains unmeasured. [Shortlist results](semantic-prefilter-trial.json) · [Shortlist implementation](../scripts/semantic_prefilter.py) · [Bounded traffic and inference trial](../scripts/semantic_prefilter_study.py)

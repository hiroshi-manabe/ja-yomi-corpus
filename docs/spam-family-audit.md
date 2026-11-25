# Japanese FineWeb2 spam family audit

The unit of review is a source page and its original passage. For a substitution family, look for two independent source pages with shared surrounding wording and different slot values. Read the surrounding text before deciding whether to omit the repeated passage or the whole page. A different capture of the same URL contributes one source witness.

The expanded [pattern inventory](spam-pattern-inventory.md) documents 12 families and 41 concrete patterns with pinned source rows and a replay of the current experimental filter.

## Word salad and related corruption

| Visible mechanism | Evidence in the pinned Japanese source | Discovery route |
| --- | --- | --- |
| Foreign text inserted inside a word or clause | Exam codes and URLs split verbs in the original collection. Rows 399167993 and 328048459 insert different product listings into the same news report, including inside 存在. Row 210468902 has place names inserted into fashion prose. | Japanese text surrounding a link or code, or several original passages with variable insertions. |
| Unrelated passages stitched together | Row 2397437 juxtaposes device instructions, baby products and casino text. Row 60057602 switches from match reporting into unrelated merchandising and keyword fragments. | Read successive clauses for a discontinuity inside running prose. |
| Lexical substitution and synonym spinning | Row 160938727 retains much of a fluent sentence framework while replacing content words. Rows 328048084 and 328048659 vary a locality, a query, and word choices inside the same recruitment copy. | Match clause structure across pages and inspect whether the substituted words fit. |
| Missing arguments or unexpanded slots | Row 228018604 repeatedly starts sentences with particles and leaves argument positions empty. Row 387530922 combines missing arguments with inconsistent topical substitutions. | Seek multiple missing arguments or broken joins on a page. |
| Translation-like distortion and damaged dates | Row 397949138 has impossible months and broken year, month, and day order inside a ship history. The local model surfaced translation-like distortions in a watch description in row 293541429. The generating process is unknown. | Combine language-model ranking, impossible values and contextual review. |
| Keyword runs and interleaved product fields | Row 322148689 combines kayak covers and rice-flour bread with prices and dimensions interrupting clauses. Row 317370063 interleaves clothing keywords and sizes inside product prose. | Look for inconsistent product fields inside prose and compare against genuine catalog listings. |
| Repetition, broken joins and degenerating prose | Distinct spliced pages reuse a clause with repeated します. Row 83319595 has an isolated doubled ending inside an otherwise coherent notice. | Require recurring corrupted wording or multiple independent defects. |
| Extraction and encoding damage | An editorial heading appears inside トップ in row 381737943. Rows 115316612 and 255457415 contain garbled runs within coherent pages. | Treat these as text-quality failures. The extracted text supplies insufficient evidence of spam intent. |

## Substitution and repeated templates

| Variable fields | Verified example or boundary case |
| --- | --- |
| Place, station, district or clinic branch | The earlier tutoring series repeats six locality positions across nine pages. Flower-delivery pitches in rows 115316600 and 399168649 swap municipality and query terms. Rows 331347899 and 331347900 reuse three clinic review sentences with a different branch. |
| Place plus service or search intent | Rows 328048084 and 328048659 combine different municipalities with different preschool queries. Rows 93225273 and 93225358 swap the search term across unrelated domains and use locality targets in the page structure. |
| Book or film title plus price, payment or availability | Rows 228018028 and 228018100 reuse purchase and payment copy across unrelated domains with different book titles. Similar results recurred in the second draw. Rows 308675532 and 399725509 reuse three streaming-affiliate sentences with different film titles and can also supply useful film-specific facts. |
| App name, song title, download target or product query | Rows 217796172 and 394087225 present different app downloads with the same wording. Rows 171569221 and 293541204 do the same for songs. Rows 48465956 and 370439254 reproduce a retailer's query-and-count wording on unrelated hosts. |
| Product name, model number, brand, company or service | The news insertion pair varies full product titles and slogans. Earlier work corroborated sales copy with different company and service values. Rows 73345591 and 246400908 show the same shape in a functioning comparison directory. |
| Synonym or clause rewriting across domains | Rows 32934034 and 32934741 reuse an unusually worded debt paragraph on different locality pages. Earlier held-out examples also corroborated affiliate-work and consumer-loan paraphrases. |
| Numbers, dates, prices, counts and administrative fields | These occur alongside names and queries in reviewed pages. Booking availability, store notices, official forms, and product availability can use the same structures. A numeric change alone gives weak evidence. |

Controls include original catalog text on booklive.jp (288254150), actual property listings for different railway lines (138970668 and 183386548), PDF-reader instructions, and a real car-sharing directory varying both vehicle and location (106846845 and 106846846). Attach the verdict to the witnessed passage and its role on the page. Dialect, adult subject matter, specialist notation, and place names are compatible with coherent Japanese.

## Discovery and evidence

Two disjoint draws outside the 1,000-case mining groups covered 32,000 and 48,000 source pages. Dates and hosts within a row group can be clustered. The scanner sampled several positions, retained randomly chosen and anomalous excerpts, and looked for pairs with shared outer wording or shared wording after masking likely numeric, quoted and identifier fields. Alignment exposed the differences. The runs returned 1,673 and 1,858 candidate page pairs. Many involve a single book campaign or ordinary reuse. Applying the same pairing method to the previously retained 100,000 sentences returned 23 candidate pairs. Those sentence-only matches remain leads when source provenance matters.

The local Rinna model scored 324 passages from new source groups whose pages passed the prior word-salad text rules. Its upper ranks included specialist prose, place names inserted inside words, and broken translation. Sampling, local fluency ranking, and cross-page comparisons find different cases. [Exact and semantic trials](semantic-spam-study.md) · [Tutoring evidence](tutoring-reuse.md) · [Company-directory evidence](commercial-context-sample.md)

A third disjoint draw covered 16,200 pages across 36 additional groups. Matching long unchanged text at either end raised its shortlist from 1,504 to 1,853 page pairs. The extra pairs include two pages for different municipalities advertising the same lender (126431857 and 126431030) and an ordinary authorship and date notice (19566275 and 19566276). Separate matches exposed catalog-copy templates across unrelated hosts and an unrelated domain repeating the same repair pitch for a music stand and a coat. The extended matcher increases discovery and supplies additional controls.

I spot-checked 60 randomly drawn excerpts from pages that passed the earlier word-salad text rules, 20 from each draw. Two had clear corruption within the inspected window. One was a translation-like product description (157542803). The other inserted place names into fashion prose (293541316). Both fit mechanisms already found by other routes. The 60 excerpts are a limited check of residual error. I also re-fetched source pages for 15 chosen pairs and verified distinct source URLs and original passage offsets.

Google's scaled-content guidance describes automated rewriting, translation, and stitching. Uzushio adds paragraph and document language-model checks. These suggest independent discovery routes. Redirects, hidden content, and publisher intent may be unavailable in extracted text. [Google Search spam policies](https://developers.google.com/search/docs/essentials/spam-policies) · [Uzushio paper](https://www.anlp.jp/proceedings/annual_meeting/2024/pdf_dir/P3-25.pdf)

## Coverage standard

Keep source-backed examples and same-topic or same-shape controls for each mechanism. Compare discovery across disjoint crawl groups and sites, and review survivors as well as independent fluency and template shortlists. Count new mechanisms separately from repeated instances of a known campaign. Reopen a check when a new mechanism or a convincing survivor appears. Coherent generative spam, isolated paraphrases, and copied text with no sampled counterpart remain difficult to verify.

The earlier text-only word-salad rules passed the newly found product-in-news pair, the empty-slot example, and the book, app, and multi-slot recruitment examples. Coverage of every type cannot be established from these samples. An independently labeled, genre- and crawl-stratified audit of the survivors and a held-out evaluation of filters for the new families remain open. [Replay scanner](../scripts/audit_spam_families.py)

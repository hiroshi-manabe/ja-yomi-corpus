# BCCWJ, corpus balance and the reading benchmark

## What the current archive can establish

The 2011 `core_SUW.zip` used for the balance study contains a single 25-column short-unit table. A streaming count on 2026-11-18 found **1,290,060 rows, 1,980 distinct source samples and 59,432 sentence-start markers**. The source includes original surface text, offsets, grammatical information and surface pronunciation. The separately verified BCCWJ 1.1 table supplies the kana spellings for benchmark import. All balance figures below refer to the 2011 copy. [NINJAL TSV fields](https://clrd.ninjal.ac.jp/bccwj/tsv.html) · [Core coverage](https://clrd.ninjal.ac.jp/bccwj/dvd-index.html)

| Core register | Source samples | Sentence starts | Sentences containing Arabic digits |
| --- | ---: | ---: | ---: |
| Books (PB) | 83 | 9,969 | 378 |
| Magazines (PM) | 86 | 12,861 | 2,349 |
| Newspapers (PN) | 340 | 16,717 | 3,834 |
| Government white papers (OW) | 62 | 5,967 | 3,312 |
| Yahoo! Chiebukuro Q&A (OC) | 938 | 6,376 | 833 |
| Yahoo! blogs (OY) | 471 | 7,542 | 1,357 |

To reproduce the counts, group by register and sample ID, begin a sentence at each `B` label, and test for at least one ASCII or full-width Arabic digit in the original-text field of its rows. The counts describe this copy under its own boundary conventions. They include sentence fragments that still need screening before benchmark admission. In the original edition, Yahoo! Chiebukuro boundaries generally followed logical lines. Source text and individual records stay out of Git. [NINJAL sentence-boundary manual, §8.1](https://clrd.ninjal.ac.jp/bccwj/doc/manual/BCCWJ_Manual_08.pdf#page=1)

## Register balance before sentence selection

The BCCWJ1 core was designed to train morphological analysis and provide shared texts for annotation. The original design allocated about 200,000 short-unit words each to white papers, books, magazines and newspapers, and 100,000 each to Yahoo! Q&A and blogs. The table shows the released counts. Each percentage is the register’s share of all counted short-unit words in that column. [Yamazaki 2009, §9.2 and Table 6](https://www.jstage.jst.go.jp/article/jjsai/24/5/24_623/_pdf#page=8) · [NINJAL paid-edition counts, 総語数](https://clrd.ninjal.ac.jp/bccwj/dvd-index.html)

| Register | Local core words | Core | Full BCCWJ1 | Full BCCWJ1 within the core’s six registers |
| --- | ---: | ---: | ---: | ---: |
| Books, publishing sample (PB) | 204,050 | 18.58% | 27.22% | 47.83% |
| Magazines (PM) | 202,268 | 18.41% | 4.24% | 7.44% |
| Newspapers (PN) | 308,504 | 28.08% | 1.31% | 2.30% |
| Government white papers (OW) | 197,011 | 17.93% | 4.65% | 8.18% |
| Yahoo! Chiebukuro Q&A (OC) | 93,932 | 8.55% | 9.78% | 17.18% |
| Yahoo! blogs (OY) | 92,746 | 8.44% | 9.72% | 17.08% |
| Other seven registers, including library books | 0 | 0.00% | 43.09% | — |
| **Words in denominator** | **1,098,511** | **1,098,511** | **104,911,464** | **59,700,840** |

For the core, omit rows whose top-level part of speech is `空白`, `補助記号` or `記号`. The resulting counts match NINJAL’s six core rows exactly. For each full-corpus register, add its core and non-core entries in NINJAL’s table. The full corpus has multiple sampling populations. Its designers sampled white papers separately to cover government writing. Within that register, the full corpus spans 1976–2005, while all 62 local core samples carry the `OW6X` prefix for 2001–2005. [BCCWJ design, §§2.2.5–6](https://clrd.ninjal.ac.jp/bccwj/doc/manual/BCCWJ_Manual_02.pdf#page=4) · [White-paper sampling, §3.6.5](https://clrd.ninjal.ac.jp/bccwj/doc/manual/BCCWJ_Manual_03.pdf#page=9) · [Sample ID conventions, §6.2](https://repository.ninjal.ac.jp/records/2868)

**White papers have more influence on a reading benchmark than their sentence count suggests.** They supply 3.13% of source samples (62/1,980), 10.04% of marked sentences (5,967/59,432), and 23.16% of kanji occurrences (162,480/701,419). A marked white-paper sentence averages 33.0 short-unit words, compared with 18.5 across the core. Arabic digits appear in 55.5% of white-paper sentences and 3.8% of book sentences. Newspapers and white papers together supply 46.02% of core words and 56.21% of kanji occurrences.

For the kanji count, take the original-text field once per unique original start/end offset pair within each sample, then count Unicode unified and compatibility ideographs. This avoids repeating characters from normalized numbers. A kanji occurrence measures exposure only. For example, `日本` contributes two characters here and one correction unit in the project. The actual correction-unit shares can be counted once benchmark spans have been assigned.

### A weighted reference for FineWeb2

The provisional reference for FineWeb2 gives white papers and newspapers a weight of **0.5** and the other four registers a weight of **1.0**. Keep every core sentence. The weights apply when computing the reference distributions. The comparison below also shows the effect of weighting all six registers to reproduce their relative short-unit word volumes in the full BCCWJ1. The half-weight column governs the first [random FineWeb2 pilot](fineweb2-random-pilot.md).

| Measure in the local core | Original | Half weight for white papers and newspapers | All six weighted to full BCCWJ1 word shares |
| --- | ---: | ---: | ---: |
| White-paper share of sentence starts | 10.04% | 6.20% | 4.32% |
| Newspaper share of sentence starts | 28.13% | 17.38% | 2.17% |
| Publishing-book share of sentence starts | 16.77% | 20.73% | 40.73% |
| Sentences containing Arabic digits | 20.30% | 17.65% | 12.96% |
| Mean kanji occurrences per marked sentence | 11.80 | 10.49 | 9.35 |

Compute each column by multiplying each register’s counts by its weight, summing, then dividing by the weighted sentence total. For the last column, each register’s weight is its word share within the full corpus’s six shared registers divided by its word share in the core. Applying those weights to local sentence counts gives the sentence shares above. For example, the full word calibration gives 40.73% of the sentence weight to just 83 book excerpts. The spread between columns shows how much the choice matters before assigning any FineWeb2 quotas. [NINJAL register counts](https://clrd.ninjal.ac.jp/bccwj/dvd-index.html)

During the full FineWeb2 inventory, compare the eligible pool and proposed selections against the reference on sentence length, kanji per sentence, digits, and frequencies of common words and compounds. Use the same feature definitions on both sides and check genre labels on a random sample from across sites. Compare like genres where possible. If news prose from a few sites is crowding out conversational writing, try selecting more of the latter across distinct sites and compare the resulting profiles. Record both the natural web distribution and the effect of each proposed adjustment. [Register-specific word lists](https://clrd.ninjal.ac.jp/bccwj/en/freq-list.html)

Keep coverage counts for web writing with no clear core counterpart, such as product reviews and forum threads. Track adult and erotic writing as a subject across books, blogs, forums and other genres. Use the web inventory to choose those coverage targets and identify any need for supplements. Freeze the chosen reference weights and their rationale alongside the selection rules and sentence IDs. For the later benchmark, distribute checked core examples across source samples and report their results by register. Use a probability sample of the frozen web population to estimate the missed-error rate per correction unit.

## Realign the enriched core to Sudachi B units

On 2026-11-18, a local streaming check verified the headerless UTF-8 `core_SUW_with_kana.tsv` from BCCWJ 1.1 core NT. Its SHA-256 matched the accompanying manifest (`b544546544bfd94f1fee3ccc8d905f72caa4036ed2d40aeac095391c5f4cfeaf`). Removing column 26 reproduced the manifest’s checksum for its source TSV. The table contains **1,290,060 rows, 1,980 samples, and 59,983 sentence starts**. The older local table differs on at least one original field in 133,381 rows, including changes to original offsets and sentence starts. Read the enriched table directly for conversion.

Column 26, `kanaToken`, gives the spelling for the normalized surface `orthToken`. The manifest records 154,603 rows using explicit XML kana and 1,135,457 using the `formBase` fallback. Of 181,672 empty kana values, 180,348 are whitespace or supplementary-symbol rows. The remaining 1,324 require a decision about whether a reading is in scope. These are source annotations prior to the project’s ruby and number policies.

The benchmark import uses a pinned Sudachi tokenizer, dictionary release and B split mode. Its input is a reconstructed sentence with the **original** characters. The resulting B boundaries are the starting segmentation. The tokenizer and dictionary for later large-scale annotation can be chosen independently. [Sudachi split modes](https://github.com/WorksApplications/Sudachi#the-modes-of-splitting)

1. Read the 26 fields from the verified enriched table, preserving sample identity, row order, original and normalized offsets, and both `pronToken` and `kanaToken`. Within each sample, the tuple `(original_start, original_end, order_id)` was unique for every row. The original span alone repeated for 8,993 keys. Use the kana column for spelling. Check gaps and surface agreement within this edition before mapping readings to a reconstructed sentence.
2. Recover each original sentence. BCCWJ has separate original and normalized offsets, counted in steps of ten. Several short units can repeat the same original range after number normalization. Emit that source range once and map its constituent short units back to it. Check numbers, fractions, widths, spaces, sentence fragments and changed edition boundaries. Preserve the source and BCCWJ offsets alongside the new spans. [NINJAL number-alignment example](https://clrd.ninjal.ac.jp/bccwj/tsv.html) · [Sentence-boundary revisions](https://repository.ninjal.ac.jp/records/471)
3. Align B units to the original spans. For a one-to-one match, carry over the corresponding attested kana. When a B unit combines complete short units, concatenate compatible readings in source order and preserve their provenance. When a B boundary divides a short unit or cuts across an opaque group, assign kana only if its split is supported by source ruby, unambiguous kana anchors, dictionary evidence verified against the whole reading, or adjudication. Record the difference between supplied, inferred and human-checked labels. The tokenizer's predicted reading is a candidate, never the answer key for testing that tokenizer.
4. Verify coverage, offsets, exact surface reconstruction, and reading conservation where readings concatenate. Keep unresolved splits, overlapping number transformations and incompatible labels in a review queue. Apply the corpus display rules afterward. Thus an imported reading of an ordinary number does not force visible ruby on `123`. A compound such as `1人` can own one ruby span. Keep source, B units, final editable morphemes and displayed ruby spans traceable.
5. Inspect a register-stratified sample covering joins, splits and numbers as well as straightforward matches. Record counts of automatic transfers, inferred splits, adjudications and unresolved cases. Count corrected B boundaries separately from corrected readings. Later manual regrouping is allowed where a compound or a useful reading span requires it.

NINJAL's core has manually checked morphology. Project-specific spellings, transformed boundaries and per-kanji assignments need their own evidence. Keep licensed source and derived records within the holder's permitted environment. Exporting records or transmitting sentences to R2 or an API depends on the actual terms. Run cloud comparisons on eligible source material. [Core design manual](https://clrd.ninjal.ac.jp/bccwj/doc/manual/BCCWJ_Manual_02.pdf) · [BCCWJ licensing FAQ](https://clrd.ninjal.ac.jp/bccwj/qa.html)

## Assemble about 10,000 benchmark sentences

The local conversion pilot found [37,506 distinct candidates with complete kana transfer on kanji-bearing B units](bccwj-benchmark-alignment.md).

A starting allocation is **7,000** core sentences prefilled from the enriched copy, **2,000** randomly sampled from the frozen target corpus including supplements in their actual proportions, and **1,000** challenge cases. These are proposed counts, revisable after the conversion pilot and the source inventory. Uniform sampling of 7,000 local sentence starts before screening would yield about 703 white-paper sentences on average. Choose the core allocation by register once the web inventory shows where checked examples add coverage. Record the outcomes separately and keep development items outside the scored holdout. Put documents, near duplicates and repeated templates on one side of a development/test split.

Challenge cases should cover names, rendaku, numbers and counters, plain and grouped ruby, meaningful Latin text, emoticons, and the supplemented registers. Review the complete sentence for omitted targets. Record justified alternatives and genuinely unresolved readings. Blindly recheck some apparently routine imports to detect systematic conversion errors. Time imports, independent annotation and adjudication separately. A reviewer checking a model draft and a reviewer supplying an independent reading provide different evidence.

## Measure errors that never reach review

The 10,000-sentence target sets the size of the benchmark. The **99.95% quality target uses kanji reading correction units (漢字修正単位)**. A unit is an occurrence of a kanji or group of characters whose reading the reviewer can correct as one decision in context.

| Original text | Correction units | Count |
| --- | --- | ---: |
| 持ち上げる | 持 · 上 | 2 |
| 日本 | 日本 | 1 |
| 社会保障 | 社会 · 保障 | 2 |

Use these examples to calibrate editorial judgment. Other compounds can admit several reasonable divisions. For each benchmark version, save the chosen groups as source offsets before comparing models. Sudachi B boundaries, ruby rendering and UI clicks can differ from this grouping. Accept equivalent representations that preserve the reading and its attachment. When a grouping is debatable, record it for reconsideration. A revision to the grouping requires rescoring the runs under comparison.

**Missed-error rate = correction units with at least one unflagged reading or ruby error / all eligible reference correction units.** Count each occurrence once in the denominator, including a target for which the system produced nothing. Multiple missed errors within one unit count once. For example, a correct 社会 followed by an incorrect, unflagged 保障 contributes **one miss across two units**. Count a unit as presented only when the reviewer is asked to decide its affected reading or placement. Save that routing decision before the blind audit. If a flagged error survives human review, record it in final error rates. Record spurious ruby entirely outside the defined units, such as ruby on a bare number, as a separate error count.

Report misses, total scored units, excluded or unscorable cases and the grouping version alongside the percentage. Also report the proportion sent to review, final unit accuracy, and the share of sentences containing a miss. Report BCCWJ, representative target material and challenge cases separately.

For a fixed workflow, a simple random sample of **5,990 representative correction units** with zero misses gives a one-sided 95% upper bound just below 0.05% under the binomial model. When auditors sample whole sentences or documents and check all their units, estimate the rate from the unit totals using the sampling weights as needed, and account for clustering when calculating uncertainty. Measure the time to audit a full sentence and the number of units it contributes before budgeting reviewer hours. [NIST on binomial intervals](https://itl.nist.gov/div898/handbook/prc/section2/prc241.htm)

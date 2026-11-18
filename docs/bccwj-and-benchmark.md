# BCCWJ, corpus balance and the reading benchmark

## What the current archive can establish

The local 2011 `core_SUW.zip` contains a single 25-column short-unit table. A streaming count on 2026-11-18 found **1,290,060 rows, 1,980 distinct source samples and 59,432 sentence-start markers**. The source includes original surface text, offsets, grammatical information and surface pronunciation. The dedicated kana-spelling column required for reading labels is in a separate enriched copy that the owner will supply. Corpus selection and balance analysis can begin with the existing table. [NINJAL TSV fields](https://clrd.ninjal.ac.jp/bccwj/tsv.html) · [Core coverage](https://clrd.ninjal.ac.jp/bccwj/dvd-index.html)

| Core register | Source samples | Sentence starts | Sentences containing Arabic digits |
| --- | ---: | ---: | ---: |
| Books (PB) | 83 | 9,969 | 378 |
| Magazines (PM) | 86 | 12,861 | 2,349 |
| Newspapers (PN) | 340 | 16,717 | 3,834 |
| Government white papers (OW) | 62 | 5,967 | 3,312 |
| Yahoo! Chiebukuro Q&A (OC) | 938 | 6,376 | 833 |
| Yahoo! blogs (OY) | 471 | 7,542 | 1,357 |

To reproduce the counts, group by register and sample ID, begin a sentence at each `B` label, and test for at least one ASCII or full-width Arabic digit in the original-text field of its rows. The counts describe this copy under its own boundary conventions. They include sentence fragments that still need screening before benchmark admission. Source text and individual records stay out of Git.

For example, 3.8% of the book sentences contain Arabic digits, compared with 55.5% in the white papers. A change in the proportion of these registers could change how often numeric annotation cases appear even with identical reading rules. Count site or document diversity and word and document frequency within each register. Compare lemma, part of speech, written form, script, and length distributions in the core, the web input, and the frozen selection. Measure erotic writing and other underrepresented registers explicitly in the web sources. The six-register core gives comparison points. Target genre shares for a web corpus remain an editorial decision. [BCCWJ sampling design](https://clrd.ninjal.ac.jp/bccwj/basic-design.html) · [Register-specific word lists](https://clrd.ninjal.ac.jp/bccwj/en/freq-list.html)

## Realign the enriched core to Sudachi B units

The benchmark import uses a pinned Sudachi tokenizer, dictionary release and B split mode. Its input is a reconstructed sentence with the **original** characters. The resulting B boundaries are the starting segmentation. The tokenizer and dictionary for later large-scale annotation can be chosen independently. [Sudachi split modes](https://github.com/WorksApplications/Sudachi#the-modes-of-splitting)

1. Identify the incoming kana supplement's edition and schema. Join records by sample identity, original offsets and, where needed, order within the sample. Check surface agreement, duplicate keys, gaps and coverage before accepting readings. The incoming file's exact key and field names are pending. A surface pronunciation such as コージ alone cannot resolve the kana spelling こうじ.
2. Recover each original sentence. BCCWJ has separate original and normalized offsets, counted in steps of ten. Several short units can repeat the same original range after number normalization. Emit that source range once and map its constituent short units back to it. Check numbers, fractions, widths, spaces, sentence fragments and changed edition boundaries. Preserve the source and BCCWJ offsets alongside the new spans. [NINJAL number-alignment example](https://clrd.ninjal.ac.jp/bccwj/tsv.html) · [Sentence-boundary revisions](https://repository.ninjal.ac.jp/records/471)
3. Align B units to the original spans. For a one-to-one match, carry over the corresponding attested kana. When a B unit combines complete short units, concatenate compatible readings in source order and preserve their provenance. When a B boundary divides a short unit or cuts across an opaque group, assign kana only if its split is supported by source ruby, unambiguous kana anchors, dictionary evidence verified against the whole reading, or adjudication. Record the difference between supplied, inferred and human-checked labels. The tokenizer's predicted reading is a candidate, never the answer key for testing that tokenizer.
4. Verify coverage, offsets, exact surface reconstruction, and reading conservation where readings concatenate. Keep unresolved splits, overlapping number transformations and incompatible labels in a review queue. Apply the corpus display rules afterward. Thus an imported reading of an ordinary number does not force visible ruby on `123`. A compound such as `1人` can own one ruby span. Keep source, B units, final editable morphemes and displayed ruby spans traceable.
5. Inspect a register-stratified sample covering joins, splits and numbers as well as straightforward matches. Record counts of automatic transfers, inferred splits, adjudications and unresolved cases. Count corrected B boundaries separately from corrected readings. Later manual regrouping is allowed where a compound or a useful reading span requires it.

NINJAL's core has manually checked morphology. Project-specific spellings, transformed boundaries and per-kanji assignments need their own evidence. Keep licensed source and derived records within the holder's permitted environment. Exporting records or transmitting sentences to R2 or an API depends on the actual terms. Run cloud comparisons on eligible source material. [Core design manual](https://clrd.ninjal.ac.jp/bccwj/doc/manual/BCCWJ_Manual_02.pdf) · [BCCWJ licensing FAQ](https://clrd.ninjal.ac.jp/bccwj/qa.html)

## Assemble about 10,000 benchmark sentences

A starting allocation is **7,000** core sentences prefilled from the enriched copy, **2,000** randomly sampled from the frozen target corpus including supplements in their actual proportions, and **1,000** challenge cases. These are proposed counts, revisable after the conversion pilot and the source inventory. Record the outcomes separately and keep development items outside the scored holdout. Put documents, near duplicates and repeated templates on one side of a development/test split.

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

# Full BCCWJ core conversion

The local exporter processes all 59,983 sentence blocks and preserves the kana and pronunciation fields from all 1,290,060 enriched short-unit rows. It uses SudachiPy 0.6.11 and SudachiDict-core 20260428. Output is a private gzip-compressed JSONL file with one record per source sentence block.

Each record has the original sentence, its Sudachi B units, and independent source reading spans. Offsets in the reconstructed sentence are zero-based Unicode code points with an exclusive end. Original BCCWJ offsets remain in their original units. A reading span stores its source rows even when a B boundary falls inside the span. Rows that share an original extent retain their individual normalized surfaces and kana. The converter preserves source readings without inferring a split. It gives ordinary digit–counter boundaries such as `１｜本` the same alignment checks as other boundaries. The revised export has 7,092 flagged blocks and 52,891 unflagged blocks.

The `source` tuples in each reading span contain the original surface, normalized surface, kana, pronunciation, order ID, normalized start, and normalized end. For 61 blocks with out-of-order original spans, the exporter reconstructed surface order using the original offsets and recorded the ordering issue. For 439 blocks, separate `sudachi_empty_tokens` entries preserve the raw positions and indices of zero-length, empty-surface tokenizer entries.

```sh
python -B scripts/bccwj_full_b.py /path/to/enriched-core.zip /private/path/core-b-full.jsonl.gz
```

The exporter verifies the input checksum before publishing the owner-only file and requires a new output path. Reading flags identify possible editorial work. Benchmark selection also applies separate checks for sentence completeness and duplicate text. [Benchmark pilot](bccwj-benchmark-alignment.md)

## Lexicalized numeric readings

The exporter matches the [26 documented forms](numbers-and-repair.md#special-numeric-reading-units), including full-width digits. The separate `numeric_reading_spans` layer records the full surface range and links to the source reading spans. The importer accepts a reading when complete BCCWJ source spans cover the expression and their combined kana matches a documented variant. Review entries preserve the source references and leave the derived reading empty. Surface matching can include false positives such as `２０｜日経`, which appear as crossing a source span.

The full run found 1,047 matches. It resolved 938 and flagged 109 across 104 blocks. Of the flagged occurrences, 73 had kana outside the exception inventory and 36 crossed a source span. For example, all 54 occurrences of `1つ` resolved. All 35 matches of `14日` have a proposed whole-expression span and await review because their source kana differs from ジュウヨッカ. All 59,983 records were checked against the preceding export for identical B boundaries and source readings.

## Project boundary and reading decisions

The latest export splits 日 and 間 within a Sudachi B unit, including 数日間. It records the original token in `original_sudachi_units_at_policy_splits`. Existing ひとり compounds keep their tokenizer boundaries. A source-aligned 14日 receives ジュウヨッカ, with the original BCCWJ kana and an explicit `policy_override` marker when the source differs. 日間 splits can cross an original reading span, which remains available for inspection.

## Context audit

The revised import standardizes both 14日 and 24日. Other whole-span readings require source kana that matches the documented form. The converter checks lexical boundaries and preserves ordinals, parts of decimals, and compounds such as １人暮らし and １人ひとり. In numbered prose, 日 can abbreviate Japan, as in ３｜日・ＡＳＥＡＮ. Preserve the slices in that use.

The numeric layer also records supported splits inside BCCWJ short units. In ３日間 the source may supply ミッ｜カカン. The import attaches ミッカ to ３日 and カン to 間. In ２人組 it can split the source フタリグミ into フタリ｜グミ. General BCCWJ source splits require complete B units whose Sudachi dictionary readings concatenate exactly to the original BCCWJ kana. These splits have their own provenance and are unsuitable as independent evidence when evaluating Sudachi's boundary placement. When no split is supported, retain the source reading across the existing span. This includes likely tokenizer boundary disagreements such as 侍医 overlapping a B unit for 主侍.

For lists and ranges such as ５、６日 and ２〜３日, keep the ordinary numeral and the day suffix separate in the reading layer. Keep BCCWJ’s source reading, including ロクニチ in １１月５、６日. This context takes precedence over the isolated-day rules for 14日 and 24日.

## Using the Sudachi A breakdown

For an ordinary join, query the actual B token for its dictionary A decomposition. The joined reading is supported when the A boundaries, original surfaces and kana all agree with the complete BCCWJ source spans and their concatenation agrees with the B reading. For instance, 発信者 has 発信（ハッシン） and 者（シャ） as dictionary A components. The full export records 28,957 such joins in `dictionary_supported_b_joins`. Preserve individual source spans when the dictionary provides no matching decomposition. The numeric reading layer retains its established whole-span rules.

Splitting a single original reading is a separate operation. Retain its full source span when the subdivisions lack support. Dictionary-assisted splits and joins should carry their provenance when building a benchmark for Sudachi itself.

## Active reading spans

Use `active_readings` for the B-aligned reading view. Every active span is wholly inside one output B unit. Source-confirmed splits provide readings such as 一人（ヒトリ） and 暮らし（グラシ） in separate B units. Existing BCCWJ reading spans and lexical numeric records remain evidence. A reading that crosses a B boundary and has no supported split produces separate review placeholders with links to the original. Confirmed numeric exceptions also set the output boundaries. For example, １４ and 日 combine into １４日, which carries ジュウヨッカ as one active reading. The exporter records the replaced units in `numeric_unit_merges`. Lists and ranges such as ５、６日 and ２〜３日 keep their earlier boundaries and ordinary source readings.

## Intentionally unannotated kanji numerals

The v12 export marks runs of two or more kanji numerals, including 〇, as intentionally unannotated in the active reading layer. The original BCCWJ kana remain available as source evidence. The policy preserves lexical 七五三 and the given name 一二三 when source kana or name context identifies them. Neither spelling occurs in the local core, so the lexical cases are verified by a regression test.

The run marked 3,186 numeral ranges, represented by 5,392 active spans. After excluding these spans, 775 kanji-containing active spans in 470 blocks still lack a reading. There are 640 spans with an unresolved boundary or remainder, 88 with multiple source readings sharing an extent, and 47 lacking source kana. This count includes symbols or emoticons that contain a kanji and other forms whose final display policy may exclude them.

## One-time reading cleanup

After inspecting the unresolved source spans in context, the v16 cleanup applies 318 supported splits and keeps 26 opaque lexical readings together. It supplies 21 readings for originally empty kana. Ninety mixed-script or currency numbers have separate output units for the Arabic digits and the suffix, as in １０｜万（マン）. The Arabic digits are intentionally unannotated. The cleanup groups 177 recognized parenthesized kaomoji, including their attached arms where recognized, and assigns the label かおもじ.

The final verification checked that every output unit reconstructs the original text, no active reading crosses an output boundary, and all original BCCWJ readings are preserved. After intentional omissions, 69 kanji-containing reading spans in 44 blocks remain unresolved. Residuals include uncertain misspellings, unusual typography, and classical Chinese quotations without source kana. The private residual list contains the original offsets and short contextual excerpts.

Replay the checked decisions against the v12 export using `python -B scripts/bccwj_manual_cleanup.py INPUT OUTPUT`.

## Benchmark candidate pool after the final reading review

Review of the last 69 kanji-containing spans resolved 38. The 31 unresolved spans occur in 14 blocks, which are excluded from the benchmark candidate file. The review retains the observed text and distinguishes reading assignments from intentional omissions. For example, it reads 先々月 as センセンゲツ and leaves the written number 三四・六 unannotated. A classical Chinese quotation with no attested Japanese reading and garbled passages whose intended reading is unclear stay in the full local archive and the private exclusion list.

The shortlist requires a BCCWJ sentence-start marker, sentence-final punctuation, at least one assigned kanji reading, and no unresolved kanji-containing active span. Exact duplicates count once. The result contains **42,649 distinct candidates** from **1,910 source excerpts**. A cap of ten candidates per excerpt would still leave 13,137 across all six registers. These figures establish capacity for the planned 7,000 BCCWJ sentences. Sentence completeness, register quotas, and final gold-label checks belong to assembling the benchmark. The shortlist retains all original BCCWJ reading evidence and records final manual decisions separately.

## Reviewed boundaries for 6-gram training

The revised full-Core training snapshot joins eight context-reviewed occurrences of the title `市長`. Four were `市｜長`. The other four include a city or modifier that stays separate, as in `安来市｜長` → `安来｜市長`. For those four, split the active place reading at its attested final `シ` and retain the original reading evidence. Existing compound units such as `市長選` stay intact.

A second pass reviewed 96 occurrences of `部長` and `局長` that crossed a stored boundary. It joins 50 department titles and 44 bureau titles. For example, `人事部｜長`, `事務局｜長`, and `郵便局｜長` become single units. A standalone modifier stays separate, as in `担当｜部長`. The two occurrences inside `国防部｜長官` and `文教部｜長官` keep their boundaries. The pass uses reviewed record offsets and checks the adjacent units before applying each join. The original text and both reading layers are preserved. [Training commands](reading-and-review.md#n-gram-corpus-and-decoding)

In the first 10,000-sentence FineWeb2 replay, the title-reviewed hybrid reduced internal splits in the 18 department and bureau title occurrences from 14 to 2, including a reduction from 3 to 0 for `事務局長`. The hybrid rejected the new 6-gram's `同｜部長` and `支局長` proposals because they lacked training support. All seven `市長` occurrences stayed together. One other sentence regressed from `一部` to `一｜部`.

### Audit against the Sudachi B dictionary

The full audit compared all 59,983 stored blocks against contextual Sudachi B segmentation. It restored 111 edited regions that introduced units without a single B dictionary entry. This includes 44 longer titles, such as `事務局長` → `事務局｜長` and `事業部長` → `事業部｜長`, and 67 other regions, such as `十二｜指腸` → `十二指腸`. It retains dictionary-attested contextual corrections and the explicit numeric and kaomoji rules. It also joins 15 `業｜者` occurrences with matching source kana. Existing compounds such as `事業者` and the B decomposition `販売業｜者` keep their boundaries.

All original BCCWJ readings remain available. For readings newly crossed by a restored B boundary, six splits matched the original kana using the contextual dictionary readings and 21 were resolved through review. Two masked spellings, `亜○亜` and `小○`, retain their unsplit reading as evidence and carry review flags in the active layer.

On the same 10,000-sentence FineWeb2 preview, the revised hybrid changed six sentences. Three now use `事務局｜長`, two now use `業者`, and one keeps the Sudachi B form `あったか` in an adjectival context. Across this draw the revised hybrid introduced zero units absent as single B dictionary entries. [Training commands](reading-and-review.md#n-gram-corpus-and-decoding)

## 7,000-sentence BCCWJ benchmark draw

The private draw uses 1,400 books, 1,400 magazine sentences, 1,300 newspaper sentences, 400 white-paper sentences, 1,400 Yahoo! Chiebukuro sentences, and 1,100 Yahoo! blog sentences. Newspapers and white papers contribute 24.3% together. Within each register, shuffle each excerpt's candidates and take at most one sentence per excerpt in each round. The draw uses a cap of 20 per excerpt, with an observed maximum of 17. It represents 1,910 original excerpts.

Replay with `python -B scripts/sample_bccwj_benchmark.py SHORTLIST PRIVATE_OUTPUT_DIR`. The output includes the selected records, aggregate counts and one displayed example per register. This is the selected core subset awaiting final gold review. In particular, the shortlist's punctuation screen can admit headings and sentence fragments.

## Display ruby for the 7,000-sentence draw

The initial sample displayed whole-unit kana in brackets. The ruby export now derives independent character ranges in `ruby_spans`. It aligns the accepted kana against visible kana in the source. A word such as 未だ（イマダ） becomes ruby いま on 未, with だ still visible. Adjacent kanji can receive a single ruby span when the chosen alignment provides no supported internal cut.

Like the linked article, the exporter uses unambiguous alignments from Sudachi dictionary entries as evidence when several anchor placements are possible. This pass queries dictionary entries for the benchmark's written forms. It keeps the accepted BCCWJ kana and records any alignment it cannot establish in `ruby_review`. The run aligned 53,594 readings uniquely and used dictionary evidence to rank five additional placements. Thirteen readings in twelve sentences still need a ruby-placement decision. [SudachiDict alignment article](https://hiroshima-pot.hatenablog.jp/entry/2025/08/25/121535)

A second check compared all thirteen open ruby placements with their original B tokens and local dictionary entries. Twelve placements were resolved by checking the exact spelling and accepted kana, including punctuation within known dictionary entries and whole readings preserved during manual cleanup. The remaining occurrence is 物ほしみ with モノオシミ. The visible kana and imported reading differ inside the word. Its ruby is left pending until the historical spelling and reading are adjudicated.

The current ruby export stores active readings and ruby readings in katakana and renders ruby in hiragana. It adds readings to Latin spans with accepted kana, including Ａ（えー）子（こ）. The checked spelling 物ほしみ stores モノホシミ, with the imported モノオシミ retained as evidence.

### Exclude malformed text from scoring

Treat clearly malformed text and unresolved spelling-and-reading conflicts as Skip material for the production workflow. Exclude these occurrences from the scored reading benchmark. Keep the original text and source evidence in the local archive. The screened draw replaced three selected blog sentences, including the occurrence of 物ほしみ, and keeps the six register totals and excerpt limit. The receipt lists each replacement and its reason. This pass used the known cases from the reading review and did not rejudge every sentence for text quality.

The sentence-quality audit found 35 definite exclusions after the reading review. The next draw replaces exactly those records, with 17 newspaper, 13 magazine, four blog and one white-paper replacement. Each replacement was read for completeness and natural Japanese before inclusion. The replay command is `python -B scripts/replace_bccwj_benchmark_sentences.py PREVIOUS SHORTLIST REVIEWED_MANIFEST PRIVATE_OUTPUT_DIR`. The register totals and maximum contribution of 17 sentences per excerpt hold in the revised draw.

### Calendar readings in context

The selected core inherits BCCWJ’s preference for イッサクジツ, ミョウゴニチ, and アス. In the reviewed draw, casual blog and Q&A prose and two identified dialogue occurrences prefer オトトイ, アサッテ, and アシタ where applicable. Keep the other attested reading in `accepted_reading_alternatives` on the same span so it can be accepted when scoring is implemented. Keep BCCWJ’s original readings separately. This pass covers one 一昨日, one 明後日 and 21 明日 occurrences. The first two prefer the everyday reading, as do 17 of the 明日 occurrences.

The follow-up audit screened the 7,000 selected sentences for common homographs and exact-span discrepancies with Sudachi B. It corrected 17 context-confirmed readings. These include ホウ in a comparison, カイシャ in 派遣先の会社, and documented readings of names. Nine calendar dates written with kanji numerals use the existing special-day readings for 14日 and 24日. In those cases the date itself is the lexical output unit. Keep the original BCCWJ spans and kana as evidence. The screen can miss mistakes where the source and Sudachi agree.

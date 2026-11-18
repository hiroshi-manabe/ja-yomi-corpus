# Which reference spellings were scarce before stricter selection?

The all-shard survey replayed 4,005,443 saved sentences from 166,991 contributing documents. We compared observed spellings with forms appearing in at least five of the 1,980 licensed BCCWJ core samples. Every one of the 2,171 reference kanji appeared on at least four web sites. The same held for 7,491 of 7,507 adjacent kanji pairs and 901 of 902 exact katakana runs. Coarse publisher domains supply the site count; a blog platform can represent many authors. These results describe the initial passage survey. The final selection has its own coverage check. [Counts for each scarce form](reference-spelling-survey.json)

The 16 scarce kanji pairs were checked against original character offsets and BCCWJ short-unit boundaries. Fourteen occurred only across a short-unit boundary in the inspected core. Examples include `地災` in 山地災害, `戒避` in 警戒避難, `川情` in 河川情報, and `牛海` in 牛海綿状脳症. These are meaningful subjects to seek in intact disaster-prevention, public-health and technical prose. The pair `六倍` likewise joined a numeral and a counter. The remaining two pairs were `広務`, a public figure's given name, and `六一`, usually part of a year written in kanji.

Three reference pairs were absent from the survey. `両容` occurred in newspaper references to two suspects. `枢同` occurred in newspaper wording about terrorist attacks on the United States. `移注` occurred where a white-paper table or figure caption ending in 推移 ran into a note beginning with 注. Restoring a broken caption would add noise. Suitable articles on the underlying topics and intact passages using the longer meaningful forms provide a better coverage check.

The sole katakana run below four sites was `ムシャラフ`, supported by five core samples and one web document. Inspection confirmed references to the Pakistani president in period news and a white paper. One spelling can reflect the reference corpus's publication years. The focused source search checks this name alongside the disaster, veterinary, numerical and political terms. [Source search](../scripts/spelling_rescue.py) · [Full-selection coverage measurement](../scripts/coverage_final.py)

## Reviewed longer forms

The focused search read 350,000 documents, two Parquet row groups from each of the 175 Japanese training shards. The first group in each shard overlaps the existing all-shard survey. The second was selected independently. Counts below are per source document. The compact pool additionally requires a source up to 8,000 characters and one intact candidate sentence of 15 to 140 characters with a terminal mark. Only one candidate per form per document enters that pool.

| Exact form | Raw sources | Passed initial whole-page screens | Compact candidates | Vetted source |
|---|---:|---:|---:|---|
| ムシャラフ | 1 | 1 | 1 | Country profile referring to the Pakistani president |
| 野中広務 | 8 | 1 | 1 | Political commentary attributing a public diplomatic statement |
| 山地災害 | 3 | 2 | 2 | Prefectural forestry office describing erosion control |
| 河川情報 | 4 | 2 | 1 | Ministry report about circulating river measurements |
| 警戒避難 | 3 | 3 | 3 | An explanation of landslide warning and evacuation arrangements |
| 牛海綿状脳症 | 7 | 2 | 1 | Agricultural policy concerning livestock disease outbreaks |
| 交渉再開 | 7 | 3 | 2 | Broadcast news on a diplomatic request to resume peace talks |
| 一九六一 | 2 | 1 | 1 | An economics article writing a historical year in kanji |
| 六倍 | 5 | 2 | 0 | No compact witness in this frame |

Eight approved sentences came from eight independently hosted sources. The assessor read each entire source with the exact proposed sentence marked, checked that it used the intended word in a complete sentence, and applied the whole-page privacy, encoding, campaign and dialog-boundary screens. The publication on flood management uses 河川情報 inside the institutional name 河川情報センター. The separate landslide article uses 警戒避難 in 警戒避難体制. Neither form was inferred just from co-occurrence on the page. The receipts store fingerprints and approved source coordinates. [Vetted supplemental spans](spelling-supplements.json)

A source may appear under several terms in the search counts. A domain can host multiple authors or reproduce an article, and the eight separate domains establish independent hosting, not independent authorship. Sources were intentionally sought for scarce spellings. Eight affirmative witnesses demonstrate the existence of these forms in suitable contexts but cannot establish representative coverage or prove that every form was absent from the rest of a candidate. A follow-up distinguished the full numeral from decimal and range endings, checked both previously cleared FineWeb2 sources, and recovered a public historical nonfiction sentence with the exact sixfold multiplier. [Numeral and source review](sixfold-coverage.md)

Independent range reads verified all eight sentence digests and complete-source and publisher fingerprints. The source row groups for all eight are outside both the qualified candidate-03 and polished candidate-04 sampling frames. The eight approved occurrences therefore add new source contexts even if the same spellings occur elsewhere in those candidates. Full-collection term frequencies have a different denominator.

Each of the eight exact terms also appears in the licensed 2011 core, in two to seven distinct source samples per term. Across all 1,980 core samples, **none of the eight approved sentences** matched a normalized core substring. None matched even the local window consisting of the term and up to 15 characters on each side. This checks the immediate wording for duplication while preserving the licensed text locally. [Aggregate source search and comparison](spelling-rescue.json)

## Coverage of the assembled selection

The coverage report preserves its existing top-level fields for the FineWeb2 Japanese selection, including FineWeb2 supplements. Its `measurement_population` identifies those selected centers. A complete run additionally returns `assembled_coverage`. A partial shard run describes only the specified web shards. The web counters and host witnesses are collected once. Existing per-shard checkpoints remain usable for the same policy, reference, probes and web-counting implementation.

| Field inside `assembled_coverage` | Meaning |
| --- | --- |
| `external` | Canonical companion digest, number of replayed centers, number of contributing works and distinct original publisher sites. |
| `combined` | Selection totals, BCCWJ form support, scarce forms, tracked frequencies, contrasts and reading/genre probes across both strata. |
| `external_form_and_probe_contributions` | Every reference form and probe found in an external center, with separate FineWeb2, external, and combined occurrence, document and capped-site counts. |
| `newly_observed_reference_forms`, `newly_observed_probes` | Items with zero selected FineWeb2 occurrences that occur in at least one verified external center. |

The external replay checks the policy’s companion digest and the pinned original bytes, sentence boundaries and surrounding context. Counts use only each selected center. Works provide document support. Publisher hostnames use the same domain grouping as FineWeb2, and overlapping sites count once across both strata, up to the existing cap of four. The v3 companion replay yielded three centers from three works on two sites, `aozora.gr.jp` and `slib.net`. One selected center contained `六倍`. Whether that occurrence fills a gap in the web stratum depends on the complete FineWeb2 result. [Coverage runner](../scripts/coverage_final.py) · [Three-work companion](external-selection-v3.json)

An isolated end-to-end check paired the earlier survey’s shard 0 with the three verified external centers. The independent web-only and combined runs agreed on every web marker and tracked BCCWJ frequency. The web portion had 23,491 selected occurrences on 957 pages. Adding the three works brought the total to 23,494 occurrences and added one instance of 六倍. The production acceptance review uses its own completed inventory.

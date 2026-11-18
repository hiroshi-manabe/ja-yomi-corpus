# A verified tutoring advertisement copied across localities

Nine pinned FineWeb2 pages on one host contain the same five-sentence introductory paragraph. Six positions in the paragraph take the street or town name given in that page’s labeled address table. Replacing that literal value with `{PLACE}` makes all nine introductions byte-identical. The nine location labels and postal codes are distinct. One sentence in the later advertisement was first noticed during the line-break review. Its particle is katakana ヘ. Its exact wording occurred on just one of the nine pages, so it remains eligible.

## Evidence from the selection in progress

The bounded study searched only completed, nonreserved production groups. Each stage has a different footprint. The match columns follow the nine corroborated source pages. A separate exact nationwide search covered every stored Q2 occurrence in the recorded footprint.

| Fixed prefix | Assessed groups searched | Selected spans searched | Known pages contributing | Selected spans on those pages | Signed introductory spans | Selected later spans with a demonstrated duplicate | Other selected spans on those pages |
|---|---:|---:|---:|---:|---:|---:|---:|
| Q2, first 119 shards | 5,006 | 3,721,668 | 9 | 27 | 6 | 4 | 17 |
| Q4, first 102 shards | 4,306 | 2,423,168 | 8 | 24 | 6 | 3 | 15 |
| Q5, first 9 shards | 387 | 195,369 | 1 | 3 | 0 | 1 | 2 |

The six selected introductions are six distinct surface forms on six different pages. Their Q2 and Q4 occurrence sets agree, and all six lie outside the Q5 shard prefix. The ordinary three-copy limit permits a single occurrence of each surface. Whole-source verification found a nine-sentence later promotional paragraph on each page. Of its 81 sentence occurrences, 77 forms are distinct. Exactly four forms occur twice, each on two independently captured pages with different localities. All nine complete later paragraphs differ. None of the four repeated sentence forms contains a locality slot. Of the three later Q5 occurrences, one has this corroboration. The highlighted pitch and the third occurrence each have one witness.

The archived nine-shard combined-rule replay shortlisted exactly one occurrence and confirmed it against the complete original. [Aggregate replay receipt](tutoring-reuse-preview.json)

The discovery started with six surface digests for the highlighted pitch, varying ヘ/へ and final 。/?/？. The search found one selected occurrence per stage, with katakana ヘ and 。. Nine later companion sentence digests yielded two source pages. Eight additional companion digests from that pair yielded a third. The nationwide lookup found six further pages, each contributing one of the signed introduction's surfaces. The source screens and the pinned FineWeb2 text and URL were checked for all nine. Nine group-relative 32-document neighborhoods are reserved from fresh final QA. Only the source pages actually inspected have an exact review commitment. [Registry](tutoring-reuse-registry.json) · [Prior review reservations](tutoring-reuse-reservation.json)

## The occurrence test

1. Verify the exact source hostname, one labeled locality, a postal code in the expected field, and a labeled address ending in that same locality. The first physical paragraph must contain exactly six literal locality substitutions. Its complete normalized UTF-8 SHA-256 must equal the registered one.
2. Match the five individual spans in that paragraph for registered postal labels. Elsewhere on the page, recognize only the final promotional paragraph immediately following its registered, unique heading. Match an individual sentence there only if its normalized SHA-256 appears among the four independently corroborated forms. Each match retains its original source offsets.
3. Intersect matches with the actual ordered Q5 entries. Recover every shortlisted surface from the pinned source, require the whole-source and fragment privacy checks, and retain only verified selected occurrences in the private ledger. The assembly applies the independent boundary decision first and reports overlap and net campaign removals separately.

The educational controls came from a previously opened 768-document Q5 frame. Five sources on five hosts had qualifying selected text under a broad education query. Four contained education or training in context, including a classroom reflection and a road-safety teaching resource. One discussed muscle retraining. All five passed. A narrower tutoring query in an additional 2,304 already reserved rows found zero eligible selected witnesses. No commercial tutoring control is claimed from that draw. All 23 approved FineWeb2 additions, including an education-ministry white paper and a public event on education history, came from different registered sites. Their selected digests are disjoint from the registered candidates. A same-host synthetic test preserves unrelated paragraphs and unregistered wording.

## Exact lookup and replay

The 2026-10-30 Japan Post UTF-8 release contained 124,527 postal records. Taking each municipality, each town and its portion before the first fullwidth opening parenthesis produced 89,746 distinct, nonempty labels. The bundled file contains only that sorted label set, with UTF-8 LF separators. Its uncompressed SHA-256 is `3206c026d3323bf46b471edf8b983bb1793ebe7bfa3a02a1ef2b8580d47352f2`. Japan Post explicitly allows redistribution of its postal-code data. [Dated release page](https://www.post.japanpost.jp/service/search/zipcode/download/utf-zip.html) · [Japan Post’s UTF-8 data description and reuse terms](https://www.post.japanpost.jp/service/search/zipcode/download/utf-readme.html) · [Derived label set](tutoring-reuse-postal-labels.txt.gz)

Instantiating the five registered sentence forms gives 448,730 BLAKE2b-128 surfaces. The four later forms bring the index to 448,734. Sorted unsigned byte strings concatenate to a 7,179,744-byte private file with SHA-256 `2ffdf5e0aa2e74153bc609db7bacd68479fad507f8882552a1a5badeb487434e`. A clean run can rebuild it from the bundled labels, the signed unreserved Q5 anchor and the pinned FineWeb2 source. The local file contains only hashes and can be reused. Historical place spellings absent from the registered names remain outside the introductory lookup. Other campaign wordings and hostnames would require separate evidence.

Use the project’s pinned Python 3.11.13 selection environment. The default nine-shard check opens only nonreserved groups. Complete mode processes every ordered group, verifies each logical Q5 shard against its checked local receipt and reads remote text and URLs only for the short list. The public proof includes stage and per-shard counts and commitments. The private files retain only positively verified selected occurrences, bound to their original surface, whole page and location-label fingerprints. They contain no source text. Publication of the proof is the final atomic step.

```sh
python -B scripts/audit_tutoring_inventory.py "$state" --shards 9 --directory "$private/preview"
python -B scripts/audit_tutoring_inventory.py "$state" --shards 175 --include-reserved \
  --directory "$private/complete"
```

The private ledger is an input to assembly and final QA. An interrupted ledger write can be retried with the same pinned implementation and inventory. A different result cannot replace an existing checkpoint.

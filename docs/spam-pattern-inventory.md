# FineWeb2 spam pattern inventory

The pinned Japanese FineWeb2 inventory contains **12 families and 41 concrete patterns** with evidence from **86 distinct source pages**. Each pattern needs a distinguishable detection check. A source page can illustrate several patterns. Extraction and encoding defects are included because they can prevent faithful furigana annotation.

## Replay results

| Example screen | Patterns with signals on all examples | Some examples | No examples |
| --- | ---: | ---: | ---: |
| Original local rules on the first 36 patterns | 20 | 4 | 12 |
| Original rules plus structural checks on those same 36 | 28 | 3 | 5 |
| Combined rules on the expanded 41 | 28 | 6 | 7 |

A signal is a page label or an original-text span proposed for exclusion. The version 6 local gate and the version 5 structural trial produced no signal on the 12 curated controls. These include a real catalog, location and vehicle pages from a functioning directory, technical writing, colloquial reviews, adult material, and editorial bylines with variable dates.

The replay checks paired excerpts against original offsets. A rule can trigger on a different defect on the same page, such as an exam-campaign URL on a page with inline exam codes. The results describe the documented cases. Held-out recall is a separate measurement. [Validation protocol](spam-coverage-validation.md)

## Patterns and evidence

### Links and codes inside running text

| Pattern | FineWeb2 rows | Current signals | Evidence to inspect |
| --- | --- | --- | --- |
| Link in word | `176950286` | All examples | An HTML URL interrupts です inside a narrative clause. Look at the characters on either side of the URL. |
| Exam code in word | `177937082` | All examples | An exam-code pitch splits どこか. Check that it interrupts a word rather than naming an actual exam. |
| Exam ad in story | `36456434`, `177937712` | All examples | Complete exam-preparation pitches and narrative passages coexist on the same page. Check the register shift across lines and compare the surrounding narrative. |

### Japanese insertions inside unrelated prose

| Pattern | FineWeb2 rows | Current signals | Evidence to inspect |
| --- | --- | --- | --- |
| Place in katakana | `210468902`, `293541316` | All examples | Unrelated locality names split Japanese words and katakana brand or fashion terms. Check morphological continuity. |
| Catalog in news | `399167993`, `328048459` | All examples | Different listings replace the same insertion slot in otherwise matching news prose, including inside 存在. |
| Multilingual brand queries inside prose | `110275993` | No examples | A repeated brand is followed by varying unrelated English query strings inside excerpts from several topics. Check whether the strings interrupt prose instead of naming real works. |

### Stitched passages

| Pattern | FineWeb2 rows | Current signals | Evidence to inspect |
| --- | --- | --- | --- |
| Unrelated topic montage | `2397437`, `60057602` | All examples | Device instructions, shopping copy and casino text alternate within one text stream. Check abrupt changes within running prose. |
| Search result compilation | `335323678`, `387211303` | Some examples | Dates and snippets from different help pages are fused into a paragraph. Check snippet boundaries and source transitions. |
| Catalog editorial islands | `193708546`, `379346625`, `130119405` | No examples | A product listing alternates with substantial travel passages. Each island can pass a sentence-only review. |

### Lexical and clause rewriting

| Pattern | FineWeb2 rows | Current signals | Evidence to inspect |
| --- | --- | --- | --- |
| Bad substitutions within one topic | `160938727`, `151857392` | Some examples | Multiple word choices are incompatible with their immediate context even though the page stays on the same topic. |
| Keyword replacement across topics | `397487246`, `212333296`, `363469206`, `97557484`, `338386133`, `353129531`, `357567941` | No examples | Different injected topic words interrupt mostly intact sentence frames across independent copies. |
| Fluent paraphrase campaign | `204238677`, `171452352` | No examples | Nearby paraphrases in ebook marketing are fluent enough to pass excerpt checks. Compare against the aligned promotional blocks. |

### Broken grammatical slots and joins

| Pattern | FineWeb2 rows | Current signals | Evidence to inspect |
| --- | --- | --- | --- |
| Leading particle holes | `228018604` | All examples | Many lines begin with orphaned particles. Count repeated missing arguments across the page. |
| Contaminated grammar slot | `387530922` | All examples | A promoted phrase enters a partially empty argument slot and leaves a malformed particle chain. |
| Duplicate clause end | `190183506`, `397947214` | All examples | The same doubled verb ending appears within reused distorted prose. An isolated doubled ending is a weak signal. |

### Translation-like distortion and damaged values

| Pattern | FineWeb2 rows | Current signals | Evidence to inspect |
| --- | --- | --- | --- |
| Literal product rendering | `293541429`, `375477544` | No examples | Repeated awkward literal expressions distort meanings in a watch or glassware description. Product terminology alone is allowed. |
| Instruction meaning distortion | `321106247` | No examples | A home-insulation guide has errors that materially change the Japanese meaning. Check whether the sequence of instructions still makes sense. |
| Impossible calendar values | `397949138` | All examples | Repeated impossible month or date sequences break a historical narrative. Check numerals and units separately from sentence fluency. |
| Puns that break in literal translation | `178128184` | No examples | A translated question-and-answer joke loses the word-sense contrast needed for its punch line, repeatedly across a numbered list. Check the question and its answer together. |
| Unexpanded numeric placeholder | `47438205`, `330004904`, `375477409` | All examples | A literal numeric placeholder survives before a counter or unit in machine-rendered text. Inspect the affected quantity and retain other coherent passages. |

### Extraction or encoding damage

| Pattern | FineWeb2 rows | Current signals | Evidence to inspect |
| --- | --- | --- | --- |
| Heading splits word | `381737943` | All examples | An editorial heading breaks トップ in an otherwise legitimate article. Treat the affected span as extraction damage. |
| Replacement character runs | `115316612`, `255457415` | All examples | Replacement characters corrupt portions of otherwise readable pages. Check the span containing garbling. |

### Keyword and field stuffing

| Pattern | FineWeb2 rows | Current signals | Evidence to inspect |
| --- | --- | --- | --- |
| Query echo | `228018604`, `328048084` | All examples | An entire search query is repeated where a noun phrase ought to be. Check repeated long queries in successive phrases. |
| Product field stitch | `322148689`, `317370063` | Some examples | Unrelated product names, units and prices appear inside one Japanese clause or item stream. |
| Replica pitch density | `396165915` | All examples | Replica-sale phrases recur at high density on a different product site. Check the relationship between the pitch and the source page rather than flagging replicas as a topic. |

### Geographic and search-route substitution

| Pattern | FineWeb2 rows | Current signals | Evidence to inspect |
| --- | --- | --- | --- |
| Location in reused intro | `115316600`, `399168649` | All examples | Different municipality values fill the same floral-delivery introduction. Require comparable wording or independent corroboration. |
| Station table with generic pitch | `231027950`, `93225358` | All examples | Station reference fields are combined with generic promotional text. Look for evidence connecting the station to the actual service. |
| Location query service combination | `328048084`, `328048659` | All examples | Town, search query and promotional text vary together across recruitment pages. |
| Locality route with generic body | `126431857`, `126431030` | All examples | Different municipalities appear in routes or introductions while the body repeats the same national lender offer. |
| Municipality landing page followed by profiles | `388719126`, `388717834`, `388718686`, `388718790` | Some examples | Identical enrollment instructions replace the municipality in the heading and call to action, then give way to varying first-person profiles. Compare the introduction across multiple locations. |
| Ordered rewrites on municipality routes | `1188504`, `1188627`, `141570483`, `370076194`, `100770967`, `326151653` | All examples | Municipality routes on independent sites reuse the same ordered clauses about used cars or skin care, with many substituted phrases. Compare the sequence of long clauses across each page. |

### Titles, downloads and storefront slots

| Pattern | FineWeb2 rows | Current signals | Evidence to inspect |
| --- | --- | --- | --- |
| Title repeated in pitch | `295851550`, `295851637`, `304042676` | Some examples | A book title fills the same repeated positions in a sales paragraph across unrelated domains. |
| Title and price in structured fields | `344928653`, `344928907`, `108868042`, `100770193` | All examples | Book title and price differ in matching field lists and near-parallel marketing prose. Use metadata and body evidence together. |
| Film affiliate slot | `308675532`, `399725509` | All examples | Film titles vary across the same streaming pitch. The pages also contain film-specific facts, so assess the promotional spans. |
| App installer slot | `217796172`, `394087225` | All examples | Different download targets appear inside the same installer copy. Check the relationship between the target and actual instructions. |
| Song download slot | `171569221`, `293541204` | All examples | Different songs or artists are inserted into the same download pitch alongside unrelated surrounding text. |

### Business, product and service substitution

| Pattern | FineWeb2 rows | Current signals | Evidence to inspect |
| --- | --- | --- | --- |
| Repair product slot | `398608573`, `398608926` | All examples | Different products are inserted into the same irrelevant repair copy. Verify the service still describes the named product. |
| Dating platform and audience | `170077567`, `399596795`, `321718399` | Some examples | Dating platform and target group are switched through recycled affiliate passages. Adult subject matter alone is allowable. |
| Retailer query and count | `48465956`, `370439254` | All examples | Retailer wording is reproduced on unrelated hosts with changed query and result-count fields. Genuine directory counts can vary. |

### Reused claims with changed attribution

| Pattern | FineWeb2 rows | Current signals | Evidence to inspect |
| --- | --- | --- | --- |
| Same testimonial under different names | `186689372` | All examples | The same long testimonial is attributed to two different people in one page. |
| Clinic branch review slot | `331347899`, `331347900` | All examples | The same claims and review prose change the clinic branch across pages. Verify that content beyond a generic header repeats. |

## Reproduce the example replay

The replay reads cached full pages and pair lists wherever available. Optional sparse reads fill missing witnesses from the pinned source. The local output directory holds the source cache and receipt. The inventory stores descriptions and source row identifiers.

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
bench="$state/benchmark-fineweb2"
"$state/runtime/selection-py311/bin/python" -B scripts/replay_spam_inventory.py \
  "$bench" "$bench/spam-pattern-inventory-replay-v5" --fetch-missing --structural
```

[Machine-readable inventory](spam-pattern-inventory.json) · [Earlier discovery work](spam-family-audit.md)

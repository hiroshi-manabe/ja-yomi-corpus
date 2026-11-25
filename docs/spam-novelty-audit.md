# Finding spam patterns that the specialists miss

This audit draws 500 sentence occurrences from passages rejected by the broad FineWeb2 filter after basic sentence cleaning. It includes publisher-only rejections. A span enters the discovery pool when no current specialist, including a review-only rule, explains its rejection. Earlier reviewed sites, pages, and identifiable near-duplicate groups are held out. The draw uses one sentence per page and at most two per connected site or template group.

Reviewers see the sentence, its immediate context, and excerpts from the beginning and end of the page. They expand the full page when the origin of a passage is unclear. The decision distinguishes confirmed spam, uncertainty, and the absence of spam evidence. Sentence boundaries, typographical errors, ordinary translations, and coherent commercial text can be assessed separately. A lead becomes a distinct pattern when multiple source pages show the same mechanism and the existing inventory lacks a suitable rule for it. We look for examples in the local archive and replay new rules against genuine lookalikes. A cue limited to a witnessed site or route remains eligible for manual review.

The stopping rule is two consecutive fresh 500-sentence draws that reveal no newly corroborated mechanism. A separate pass-side draw checks what the broad filter lets through. Neither draw estimates spam prevalence in the entire FineWeb2 release.

## Starting example

The shrine and temple pages exposed a conventional directory listing with a garbled description of the same named place appended below it. The strongest examples contradict the address provided in the listing. A scoped review cue marks the lower description on all four previously discovered pages on the same directory, while leaving the earlier text untouched. It requires the observed directory route and listing structure. It is a review cue because local copies of this structure alone do not establish that a description is false.

## New evidence from the first two draws

The discoveries below include previously unrecognized subtypes within existing spam families. Each had a repeat witness in the draw or the local archive. Familiar mechanisms that escaped a rule threshold were also recorded.

| Variant | Evidence used by the specialist |
| --- | --- |
| Reviews for a different product | Marketplace fields or review headings surround passages naming an incompatible product, such as fishing line with nutritional-supplement reviews. |
| Affiliate ranking above or below pasted reviews | A dated ranking label and the spaced Rakuten credit occur around a long, unattributed review stream. |
| Numbered, same-topic snippet montage | Several distinct small integers are welded to Japanese sentence endings on a machine-shaped article route. |
| Unexpanded retail name slots | Repeated literal name placeholders appear between repeated sale prompts after a shopping-search heading. |
| Question-and-answer pseudo-diary | Unrelated question fragments fill a short page between a decorative greeting and farewell on a witnessed route. |
| Comma-joined scrape journal | Clauses from multiple sources are pasted together with commas following Japanese sentence-ending punctuation on a recurring hashed route. |
| Dating keyword grafts | The same dating query repeatedly appears at line ends in unrelated, broken prose on two witnessed sites. |
| Snippets above a numbered sitemap | Scraped material contains repeated ASCII snippet separators and ends in a distinctive consecutively numbered sitemap footer. |
| FAQ stuffing | A machine-shaped route carries a high concentration of short question lines, with recurring machine-translated examples. |
| Unrelated promotion before a repeated lead | A known promotional phrase appears at the end of an unrelated article, immediately before the repeated opening sentence. |
| City-specific rental listing with a skincare body | A place-specific suitcase rental page swerves into skincare prose where a shipping phrase appears as an ingredient. |
| Fabricated research frames | Multiple paragraphs repeat vague research introductions and unsourced quotation endings. |

Only the repeated literal retail placeholder currently supplies a blocking specialist signal. The other additions supply review evidence. In the first two 500-sentence draws, reviewers found 36 and 31 confirmed spam cases, with 16 and 22 uncertain cases. On replay, the revised rules flagged 13 and 11 confirmed cases respectively, with no flag on a case labeled uncertain or without spam evidence. These are development results.

## Additional variants from draws three and four

| Variant | Evidence used by the specialist |
| --- | --- |
| Fabricated rating banner | A dated, machine-shaped route combines a generic English rating header with a site-map footer and copied snippets between them. |
| Unrelated review headlines below a product review | A repeated review route appends a long list of unrelated short headlines after a stable separator. The cue marks the appended list. |
| Game plots in a fake editor's note | An affiliate template combines coherent product metadata with a note made of unrelated plot fragments. The cue marks the note and leaves the coherent synopsis and following section eligible. |
| Advertising terms at sentence starts | Many different advertising terms are welded directly to the starts of sentences in otherwise unrelated prose. |
| Postal and reading card inside generic promotional prose | A distinctive four-field location card occurs after repeatedly substituted place names in a generic commercial pitch. The card alone supplies no spam signal. |

Several related misses expanded the scope of existing rules. These include repeated reviewer labels on copied marketplace listings, new routes for comma-joined scraping, and an additional site using repeated dating keywords. Those changes did not add a new subtype.

Draw five corroborated a spun affiliate testimonial for unrelated courses across two hosts. Both versions claimed recent interest, described how hard it was to research the reviews, and ended with a formulaic personal impression and endorsement. The same scaffold promoted multiple incompatible products within the archived witness. This is a review cue. An opaque viral-story URL also recurred across domains, but those samples did not establish a shared mechanism of fabrication.

## Stopping result

The three AI reviewers screened all 500 cases in each round. A second reading spot-checked a seeded subset and the proposed new variants. Follow-up used cached FineWeb2 pages. A single suspicious page, a shared URL shape, or common navigation without a shared defect in the prose did not establish a recurring spam pattern.

| Discovery draw | Reviewed | Confirmed spam | Uncertain | New recurring subtypes |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 500 | 36 | 16 | 7 |
| 2 | 500 | 31 | 22 | 5 |
| 3 | 500 | 27 | 24 | 3 |
| 4 | 500 | 13 | 16 | 2 |
| 5 | 500 | 23 | 17 | 1 |
| 6 | 500 | 24 | 14 | 0 |
| 7 | 500 | 17 | 17 | 0 |
| Total | 3,500 | 171 | 126 | 18 |

The last two draws used the same frozen specialist revision. They met the stopping rule for discovery. Together they still contained 41 confirmed cases in known families. Some matches require stronger or different evidence than the current rules accept. For example, the last two draws included alternate templates for fake affiliate testimonials and marketplace reviews attached to unrelated products.

The final specialist revision marked 37 already reviewed spam occurrences in the first five draws, with zero marks on examples classified uncertain or without affirmative spam evidence. This is replay on material used to develop the checks. A rule only counts when its marked span overlaps the sampled sentence, so a genuine synopsis above a flagged affiliate note does not count as a hit. The default filter remains unchanged. No paid API calls were used.

## Separate audit of retained sentences

The reviewers checked 500 sentences the broad filter passed, across 488 source groups in three reserved frames. They found one advertising link directory and one uncertain sales article. The directory presented copied first-person advertisements from several clearly labeled vendors. We counted it conservatively as commercial spam for corpus selection. The reviewers found no clear word salad in the selected sentences, and confirmed no new recurring subtype on this side of the filter.

The reviewers also recorded 39 ordinary sentence-quality or boilerplate issues and five cases where the selected sentence was coherent and the surrounding context contained unrelated noise. The final specialist replay marked eight retained cases using earlier review-only cues. The eight included an authored legal explainer, ordinary product descriptions and a genuine list of one customer's reviews. None triggered a newly added cue.

## Replay

Use `draw_spam_novelty_audit.py --help` for the frozen frame, reference files and prior-draw inputs. Draws, review decisions and source follow-up are kept in the private `spam-novelty-audit-20261120` audit directory.

The original [pattern inventory](spam-pattern-inventory.md) records the earlier witness set. The source-pattern additions above supplement that inventory.

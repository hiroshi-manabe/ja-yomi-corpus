# Random audits of 500 retained FineWeb2 sentences

The November 20 audit stopped after the fourth draw. The assistant read all 500 selected sentences from that draw with nearby text and checked expanded source text for suspicious passages. None contained clear spam. The audit counted selected spans from demonstrably spun or scraped pages when the source supplied evidence that the selected wording was part of the spam.

| Draw | Confirmed spam sentences | Distinct source rows |
| --- | ---: | ---: |
| 1 | 22 / 500 | 487 |
| 2 | 15 / 500 | 462 |
| 3 | 12 / 500 | 476 |
| 4 | 0 / 500 | 355 |

Each draw was uniform over retained sentence occurrences in its own frame. The four frames used disjoint FineWeb2 row groups. Round 1 used the unused portion of a previously scanned frame and omitted rows already reviewed there. The samples overlap in hosting providers and can share crawled copies of the same publisher.

## Filter changes and retention

The added document patterns use evidence of ebook affiliate campaigns, broken word substitutions, and scraped or stitched listings. Exact copy detection requires at least three distinct long passages from the same previously verified spam page. The local Qwen comparison accepted 15 of 21 known spam pages with a simple label decision, so the final filter used the deterministic rules and a stricter publisher check. There were no paid API calls.

The fourth frame had 8,334 candidate sentences before the added checks. The spam patterns removed 146. The publisher check removed 7,065 more, leaving 1,123 (13.5% of the previous candidates). It admits recognizable Japanese institutional URLs, attributable posts on a few blog platforms, and previously observed publisher scopes. The final draw covered 294 normalized hostnames and included personal posts, fiction, questions and answers, news, institutional materials, technical writing and some sexuality-related passages. Organization domains supplied 247 of the 500 sentences. Publisher categories are rough proxies. Coverage of rare registers and the effect on BCCWJ vocabulary remain unmeasured for this stricter tier.

The zero count describes this draw. Some sentence-boundary defects, including a heading attached to a recipe sentence, and awkward translations remained in the sample. The stricter tier is opt-in.

## Replay

The local audit directory contains the four draws, their verdicts, the pinned source scopes and confirmed spam references. To draw from an existing scan, use the round 16 frame and the saved references:

```sh
python -B scripts/draw_spam_sentence_audit.py "$frame" "$output" \
  --seed 6095616 --audit-patterns --reference "$audit/verified-sources-v3.json" \
  --source-evidence "$audit/source-scopes-v1.json" \
  --exclude-draw "$audit/round-01.json" --exclude-draw "$audit/round-02.json" \
  --exclude-draw "$audit/round-03.json"
```

A new scan can apply the same checks by enabling `--audit-patterns`, passing the same file via `--audit-reference`, and enabling `--source-evidence`. The original outcomes, rule hashes and source revision are recorded with the draw.

## Auditing spam and clear translations together

Enable `--translation-screen` on the draw or scan. Supply the translation scope file recorded in the final draw via `--translation-scopes` when using the source evidence accumulated in this audit. The scope file is tied to the pinned FineWeb2 revision. A scope identifies a verified page or archive of translations, or a verified passage inside a page. The script keeps source offsets so that other sentences on a mixed page remain eligible.

The optional `require_japanese_context` setting strengthens the source check for generic company and association pages and many publisher routes. It accepts signs such as an identifiable Japanese byline, reporting context, or an account grounded in firsthand observation. The setting is a proxy for authorship. It also discards some original Japanese where the page supplies little evidence, including technical and journalistic prose.

Read each target in a uniform draw of 500 retained sentence occurrences. Expand the surrounding source for suspected spam or translated wording and look for corroboration such as an original publication, a translation credit, or overlapping text on a second page. Ordinary Japanese about a foreign topic stays eligible. Keep reviewer decisions in the local audit directory with their draw hashes. After each confirmed miss, update the script or source evidence and check affected sentences on the old draw. Use previously unreviewed pages for the next draw.

Report spam, clear translated text, and recognizable page furniture separately. The assessment is based on manual judgment of the visible text and available source evidence. In particular, fluent uncredited translations can be hard to recognize, and the sources qualifying for this audit already pass a restrictive publisher check.

## Final November 20 run

The first ten draws used the initial instruction to flag clear translations. The final draw applied the updated criterion and accepted ordinary translations, including a public-health report. The final draw used the earlier publisher check, without `require_japanese_context`, and left the separate translation screen off.

The audit checked 5,500 sentences over 11 draws. The final draw contained 500 sentences from 405 previously unreviewed source rows across 341 normalized hostnames. It contained zero confirmed spam sentences. It also contained a routine retailer return policy and one sentence split at a line break in a blog reply. The final frame had 14,823 candidate sentences before the additional spam and publisher checks and 2,312 afterward. That is 15.6% of the candidate frame for this draw.

The local `spam-translation-audit-20261120` directory has the per-draw decisions, `result.json`, and `final-examples.md`. For the final replay, use held-out frame 26, seed 6095641, `--audit-patterns`, and the previous audit's `verified-sources-v3.json` and `source-scopes-v1.json`. No paid API calls were used.

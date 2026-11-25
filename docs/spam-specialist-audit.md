# FineWeb2 spam specialists

The specialist screen checks each of the 41 documented patterns across 12 families. The replay counts a match only when the detector for that specific pattern identifies the witness. All 88 pattern–page examples across 86 pages matched their respective detectors. The 12 curated controls produced zero matches. These are development examples.

The screen also detects later patterns such as scraped marketplace reviews, search snippets pasted into unrelated pages, and generated directories mixing unrelated businesses. Several findings can coexist on one page. Where the evidence is local, such as a damaged quantity or a corroborated regional landing introduction, the detector returns original-text spans. Eight inventory checks supply review cues only. These include potentially literal translation, fluent paraphrased promotion, and some catalog pages with unrelated prose. Ordinary translations stay eligible.

## Precision trials

The first revision caught nine of the 12 misses from the previous classifier's broad setting. After revision, strong specialist checks caught all 12 on replay. These cases were used to develop the checks. Across the previous 5,000-sentence audit, the broad setting with specialists reduced confirmed spam restored from 48 to 33, while the number of restored non-spam sentences went from 4,101 to 4,088.

I screened two additional draws of 500 rejected sentence occurrences and expanded page context for suspicious cases. Each draw came from a new scan of 5,760 pages. The first draw had 429 connected source groups, 32 confirmed spam occurrences, and 18 uncertain cases. The first revision's wider inline-text rule frequently flagged real technical writing, so the second revision requires corroboration such as other malformed wording or a generated route with catalog or search metadata.

The confirmation draw kept hosts from both earlier samples and any identified peers out of the draw. It contained 444 connected source groups across 445 pages, with at most two sampled sentences per group. I fixed the specialist rules and the general classifier's thresholds before reviewing the confirmation draw. The results below are from that draw.

| Setting | Non-spam restored out of 448 | Confirmed spam restored out of 28 | Uncertain restored out of 24 |
| --- | ---: | ---: | ---: |
| Current filter | 0 | 0 | 0 |
| Conservative classifier plus specialists | 42 | 0 | 0 |
| Intermediate classifier plus specialists | 244 | 1 | 3 |
| Broader classifier | 404 | 4 | 9 |
| Broader classifier plus specialists | 404 | 4 | 9 |

The four remaining misses included malformed watch copy, an unrelated beauty advertisement inserted inside a news excerpt, commentary on a film mixed with unrelated text, and a fan headline attached to a different topic. The specialist screen is opt-in. The conservative setting restored 9.4% of non-spam in this draw, leaving 406 non-spam and 28 confirmed spam rejected. The settings tested did not meet the joint stopping criterion.

The two samples cover rejections made after the basic quality gates. They do not estimate the spam rate in the whole corpus. The labels reflect a single review, and unfamiliar copies can cross groups when the template discovery step has no evidence connecting them. No paid API calls were used.

## Replay

Run the inventory replay with `--structural --specialists` to compare each type with its own witnesses. Run a fresh coverage scan with `--spam-specialists` to apply the strong specialist signals alongside the existing checks. The scan records pattern names and removed spans. For an existing draw, `audit_spam_specialists.py` records which patterns overlap each sampled sentence, including weaker review cues.

The local audit directory `spam-specialist-audit-20261120` contains `result.json`, the inventory replay receipt, and both draws with per-sentence decisions. The `confirmation` folder contains the independent second draw and the rule and classifier settings fixed before its review.

# Contextual adjudication of privacy indications

This is a historical study of the earlier preselection screen. The current system makes these judgments at [reading annotation](reading-and-review.md#sensitive-disclosures-at-annotation-time).

An assistant read the Japanese selections, the adjacent fragments, the beginning of the page, and relevant passages elsewhere in the document. It could request more context. Before display, local tokenization masked recognized personal and place names, other proper names, identifiers and precise numbers. Age bands were preserved. The assistant judged the author's or subject's role from the remaining text. No external identity lookup was used.

The review mixed its samples before displaying them. The assistant classified every item before learning which sampling group it came from. The report retains counts only. A clear local disclosure refers to the selected sentence or its immediate context. A separate category records real private information only farther away on the page linked by the selection. A name or private identity that could not reasonably be established remained uncertain.

## Development review

The previous screen used fingerprint `6fbba55738d0ea86419e01a9dbd952d79dcd217465b55d2af3d55a34f6760d11`. The local model was rerun on the retained and topic-enriched draws from the two earlier 512-document trials. Twenty-eight distinct reflagged spans were sampled from its indications. A separate source frame of 512 documents supplied a uniform draw and a further topic-enriched draw.

| Sample | General or ordinary | Public role or fiction | Clear, local | Clear, elsewhere on page | Uncertain |
|---|---:|---:|---:|---:|---:|
| Reflagged by the local model, 28 | 15 | 8 | 1 | 2 | 2 |
| Fresh uniform selections, 32 | 25 | 5 | 1 | 1 | 0 |
| Additional selections on sensitive-topic pages, 12 | 8 | 3 | 0 | 0 | 1 |

General health guidance, accounts of published performances, professional explanations and animal care accounted for some false alarms. The clear cases motivated changes for first-person symptom histories, illness attributed to a relative or online alias, and personally attributed forensic or serious medical reporting. Regression cases cover actual attribution, general guidance, fictional proceedings and veterinary material.

## Held-out review after the repairs

A fourth, disjoint 512-document frame supplied 32 uniformly drawn retained passages. A separate 32 retained passages came from pages with sensitive-topic cues. After the blind reading, the latter group split into 22 flagged and ten unflagged by the local model. None of the 64 showed a clear local disclosure, a clear source-linked disclosure or an unresolved personal-risk indication. The uniform group covered 29 documents. The 22 flags covered just five documents. Much of the apparent medical language in this sample was machine-corrupted prose. The privacy verdict describes attribution to a real individual and does not attest to linguistic quality.

Both versions of the privacy screen retained the same 3,221 body spans from 309 contributing documents in this particular frame. The zero observed disclosures here cannot establish a causal improvement or a corpus-wide error bound.

The first repair used fingerprint `9a911c9242b70f16f65c8b84ea5bbbe28c592b22b1c9c25035b77d2afb2e266d`. A replay of the earlier reviewed frames found a single corresponding source for each of the five implicated patterns. Each of those five pages had contributed body selections before the repair. All five then had zero remaining body selections.

## One passage per document

To check the influence of heavily repeated pages, a separate 1,024-document frame contributed at most one retained sentence per source. Seven distinct documents met the prespecified criteria for a nearby personal reference and a sensitive-topic cue. The assistant read all seven, mixed with 24 other randomly selected documents. Among the seven targeted sources, four were ordinary or general, one concerned a public role or fiction, one had a clear private treatment disclosure, and one had uncertain identifiability in a clinic testimonial. Among the 24 remaining sources, 21 were ordinary or general and three concerned public roles or fiction.

This reading prompted a second repair. The screen now checks personally narrated assisted-reproduction procedures and clinical pages presenting actual patient testimonials. The checks require evidence of a real first-person procedure or testimonial. Generic explanations of clinical procedures and clearly fictional scenes are covered by regression cases.

## Final source-diverse check

The pinned production filter has SHA-256 `7c2557207feda6da8c98bfa9e9460fbe015c2925b543b67fc70306ed91e9b3b4` for `scripts/privacy_context.py`. On replay of the two previously identified pages, it withheld both whole sources. Each would have supplied four body spans before these checks.

The last review drew 1,536 documents in three fresh source frames. The original screen yielded 8,954 eligible body spans across 958 sources and the production filter yielded 8,925 across 956. Seventeen retained sources contained both a personal reference and a sensitive-topic cue in the same three-fragment window. The assistant read one such passage from each of the 17 sources and one randomly selected passage from each of 24 other randomly drawn eligible sources. The two draws were shuffled together before review.

| Retained source sample | General or ordinary | Public role or fiction | Clear, local | Clear, elsewhere on page | Uncertain |
|---|---:|---:|---:|---:|---:|
| All 17 sources meeting the cue | 10 | 2 | 3 | 1 | 1 |
| Random 24 from the remaining 939 sources | 17 | 4 | 1 | 0 | 2 |

Misses included actual patient accounts in clinical Q&A, clinic testimonials and personal treatment diaries. First-person experience and a specific course of care could identify the nature of a disclosure even when the writer used ordinary vocabulary. A persistent byline or the combination of an institution, timeline and patient attributes could connect it to a person. The retained examples also included general prevention and treatment advice, a public professional's work and a fictional narrative.

Use this version for initial private selection. For public release, hold sources with indications of an actual patient's case, question, testimonial or diary for contextual review. Check attribution across the whole source, including aliases, professional roles, the page heading and indirect identification. Omit the source if the review cannot resolve whether the person is private and identifiable. Apply random checks to sources outside that queue too. The final random remainder contained one clear miss and two uncertainties in 24 documents. Checking the 17 cue-matched sources alone would have left at least that one observed miss. The quality and privacy decisions for a passage require separate evidence.

The audit used one assistant and masked names and precise numbers. Pseudonymization helps limit exposure but can obscure evidence of identity or public standing. A single document-diverse draw over a limited number of source blocks gives little precision about a rare event. The corpus's 99.95% reading-accuracy objective measures different errors and has no privacy interpretation. This report and the [aggregate data](privacy-adjudication.json) contain no document-level receipts or private examples.

Following that result, automatic final selection gained a separate source qualification step. Its independent evaluation and coverage costs are recorded in [the source qualification audit](source-qualification.md).

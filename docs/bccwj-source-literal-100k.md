# Were missing BCCWJ words present on the original web pages?

The raw-page totals are shared by the two editions. The retained-sentence totals on this page refer to the historical privacy-screened draw. Use checkout `b42053e888ea036b070c347130f3a1643a449922` to repeat the commands on this page. [Current corrected comparison](selection-privacy-timing.md)

The 100,000 retained sentences lacked eight MeCab word identities that occurred in at least 20 separate BCCWJ excerpts. **Every one of the eight had its written dictionary spelling somewhere on the original 240,000 FineWeb2 pages.** Seven word identities had no literal spelling witness in the retained sentences. The eighth was the proper-name analysis of 共同. Its spelling survived in 77 sentences from 73 pages under other analyses. The sample used 240 fixed source groups in 105 shards and retained sentences from 52,150 pages. [Word-identity comparison](bccwj-vocabulary-gaps-100k.md) · [Source frame and sample counts](retained-100000-frame.json)

| Missing BCCWJ word identity or spelling | BCCWJ excerpts | Original pages containing the literal spelling | Retained sentences containing it |
| --- | ---: | ---: | ---: |
| 容疑, ordinary noun | 39 | 973 | 0 |
| 共同, proper noun | 32 | 4,558 | 77 |
| ｈｔｔｐ | 99 | 5 | 0 |
| ｊｐ, two reference identities | 83 and 26 | 20 | 0 |
| ｙａｈｏｏ | 27 | 12 | 0 |
| ｈｔｍｌ | 26 | 3 | 0 |
| ｃｏｍ | 26 | 61 | 0 |

Of 4,992 word identities found in at least ten BCCWJ excerpts, 32 were missing from the retained sample. For 27, the written spelling occurred only in the original pages. For four, it still occurred in the selected sentences as a substring. One spelling, ｂｌｏｇｓ, was absent from the original pages. Additional ordinary spelling gaps included 退院 (873 original pages), 官房 (350), 白書 (279), and 公判 (104). None appeared literally in the 100,000 selected sentences. These raw matches include occurrences inside longer words and on pages subsequently withheld from public display. The counts alone cannot identify suitable sentences for inclusion. [All counts, gap classifications and fingerprints](bccwj-source-literal-100k.json)

The search counted unnormalized, case-sensitive substrings once per page or sentence, including overlapping terms. It covered 4,966 distinct dictionary spellings associated with 4,992 part-of-speech and proper-name identities. On the whole 240,000-page frame, only ｂｌｏｇｓ and 余儀ない lacked a literal base-form witness. The separate morphological analysis found 余儀ない in the retained sample, illustrating why inflections matter. The source count uses all original material. The retained count follows selection and public display screening, the batch-wide identical-sentence cap, and a seeded draw of 100,000 of 115,377 eligible occurrences. These measurements cannot attribute a loss to an individual step.

## Replay offline

The committed result includes raw-page, selected-page and selected-sentence count vectors for all 4,966 spellings. The spellings are ordered by the locally reproducible BCCWJ lookup. No FineWeb2 text, page identifiers or URLs are in the result. All 4,966 selected-sentence counts were also checked against the numbered sample whose SHA-256 is in the frame receipt. To reproduce the report from the aggregate vectors, use the project's Python environment, MeCab with UTF-8 IPADIC, and the original licensed 2011 core. Existing output files with conflicting content are protected.

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
py="$state/runtime/selection-py311/bin/python"
work="$(mktemp -d)"
"$py" -B scripts/sample_lexical_presence.py prepare \
  --core "$HOME/Software/bccwj/core_SUW.zip" --output "$work/reference.json"
"$py" -B scripts/sample_lexical_presence.py compare \
  --reference "$work/reference.json" --saved-comparison docs/bccwj-source-literal-100k.json \
  --morphology-gaps docs/bccwj-vocabulary-gaps-100k.json --sample-receipt docs/retained-100000-frame.json \
  --output "$work/comparison.json"
cmp "$work/comparison.json" docs/bccwj-source-literal-100k.json
```

For a fresh source replay, the [sample collector](../scripts/sample_retained_100k.py) accepts `--lexical "$work/reference.json" --lexical-output "$work/literals.json"` with the usual arguments for the sample frame. Use `--literal-counts "$work/literals.json"` in place of `--saved-comparison` afterward. The collector inspects each sampled page once. [Counting and comparison code](../scripts/sample_lexical_presence.py)

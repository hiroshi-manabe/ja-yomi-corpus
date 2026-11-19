# Two BCCWJ kanji missing from the first twelve precision shards

Of the 2,171 single kanji present in at least five BCCWJ core samples, 2,169 appeared in the 267,747 precision-selected FineWeb2 sentences from shards 0–11. The two missing characters were **摑** (U+6451) and **鉉** (U+9249). Each crosses the reference threshold at exactly five of 1,980 samples. The web count covers 126,404 contributing documents before final assembly.

| Original glyph | Occurrences | Distinct samples | Weighted occurrences | Register breakdown, occurrences / samples |
|---|---:|---:|---:|---|
| 摑 | 6 | 5 | 5.5 | Books 3/2, magazines 2/2, newspapers 1/1 |
| 鉉 | 5 | 5 | 3.0 | Magazines 1/1, newspapers 3/3, white papers 1/1 |

Sample support is unweighted. Occurrences receive weight 0.5 in newspapers and white papers, and 1 elsewhere.

**摑 is a verb spelling.** Three occurrences have the BCCWJ lemma 掴む, with written base forms 摑む (2) and 摑める (1). Three have the lemma 捕まる and written base form 摑まる. All six short units carry the general-verb label. The same two lemmas have other spellings in this edition. For 掴む, the base forms つかむ and つかめる account for 33 and 9 short units, and 掴む and 掴める for 3 and 1. For 捕まる, the other base forms are 捕まる (17), つかまる (2) and 捉まる (1). These are lexical groupings in BCCWJ. The exact alternative character 掴 (U+63B4) appears in four samples, below the coverage vocabulary’s five-sample minimum, so the twelve stored checkpoints do not measure its web frequency.

**鉉 is part of a given name in all five occurrences.** Four short units have the original spelling 武鉉 and the recorded pronunciation ブゲン. One has 世鉉 and セゲン. All five are annotated as personal given names. The pronunciation field applies to the entire short unit. These data establish exposure to two written names while leaving their preferred pronunciation in a new source to be checked there.

NFC and NFKC preserve 摑 and 掴 as different code points, and both preserve 鉉. Collapsing graphic variants or counting by lemma would hide the distinction between exposure to the written character and exposure to the verb. A zero in this twelve-shard census applies only to the exact character in a selected center.

## Where the characters occur in the original web sample

We compared one predetermined group in each of the 175 FineWeb2 Japanese shards. This gives **175,000 original pages**, 128,167 sentences after the first selection and its per-page limit, and 95,557 after polishing. We checked each saved sentence against the original page. Each table entry counts pages or sentences containing the exact glyph at least once. [Counts, site support and source commitments](reference-glyph-stages.json)

| Glyph | Original pages | After first selection, sentences | After polishing, sentences |
|---|---:|---:|---:|
| 摑 | 9 | 0 | 0 |
| 掴 | 2,288 | 74 | 58 |
| 鉉 | 16 | 1 | 1 |

All nine source pages containing 摑 came from different sites. The 16 pages containing 鉉 came from 13 sites. The one 鉉 sentence still present after polishing is outside the first 42 shards. In the same predetermined groups within those 42 shards, precision retained 15 sentences containing 掴 on 13 sites. Neither 摑 nor 鉉 reached that stage in those groups. The final coverage census checks both rare glyphs across the entire assembled selection.

All nine instances of 摑 had verb endings and occurred in fragments that failed the initial prose checks before the per-page cap. To test whether the spelling itself triggered removal, we changed only 摑 to 掴 on each original page and replayed the same rules. Every fragment boundary and the complete set of eligible spans stayed identical on all nine pages.

Of the 25 original 鉉 occurrences, 19 were in fragments that failed the initial prose checks, four were on pages where all fragments were hidden by the privacy screen, one passed those checks and lost its place at the per-page cap, and one survived. The survivor is part of one of the two exact given-name forms seen in BCCWJ. Replaying the pinned precision policy on its original page retained the occurrence. That replay establishes the policy decision for this page. The final inventory and the craft use are separate coverage questions. [Per-occurrence reasons and paired spelling test](reference-glyph-fates.json) · [Replay implementation](../scripts/reference_glyph_fates.py)

We also recovered the 65 approved web additions from their 63 original pages, checking each whole-page and sentence digest, and the four passages from the pinned external editions. All 69 sentences had zero occurrences of 摑 or 鉉. With this set of additions, any coverage of either glyph comes from the regular FineWeb2 selection. [Reviewed web inputs](reviewed-web-additions.json) · [External editions](external-selection-v4.json)

From the project checkout, use the interpreter and working directory from the production recipe. The program replays all 175 source groups and verifies their first-stage decisions against the completed site comparison. Its output holds aggregate counts and fingerprints. [Comparison program](../scripts/reference_glyph_stages.py) · [Earlier source and site counts](site-concentration-guarded-all-shards.json)

```sh
"$py" -B "$repo/scripts/reference_glyph_stages.py" "$work" --precision-shards 42 \
    --output "$work/reference-glyph-stages.json"
"$py" -B "$repo/scripts/reference_glyph_fates.py" "$work" --workers 4 \
    --output "$work/reference-glyph-fates.json"
```

## Independently attested uses

Sports reporting provides a contemporary example of the original spelling 摑んだ in a complete sentence about a pitcher's opportunity after a transfer. The terminal verb uses literal U+6451. A number of occurrences of 掴 elsewhere would establish coverage of that alternative and still leave the status of 摑 open. [酒井俊作, Number Web, 1 July 2025](https://number.bunshun.jp/articles/-/866255?page=3)

A historical example appears in Mori Ōgai’s story 「蛇」, printed on page 54 of the 1948 second impression of Iwanami Shoten’s 『妄想 : 他3篇』. We checked the sentence 蛇位はわたしだつて摑まへる。 against the National Diet Library’s scanned page. It crosses a printed column boundary and ends with a full stop. Its 14 code points have UTF-8 SHA-256 `28fd898cfe0d0ba67bd880f67df25fb4fd5b650fe0e9c036ccb3c6ae0b16f7f3`. The library’s record marks the item PDM. This provides a source for literary dialogue with the historical spelling if the completed selection is thin. [Printed page, scan leaf 29](https://dl.ndl.go.jp/api/iiif/1134395/R0000029/full/full/0/default.jpg) · [NDL edition metadata](https://dl.ndl.go.jp/api/iiif/1134395/manifest.json) · [Transcription, revision 240049](https://ja.wikisource.org/wiki/Special:PermanentLink/240049)

For 鉉, a Morioka ironworks explains how to forge a kettle handle and supplies the reading つる. A separate Agency for Cultural Affairs record on Nambu iron kettles uses the same noun and reading in its account of how kettles developed from tea cauldrons. The second sentence in the description contains the literal characters `鉉【つる】`. Its 103 code points, including the original annotations and sentence terminator, have UTF-8 SHA-256 `623596d6081977115a9913fe76f398b32f0be7a9a2e4d806566c5dcc4d800511`. The page repeats the description for its two views. This gives one editorial occurrence from the agency. [Ironworks, step 10](https://www.nanbukozan.co.jp/about/) · [文化庁『国指定文化財等データベース』「南部茶の湯釜南部鉄瓶」](https://kunishitei.bunka.go.jp/heritage/detail/313/229)

The agency identifies this text as reusable with attribution. If the completed selection lacks the common-noun use, this sentence is a possible supplement. Credit the agency and record, link the source and disclose any changes to the reading notation. These external examples are recorded here as research references. [Database terms for text](https://kunishitei.bunka.go.jp/top/policy) · [Ministry terms on attribution and edits](https://www.mext.go.jp/b_menu/1351168.htm)

Japan Search’s JSON and RDF/XML exports both reproduce the agency sentence’s 309 UTF-8 bytes exactly. The JSON record was updated on 12 November 2026. The RDF gives 2 September 2024 as the source update or conversion date. Both URLs can change, so a separate standby record preserves the sentence, attribution and checksum as retrieved on 19 November 2026. [Japan Search JSON](https://jpsearch.go.jp/api/item/bunka-209210) · [Japan Search RDF/XML](https://jpsearch.go.jp/data/bunka-209210.rdf) · [RDF date definition](https://jpsearch.go.jp/static/developer/property_access-source/) · [Text-only standby](nambu-kettle-handle-standby.json)

## Reproducing the counts offline

Use the licensed 2011 core table and the first twelve existing precision coverage checkpoints. The [core table and archive hashes](reproduce-selection.md) and the [shard commitments, policy and original coverage plan](local-allocation-tax-first12.json) identify the inputs.

1. Group the 25-column `core_SUW.txt` by register and sample. Reconstruct original text from columns 3–4 and 24 (one-based), preserving one copy of each original span. Count occurrences and samples per character. The [reference counter](../scripts/coverage_final.py) uses these same surfaces. For the short-unit checks, compare written surface (23) with original surface (24), and tabulate lemma (13), part of speech (17), written base (22) and surface pronunciation (25). The two surface fields agree on every counted target unit.
2. For each shard 0–11, verify the local Q5 manifest summary against its completed receipt. Read the matching [coverage checkpoint](../scripts/coverage_final.py) under plan `90d22e9c7ded437c8d4df106251b8be2eb7c2ac060858199133dfda968ef647e` and verify its statistics checksum and shard binding. Sum the `kanji/` occurrence counters and compare them with the reconstructed five-sample reference vocabulary. The ordered shard logical-hash commitment is `a2ffb180526a584cd97654e738a7bf72ca8c26c5cb38203f0be91fb8f8f75bc7`.

# Historical consecutive-passage experiment

One experimental profile selects sentences from a passage containing at least two consecutive sentences ending in 。. Retaining every eligible fragment from a document with one qualifying passage let unrelated material from elsewhere on the page back in. The percentage retained in this pilot measures eligibility. The eventual corpus can draw a much smaller share after checking topic and spelling coverage.

This page records an early comparison. The current [passage comparison and contextual audit](passage-comparison.md) also tests unpunctuated writing and measures the additional effect of a geographic match. The [selection goal](sentence-selection-goal.md) sets the quality and coverage criteria. For the geographic substitution experiment, search the corpus for an otherwise matching passage with a different place in the same position.

## What qualifies

Start with the [strict fragment rules](strict-web-selection.md) and the original source order. A pair can occur on the same line or across a single ordinary newline. A blank line, heading or rejected fragment breaks the sequence. A closing quotation mark attached to a sentence can follow its 。. Broken quotes, detached grammatical endings and a sentence split inside a quoted title do not establish a run. The selector preserves source text and indices.

Keep the sentences in the run, plus at most one complete question or exclamation immediately touching either end. This admits ordinary dialogue while keeping page navigation or unrelated text outside the passage. The document-only comparison uses the more literal rule: once a pair of adjacent strict-eligible fragments ending in 。 occurs, the document contributes all of its strict-eligible fragments.

## Place names and templates

Look for Japanese place names anywhere in each fragment. The local inventory uses the 47 prefectures and municipal and ward labels derived from the Geospatial Information Authority of Japan. Context limits ambiguous bare names. Foreign names, smaller local features and bare names outside the inventory are gaps. This historical trial marked a place match for investigation. It tested filtering on cues such as a locality-specific service pitch or otherwise identical wording with three distinct place names on three distinct pages of the same host. A firsthand repair story set in 所沢市 or local election coverage remains eligible on geographic grounds. [Name inventory and provenance](../scripts/jp_municipalities.txt) · [Official source](https://maps.gsi.go.jp/js/muni.js) · [GSI reuse terms](https://www.gsi.go.jp/kikakuchousei/kikakuchousei40182.html)

A place name can also indicate a problem with the page as a whole. The trial found pages alternating ordinary-looking stops with lists of cities and search terms. The page test looks for at least twelve distinct prefectures across at least three list-like lines. Each such line must contain two prefectures, three separators, and at most 30% hiragana, and must lack a recognized sentence-final predicate. These lines must account for at least one quarter of nonempty lines and one third of nonwhitespace-trimmed line lengths combined. This rule is independent of subject. Article paragraphs remain eligible when an unrelated navigation list fails those thresholds.

## Measuring what disappears

For each single kanji, overlapping kanji pair and exact katakana run, compare the number of distinct source documents before and after passage selection. Separately inspect forms present in at least five baseline documents, including terms losing most of their sources. Compare with 20 uniform draws of the same size from the strict baseline. A separate replay checks the eventual BCCWJ draw too. A missing run such as セックス is different from whether the substring occurs inside a word such as ユニセックス.

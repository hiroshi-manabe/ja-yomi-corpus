# Readings for Japanese web notation

The project selects whole sentences, stores readings on morpheme spans and lets reviewers edit ruby on individual characters or groups. These decisions can differ. A sentence can be valuable Japanese even when its final emoji needs no ruby. Under the proposed inflection merge, `持ち上げます` is one unit with the reading `モチアゲマス`. The editor offers readings on 持 and 上, with the intervening kana visible. [Inflection merges](reading-and-review.md#segmentation-before-api-review)

## Faces, laughter and parentheses

These examples describe the private reference project. Use them as paired benchmark cases when settling the new conventions.

| Source form | Reference behavior | Question for the benchmark |
| --- | --- | --- |
| `（●＾o＾●）`, `（ノ∀｀）`, `^ ^` | A whole token identified as a symbolic kaomoji gets the stored reading label `カオモジ` (displayed as `かおもじ`). A face can contain a kana character, a Latin letter or an internal space. Fragmented or unrecognized faces remain reviewable. | Can the editor preserve the whole face, including its space? Should the category be stored separately from any spoken reading? |
| `（笑）`, `(泣)`, `（涙）`, `（汗）`, `（苦笑）` | The lexical content gets わらい, なき, なみだ, あせ or にがわらい. Both styles of brackets stay outside the ruby, even if the tokenizer classified the whole expression as a face. | Can a reviewer correct the inner word without selecting a bracket? |
| `w`, `ｗ`, `ww` | Standalone lowercase laughter defaults to no ruby and bypasses the reading API. Uppercase `W`, `W杯`, `W主演`, `Wii` and `WiFi` retain their lexical treatment. | Does the detector use context and token boundaries when a lowercase run adjoins Japanese, a unit or a URL? |
| `（株）`, `（有）`, `（社）`, `（財）`, parenthesized weekdays | The reference uses short readings for abbreviations, e.g. かぶ and しゃ. Dates can call for `（月）` as げつ or `（日）` as にち. A standalone 月 or 日 needs its own context. | Can the same glyph receive different candidates in a company name, a calendar and ordinary prose? |

The tests exercise these distinctions with both bracket widths and with spaces inside faces. [Face and laughter rules](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/docs/WORKING_PIPELINE.md#L903-L928) · [Kaomoji test cases](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_yomi_pipeline.py#L1086-L1193) · [Abbreviations and weekdays](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/docs/WORKING_PIPELINE.md#L220-L232)

## Kana, symbols and meaningful letters

| Source form | Reference behavior worth testing |
| --- | --- |
| `な〜`, `う～ん`, `5～8`, `う～み` | In an expressive kana token, an attached wave mark can lengthen the vowel. An isolated mark, a range and an established name need distinct treatment. A name can have its own dictionary reading. |
| `。`, `！`, an isolated emoji | A punctuation- or emoji-only unit can stay in the corpus. The reference can store `。 → 。` and `～ → ～`. Rendering either as plain text does not require an invented spoken reading. |
| `ラ・カンパネラ`, `M&A`, `COVID-19` | The middle dot, including its halfwidth form, can separate ruby spans. Other punctuation belongs to the established name. Independent component guesses may conflict with the whole reading and need review. |
| `A`, `Ａ`, `t`, `ＴＶ`, `JR`, `Tシャツ` | A single uppercase letter gets its Japanese letter name in the reference. Lowercase units and established multiletter forms have their own readings. In mixed writing, the kana following a Latin target can stay outside the ruby. |
| `α波`, `μm` | A Greek letter or mixed-script unit can carry a reading such as あるふぁー or まいくろめーとる. Greek-script presence alone is a poor reason to drop a Japanese sentence. |
| `日々`, `𠮟られる`, kanji with a variation selector | Include the iteration mark when resolving 日々. Recognize kanji beyond the Basic Multilingual Plane, keep a variation selector with its base character, and leave visible kana endings available as alignment anchors. |

Changes to character width, kana, punctuation and variation selectors can affect the alignment between a reading and the original text. [Waves and punctuation-bearing names](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/docs/WORKING_PIPELINE.md#L220-L236) · [Stored punctuation convention](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/docs/WORKING_PIPELINE.md#L303-L317) · [Letter names and units](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_yomi_pipeline.py#L115-L134) · [Greek letters](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_yomi_final_review.py#L2144-L2166) · [Iteration marks](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_yomi_llm_readings.py#L568-L582) · [Supplementary kanji and Latin ruby](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_yomi_final_review.py#L2947-L2973) · [Variation selectors](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_yomi_pipeline.py#L162-L178)

## Open representation decision

The new corpus requires no displayed ruby for a standalone number. The representation for nonlexical symbols is open. The benchmark editor should distinguish an intentional no-ruby decision from an unresolved reading. Record the original spelling and span in both cases. Evaluate whether a category such as “symbolic face” belongs in a separate field, whether plain kana can be represented by reference to its surface, and whether an export needs a literal symbol in the reading field. An empty reading, a literal copy and a class label should never silently become interchangeable in scoring.

## Sentence selection and boundaries

Review pairs of examples with the same character serving different functions. Incidental English navigation can be filtered out during target selection. A useful Japanese sentence about USB, a unit of measure or an English-language title is eligible. The strict web selection rules drop a standalone punctuation-only fragment. Symbols and faces inside retained prose keep their original form. [Strict web selection](strict-web-selection.md) The reference retired its broad scope classifiers after false positives consumed reviewer time. Test the new classifier on a random sample of the candidates it would filter out as well as on known difficult examples. [Reference experience with automatic selection](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/docs/SCOPE_TRIAGE_REMOVAL_PLAN.md#L12-L30)

Protect punctuation inside a recognized face when finding sentence boundaries. The reference flagged a halfwidth stop `｡` outside such a face and a period ending Japanese prose as possible evidence of a malformed unit. Numbered lists and repeated-dot ellipses were exceptions. It also treated lookalike radical characters such as `⻑` as grounds for a reversible Skip. In the new corpus, use these cases to test the splitter and scope rules before freezing sentence IDs. Count how often a flag catches a real defect and how often it would discard valid Japanese. [Boundary cases](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/docs/WORKING_PIPELINE.md#L3366-L3372) · [Radical lookalikes](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/docs/WORKING_PIPELINE.md#L482-L488)

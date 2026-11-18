# Numerals, ruby and local repairs

## Confirmed display decisions

| In context | What the reader sees | What the reviewer can do |
| --- | --- | --- |
| A plain number such as `123` | The original digits, with no ruby. | Confirm that leaving the number unannotated is intentional. |
| `1人` meaning one person | Ruby `ひとり` over the entire `1人`, including the digit. | Select or correct the reading on the whole expression. |
| A nonlexical sequence of kanji numerals such as the project's `十二三` example | Preserve the sequence without adding ruby by default. | Use the surrounding text to identify lexical exceptions. |
| `七五三` denoting the celebration | Show the lexical reading `しちごさん`. | Select the reading appropriate to this occurrence. Use the ordinary alignment policy to determine its ruby bases. |

These decisions describe the visible annotation. A bare number may have several perfectly ordinary spoken readings. The corpus does not ask the reviewer to supply one for every occurrence. The `1人` decision covers lexicalized expressions whose reading belongs to the combination. The scope of any broader digit-plus-counter rule is open.

The reference recognizes digit-style strings such as `二〇〇二` and `二○二六`. Its numeric-run test puts unit-bearing strings such as `十三` and `二十五` on its ordinary lexical path. The new project's `十二三` example therefore warrants its own test. Include `十三` in ordinary prose, a sequence written to enumerate digits, the name `一二三` read `ひふみ`, and the celebration `七五三` as contrasts. A character-class rule alone cannot establish the use in context. [Reference numeral tests](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_numeric_surfaces.py#L23-L58) · [Reference dictionary-candidate fixture](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_yomi_final_review.py#L874-L907)

## Cases to settle on the benchmark

The examples below come from the reference and identify choices to evaluate for this project. Only the display decisions above are settled.

| Family | Cases and question |
| --- | --- |
| Dates and durations | Contrast `1日` in a date and in a duration. The reference offers `ついたち`, `いちにち`, and `いっぴ`. For `3日間`, check whether `3日` carries the lexical reading and how the remaining `間` attaches. |
| Native counts and lexical compounds | Test `2人`, `1つ`, `3つ目`, `3つ星`, and full-width variants. The reference stores `1つ` as one reading unit and projects ruby onto the digit, leaving the kana suffix visible. In `3つ星`, both the first component's reading and the voicing of `星` matter. |
| Productive counters and units | Compare `3階`, `30分`, and `5kg`. If only the counter takes ruby, evaluate its contextual voicing. Track common shortened and formal readings of measurement abbreviations as alternatives. |
| Formatting and notation | Compare `2,035.28`, `＋１，０００．５`, malformed `2,03`, a range, and a trailing percentage or currency mark. Preserve punctuation and original character width. Decide which characters share an annotation span. |
| Numeral-like characters and words | Compare circled `①`, Roman numeral `Ⅲ`, letters `III`, the name `聖飢魔Ⅱ`, a zero in `二○二六`, and a placeholder `○○`. The same-looking mark can play different roles. |

The reference covers additional dates and people counters, short and long measurement readings, and separate displays for fused and compositional units. Its final split for `1日` can even depend on the accepted reading. These are test material for the new design. [Compound inventory](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/src/yomi_corpus/yomi/numeric_compounds.py#L46-L84) · [Ruby projections](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_yomi_final_review.py#L2924-L2944) · [Date finalization](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_numeric_compounds.py#L230-L252) · [Formatted numbers and circled numerals](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_numeric_surfaces.py#L9-L21)

## Rejection and repair at a numeric boundary

1. Suppose a model returns separate spans for `1` and `人`, with ruby `にん` on 人. The reviewer long-presses 人 to cancel that reading. The release of the long press must not also cycle to the next reading.
2. The immediately adjacent `1` becomes selectable. A tap on it extends the repair to `1人`. An untouched numeral on the other side stays outside the repair. The reviewer can change the selection before submission.
3. Submit the selected original range together with sentence context. A repair can propose `1人 → ヒトリ` and resegment within that range. Accept the result only if its pieces reproduce the exact selected source in order. A reviewer can confirm the proposal, edit it, or leave it unresolved.
4. Exercise the mirror case with the selected numeric token on the right and a kana bridge between two rejected spans. Selecting the same adjacent pieces in a different order must yield the same repair range. A deliberate decision to suppress ruby must not enqueue a repair.

Keep original source offsets independent of the clickable ruby. They let a reviewer start at one kanji, explicitly grow the range, and correct a boundary without changing ordinary per-kanji editing. The reference also tests joining `2` to `nd` to repair `2nd` as `セカンド`. [Reference gesture](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/web/review/app.js#L5711-L5740) · [Adjacent repair spans](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/docs/WORKING_PIPELINE.md#L3115-L3133) · [End-to-end repair fixture](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_yomi_final_review.py#L4467-L4495)

## Open storage convention

The reference serializes plain digits with an empty reading and many symbols with the original or normalized symbol repeated in the reading field. The project will evaluate an explicit representation for three independent decisions.

- **Reading** records the lexical kana, if supplied.
- **Ruby** records which original characters receive ruby, including an intentional decision to show none.
- **Review** records whether the reading or boundary is unresolved, accepted, or awaiting repair.

Before adopting an encoding, round-trip `123`, `1人`, punctuation, the kana-only `ます`, and a rejected reading through the editor and export. A consumer must be able to recover the exact original text and distinguish deliberate no-ruby from missing work. Keep this choice open until it also accounts for kaomoji and laughter markers. [Reference structural rules](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/docs/WORKING_PIPELINE.md#L2886-L2910)

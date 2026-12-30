# Reading annotation and review

The [corpus reader and review app design](corpus-review-app.md) specifies the generated HTML, review queues, editor, search and issue submission.

## Initial annotation workflow

1. **Sudachi B** proposes the initial source boundaries.
2. **Deterministic postprocessing** applies the inflection, numeric, punctuation and kaomoji rules to the source spans.
3. **API boundary correction** reviews those spans in context and returns joins or splits over the original text. When the boundary view contains a masking candidate symbol, the initial check and correction recheck remind Sol to flag splits within a masked word and preserve standalone marks.
4. **Masking intake** sends Sol individual corrected units that contain both a masking candidate symbol and a letter or number. Standalone symbols, kaomoji, and units handled by the kanji-numeral rules bypass it. Cache each verdict by width-normalized unit using the shared API cache. A clear masking verdict skips the sentence and preserves its original text. The reading receipt records decisions under `masking`.
5. **Reading assignment** prefills verified name readings on matching units and sends the remaining targets to the reading API. Readings use standard katakana spelling, and ruby spans must fit inside their assigned unit.
6. **Rendaku and targeted reading review** apply accepted rendaku decisions, then use Sol to resolve flagged readings in context or to look up specific evidence on the web.
7. **Late katakana segmentation** asks Sol about draft units of at least six katakana characters that lack an exact or width-normalized Sudachi entry. It sees the full sentence and returns `KEEP` or literal pieces. The prompt favors clear component boundaries even in common compounds and preserves single terms with a conventional meaning. A split must reconstruct the marked source exactly and preserve its kana reading. Unknown pieces go through ordinary dictionary candidate review. The decisions and API usage are recorded in `06-katakana-boundary.json`.
8. **API final review** checks boundaries, readings, and their attachment to the original text together. Surface any uncertain or inconsistent spans for review.
9. **Sampled human review** checks a subset of the results, including cases flagged by the API and a sample of automatically accepted units to estimate missed errors.

Retain the initial and revised spans, decisions and model versions so errors can be traced to the stage where they entered. The local preparation command implements the first two stages. The API and human stages describe the intended workflow.

The [local tuning pass](#replaying-and-tuning-local-analysis) uses short N-grams from the reviewed corpus. The full statistical decoder and dictionary-join trials remain available for research.

## Sensitive disclosures at annotation time

The frozen selection is a private set of candidates awaiting annotation. At annotation intake, check each complete source for literal terms such as `少年院`, `警察`, `容疑`, `逮捕`, `前科`, `送検`, and `服役`. For a matching source, Sol receives the whole document with each selected sentence marked. Every selected sentence in that document is judged individually, including those without an apparent name.

The model returns `EXCLUDE` when the source identifies a private person and the marked sentence discloses that person's arrest, conviction, criminal record, or juvenile detention. A recognizable incident alone leaves the verdict at `KEEP`. One `EXCLUDE` removes that sentence. Two or more remove all selected sentences from the document, including when the verdicts came from separate API batches. The keyword gate found 100 matches across the 4,791 source documents behind the 100,000-sentence sample. The stricter identity prompt retained 43 of 61 previous exclusions in a limited recheck. [Intake prompt and gate](../scripts/yomi_privacy_intake.py)

```sh
umask 077
python scripts/yomi_annotation_pipeline.py source-sentences.json source-documents.json receipts --screen-privacy
```

With `--screen-privacy`, supply new selected rows with `number` and `text`, and complete source documents with verified sentence offsets. The command records `00-privacy.json` with counts and API usage. A confirmed exclusion leaves the sentence number and status in annotation receipts. Its source text and URL are unavailable to the subsequent full-document lookup for that page. Annotation Skip retains the original sentence and reason. [Annotation decision handler](../scripts/annotation_privacy.py) remains available for applying separately supplied decisions and human overrides.

### Document content screening

Before alphabet intake and reading annotation, Sol checks the selected, privacy-cleared sentences of each document together. For a windowed draw, this is the selected window. The model receives one decision target per document, and requests can group up to five independent documents. Original page text outside the selected sentences stays outside this request.

Judge the excerpt in context. An isolated keyword, slang term, or genre label is insufficient evidence for exclusion.

The check excludes a document for clear sexual depictions involving minors or actionable instructions for serious physical harm, such as making weapons or producing dangerous agents. Adult sexual content, unclear ages, ordinary mentions of minors, and non-actionable reporting remain eligible. [Intake prompt](../scripts/yomi_content_intake.py)

Sol returns just `KEEP` for eligible documents. For each exclusion, the local `00-content.json` receipt stores the document number, screened sentence IDs, label and a brief Japanese explanation (`reason_ja`, up to 80 characters), alongside the aggregate counts and API usage. The reason, excluded text and URL stay out of later annotation stages and Pages exports.

Run `python3 scripts/inspect_yomi_screening.py 1811 --receipts-only` to see the original decisions and any separately saved `00-content-recheck.json` for a displayed document. Omit `--receipts-only` to include the selected sentences. Older receipts may contain only the counts.

### Automatic annotation skips

Assess whether a sentence is suitable for reading annotation separately from its segmentation. An annotation skip keeps the original sentence and a reason. The first candidates for automatic skips are:

- **Foreign text embedded in Japanese.** Skip a sentence containing a flagged Latin-script sequence when a typical Japanese speaker cannot confidently give it a natural reading in context. Familiar words used in Japanese and explicit kana glosses can qualify. Everyday expressions such as `それはOKです` and `B to B` remain eligible.
- **A clear defect in the source text.** Skip a confirmed grammar error when it prevents reliable segmentation or reading. Also skip an obvious same-reading kanji conversion error when the written word denotes an unrelated action, entity, or concept and the intended replacement is clear, such as `吸われました → 座れました` in a restaurant review. Allow closely related kanji choices even when another spelling is more conventional or precise. Allow dialect, conversational omission, and grammatical errors that leave the boundaries and readings clear.

For a pilot, test local evidence for foreign spans and use sentence context for ambiguous script use and grammar. Validate each reason against examples that should remain eligible before letting it trigger an automatic skip.

A 16-sentence GPT-6.2 Sol pilot asked whether every Latin- or Greek-script expression was conventionally used in Japanese in that context. It kept standard abbreviations, mixed-script terms, established service names and notation, including `B to B`, `YouTube` and `μm`. It referred a whole sentence to annotation Skip when any expression had a clearly foreign or opaque use, even if the sentence also contained an established abbreviation. With the refined instruction, nine cases were eligible and seven were skip candidates. The first prompt needed review for `St’Peter` and treated a password example as integrated. The refined prompt required positive evidence of conventional Japanese use for names and distinguished standard notation from literal strings. These hand-picked cases helped tune the prompt. They give no estimate of the skip rate in the corpus. The English prompt now returns `INTEGRATED`, `NOT_INTEGRATED`, or `REVIEW` and gives reasons in English, preserving quoted source expressions. The English response format produced the same 16 decisions.

In the first 100 prepared sentences, nine contained Latin or Greek letters and four were acceptable annotation skips under the English intake prompt. A niche service name such as `Lobi` or a Latin-script word in a recurring event title such as `臨床内分泌代謝Update` can be skipped even when the spelling has an official Japanese reading or documented local use. Retaining these names is optional for this corpus. Common abbreviations and standard units such as `OJT`, `LCC`, and `km` stayed eligible.

The [alphabet intake command](../scripts/yomi_alphabet_intake.py) applies the alphabet check to expressions containing at least four consecutive Latin letters or a model-number pattern after width folding. Model-number patterns start with a Latin letter and contain at least two Latin letters and one digit, with at least four letters and digits in total. Embedded hyphens are allowed, as in `SB-80DX`. The API can keep a conventional use or skip a product-specific identifier. Digits, punctuation, spaces and other scripts break the run. Short expressions such as `Ｎo.145N`, `XD` and `B to B` pass locally. It checks a case-sensitive catalogue of SI units and prefixes, along with common non-SI and information units. It folds width for local matching and accepts familiar unit symbols and recognizable measurement notation, including quantities and compound units. A sentence whose alphabetic expressions are all exempt needs no API call. For mixed sentences, the prompt receives the whole sentence for context and a list of only the expressions that need judgment. [BIPM SI Brochure](https://www.bipm.org/en/si-brochure-9) · [NIST conversion tables](https://www.nist.gov/pml/special-publication-811/nist-guide-si-appendix-b-conversion-factors/nist-guide-si-appendix-b8) · [IEC information units](https://webstore.iec.ch/en/publication/87379)

Reading preparation gives standalone Latin letters their standard Japanese letter names, such as `M（エム）`. It also gives common case-sensitive quantity symbols their conventional readings, such as `5t` with `トン` and `10 m` with `メートル`. The original spacing and width are preserved and the digits stay without ruby. These readings are part of the comparison baseline. The API still receives the targets and can propose a contextual reading. If it returns no usable reading, the local default is available with the review flag retained.

Single-character organization abbreviations, era names, selected unit symbols and `〼` receive local readings without an API request. Each glyph keeps its own span, including `いただき｜〼（マス）`. The review app offers both カブ (default) and カブシキガイシャ for `㈱` and `㊑`. The full sign `㍿` reads カブシキガイシャ. Parenthesized and circled weekday symbols receive weekday readings only after a date, as in `4/3㊐` or `３日㈰`. This leaves brand spellings such as `木造DE㊍RU` alone.

```sh
umask 077
python scripts/yomi_alphabet_intake.py sentences.txt local-alphabet-intake.json
```

Replaying the first 100 sentences sent seven of the nine originally screened sentences to the API. The two sentences containing only `ｍ` or `km` passed the local check. In the focused request, `Update` moved from `NOT_INTEGRATED` to `REVIEW`.

Both `NOT_INTEGRATED` and `REVIEW` set the alphabet intake receipt's `skip` field to true. `INTEGRATED` and local exemptions clear this check. The readability prompt uses a fresh verdict store at `local-data/cache/alphabet-readability-decisions.sqlite3`. Ordinary keys fold width and repeated whitespace and preserve letter case. When the sentence contains a reading cue such as a kana gloss or a naming explanation, the key uses a digest of the expression and sentence so the contextual verdict stays independent of the bare spelling. `Lobi` retains its curated `INTEGRATED` entry. The receipt identifies contextual cache judgments, and `--cache` selects a separate expression database.

### Shared API query cache

API clients use `scripts/yomi_api_cache.py` to reuse validated responses to exact requests. Keys hash the endpoint and canonical request body. The local SQLite cache compresses responses and evicts least recently used rows to keep the database within 64 MiB. It stores response data and the digest, and usage reported by the pilots counts only new API calls. The durable alphabet decisions use a separate database and survive eviction from this cache.

## Morphemes and ruby

Store accepted readings and ruby readings in katakana. Convert ruby to hiragana for display. Meaningful Latin text can carry ruby, as in Ａ（えー）子（こ）. When a checked source reading conflicts with the written kana, preserve the written surface and store the corrected reading separately from the original source evidence.

Keep `ゐ`, `ヰ`, `ゑ` and `ヱ` in the source. Use `イ` for the first pair and `エ` for the second in readings and when aligning visible kana. For example, `よゐこ` has the reading `ヨイコ` and needs no ruby. In `波多ゑ` with the reading `ハタエ`, only `波多` receives ruby (`ハタ`). This convention leaves `を` and `ヲ` unchanged.

Store an ordered sequence of morpheme-sized spans tied to the original sentence. Use Sudachi B units as the starting granularity and apply the [inflection merges](#segmentation-before-api-review) before asking the API to review the boundaries. A reviewer may join or split units to express a lexical reading. Equivalent boundaries can coexist when the reading and its attachment to the source agree. Record the tokenizer, dictionary edition and later edits so that an annotation can be reproduced. [BCCWJ alignment and benchmark](bccwj-and-benchmark.md)

For `持ち上げます`, the merge gives one unit with the reading `モチアゲマス`. The editor renders **持（も）ち上（あ）げます**. The readings on 持 and 上 are independently selectable. Changing either updates the complete unit reading and preserves the visible source kana. The text stays selectable even where no ruby is drawn. Intentional absence of ruby, a missing annotation, and a rejection awaiting repair are distinct review outcomes. The encoding of unannotated digits and symbols is still open. [Numbers and repair](numbers-and-repair.md) · [Web notation](web-notation.md)

Use source offsets for the morpheme, the ruby base and any proposed replacement. Store offsets in one explicit unit, preferably Unicode code points, and translate them at the browser boundary. Token surfaces must join back to the exact source. Preserve width variants, spaces, tabs and variation selectors. A selector belongs to the preceding character for display and hit testing. Use the same lookup and ruby rules for full-width and half-width variants. Preserve the original surface and code-point offsets in all exported records. Treat Roman numeral symbols such as Ⅰ as their own written forms. Include supplementary characters such as 𠮟 and 𩸽 in selection and editing tests. [Reference source handling](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/docs/SOURCE_SURFACE_MIGRATION.md#L5-L43) · [Reference Unicode cases](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_furigana.py#L30-L57)

### Reading targets and visible kana

Treat the following parenthesized markers as single units before boundary review. Keep the source parentheses, including mixed widths, and put ruby over the inner characters only. The first reading is assigned locally. The marker stays visible and unnumbered in reading requests.

| Markers | Readings in the same order |
|---|---|
| （笑） （泣） （汗） （涙） （爆笑） （苦笑） | ワライ, ナキ, アセ, ナミダ, バクショウ, ニガワライ |
| （株） （有） （代） （資） | カブ, ユウ, ダイ, シ |

Reviewers can also select クショウ for `（苦笑）` and カブシキガイシャ for `（株）`. The abbreviated forms share their defaults with ㈱, ㈲, ㈹ and ㈾. Other parenthesized text follows the usual rules.

In the reviewer, `∅` is a selectable, deliberate omission for digit-by-digit kanji sequences and standalone lowercase `w` or `ｗ` units. Laughter defaults to omission at the end of a remark, between Japanese phrases (including before a space or an opening quote), in parenthesized asides, and for a leading full-width ｗ before Japanese text. Numeric units, variables and keyboard labels keep their ordinary handling. API readings of わら or わらい (including repeated forms) on lowercase w runs become explicit omissions, even in detailed review. Manual choices remain authoritative. An ordinary letter defaults to its letter reading. Long press shows `―` and requests detailed review even when no ruby was present before. Confirmed omissions display the unchanged source without ruby.

| Unit | Reading policy |
|---|---|
| Contains a kanji, a Latin letter, or a Greek letter | Assign a reading to the full unit, including mixed spellings such as `関ジャニ∞`, `A子`, and `μm`. Use context to decide how a symbol in the unit contributes to the reading. |
| Kana-only | Derive the reading by converting the written kana to katakana after the length-mark normalization below. No API assignment or ruby is needed. For example, `ます` yields `マス` and `こんにちは` yields `コンニチハ`. |
| Arabic numerals mixed with letters or Japanese text | Assign a reading to the whole unit, including each written number. For example, `たこたこ２` can receive `タコタコツー`, with ruby on `２`. Keep a review flag when the proposed reading cannot account for a written number. |
| Digits, punctuation, emoji, whitespace, or other units with no reading target | Leave them without an assigned reading by default. Preserve the established exceptions for numeric expressions and recognized kaomoji. |

Existing [numeric rules](numbers-and-repair.md) still apply, including the intentional omission for digit-by-digit kanji sequences used as numbers. For a unit containing both a reading target and kana, the katakana reading must contain all visible kana runs in order after normalization. Each uninterrupted visible run stays contiguous in the reading. For example, `取扱い` must retain `イ`, and `関ジャニ∞` must retain `ジャニ`. For kana anchors, `ケ` and `ヶ` can match `ケ` or `ガ`, with the established `カ` treatment for counters. A visible small `ッ` can also match `ツ`. Allow other departures only for an explicit exception tied to the written form and context, such as the place name written `八ッ場` or `八ツ場`. The stored reading follows this orthographic convention. A dictionary can supply alternative pronunciations for investigation.

Greek letters can carry ruby directly. For a kanji-containing unit that starts with a single Latin letter, its standard reading can resolve an otherwise ambiguous ruby split when exactly one alignment matches. For example, `Ｂ型（ビーガタ）` becomes `Ｂ（ビー）｜型（ガタ）`.

Normalize a run of `ー`, its halfwidth equivalent `ｰ`, or wave marks `〜` and `～` to one `ー` when it marks vowel length or is a standalone stretch. Recognize the source wave marks before folding character width. Use the normalized view during processing and retain a mapping back to the source offsets. Restore the exact original spelling in the result. Both `う〜ん` and `う〜〜〜ん` have the derived reading `ウーン`. Standalone stretches such as `ーーー` and `〜〜〜` contribute one `ー` in the normalized reading stream and carry no ruby. A range marker such as the one in `5〜6` has its own numeric role.

Treat unexpected symbols inside kana as a review or boundary issue. A symbol can stay in the source when its role is clear, as with the middle dot in `サントメ・プリンシペ` or the length marker in `う〜ん`. The reading uses katakana and its approved length mark. A structural separator can sit in its own source unit. Annotation keeps the 62 katakana spellings in the [middle-dot word list](../lexicon/sudachi-middle-dot-words.txt), including `カフェ・オ・レ` and `ア・ラ・カルト`, as single units. Their derived readings omit the dots. `パ・リーグ`, `セ・リーグ`, and names such as `サントメ・プリンシペ` still split at their dots. [Dictionary discrepancies and exception candidates](web-notation.md#dictionary-check-against-the-reading-policy)

## Segmentation before API review

Keep the kana greetings `ひさしぶり`, `ありがとう`, and `おつかれ` together with a trailing stretch when the full expression falls on existing unit boundaries. For example, `ひさしぶりーーー` is one unit with the derived reading `ヒサシブリー`. The original marks stay in the text.

Keep the original Sudachi B boundaries, the initial boundaries after the merge pass, and any accepted API or human corrections. The merge pass uses Sudachi's part-of-speech and conjugation information to attach inflectional endings to the verb they belong to. This distinguishes `行かない` from the independent predicate in `お金｜が｜ない`. Keep the copula separate from the preceding noun in `日本人｜です`, `日本人｜でした`, and `日本人｜だった`. Attach `ませんでした` to the verb as part of the polite negative past.

| Sudachi B or initial boundaries | Unit sent for review |
|---|---|
| `行っ｜て` | `行って` |
| `行っ｜た` | `行った` |
| `行か｜ない` | `行かない` |
| `行か｜ぬ`, `行か｜ず`, `偽ら｜ざる` | `行かぬ`, `行かず`, `偽らざる` |
| `行け｜ば` | `行けば` |
| `行き｜ます` | `行きます` |
| `行き｜まし｜た` | `行きました` |
| `行き｜ませ｜ん｜でし｜た` | `行きませんでした` |
| `居｜られ｜ませ｜ん` | `居られません` |
| `つけ｜られ｜ない` | `つけられない` |
| `日本人｜です` | `日本人｜です` |
| `日本人｜だっ｜た` | `日本人｜だった` |
| `切っ｜て｜て` with auxiliary `てる` | `切ってて` |
| `走ら｜せ｜ない`, `食べ｜させ｜られ｜まし｜た` | `走らせない`, `食べさせられました` |
| `切っ｜てく` | `切ってく` |
| `切っ｜とい｜た` | `切っといた` |
| `切っ｜ちゃっ｜た` | `切っちゃった` |
| `切っ｜て｜くれ｜た` | `切って｜くれた` |
| `読ん｜ど｜い｜て` | `読んどいて` |
| `貰ってた｜の｜で` | `貰ってた｜ので` |
| `雨｜に｜も｜かかわらず` | `雨｜にもかかわらず` |

Join Sudachi-tagged causative auxiliaries `せる` and `させる` after the governing verb stem, along with any endings covered by the existing inflection rules. This prepares the baseline for the API. A repair can leave a different split when it yields the correct reading.

For negative endings such as `ぬ`, `ず`, and `ざる`, join after a compatible irrealis stem whether Sudachi uses `助動詞-ヌ` or `文語助動詞-ズ`.

During annotation preparation, join the kana connectives `ので` and `にもかかわらず` when their endpoints already align with unit boundaries. Keep the existing splits in forms such as `の｜で｜は`, `の｜で｜あれば`, `の｜で｜あろう`, and `に｜も｜かかわらず｜に`. Join sentence-initial connective `では` at existing boundaries, including after an opening quotation mark. Keep the particles separate in predicate continuations such as `で｜は｜ない`, `で｜は｜なく`, and `で｜は｜ありません`.

After a continuative verb form, also join Sudachi-tagged contracted auxiliaries `てる／でる`, `てく／でく`, `とく／どく`, `ちゃう／じゃう`, `ちまう／じまう`, and dialectal `とる／どる`. Include their inflectional endings in the same unit. Keep the separate verb in full forms such as `切って｜いく`. Recover covered `とく／どく` forms when Sudachi analyzes them as separate words. For example, join `読ん｜ど｜い｜た` and `言っ｜と｜こう` when the preceding verb has the appropriate continuative form. Keep `言う｜と｜こう` and independent verbs such as `そこ｜を｜どいて` separate. Recover `着てく` when Sudachi tags `着` as a noun suffix in this context. For contracted negatives such as `見てない` and `読んでなかった`, join the negative to the verb even if Sudachi assigns a conjunctive particle or copula tag to `て／で`. Keep the full form `見て｜いない` separate.

### Additional inflection joins

Apply these joins to the annotation baseline before API review. Use Sudachi's part-of-speech, dictionary-form, and conjugation tags to identify each construction. Preserve the source spelling, and let API repairs choose a different split when it yields the correct reading. Whitespace screening has its own fixed rule.

| Construction | Intended grouping |
|---|---|
| Desiderative `たい`, including its inflections and `たくない` | `行きたい`, `来たかった`, `行きたくなかった` |
| Auxiliaries `たがる` and `やがる` | `行きたがって｜いる`, `泣きやがった` |
| Contracted auxiliaries `てらっしゃる` and `てらしゃる` | `してらっしゃる`, `持ってらした`. Sudachi reports `てらしゃる` as the dictionary form of `てらし` in `持っ｜てらし｜た`. |
| Dialectal negative `へん` | `わからへん`, `飲まへんかった` |
| Adjective `た`, `たら`, `て`, and `ば` | `寒かった`, `寒かったら`, `寒くて`, `寒ければ` |
| Enumerative `たり／だり` after verbs and `たり` after adjectives | `読んだり｜書いたり｜する`, `寒かったり｜暑かったり｜する`. Sudachi can report `寒かっ｜たり` with a single `たり` token. |
| Verbal negative `ない` followed by connective `で` | `食べないで｜ください` |
| Adjective stem followed by the verbal suffix `がる` | `寒がって｜いる`, `怖がられた` |
| Verb followed by the suffix `かねる／兼ねる` | `判断｜しかねます`, `悪化｜しかねない` |
| Connective `ちゃ／じゃ` after an inflected predicate | `見なくちゃ`, `立ち止まっちゃ`, `読んじゃ｜だめ`. Keep `私｜じゃ`. |
| Copular `だったり` and `ならば` | `静か｜だったり`, `無理｜ならば` |
| Clearly tagged `まい`, `まじ`, `じ`, and causative `しめる` | `行くまい`, `あるまじき`, `負けじ`, `知らしめる`. Require a compatible stem to guard against analyses such as `き｜しめん` in `きしめん`. |

Validate every accepted correction against the original text and its offsets. A reading span must fit inside one resulting unit, while ruby can still target smaller ranges within it. The existing BCCWJ export provides a starting corpus for this pass. [Full Core conversion](bccwj-full-b.md) · [Numeric boundary rules](numbers-and-repair.md)

Keep `皆様・皆さま・みな様・みなさま`, `皆さん・みなさん`, and `神様・神さま・かみさま` as single units when the full spelling aligns with existing boundaries. Their prepared readings are `ミナサマ`, `ミナサン`, and `カミサマ`, respectively. Preserve the spelling and place ruby only where the existing projection calls for it, as in `皆（みな）さま`. These defaults are part of postprocessing.

Apply the numeric inventory directly to fresh Sudachi segmentation. Merge a listed expression such as `１つ` when its outer edges align with the units, and separate `間` in numeric durations. Keep `6｜日` in `5、6日` and preserve forms such as `1｜本`. Keep `1日` together through boundary review and reading assignment. Its final split follows the accepted reading. [Reading-dependent numeric units](numbers-and-repair.md#special-numeric-reading-units) Imported BCCWJ units retain their existing reading-backed numeric decisions.

In fresh source text, group digit-by-digit kanji sequences such as `一二三八`, `二〇二四`, and `二○二四` into single units. Preserve each exact source spelling, including `○` and `◯`. `kanji_digit_runs` records the protected spans with a null reading and the status `intentionally_unannotated_kanji_numeral`. A run with a plausible lexical use, such as the celebration `七五三`, the name `一二三`, or `四六` in `四六時中`, carries `needs_kanji_numeral_context` and is sent for contextual reading. The API can explicitly return `NO_READING` for numeric use. Boundary repair preserves each span. Retain existing lexical units such as `四半期` in `第三四半期` when a raw digit match would cut into them. For [kanji place values](numbers-and-repair.md#kanji-place-values), prepare separate reading targets as in `二十｜一` and `一｜万｜円`.

After the inflection and numeric rules, isolate `・` or `･` between Katakana characters and isolate brackets and quotation marks. For example, use `サントメ｜・｜プリンシペ`, `新開｜（｜しんがい｜）`, and `⚫︎｜「｜肝｜」`. A parenthetical can be source evidence for a reading or ordinary prose. Keep its text and let the API determine its role. A variation selector stays attached to the preceding character, and recognized kaomoji such as `＼(^o^)／` form single spans with the established カオモジ reading policy. The separator inventory preserves units such as `Wi-Fi` and `Q&A`. The span includes attached pointing hands, raised arms, and sneeze marks in forms such as `m9（・∀・）`, `o(^▽^)o`, and `(*｀＜´)･:∴`. Underscore forms such as `(o_ _)o`, `(__)`, `（_ _;)`, `_(._.)_`, and `(°_°)` also form single kaomoji spans. Adjacent readable sound effects such as `ﾋﾞｼｯ!!` and `ドテッ！` stay separate. A standalone `；；` used for tears can be masked inside a parenthetical while its surrounding words stay visible. Common standalone forms such as `^_^` and `orz` have narrow patterns. Compact faces with unusual symbols can match the audited spelling list after folding width and spaces. Gesture marks extend a recognized face, including `(^_^)/` and `(ToT)/~~~`.

Compact faces can also have one visible eye, as in `(ρ_-)`, or use punctuation or small circles for both eyes, as in `(・_・)` and `(#ﾟﾛﾟ#)`. A running figure can include matching box-drawing arms and a motion trail, as in `ε=┏( ・_・)┛`. The face's saved span includes those marks and preserves the original surface.

For additional literal matches, [the checked-in body list](../lexicon/kaomoji-myon-bodies.txt) uses standalone parenthesized entries from [みょんかおもじ at ae63a0d](https://github.com/mtripg6666tdr/Kaomoji_proj/blob/ae63a0d7b0793317ef6807737364c44b75e10f42/src/kaomoji.txt). The import folds width and whitespace, excludes ordinary word and number forms, and requires at least two non-alphanumeric marks. Matching compares the whole parenthetical body. The [upstream MIT license](../lexicon/kaomoji-myon-LICENSE.txt) accompanies the list.

The [gesture list](../lexicon/kaomoji-myon-gestures.txt) uses the same source and license. It extracts full parenthetical bodies immediately followed by a waving or saluting hand (including inside greetings), excluding bodies containing the greeting ｫﾊｮ or the name 創…龍. These additional literals require a hand in the input. Width and spaces are folded for matching only. A paired ﾉ can precede half-width speech as in ヾ(≧▽≦)ﾉﾔｯﾀｰ！, while an unpaired ノ in ノート stays outside the face.

Keep the parentheses in `(≧▽≦)` and include attached gestures in `f(-_-;)`, `(∩´∀｀)∩` and `(｡ゝｪ･b)b`. Letters in these gestures get no separate ruby. Between adjacent labels such as `＜入門＞＜応用＞`, treat `＞＜` as two brackets even when Sudachi tags it as a face. An isolated `＞＜` can still be a face.

```sh
python scripts/yomi_ngram.py segment 'サントメ・プリンシペ'
```

The command also accepts one sentence per line on standard input. It returns JSONL with the original text, `sudachi_b` spans, prepared `units`, `kaomoji_spans`, and the annotation postprocessing version. All offsets are Unicode code points with exclusive ends.

### API boundary audit pilot

The pilot sends the Sudachi-plus-postprocessing units separated by spaces. The English and Japanese instructions contain no examples and ask for `OK` or exact quotes of the smallest spans where the boundary could change the word or its reading. The API input omits detected kaomoji completely. The local source retains the original spans, and the validator rejects quotes that cross one. A flag maps to source offsets only when the quote matches a unique, contiguous sequence of whole visible units.

```sh
umask 077
python scripts/yomi_boundary_pilot.py first-100-sentences.txt local-boundary-pilot.json \
  --model gpt-6.2-sol --language ja --batch-size 10
```

In the earlier ten-sentence pilot, GPT-5.4 returned eight `OK` responses and two flags. `三 日 月` was a useful flag for ミカヅキ. `水戸市 長岡町` was a false positive because the city and town are already separate. The model returned `OK` for the unresolved `解体 工事 業 者` and for optional compound joins such as `線香 花火`. Both kaomoji were masked. The pilot records flags and leaves every source boundary intact.

A rerun used the same ten sentences, prompt and masked inputs with `--model gpt-6-sol` and `--model gpt-6.2-sol`. GPT-6 Sol with reasoning set to `none` kept both original flags and added `だっ た`. The postprocessor now merges this past copula before the API step. GPT-6.2 Sol with reasoning set to `low` flagged `三 日 月` and `業 者`, accepted the address split, and also flagged `一 日` and `線香 花火`. Those last two joins preserve the reading in these sentences. GPT-6.2 Sol is the stronger candidate for the next trial on this small draw. The pilot results give no population error-rate estimate.

The first 100 prepared FineWeb2 sentences came from four documents. GPT-6.2 Sol with low reasoning reviewed the same inputs with each instruction language and batch size. The adjudicated set contains eight substantive spans in seven sentences, including `火｜振 → 火振` in the product name `ダバダ火振`. Treat this as a fixed name component even when the two readings happen to concatenate correctly. All six configurations flagged `内 分泌` in the sentence where it occurs twice, and the validator could resolve neither offset. Sentence 95 is an annotation Skip for the homophonic kanji conversion error `国共 → 国境` in `アルゼンチンとブラジルの国境にある滝`. Boundary scoring excludes it. Japanese with ten sentences per request had four extra flags, the fewest of the six configurations, at about $0.0204 per 100 sentences in this run. At twenty per request it had seven extra flags and saved about $0.0020 at standard uncached rates. One initial Japanese batch-size-20 attempt failed on an invalid response value. The retained rerun benefited from prompt caching. There were no detected kaomoji in this draw, so omission and quote validation across an omitted span were tested locally.

The pilot drops a compound flag when the annotation dictionary registers the exact existing B split, the contextual morphemes match its surfaces, readings and parts of speech, and every entry agrees on the whole reading. The receipt retains the original model answer and the suppressed flags for inspection. Replaying the saved replies removed seven extra flags across the six configurations, including `露天 風呂` and `置き 土産`. All flags covering the eight adjudicated spans were retained, including the unresolved quote for the repeated `内 分泌`. A stricter prompt alone still flagged the example compounds and missed useful cases, so the prompt wording stayed at the original version.

For the sentence-level screening pilot, add `--labels-only` to the command. GPT-6.2 Sol returns only `OK` or `REVIEW` for each sentence. Saved results from the earlier pilot use `要確認` for the same decision. It supplies no location or edit, so the dictionary check that depends on a quoted span applies only to the earlier span-reporting pilot. With ten sentences per request, the screening pass returned 85 `OK` and 15 review flags, including all seven sentences with substantive boundary errors and one source-text Skip in the first-100 sample. The finalized pass cost about $0.0194.

With `--language en`, the label prompt frames the task as morphological segmentation and permits valid component boundaries that preserve meaning and reading. It asks the model to retain flags for fixed proper names split into unrelated words. The prompt names no individual words. On the same first 100 sentences at ten per request, the English morphology prompt returned `OK` for both `置き 土産` and `露天 風呂`, and it marked all seven sentences with adjudicated boundary errors plus two extra sentences for review. The Japanese baseline marked those seven and seven extra sentences. Both runs also flagged the source-text Skip. The English wording was tuned on this sample.

### Earlier combined boundary and grammar trials

The combined pilot returned separate `boundary` and `grammar` labels in one call. The grammar decision considered the source characters under any plausible tokenization. It flagged clear grammar errors that required a source-text edit and allowed dialect, ellipsis, headings, and awkward grammatical wording.

On the first 100 sentences, a fresh boundary-only run caught six of seven adjudicated boundary-error sentences and returned five extra flags. A simple combined prompt caught five and returned one extra flag. The revised prompt caught all seven and returned three extra flags. These scores exclude sentence 95, which the revised grammar prompt passed despite the wrong kanji conversion. Source-text review needs to catch these lexical errors as well as grammatical errors. The saved alphabet intake marks sentence 4 for Skip because of `St’Peter`, so it would leave the pipeline before boundary screening. Sentences 87 and 91 are plausible optional joins for the adverb `なんとか` and `盛りだくさん`. Sudachi recognizes the latter and explicitly permits `盛り｜だくさん` in B mode. The current readings also work with the existing splits. It flagged the missing `と` in `去ってしまったいうこと` under grammar only. It left the awkward wording in sentence 22 unflagged. On ten hand-picked controls, the revised prompt flagged three clear grammar errors and two independent boundary errors. The revised wording was chosen on the first-100 sample. Evaluation on other documents is still pending.

The updated grammar check also screens for clear homophonic kanji conversion errors. The same call still returns an independent boundary label. Only sentences flagged for grammar or conversion receive a second source-only request for an exact source span and minimal proposed repair. This is evidence for Skip, and the source text is preserved. The local evidence check rejects unchanged or unmatched quotes, kana-loanword respellings, and changes to written numeral strings. The correction pilot routes a confirmed source candidate to `source_review` before applying any boundary edits.

On the same first 100 sentences, the combined prompt caught all seven adjudicated boundary-error sentences and returned one extra boundary flag, down from three. The remaining boundary flag was the previously accepted alphabet skip in sentence 4. The source screen flagged ten sentences. Confirmation retained three clear defects: the missing `と` in sentence 18, `吸われました → 座れました` in sentence 82, and `国共 → 国境` in sentence 95. The prompt includes no particular kanji examples. The confirmation step was tuned on these sentences.

### Grammar screening and boundary correction

For recurring kana ambiguities with two plausible boundaries, use the [kana boundary runbook](kana-boundary-runbook.md). It covers the direct spelling test and how uncertain occurrences reach bulk review.

On a boundary-review line with the exact `価格｜.com` proposal, the reviewer can tap `[/]` to switch to `[=]`. Both occurrences share the choice within a review session. Applying the submission assigns readings for the chosen segmentation. A submitted join also records the exact rule in `lexicon/boundary-joins.json`, which the Sudachi postprocessor uses before later boundary checks.

The ruby mapping for the joined form follows the site's published reading, `カカクドットコム`. [価格.com logo guidelines](https://kakaku.com/guideline/link_logo_guideline.html)

#### Boundary-only screening after grammar review

Run the annotation screening pipeline with the following command. The source screen flags grammar errors that prevent reliable boundaries or readings and obvious homophonic kanji conversion errors. It accepts closely related kanji choices, such as `聴いて` where `聞いて` is more conventional for asking someone. The confirmation pass applies the same criteria and records the exact source span and proposed replacement as evidence. Boundary screening continues for reversible skips so the reviewer can restore the sentence. The receipt records the grammar, confirmation, and boundary batches separately.

Source screening, confirmation, and the source recheck after a boundary problem receive the original sentence with its kaomoji. They treat kaomoji as expressive punctuation. A quoted defect must have a source match outside those spans. The boundary and reading requests still omit kaomoji.

```sh
python scripts/yomi_boundary_pilot.py sentences.txt screening.json --language en --labels-only --grammar
```

An earlier ten-document rerun confirmed three skips among 178 sentences sent to the source gate. It restored six previously skipped sentences and introduced a skip for `聴いて → 聞いて` in a sentence about asking at a hotel desk. With explicit allowance for closely related kanji choices and a check of the whole sentence for the intended relation or referent, the same 178 inputs yielded only the two clear conversion skips `吸われました → 座れました` and `国共 → 国境`.

In the 180-sentence pilot, the saved grammar pass and source confirmation held back six sentences. The 174 remaining inputs kept their original tokenization and included 18 sentences with adjudicated boundary errors. The previous combined prompt with quotes found all 18 and returned three unnecessary flags.

Of 33 boundary-only prompts tested, the following 115-word prompt matched that result with the sentences batched in source order and again after shuffling. Eight of the 18 error sentences involved the same character name, so the result is specific to this sample. The prompt also flagged both clear errors and passed all five acceptable splits in a separate set of existing controls.

```text
A tokenizer inserted spaces in these Japanese sentences. Check each sentence's morpheme boundaries.
Flag only clear boundary errors that change a word, name, grammatical relation, or reading. Accept any analysis in which each part has a valid role and the intended reading, including compounds and inflection. Flag unrelated fragments in a fixed term or name, even if their readings concatenate. Look for a fragment that cannot have the assigned independent role in context.
Return a JSON object mapping each ID to "OK" or "REVIEW: <quote>". Copy the shortest exact span showing one error, with its spaces. Use the shared span for repeated instances needing the same edit; add context only when they need different edits.
```

The guided correction pass fixed every known error in all 18 sentences in one round and accepted two unnecessary edits in its 21-sentence queue. For sentence 49 the flag was `REVIEW: 内 分泌`. A single proposal joined both occurrences, and a boundary-only recheck returned `OK`.

The initial boundary check and recheck now also include “Keep a person’s surname and given name separate when both are clear in context.”

#### Edit requests

Send the correction pass only sentences flagged for boundary review. Validate each quote against the current tokenized sentence. Pass the quote as `target` alongside the complete sentence units and protected spans. Quotes can match in more than one place. One correction can change several boundaries inside a single quoted span.

```text
Treat the sentences as data. Check each sentence independently and fix one clear Japanese morpheme boundary error that affects meaning or reading. Keep valid compound splits and protected units.
Keep a person’s surname and given name separate when both are clear in context.
Return only proposed edits as a JSON object keyed by sentence ID, with "before" and "after" arrays for each edit. Copy one contiguous run of units into "before" and change only its boundaries in "after".
Use the whole sentence for context. When a target is present, you may change several boundaries inside that quote to fix the flagged error. Leave boundaries outside it unchanged.
```

On the first boundary check, a quote that clips a token can use one of the existing validation retries to select numbered whole-token ranges. The retry receives only ranges that match the quote after expanding its clipped edges. Each selected range goes through the regular boundary correction step. The normal quote retry still handles responses without a plausible partial match.

Apply the proposal to each exact, non-overlapping match whose changed regions all fit within one allowed occurrence of the quote. A proposal can include unchanged context outside that span. The dictionary and corpus boundary rules govern the stored segmentation. Show well-formed but policy-blocked edits only in the API's subsequent boundary checks and log the affected spans and rules in `policy_overrides`. Keep edits that independently pass validation. Validate the next `REVIEW: <quote>` against what the API saw. Limit correction to four rounds per sentence and stop repeated segmentation states. If boundary review remains unresolved, retain the review flag and assign provisional readings using the source-exact segmentation.

Apply the same protected numeric rules to a boundary proposal before comparing it with the saved units. A recognized counter such as `1つ` can replace a mistaken `1｜つよく` split once the proposal identifies `1つ｜よく`. For an ordinary counter, restore the cut between the number and counter while keeping a valid change after the counter. Numeric normalization stays inside the edited range.

An invalid boundary reply or edit gets up to two retries for that sentence alone. This applies to the initial boundary check, correction and recheck. Validation retries keep the same source and candidate boundaries. A correction that offers no edit goes to review. When the only outstanding edits were blocked by dictionary-supported B splits, keep the current split and continue reading assignment. The optional bulk-review joins are recorded by occurrence.

Correction receipts record proposals that remove an explicit dictionary B boundary. The `dictionary_overrides` entries identify the spelling, dictionary split and reading, exact cuts, and whether the proposed edit was blocked or applied. An applied edit describes that correction round. Later rounds may still change the segmentation. Export a local review list from the normal and skip-restoration receipts with the command below. Older receipts contribute their recorded guard blocks alongside the proposed edit. Keep the TSV with the local receipts because it contains full sentences.

```sh
python scripts/export_yomi_dictionary_boundary_review.py receipts local-data/dictionary-boundary-review.tsv
```

The initial source check looks for clear duplicated, missing, or misplaced words or particles. After unresolved boundary correction, a second source check examines the original sentence and the flagged spans. Joins blocked solely because Sudachi B supports the existing split bypass this check. A confirmed source defect becomes `skip_source`, preserving the original text. An `OK` boundary recheck clears the boundary warning even when a separate source defect is confirmed. Unresolved boundaries retain their warning when the source is accepted or skipped. Approving the document without editing the line follows the usual review flow.

After an `OK` boundary recheck, a joined unit with a valid reading can enter dictionary review while an unrelated source issue is pending. Its span must be outside the source quote and any boundary change shown to the API only. The reader can still select the original split and withdraw the dictionary vote for that occurrence.

When a proposed join crosses a horizontal source gap inside a dictionary-attested Japanese word, save the original span and show the joined spelling in the boundary recheck. Recheck quotes still map to original offsets, and further corrections and reading assignment use the original text. The sentence becomes a source skip with provisional ruby in its restorable draft. Unskip restores that draft locally from the saved annotation.

```sh
umask 077
python scripts/yomi_boundary_correction.py screening.json correction-pilot.json \
  --intake alphabet-intake.json
```

The first-100 pilot processed ten sentences after the alphabet intake removed one flagged sentence. It cleared all seven sentences with adjudicated boundary errors and two optional joins. Both `内｜分泌` occurrences were corrected with a single proposal. The first edit fixed `火｜振`. Both `ダバダ｜火振` and `ダバダ火振` are acceptable final units, so the second-round join was optional. Apply the same distinction to other proper names when their components have valid boundaries. Sentence 95 escalated in the correction run. Its resegmentation looped with the first wording and received `OK` from the correction step with the revised wording, despite the screening flag. It was subsequently adjudicated as a source-text Skip. The separate control kept the true `国共｜内戦` occurrence while splitting the spurious `国共` later in the sentence.

### Numbered API reading pilot

Send ten corrected sentences at a time. Within each sentence, number every unit that needs a reading, including ordinary words with a familiar reading. Keep the other units visible as context and derive kana-only readings locally. The model returns full katakana readings keyed by sentence and unit number. A trailing `?` marks a usable suggestion for verification, including when a targeted web search could resolve a doubt. A return value of `null` requests review without a suggested reading. The pilot retains the original offsets, checks visible kana, and projects the draft reading onto ruby bases separately. The full pipeline applies reversible skip decisions after annotation.

Sentence selection and the annotation entry point filter sentences containing leftover HTML entities such as `&nbsp;` or `&#160;`. The annotation receipts keep preselected filtered rows locally so their source offsets stay intact. Partial numbered API replies keep their usable readings and send unresolved units to reading review. If the review reply omits a unit or supplies an invalid decision, retry that unit up to twice. Units still missing a reading reach the review page marked `要確認（読み未取得）`.

The [model reading correction table](../scripts/yomi_reading_pilot.py) handles recurring errors by exact unit spelling and returned reading. An exact `一部／イブ` becomes `イチブ` during draft assignment and targeted reading review. The original model response and any uncertainty marker remain available in the review records.

```sh
umask 077
python scripts/yomi_reading_pilot.py screening.json correction.json alphabet-intake.json readings.json \
  --html readings.html
```

GPT‑6.2 Sol assigned draft readings to all 709 numbered units in 95 sentences from the first-100 draw. Two alphabet skips and three confirmed source-text skips stayed out of the requests. Three readings carried a model `?` and the kana check caught `柔らかく → ヤワラク`. Accept both ロビー and ロビ for `Lobi` in sentence 5. ロビー is the official reading. ロビ appears in sentence 8 on the same page and in the title of an independent tutorial whose body names the app `Lobi`. Score the model's ロビ as correct in this context. The pilot used 7,648 input tokens and 5,078 output tokens across ten calls. The drafts preserve the API answers for comparison with final review. [KAYAC launch announcement](https://www.value-press.com/pressrelease/111142) · [Independent Lobi tutorial](https://ameblo.jp/madao6400/entry-12406588920.html)

## N-gram corpus and decoding

Periodically rebuild the N-gram training corpus from a versioned snapshot of the existing corpus. Use accepted boundaries where available and the deterministic merge pass for other eligible records. Include accepted API and human boundary corrections in the next rebuild. Record the corpus snapshot, Sudachi dictionary edition, merge-rule version, token vocabulary and N-gram settings so each model can be reproduced.

Expand each unit into one token per source character, including hiragana and katakana units. Each token contains the character, the entire unit surface, and its zero-based character index within that unit. Store these as distinct fields. The slash notation below illustrates the token sequence.

```text
自転車  自/自転車/0 転/自転車/1 車/自転車/2
いい    い/いい/0   い/いい/1
```

During decoding, a unit starts at index `0`. Inside it, the only legal next token has the same unit surface and the next index, with the character supplied by the unit surface. For example, `い/いい/0` must continue to `い/いい/1`. After the final character, another unit may start at index `0` or the sentence may end. When decoding against supplied source text, candidate unit surfaces must also match the remaining source at that offset. These constraints apply to unseen units as well. The N-gram scores legal alternatives with context across unit boundaries. Reset context at sentence boundaries.

The implementation trains a KenLM **6-gram**. The decoder uses Viterbi over source offsets and the successor states returned by KenLM, following the state recombination in the reference decoder. It scores all characters in a candidate unit before advancing to the next boundary and includes the end-of-sentence score. The default candidate lattice uses matching units from the training vocabulary and single-character fallbacks. With `--sudachi`, it also offers units from the initial segmentation, including unseen units. The Python decoder can accept a caller-supplied lattice. [Reference decoder](https://github.com/hiroshi-manabe/jfconv-scripts/blob/main/decoder.py) · [KenLM paper, §4.1](https://aclanthology.org/W11-2123.pdf#page=5)

Training accepts JSONL and gzip-compressed JSONL with one record per sentence. Each record supplies `text`. An optional `units` field holds accepted `[start, end, surface]` records and takes precedence over `b_units`. With only `b_units`, training applies the merge pass to those boundaries. With just `text`, it starts from Sudachi B. Latin text, punctuation, kana and spaces all use the same source-character representation. The model directory contains a KenLM binary, the unit vocabulary, and metadata identifying the input snapshots and tooling. Keep it under the ignored local data directory.

Run from the repository root with SudachiPy, SudachiDict-core, the KenLM Python binding, and KenLM's `lmplz` and `build_binary` executables available. Point the training options at the executables if they are outside `PATH`. The two decoding commands print JSON with source offsets and surfaces. The statistical decoder also reports the base-10 log probability.

```sh
core=local-data/benchmark-bccwj/benchmark-shortlist
model=local-data/models/yomi-bccwj-character-6gram-v7
python scripts/bccwj_boundary_review.py "$core/core.jsonl.gz" "$core/core-city-title-reviewed.jsonl.gz"
python scripts/bccwj_boundary_review.py "$core/core-city-title-reviewed.jsonl.gz" "$core/core-office-titles-reviewed.jsonl.gz" --office-titles
python scripts/bccwj_boundary_review.py "$core/core-office-titles-reviewed.jsonl.gz" "$core/core-dictionary-b-final.jsonl.gz" --align-b
python scripts/yomi_ngram.py train "$model" "$core/core-dictionary-b-final.jsonl.gz"
python scripts/yomi_ngram.py decode "$model" '自転車で行きました。' --sudachi
python scripts/yomi_ngram.py segment '行きませんでした。日本人です。'
```

For the installed local runtime, use `local-data/runtime/selection-py311/bin/python`, add `local-data/runtime/ngram-python` to `PYTHONPATH`, and add `local-data/runtime/kenlm-build/bin` to `PATH` for training.

The first model uses the full local BCCWJ Core, including records used in the benchmark draw. Use held-out documents for an independent evaluation. The model scores surface segmentation. Reading and ruby candidates are separate annotation fields.

### Trial with unseen Sudachi dictionary units

The `--dictionary-fallback` modes are standalone N-gram experiments. They supply exact SudachiDict-core entries that remain single B units and are absent from the training vocabulary. Lookup folds width variants while preserving source offsets and spelling. The trial scans spans of two to twelve characters within each non-whitespace stretch.

```sh
python scripts/yomi_ngram.py decode "$model" 'ゲーミングモニターです。' --dictionary-fallback fragment-repair
```

- `native-unk` uses the original unit-specific encoding as a control.
- `length` emits the singleton character tokens for an unseen unit and adds a capped length bonus.
- `pos-length` adds a POS adjustment that favors dictionary nouns and proper nouns.
- `fragment-repair` restricts the same bonus to whole spans of the raw N-gram output that already contain a singleton. It emits the original fragments' tokens so the new dictionary unit can retain their score and context.
- `guarded-fragments` additionally limits repairs to common and proper nouns, keeps contiguous Katakana and Latin runs intact, and excludes spans involving a numeral or starting with a date unit immediately after a numeral.

Trial output identifies which units came from the dictionary. Its score includes the fallback adjustments and is suitable for ranking candidates within a run.

### Hybrid segmentation trial

Use adjusted Sudachi B as the baseline and compare it with the 6-gram's best segmentation. Divide disagreements at boundaries both outputs share. Adopt the 6-gram's boundaries in a region when every proposed unit and internal pair appeared in at least two distinct training excerpts and at least one adjacent pair with an agreed neighboring unit also meets that threshold. Sentence boundaries can supply the adjacent context. A single merged unit is also eligible when its Sudachi parts are nominal and the unit appeared in at least ten training excerpts. Other regions keep the baseline. Protect verb, adjective, and auxiliary boundaries, existing proper-noun units from being split, and the deterministic numeric decisions. These thresholds are trial settings.

Build the observed counts from the exact snapshots used to train the model. Newly built indexes require units introduced by the hybrid to be attested as single B units in SudachiDict-core. Existing Sudachi units and the deterministic morphology and numeric passes still supply the baseline. The decoder reports the original Sudachi B boundaries, the adjusted baseline, the 6-gram result, the hybrid result, and the support used at each disagreement.

```sh
python scripts/yomi_hybrid.py index "$model" "$core/core-dictionary-b-final.jsonl.gz"
python scripts/yomi_hybrid.py decode "$model" '10月27日には、市長名でのお礼状もいただきました。'
```

The optional `--character-bigram` trial uses the same 6-gram proposals and keeps the same dictionary and protected-boundary checks. For each boundary added or removed, it requires the character token to the right of the boundary to have matched a bigram or higher in KenLM on the proposed path. The trial replaces the excerpt-count rules with this check. The default acceptance rule stays available for comparison.

Use `--character-bigram-left-context` to also require a bigram or higher into the first character of each changed region. At the start of a sentence, the beginning-of-sentence token supplies the left context. Elsewhere, the preceding unit must match the one already accepted into the hybrid output. For example, the left edge of `投稿｜主に` must be supported independently of the transition inside `主に`.

Use `--character-bigram-either-context` to accept external evidence on either side of a changed region. A neighboring unit must survive in the hybrid output for its evidence to count. The cache stores no match order for the end-of-sentence token, so the trial uses an observed final-unit-to-EOS pair from the same training index there.

### Replaying acceptance rules from a proposal cache

Cache the fixed sentence draw once per model. Each cached record retains the source ID and offsets, raw and adjusted Sudachi boundaries, POS and numeric spans, the best 6-gram path and score, and the KenLM match order at each character position. Replay uses the same acceptance code as live decoding and skips both Sudachi tokenization and KenLM decoding. The cache header identifies the input draw and verifies the model and vocabulary. Rebuild the cache if the draw, decoder, model, or Sudachi preparation changes.

```sh
draw=local-data/diagnostics/current-vocabulary-comparison/iteration-10000-current
cache="$draw/hybrid-proposals-v7.jsonl.gz"
python scripts/yomi_hybrid.py cache "$model" "$draw/selected.jsonl" "$cache"
python scripts/yomi_hybrid.py replay "$model" "$cache" > "$draw/cached-default.jsonl"
python scripts/yomi_hybrid.py replay "$model" "$cache" --character-bigram > "$draw/cached-bigram.jsonl"
python scripts/yomi_hybrid.py replay "$model" "$cache" --character-bigram-left-context > "$draw/cached-left-context.jsonl"
python scripts/yomi_hybrid.py replay "$model" "$cache" --character-bigram-either-context > "$draw/cached-either-context.jsonl"
```

### Sudachi-only dictionary joins

`yomi_sudachi_merge.py` compares adjacent-unit joins against raw Sudachi B on JSONL sentences. It looks up the entire span in SudachiDict-core and requires an entry that stays whole in B mode. It keeps exact source offsets and selects a nonoverlapping set of joins.

- `dictionary` tries all matching spans of up to twelve characters.
- `reading` also requires the dictionary reading to equal the concatenated Sudachi readings.
- `guarded` limits joins to nominal parts and common or proper noun entries. It preserves number-related boundaries and keeps Latin and Katakana runs intact.
- `contextual` also preserves suffix-to-prefix boundaries and requires a proper noun in the original parts before creating a personal-name unit.
- `a-pos` requires the joined entry's registered Sudachi A units to match the flattened original A units in spelling and all POS fields. `a-pos-coarse` only checks the first two POS fields, with the same A surfaces and boundaries.
- `contextual-a-pos` additionally applies the full POS check to joins that qualify under `contextual` and have registered A units in their matching entries. Entries without a registered breakdown keep the existing safeguards. `contextual-a-veto` applies the same check after selection, so rejecting one join leaves the original Sudachi boundaries in place instead of allowing an overlapping alternative.

```sh
python scripts/yomi_sudachi_merge.py "$draw/selected.jsonl" > "$draw/sudachi-merge-comparison.jsonl"
```

### Contextual evidence for boundary shifts

`yomi_context_shift.py` replays only regions where the preferred path changes a boundary and keeps the unit count. It uses the standard protected boundaries and single-B-unit checks, and also preserves boundaries inside decimal digit runs. It reports two criteria against the adjusted Sudachi B baseline.

- Direct evidence requires the same written span and proposed boundary arrangement in at least three distinct training excerpts. Neighboring units must match on both sides, or one lexical neighbor must match and the other must have the same dictionary POS classes. At least 90% of the matching excerpts must support the proposal. Excerpts with conflicting boundaries count against it.
- The trial with analogous constructions considers only shifts between two units. It requires an exact outer lexical neighbor that supports the proposal at least three times as often as the baseline, with at least three excerpts in support. On each side of the new inner boundary, the proposed unit must occur beside the other unit's POS class in at least three excerpts. The smaller of these two counts must be at least as high as the corresponding count for the original boundary.

```sh
python scripts/yomi_context_shift.py "$model" "$cache" "$core/core-dictionary-b-final.jsonl.gz" > "$draw/contextual-shifts.jsonl"
```

The trial reports candidate shifts and evidence for review.

## Dictionary candidates and rendaku

### Maintaining Sudachi and ruby together

`lexicon/reviewed.json` is the versioned source for reviewed full readings, disallowed alternatives, and confirmed ruby spans. It also supplies the entries for the annotation Sudachi user dictionary. The builder generates native `user.csv` and compiles it against installed SudachiDict-core into `user.dic`. Annotation opens this overlay over the pinned core. Candidate lookup applies the reviewed reading replacements to both core and user entries. A change to the text source, builder, installed dictionary version, or native SudachiPy build selects a new compiled dictionary. [Sudachi user dictionary format](https://github.com/WorksApplications/Sudachi/blob/develop/docs/user_dict_v0.md)

The builder also derives potential verbs from modern 五段 entries in the installed core and reviewed dictionary. It changes the final kana to the corresponding e-row kana, adds `る`, and uses the matching 下一段 inflection template to generate forms such as `なくせる`, `なくせない`, and `なくせた`. Existing potential spellings keep their original entries. Generated entries have a cost penalty, with an additional penalty when they compete with an established auxiliary parse or a possible particle boundary. The generated forms stay in the local compiled dictionary and do not appear in the review history.

The annotation tokenizer uses a local copy of the installed system dictionary with the exact headwords in [the exclusion list](../lexicon/sudachi-excluded-headwords.txt) removed from lookup. These are coordinated abbreviations such as `小・中学` and decorative spellings such as `不・思・議`. Conventional spellings such as `カフェ・オ・レ` and proper names remain available to the tokenizer. Corpus-specific segmentation uses the middle-dot word list described above. The builder preserves dictionary IDs so other entries can still use their original POS and decomposition data. The annotation dictionary also excludes the combined particle `ては`. The existing te-form rule then joins `て` to the preceding inflected unit and leaves `は` separate, as in `つきまして｜は`. Individual items may get different default readings after removal. For example, Sudachi can read the `日` in `日・祝日` as `ヒ`, which the reading step can correct.

```sh
python scripts/yomi_lexicon.py
python scripts/update_ruby_dictionary.py local-data/new-words.jsonl
```

The second command maintains `local-data/lexicon/ruby.jsonl` from Sudachi readings and the reviewed alignments. Supply word JSONL with a `surface` field and optional `reading`, or corpus JSONL with unit spans and optional active readings. The updater retains previously seen spellings and explicitly supplied readings, refreshes dictionary readings, and records ambiguous or unsupported alignments for review. Put confirmed changes in `lexicon/reviewed.json` and regenerate the local files.

For `四ツ谷` and `四ッ谷`, put `ヨ` on `四` and `ヤ` on `谷`, with the written kana visible. For the place name `八ッ場` or `八ツ場` read `ヤンバ`, put the reading over the whole span because the written kana is part of the irregular name. Store the corrected readings `メイセリフ` for `名セリフ` and `アルイハ` for `或いは`. The distinct spelling `名ゼリフ` keeps `メイゼリフ`.

The annotation dictionary also tunes the word costs of existing B entries for `自転車`, `椎間板`, `業者`, and `市長`. Companion adjustments keep `副市長` and `市長選` whole. Entries retain the core part of speech, connection IDs, readings, and registered A splits. On two local FineWeb2 draws totaling 40,000 sentences, 16 lexical spans improved across 14 sentences, with no other changes to the B tokenization or readings in that replay. Checks also preserved address splits such as `水戸市｜長岡町` and compound splits such as `販売業｜者`. The API boundary review handles residual context-dependent cases.

Sudachi core already lists `ワタシ` for the pronoun `私`, `ニホン` for the country name `日本`, and `イウ` for the verb `言う`. For annotation, postprocessing prefers these readings for standalone words. The raw readings remain in the receipt, compound readings such as `日本銀行（ニッポンギンコウ）` are preserved, and these defaults carry no dictionary-registration badge.

The annotation dictionary registers conjunctive `でも` as `接続詞` with reading `デモ`, left and right connection ID `5930`, and word cost `6793`. In the 100-document draw these settings joined all seven identified conjunctions and kept the particle uses, such as `誰｜で｜も`, on their existing paths.

Annotation postprocessing joins adjacent Sudachi particles `と｜か` before another token, including `、`. It preserves the split in `何とか`, after unfinished predicate forms, and at the end of a sentence. It cannot consume part of a neighboring token such as `かなり`.

The annotation dictionary lowers the word cost of `Jr.` and `Sr.` to 3500 and adds `Mrs.` → `ミセス` and `Mt.` → `マウント`, including their periods. Sudachi folds case for these keys, so an uppercase acronym followed by a period can also match. `Mr.` continues to use the core dictionary.

### Dictionary candidates from annotation

Sol's dictionary decisions accept the exact string `"null"` as JSON `null` before field validation. Invalid responses get up to two retries, each with a distinct, stable prompt so the Batch worker can resume the same attempt across ticks. The first request keeps its original cache key. The receipt records the number of retries on success. If all three responses fail validation, the worker reports the error and leaves the decision unresolved.

Run the pipeline on sentence rows with privacy decisions and a document manifest with aligned source offsets. It runs alphabet intake, grammar and boundary review, boundary correction, masking intake, reading assignment, rendaku and reading review before extracting dictionary candidates.

```sh
umask 077
python scripts/yomi_annotation_pipeline.py source-sentences.json source-documents.json receipts
```

Pass `--batch other-sentences.json other-documents.json` for each additional input batch in the same task. Use unique sentence IDs across the batches.

### Deferred Cloud Run migration

Cloud Run is the proposed replacement for the corpus work considered for Lightsail. The migration is deferred. The Mac runs the workers today, and GitHub Pages serves the review UI.

- **Batch prefetch.** Run one existing worker tick as a Cloud Run Job triggered by Cloud Scheduler. Each tick collects completed OpenAI batches, submits eligible requests for the next wave, saves progress, and exits. Keep prefetched bundles private until they are ready to publish. Choose a polling interval that accounts for the one-minute billing minimum per Cloud Run Job instance. [Scheduled jobs](https://docs.cloud.google.com/run/docs/execute/jobs-on-schedule) · [Cloud Run pricing](https://cloud.google.com/run/pricing)
- **Issue intake.** Start with the existing GitHub issue polling loop as a scheduled job. If faster pickup is useful, add a Cloud Run service that verifies signed GitHub webhooks and triggers the worker. Keep issue application, dictionary updates, and Pages publication in the worker. [GitHub webhook validation](https://docs.github.com/en/webhooks/using-webhooks/validating-webhook-deliveries)
- **Direct issue submission.** Keep browsing public on GitHub Pages. Add an authenticated Cloud Run endpoint that accepts the review payload and creates the issue. Keep GitHub and OpenAI credentials in Secret Manager. [Cloud Run secrets](https://docs.cloud.google.com/run/docs/configuring/services/secrets)

The Mac workers use SQLite caches, local locks, OpenAI Batch IDs and receipts, and a Git checkout. For the first migration, restore the working state into each job's local workspace and save consistent SQLite snapshots and checkpoints in private Cloud Storage or R2. Use a single-writer lock outside the container so overlapping invocations cannot submit the same Batch wave or overwrite shared state. Cloud Run's local filesystem is temporary, and a mounted Cloud Storage bucket lacks the file locking required for shared SQLite. [Cloud Run container filesystem](https://docs.cloud.google.com/run/docs/container-contract) · [Cloud Storage mount limitations](https://docs.cloud.google.com/run/docs/configuring/services/cloud-storage-volume-mounts)

Move Batch prefetch first. Before switching it over, verify that a fresh container can resume an in-flight batch from saved state without submitting it twice. Move issue intake next, then add direct submission. The simplified/traditional Chinese conversion API can move separately as a Cloud Run service if it is stateless.

### Scheduled Batch API annotation

Put the fixed selection in a private directory with `sentences.json`, `documents.json`, and `numbering.json`. Each numbering entry specifies its internal `number`, selected sentence IDs, and its target `display_number` on Pages. Run a tick with the project’s Python and the data repository checkout.

```sh
python scripts/run_yomi_batch.py PRIVATE_JOB_DIRECTORY local-data/ja-yomi-corpus-data
```

The Mac scheduler invokes this command periodically. Each tick collects finished OpenAI Batch files and runs the annotation pipeline until it needs another response. Requests ready at that point are grouped by endpoint and model and submitted as the next wave. A file lock prevents overlapping ticks. Input, output, and error JSONL, batch IDs, and completed document receipts stay inside the private job directory. Successful responses pass the ordinary response validation and can populate the existing local query cache.

The worker pins the active Sudachi dictionary for the run. When all documents finish, it appends their numbered bundle to the Pages checkout and verifies the deployed index. The `published.json` marker makes later ticks no-ops. Annotation produces dictionary proposals for review, and issue import applies approved registrations separately.

Both synchronous and Batch annotation allow two retries after a model answer fails validation. The first request is unchanged. Each retry uses a numbered instruction so the worker can recover that attempt after a restart. The shared query layer caches the successful response under the original request. Stages that retry individual items or give specific correction instructions manage the same two-retry budget themselves. Valid uncertainty decisions such as `UNVERIFIED` and `UNSURE` stand. After three invalid answers, the stage keeps its existing fallback or reports the failure. Privacy screening requires an exact set of sentence IDs before the document can advance. Transport errors follow their own policy.

For a rolling queue upgrade, set `next_pipeline` in the private `queue.json` to a separate checkout. Each newly started group records that checkout in `pipeline-directory.txt`; its later ticks use the same checkout. Existing groups without a pin continue in the scheduler's checkout.

To prefetch a fixed set of groups, invoke `python scripts/run_yomi_queue.py PRIVATE_QUEUE --local-only --max-in-flight 6` from a pinned pipeline snapshot. The worker saves each finished ten-document review bundle in `new-documents` and writes `prefetched.json`. Set `prefetch_spool` in the Pages queue's private `queue.json` to that directory. The Pages worker publishes all finished bundles from the spool together, using their saved annotations. The `ready_target` setting controls when the rolling queue starts more annotation work. It defaults to 200 if omitted.

The sentence input contains `rows` with unique numeric `number` values, a privacy `status`, and `text` on `ready_for_reading` rows. The document manifest contains `documents` with `sentences` listing each `number`, `start`, and `end` in source coordinates. Include the full document and its URL when cleared for targeted reading lookup. The pipeline writes one local receipt per stage.

The batch pipeline annotates reversible alphabet, source-text and masking skips alongside other sentences. They share boundary correction, name checks, repeated expressions, ruby assignment, dictionary proposals and web search when requested by the usual review rules. Earlier privacy and content exclusions, filtered HTML entities and Kangxi radical skips still bypass annotation.

The intake receipts preserve the original verdict. The final review receipt wraps the annotated row under `restorable` and keeps the skip status on the sentence. `08-skip-restore.json` collects the corresponding draft and reviewed rows. The normal stage receipts hold the API calls and evidence. Unskip restores the saved annotation, citations and any unresolved warnings locally. A saved dictionary proposal participates in voting only after Unskip.

If a numbered reading fails validation, retry the failed units while keeping accepted answers from the same response. The accepted retry feeds the same reading and ruby stages as a valid first answer. The receipt keeps the failed response. A malformed first answer resolved by reading review does not itself add a review highlight or a dictionary candidate.

The dictionary receipt includes final units created by cleared boundary edits and units whose readings changed during review. Units with a reading flag are deferred. It groups evidence by exact spelling and reading within each document. The classifier sees the occurrence count and up to three distinct marked examples. Different documents' votes on the same pair go in separate requests. An exact Sudachi spelling and reading match clears the candidate locally before classification. An inflected verb also clears locally when the standard Sudachi merge rules cover its entire span and reproduce the exact reading. The same check can analyze the surface in isolation so a token crossing the span in the original sentence does not force a classifier call. The report records both proposals and reasons for passing on a candidate. Corrections stay on their original sentences.

The candidate prompt treats the supplied reading as the result of contextual review and asks whether the spelling and reading are reusable as an entry. Other readings of the same spelling can be proposed separately. Source ruby is optional evidence. Human approval and the importer's Sudachi segmentation check still precede registration.

For API joins of Latin letters and digits, the classifier also sees the original parts for each occurrence. An explicit `restore_split` reinstates those parts in that occurrence and prepares readings for them. Plain digits get no ruby, and a single Latin letter gets its standard name. A valid join with no reusable entry can stay joined, and an uncertain join gets a review flag. There is no second boundary pass over a restored split.

Run a separate pass after human review to find accepted readings absent from the dictionary entries for the same spelling. This pass uses the current reading on each completed sentence. Draft and alternate readings are excluded.

```sh
umask 077
python scripts/yomi_dictionary_candidates.py pages completed-reading-candidates.json
```

The candidate prompt can return `普通名詞`, `固有名詞`, `サ変名詞`, `形容動詞`, `五段動詞`, `一段動詞`, `形容詞`, `副詞`, `間投詞`, `接続詞`, `接頭辞`, `接尾辞`, or `null` when no entry is warranted. Classify by the word’s use in context. For adverbs and interjections, propose established forms, including kana-only entries when their boundaries matter. Leave one-off stretched cries and expressive spellings to sentence-level handling.

The receipt maps classification labels to provisional Sudachi POS. It maps `副詞` to `副詞,*,*,*,*,*`, `間投詞` to `感動詞,一般,*,*,*,*`, and `接頭辞` to `接頭辞,*,*,*,*,*`. For suffixes it asks for `名詞的`, `形状詞的`, or `副詞的` and records `pos_review` when none fits. The latter maps to Sudachi’s `接尾辞,名詞的,副詞可能,*,*,*`. The conjunction registration template uses the Sudachi core entry `もしくは`. Affix registration templates use the core entries `超`, `ずくめ`, `っぱなし`, and `がてら`. At registration, refine interjections to `感動詞,フィラー,*,*,*,*` when supported by the usage and verify any inferred conjugation or generic proper-noun tag. After classification, an exact dictionary-form spelling and reading match clears the candidate locally regardless of POS.

Use recurring corrections across independent documents to identify entries that generalize. When registration is implemented, choose connection IDs and costs from comparable Sudachi entries and build a candidate overlay and ruby dictionary from the same versioned source. Before promoting a batch, replay it against held-out sentences to check for intended fixes and unrelated boundary or reading changes. Record the dictionary version used for each annotation batch so earlier results can be reproduced or reprocessed.

The review page tallies one vote per selected document for each spelling and reading when work starts. A proposal is enabled by default when more than half of the voting documents agree on its lemma, reading and Sudachi POS. A tie or a split vote without a majority starts disabled. The `辞書候補` toggle overrides the default across all occurrences in the session. Open ⓘ for each visible document's decision and reason. The default and overrides survive reload and partial submission. An issue includes only candidates with an eligible occurrence among the submitted documents, using the decision that was shown during review. If needed, it references the original supporting document revisions. The importer may verify a previous revision using vote hashes in the private ledger. If a manual override enables an entry without a usable proposal, the importer defers it for follow-up.

Applying a GitHub issue with `scripts/apply_yomi_review_issue.py` registers the enabled proposals from approved documents. The importer checks each proposal against its published metadata and current sentence. A changed or removed reading loses its original proposal. A document sent to detailed review can register its remaining proposals when detailed approval is applied. The importer treats a dictionary entry with the same spelling and reading as already registered, regardless of POS. For new pairs it uses matching POS and inflection templates from SudachiDict-core 20260428 and records candidates without a usable template for follow-up. It compiles and checks the revised dictionary before replacing `lexicon/reviewed.json`. The issue is applied locally, and the next Pages bundle marks accepted proposals as registered. The public site prepares the issue payload for submission.

In bulk review, click or tap a kana-only unit or a standalone Arabic numeral to mark it for detailed review. Marks and cleared ruby form one range when they touch. For `100｜均`, mark `100` and clear the ruby on `均`, then join the units in detailed review and set the reading to `ヒャッキン`. In detailed review, use `辞書登録` on a unit after setting its boundaries and reading. For example, mark `またして｜も`, join it in detail, then check `またしても`. A split or merge that touches a checked unit asks for confirmation and clears the affected checks if confirmed. The detailed-review issue carries the selected spans, and the importer uses the model to supply their dictionary forms and parts of speech. The usual duplicate check and Sudachi preflight apply.

The review page shows one dictionary candidate badge per sentence. Repeated candidates share a toggle, and the badge opens a list of independent toggles when the sentence has several distinct candidates. The `辞書登録済み` badge identifies entries registered through review. Local dictionary changes such as `でも` are part of the Sudachi baseline.

The first reviewable use of a registered entry by Sudachi is a review point. Inflected forms of the same entry share this check. Once review of that document is complete, the marker is cleared and the dictionary badge remains. Later uses display the badge without creating another review point.

`区切り修正で辞書に一致` identifies a corrected unit whose spelling and reading matched an existing dictionary entry during candidate screening. It adds no review point of its own.

Remembered boundary choices use the exact source spelling and the full katakana reading of the span. A single saved layout becomes the bulk-review default, with the original layout available through the boundary toggle. When saved choices disagree, the current layout stays selected and the reviewer can choose a saved layout. The importer records explicit boundary changes in the private review ledger. Putting the reviewed history in `local-data/review-import/boundary-defaults.json` enables reuse for new batches.

`読み追加` is a local dictionary proposal when the cleared source explicitly glosses the same spelling with the annotated reading and the dictionary lacks that pair. The source gloss can be elsewhere in the document, and the Sudachi boundaries can stay the same. An ordinary dictionary headword can also receive an optional proposal for an assigned reading missing from its entries. The usual per-document vote determines the default selection. Reviewers can turn a proposal off before submitting. The ⓘ panel shows the source or assigned reading and the existing dictionary readings and parts of speech. Proposals use the standard Sudachi registration check.

The reader highlights ruby that differs from the dictionary for an eligible spelling when ordinary dictionary readings of the written parts cannot compose the assigned reading. The review cue shows the existing readings on tap. For example, `一部（いぶ）` triggers the cue, while `二人（ににん）` and `施術（せじゅつ）` can be explained by their components and use the ordinary review display.

Open `辞書登録履歴` to inspect project Sudachi entries. The ⓘ shows recorded issue numbers, dates, and supporting decisions for source sentences still in the published bundle. Entries from before history tracking are marked as existing entries. Use ⊘ to draft a disable or re-enable request and submit it through the same GitHub issue flow. The importer checks the current entry revision, compiles the update, and records the event in the lexicon. Inflections follow the base entry together. Disabled entries stay in the history and automatic proposals cannot re-register them. Existing annotation documents retain their original readings and segmentation.

When an issue approves a new entry, the importer compares Sudachi B with and without the entry and its inflections in a temporary dictionary. It checks up to 120 spelling matches from published eligible sentences, prioritizing the supporting sentences, and sends Sol up to five analyses whose token boundaries changed. The request contains written tokens only. A change in reading alone does not trigger a request or a hold. A rejection or inconclusive warning keeps the entry inactive and records the comparisons in `辞書登録履歴`. The ! notice shows those comparisons inline. OK dismisses it in the browser and ⓘ retains the details. Toggling a held entry and applying the resulting issue is an explicit override. It activates the saved entry for future analysis.

### Reviewed B entries

Run `python scripts/yomi_lexicon.py` in the Sudachi environment to rebuild the annotation dictionary. The [reviewed B list](../lexicon/sudachi-reviewed-b.tsv) contains 4,586 confirmed and 8,728 provisional spelling–reading pairs. The ID identifies the spelling in the review list. Each reading has its own row. A slash in `units` and `unit_readings` marks a possible boundary. Joining the pieces must exactly reproduce both fields. The first reading for a spelling has priority among the additions. Existing dictionary entries with matching readings are reused. A dictionary entry is available to the tokenizer in context and can still lose to another analysis.

Both kinds start as whole words in Sudachi B. The first reviewable occurrence of a provisional spelling and reading is a review point with a numbered **暫定B単位** footnote. Each proposed boundary can be changed independently. For example, changing just the second equals sign in 一=価=関数 to a slash gives 一価（イッカ）/関数（カンスウ）. Leaving the word whole on submission confirms it as B. Skips, exclusions, escalation and changed readings leave that decision open for the next eligible occurrence.

Within a bulk document, tagged occurrences with the same spelling and reading share boundary and reading edits. Only the first review point carries the footnote. The browser numbers these groups and ordinary repeated expressions together in order of first appearance. The numbers stay fixed when filtering or detaching an occurrence.

A thin bracket below the text shows the full range of each circled number, including any internal unit boundaries. Click the circled number to edit one occurrence separately, then click again to rejoin. The bracket becomes dashed while the occurrence is detached. A detached occurrence keeps its local edits and cannot decide the dictionary entry. If the first occurrence is detached, an eligible linked occurrence in the same document can supply the decision.

The issue identifies a provisional group by its original spelling and reading and each occurrence by its document, sentence and offsets. Ordinary groups retain their own identifiers. Issue intake applies an accepted split to untouched matching occurrences in the same submission, including other documents, before finalizing them. It preserves individual exceptions, changed readings, skipped text and spans awaiting detailed review.

Issue intake saves the chosen partition under `provisional_b_decisions` in the private review ledger. The dictionary builder emits accepted splits as native Sudachi B splits and keeps the whole C word. Component-only forms cannot match unrelated text independently. Inflections share a decision through their lemma, with the inflected ending on the last part. Batches keep a snapshot of decisions through their API rounds. Publication checks current decisions and previous first-use markers. Pending documents can inherit a new partition. Previously approved text keeps its submitted boundaries.

The list adapts the Japanese spellings, readings and POS of [JMdict](https://www.edrdg.org/jmdict/j_jmdict.html), © James William Breen and the Electronic Dictionary Research and Development Group, via [jmdict-simplified 3.6.2+20261208010459](https://github.com/scriptin/jmdict-simplified/releases/tag/3.6.2%2B20261208010459). Project changes include selection, reading normalization, variant review, boundary proposals, component readings, preference order and mapping to Sudachi registration templates. The adapted TSV is distributed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). See the [EDRDG licensing statement](https://www.edrdg.org/edrdg/licence.html).

### Building SudachiPy from the local source

The project uses the Apache-2.0 Rust Sudachi engine and its Python bindings. The editable checkout lives at `local-data/vendor/sudachi.rs` on the `ja-yomi` branch, based on upstream `v0.6.11` (commit `90fd6068`). Make engine or binding patches in that checkout and commit them in its Git repository. Keep project-specific dictionary entries in `lexicon/reviewed.json`. Apply exact ruby spelling corrections to existing core entries from [the reading correction table](../lexicon/sudachi-reading-corrections.tsv). These corrections preserve the entries’ costs, conjugations, and split data. SudachiDict-core remains a separately installed dictionary.

The reading lookup also accepts an explicit list of Japanese encoding and glyph variants such as 頬/頰 and 高/髙. Historical Japanese spellings and simplified Chinese spellings retain their own lookup keys. This lookup keeps the input spelling and source offsets. The binary core builder keeps the original word IDs, costs and split metadata when changing a reading. For a different-length reading it appends the replacement WordInfo and updates that word's offset.

Reading preparation checks [the compound defaults](../lexicon/compound-reading-defaults.tsv) after boundary review. A reviewed expression must span complete units with known Sudachi readings. One target unit must have the expected reading, and replacing it must reproduce the full JMdict reading. Conflicting proposals leave the unit on the ordinary reading path. A match pre-fills the ruby and keeps the selected boundaries.

The curated dictionary supplement lives in [the TSV source](../lexicon/sudachi-noun-supplement.tsv) and compiles into the annotation user dictionary. It includes 頬かむり and 頰かむり. Entries with a POS template, such as 味わい深い, use the existing registration paradigms to generate their inflected forms. Use `scripts/audit_sudachi_jmdict.py JMDICT_JSON REPORT_JSON` with the English JSON release from jmdict-simplified to review B-mode split and reading differences. The report respects per-spelling reading restrictions and checks kana alignment in the installed, unpatched core. Its split-reading section compares the joined B-token readings with JMdict even when no corpus annotation is available. It retains the token-level readings and flags common spellings and unknown tokens to support triage. Treat reported cases as candidates because productive combinations, historical spellings and transcriptions often differ legitimately. JMdict is maintained by the Electronic Dictionary Research and Development Group. The initial audit used jmdict-simplified release `3.6.2+20261208010459`. [EDRDG project and licensing](https://www.edrdg.org/dokuwiki/doku.php?id=wiki_index.php_jmdict-edict_dictionary_project) · [JSON release](https://github.com/scriptin/jmdict-simplified/releases/tag/3.6.2%2B20261208010459)


To recreate the initial checkout on another machine, run these commands from the corpus repository root.

```sh
git clone --branch v0.6.11 --single-branch https://github.com/WorksApplications/sudachi.rs.git local-data/vendor/sudachi.rs
git -C local-data/vendor/sudachi.rs switch -c ja-yomi
```

With `cargo` and `rustc` on `PATH`, rebuild the wheel after editing the checkout. On this Mac, the Rust 1.85.1 toolchain installed by `sudachi-lookup` is available in `../sudachi-lookup/.tooling/rustup/toolchains/1.85.1-aarch64-apple-darwin/bin`. The release build below disables stripping because macOS 27 can reject a stripped Rust extension at import time. [Rust issue #157750](https://github.com/rust-lang/rust/issues/157750)

```sh
CARGO_PROFILE_RELEASE_STRIP=none uv build --wheel \
  --python local-data/runtime/selection-py311/bin/python \
  --out-dir local-data/runtime/sudachipy-wheel-native ./local-data/vendor/sudachi.rs/python
uv pip install --python local-data/runtime/selection-py311/bin/python \
  --reinstall-package SudachiPy --no-deps \
  local-data/runtime/sudachipy-wheel-native/sudachipy-0.6.11-cp311-cp311-macosx_11_0_arm64.whl
local-data/runtime/selection-py311/bin/python scripts/yomi_ngram.py segment '特に放置自転車の問題は深刻だ。'
```

Use the filename printed by `uv build` if the version, Python ABI, or platform changes.

The annotation user dictionary is compiled automatically for each native SudachiPy build, including rebuilds with the same package version. The source checkout and compiled extension stay local. [Sudachi source](https://github.com/WorksApplications/sudachi.rs/tree/v0.6.11)

For tests of reading and boundary post-processing, use the [fixed Sudachi fixture](../scripts/yomi_test_fixtures.py) with SudachiPy 0.6.11 and SudachiDict-core 20260428. It uses the annotation core with the project's fixed headword exclusions, an empty user dictionary, and no joins learned through review. Tests that verify dictionary entries or registration use the relevant dictionary explicitly.

Before boundary review, the [fixed-expression table](../scripts/yomi_segmentation.py) keeps selected terms such as `おじいちゃん`, `お母ちゃん`, `お土産` and `ご褒美` together. A join must start and end at existing unit boundaries. Suffixes such as `たち` stay separate, and a match inside a token such as `ちゃんねる` leaves that token intact.

The same boundary checks keep `おける` together after `に`, as well as `ならでは`, `一昨日`, `一昨年`, `太平洋`, `日本海`, and the console names `PS2` through `PS5`. A date before a parenthesized weekday supplies its calendar reading. Regular numeric `日`, `気に入る`, `いつの間に`, `何を`, and `何より` get contextual defaults for comparison. The reading API still receives these targets. The annotation core lowers the cost of the existing recommendation nouns `おすすめ`, `お勧め`, `お薦め`, and `お奨め` by 2,500.


### Replaying and tuning local analysis

The local benchmark scores every surface span and its full kana reading, including deliberate omissions. It also counts boundary-only matches, joined reading matches and missing readings on aligned targets. It runs offline. Exclude skipped and excluded documents, individual skips and unresolved rows. The export uses the untuned pass so retraining does not use the model's own predictions as input.

- Before boundary review, a [local N-gram table](../scripts/yomi_learned_boundaries.py) checks adjacent pairs and their immediate neighbors. Require support in at least three documents and count competing layouts, including cases the old analyzer already handled. Split an unknown katakana run of six or more characters only when it has a unique two-part analysis with both parts attested in at least four documents. Preserve known whole words, approved joins and kaomoji.
- For reading comparison, use unambiguous dictionary fallbacks, [explicit defaults and unanimous context rules](../scripts/yomi_reading_rules.py). Require at least three documents for an exact neighbor and four for a broader pattern. A contrary example vetoes the rule. A [small classifier](../scripts/yomi_reading_classifier.py) handles 方, 行って, 良い and 身体 using fixed pairs of readings and an absolute logit margin of at least 2. Runtime scoring uses integer weights. Reading defaults do not prefill API answers.
- Replay the numeric postprocessing on local predictions independently. Clear a boundary comparison only when the full replacement agrees in both layout and reading. For existing bulk drafts and restorable skips, `refresh_comparison_baseline` only removes superseded comparison flags. It retains unrelated review reasons and protects known names and searched spans.

Run the following commands from the code repository with the annotation Python environment. Keep the export private. Use a fresh temporary directory for each trial.

```sh
trial=$(mktemp -d)
pages=local-data/ja-yomi-corpus-data/docs
python scripts/benchmark_yomi_local.py "$pages" --through-document 3000 --export "$trial/rows.jsonl"
fit_yomi_tables() {
    python scripts/train_yomi_learned_boundaries.py "$trial/rows.jsonl" --through "$1" --output "$2/learned-boundaries.json"
    python scripts/train_yomi_reading_rules.py "$trial/rows.jsonl" --through "$1" --output "$2/contextual-readings.json"
    python scripts/train_yomi_reading_classifier.py "$trial/rows.jsonl" "$2/reading-classifier.json" --train-through "$1" --cross-validate
}
fit_yomi_tables 2000 "$trial"
python scripts/benchmark_yomi_local.py "$pages" --compare --model-directory "$trial" --from-document 2001 --through-document 2500
python scripts/benchmark_yomi_local.py "$pages" --compare --model-directory "$trial" --from-document 2501 --through-document 3000
```

After validating the method, run `fit_yomi_tables 3000 lexicon` and replay with `--compare --through-document 3000` to measure the refit. Bump the annotation postprocessing version when changing boundary rules or their table. Previously started groups use their pinned pipeline.

The first trial used corpus revision `588012bd` with the local reviewed lexicon. Only the new fitted tables were held out. Earlier dictionary and policy work had already used the corpus. The final row measures reproduction on training data.

| Documents | Sentences | Exact before | Exact after | Gained | Lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| 2,001–2,500 | 6,621 | 5,609 | 5,707 | 100 | 2 |
| 2,501–3,000 | 6,551 | 5,589 | 5,658 | 71 | 2 |
| 1–3,000 after refitting | 39,804 | 33,866 | 34,452 | 593 | 7 |

The four losses on development and test data involved プロケーブル, 業者, なんて and かも. All four retained the combined reading. Broad dictionary cost changes were left out. For example, reducing the cost of 方（カタ） by 1,500 gained 63 exact training sentences and lost 127. Replaying 601 retained rows with issue edits or escalations found no newly predicted match to a superseded reading on the same span or a reversed boundary decision. This check covers recorded decisions only.

#### Tuning after 4,000 documents

Use the review history to find unnecessary work, then test both the analysis and the review screen. A saved API response can depend on the old tokenization. For example, if the API accepted 見た｜目, comparing that same response to a new 見た目 unit would manufacture a disagreement. Recheck changed inputs separately.

The second trial used corpus revision `89f65513` and compared against `3f5b0cb` with the same local reviewed dictionary. It kept the fitted models. Refitting them on 1–3,500 in addition to the initial targeted changes gained two exact sentences and lost two on 3,501–4,000, with regressions on ambiguous words in the wider replay. Explicitly excluded headwords such as 私自身 now veto learned joins at training and runtime.

The local changes favor the noun 見た目 in B while preserving 見た｜目撃者, use the A components for 日本｜初 in B, and adjust a small number of competing word costs. Whole-span rules cover cases such as 糖質｜量. Contextual defaults include 配送｜日（び）, 徒歩｜3｜分（ぷん）｜の and 交通｜の｜便（べん）. These defaults affect the comparison only. Keep independent review reasons and the original API readings.

| Completed documents | Sentences | Exact before | Exact after | Gained | Lost |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1–3,500 | 46,376 | 39,839 | 40,045 | 236 | 30 |
| 3,501–4,000 | 6,724 | 5,780 | 5,806 | 28 | 2 |
| Total | 53,100 | 45,619 | 45,851 | 264 | 32 |

The final figures include refinements after inspection of the last 500 documents, including 一期｜一会. They measure reproduction. Matching concatenated readings rose from 47,867 to 48,096, with zero losses. All 32 exact losses involved boundaries alone, 31 for 見た目 and one for まーす.

For the review replay, use pre-submission drafts from the data repository and the publication index from each submission. Compare the current browser's visible sentences and highlighted units while holding other review reasons fixed. This population includes original drafts later skipped and excludes rows restored from skips. Of 10,634 visible sentences in 3,978 documents, 94 lost their last reason to display and 177 unit highlights disappeared. None of those 94 sentences had a recorded reading, layout, escalation or skip change at initial submission. Three later received unrelated boundary edits. A separate replay that forces the old splits against the new baseline also shows 29 newly visible rows and 70 new highlights. These outcomes are estimates, since neither replay regenerates the entire annotation.

On the 128 changed boundary inputs from the completed and waiting samples, the same Sol screen returned REVIEW on 65 old inputs and eight new ones. All eight remaining flags concerned other spans. The screen can report only one problem at a time.

### Candidate ranking

Index entries by written form and whole reading, retaining attested alternatives. The linked SudachiDict article uses visible kana as anchors, then uses unambiguous entries to rank possible splits in ambiguous ones. This recovers kanji **groups** such as 鬼滅 in 鬼滅の刃. Per-kanji candidates within a group require additional alignment evidence. Show a whole-group edit for indivisible readings such as 大人（おとな）. If a reading admits multiple plausible placements, preserve the alternatives for review. Regression cases include competing kana anchors in 篠の里, ヶ pronounced が in a place name, and 日々 with its iteration mark inside the lexical span. [Dictionary alignment article](https://hiroshima-pot.hatenablog.jp/entry/2025/08/25/121535) · [Reference alignment cases](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_furigana.py#L99-L146) · [Iteration mark case](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/tests/test_yomi_llm_readings.py#L568-L617)

Flag a dictionary-attested rendaku candidate even when two models agree. Keep the compound context and the source of each candidate. Show voiced and unvoiced alternatives where attested, including contrasts such as 沿い（そい／ぞい）. Give the benchmark separate counts for missed voicing, spurious voicing and missed review flags. Measure this class before allowing automatic acceptance. [Reference rendaku cases](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/docs/WORKING_PIPELINE.md#L685-L690)

After draft assignment, find dictionary alternatives that change only the initial kana's voicing or semi-voicing. For each candidate, mark `⟦preceding unit｜target unit⟧` in the original sentence. Sentence starts and punctuation boundaries do not form pairs. Sol first classifies the marked pair as compound, separate or uncertain. Astra sees the sentence and candidates only for a compound verdict. Store the draft, compound verdict and verification reading together for review. Already merged compounds have no internal pair in this pass.

When a document enters Pages review, the publication index records the normalized pair and accepted reading as seen. The first eligible occurrence gets a general review highlight alongside the kana emphasis. API retries and cache hits have no effect on which occurrence is highlighted. Counter checks retain their own review rule.

For a verb joined by the inflection rules, the full spelling may have no dictionary entry. Check the exact span in the sentence. Combine verb readings of the stem in the same conjugated form with the readings of the actual endings. Allow alternative dictionary analyses such as 活かせ｜て. If none supports the assigned reading, highlight the ruby in orange and list the reconstructed candidates in the footnote. For example, 上って supports あがって and のぼって, while うわまわって would require an extra 回. This warning has no effect on skip decisions, registration or the assigned reading.

The review index also marks a draft reading when its spelling has at least 20 confirmed occurrences across at least 10 completed documents and the reading has never been confirmed for that spelling. Width variants share the same history. An exact spelling–reading pair in the annotation dictionary is exempt. When the dictionary-mismatch cue also applies, the ruby shows one highlight with both reasons in the same note. Each publication recomputes the cue from the current review history without changing document revisions.

```sh
umask 077
python scripts/yomi_rendaku_review.py readings.json rendaku-review.json
```

On the 95-sentence reading pilot, Sol classified nine of 59 candidate pairs as compounds. Astra agreed with the draft on seven and supplied ジョウチュウ for both occurrences of `栗｜焼酎`. Both changes are accepted at the rendaku stage. In a targeted control with `メンテナンス｜不足 → フソク` as the draft, Sol confirmed the compound and Astra proposed ブソク. The sentence-initial `不足` control did not form a pair.

Persist Sol's compound verdict and Astra's full reading proposal, including its uncertainty flags. Record a separate voicing decision for each Astra proposal. An unchanged reading and a change limited to the initial kana's voicing are recorded as distinct outcomes. If the proposal has no review flags, store it as `accepted_reading` for this stage. Final proofreading can revisit it. A valid reading that differs beyond initial voicing sets `escalation_pending` for a later stage. A response without a usable reading is `unresolved`. The saved draft remains available alongside these decisions.

The Astra rendaku check caches a resolved decision for the exact pair of units after width folding and the full set of initial-voicing candidates. The key includes the model and instruction. When the right unit consists entirely of kanji, the key also includes any kanji immediately following it up to the first non-kanji character. The saved reading applies to the right unit. A miss for the longer key goes to Astra. Sol still checks whether each occurrence is a compound in context. A fresh Astra check highlights the right unit, even if it confirms the existing reading. A cache hit adds no rendaku highlight. Other reading, boundary and review notices still apply. Uncertain answers and changes beyond initial voicing stay out of the compound cache.

The issue importer records an explicit human voicing correction under the exact Astra compound key without changing the API cache. A unanimous human decision takes precedence after Sol returns `COMPOUND`. Conflicting decisions leave the reading for review. A correction inside a single lexical unit uses a separate key for the whole spelling and the dictionary-supported internal voicing contrast. It applies only to those reading variants. The private review ledger stores the decisions separately by occurrence. The annotator uses `local-data/review-import/state.json` by default. Set `YOMI_REVIEW_STATE` to use a ledger at another path. Waiting Pages documents with a matching saved scope can be updated without running the API again.

Skip both the compound check and the Astra check when the left unit is an adjacent `お`, `ご`, or `御` that Sudachi tags as a prefix with the corresponding reading `オ` or `ゴ`, as in `お｜寺` and `ご｜祈祷`. The initial reading assignment still supplies the reading for the right unit.

Set `お｜方` to `カタ` when the preceding unit is tagged as honorific `オ`. For adjacent pairs that Sol recognizes as compounds with `方`, confirm `カタ` or `ガタ` with Astra and use the same compound cache policy. This works even when the first reading was `ホウ`. Fixed and cached readings replace the blanket review highlight for that occurrence. A fresh check remains highlighted, and independent uses such as `行く方` keep the usual review highlight.

Split Arabic number–counter pairs with dictionary-attested initial-voicing alternatives go directly to Astra. Keep the full adjacent quantity in the marked span even when Sudachi separates a magnitude, as in `⟦７，０５０万｜本⟧`. The response is one ordered array of counter readings. Existing calendar exceptions and date ranges retain their separate handling. Counter decisions have their own cache keys. Context-sensitive counters such as `分` include the marked sentence in the key. `品` bypasses both the compound cache and the API response cache. For cacheable Arabic counters, the first waiting occurrence of each normalized quantity, counter and reading is a confirmation point even on an Astra cache hit. For example, 100石 and 300石 share the same quantity class, but コク and ゴク require separate reviews. The Pages index stores pending positions and completed review receipts independently of the model cache. On approval the final reading is recorded. Skipping or correcting the first occurrence moves the original reading’s flag to the next eligible example. Uncached exceptions such as 品 keep their per-occurrence checks.

An adjacent kanji number ending in 一・四・六・七・八・九・十・百 and a dictionary counter go directly to Astra. This includes 数十 and 数百. A dictionary counter written in katakana, such as キロ, also triggers the check after a kanji number even though the kana have no reading request ID. Astra supplies both readings, including changes on the numeral side such as `十｜個 → ジュッ｜コ` and `四｜時 → ヨ｜ジ`. Visible kana must match exactly after width normalization and stay ruby-free. Keep the original boundaries, including those inside a longer numeral.

For regular tens and hundreds, cache the ending and counter reading. Reconstruct the numeral from its spelling. For example, a ジュッ decision for 二十キロ yields サンジュッ for 三十キロ. A ヒャッ decision yields サンビャッ for 三百 and ロッピャッ for 六百. Retain exact keys for other forms, unexpected readings, 二十歳 and 二十才. An uncertain answer never seeds this cache. `分` keeps its sentence-specific key. `品・間・巻・袋・文・棟・足` bypass both caches. Date forms with 日 or 月 and lexical 一人 and 二人 keep their earlier handling. A final 一 in a larger quantity still participates, as in `二十⟦一｜人⟧`.

Pages separately records the first reviewable occurrence of each ending decision, including both readings. Both units receive a review point on first publication, even on an API cache hit. Later occurrences retain independent flags such as boundary corrections. Counters that bypass caching are checked every time. Explicit human corrections take priority over cached answers for matching pending and future pairs. Conflicting corrections require review. Skipping, reverting or resegmenting the source withdraws its vote.

Regular integer counter readings share a cache key by counter and numeric ending. A nonzero ones digit stays as is, so `3万21本` shares `1本` and `3万21杯` shares `1杯`. For trailing zeros, use the last spoken unit. For example, `3万20本` shares `10本`, and `７，０５０万本` and `30万本` share `万本`. The request on a miss keeps the original quantity and its sentence. Zero has its own key. Decimals, leading-zero strings and unrecognized number forms retain the exact number. Context-sensitive counters such as `日` and `分` retain the full marked sentence, and lexical forms such as `1人` and `20歳` have distinct entries.

### Reading conventions in the reviewer

The browser highlights a short list of convention-dependent readings as review points. For example, it shows a note under sentences containing `礼拝` even when the reading agrees with the Sudachi baseline. These notes count for `確認ポイントのない文を隠す` and are generated at display time from the source text. Convention notes and web evidence use one footnote sequence per sentence, in source order. Evidence and notes covering the same text share a marker. Repeated mentions with the same spelling, reading, and search evidence link to the first mention’s footnote. Keep the wording grounded in usage, including overlapping conventions such as legal `いごん` and public-facing `ゆいごん`. [Jōdo-shū dictionary](https://jodoshuzensho.jp/daijiten/index.php/礼拝) · [United Church of Christ in Japan](https://uccj.org/newaccount/3308.html) · [Kanagawa Bar Association](https://www.kanaben.or.jp/profile/case/2019/08/post-52.html)

### Frequent readings from completed reviews

At the start of each new batch, the worker reads the issue worker’s local Pages checkout and saves `reading-defaults.json` in the batch directory. Every later round uses that same table, even when new reviews arrive. A worker without a local review history starts with an empty table. For a standalone annotation run, pass `--reviewed-bundle PATH` to `yomi_annotation_pipeline.py`, where PATH is a Pages `docs` directory.

History is counted separately for each exact spelling, including each inflected form. All target readings must agree. Only occurrences without unresolved review flags count toward the thresholds. Skipped documents and sentences do not contribute. Spellings must contain kanji. Kanji numerals, proper nouns and entries supported only by the user dictionary do not qualify.

| Eligible unit | Clean uses | Distinct documents | Evidence |
|---|---:|---:|---|
| Existing whole-word route, at least two characters | 50 | 20 | One dictionary reading matching the full Sudachi B unit |
| Additional whole words, including single kanji | 20 | 10 | Same, with a system dictionary match and no JMdict conflict |
| Inflected verbs and adjectives without a whole-word entry | 10 | 5 | One unambiguous stem reading followed by hiragana endings, with no JMdict conflict |

For inflections such as `思い｜ます`, the postprocessed Sudachi span must already cover the whole word, and the original B pieces must reproduce both spelling and reading. An API merge alone cannot qualify. A different inflection needs its own history. The worker pins the eligible stems with the reading. Existing whole-word defaults retain their plain string format.

[The JMdict conflict table](../lexicon/history-reading-conflicts.tsv) lists system-backed spelling and reading pairs where JMdict gives a different or additional reading. The check applies to the expanded routes. For example, `表面` has both `ひょうめん` and `おもてめん`. Regenerate after changing the system dictionary or JMdict with `python scripts/build_yomi_history_conflicts.py PATH_TO_JMDICT_JSON`. The worker needs only the generated table. It is adapted from the [same JMdict release as the reviewed B entries](#reviewed-b-entries), © James William Breen and the Electronic Dictionary Research and Development Group, under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). The generator normalizes readings to katakana, honors spelling restrictions, and retains conflicting Sudachi proposals.

Name handling and selection of a representative occurrence for linked expressions run first. Even unresolved names stay outside this shortcut. The initial Sol request keeps the word visible and omits its number. The draft records the local reading in `history_reading` and keeps its unit ID for ruby alignment, counter and rendaku checks, and human review.

### Name reading prefills

After boundary and masking checks, Sol lists kanji-containing names of people and fictional characters in the remaining selected sentences. Each exact spelling gets one proposed split per document. Sol supplies readings for familiar names identified from context. It can also propose the standard reading of a common Japanese surname when the text gives only the surname and lacks a useful search clue. The pipeline uses that reading if Sudachi has the same single surname reading and the inventory contains no full name with that surname. The reader labels it `姓の一般的な読み`. For other names Sol searches for identity and readings of the supplied parts. An unresolved part stays blank in the name receipt. A provisional reading from the ordinary reading pass remains a review point even if it matches Sudachi. The reader shows a footnote explaining that the search could not verify it. A later search with supporting evidence can clear that flag.

A verified part prefills a matching unit after the visible-kana check. When several verified parts cover one unit, split it at the verified boundaries unless an approved join or dictionary entry protects it. These units are omitted from ordinary reading requests. Name decisions and calls are stored in the local draft receipt and use the shared API cache.

If a search verifies a complete name and a part covers several consecutive units, keep those units and distribute the verified reading across them. The allocator respects the supplied part boundaries, visible kana and dictionary readings. One unknown part can take the unique remainder. An unwritten linking ノ belongs to the preceding unit, as in `早天羅（さでらの）｜比売（ひめの）｜神（かみ）`. These contextual readings are excluded from dictionary proposals. When the allocation is ambiguous, Sol may divide the fixed reading without changing it. A mismatch after ordinary reading review flags the name for human review. The source appears once for the whole span. Incomplete searches, crossing boundaries and deliberately unannotated digits retain their ordinary processing.

When a surname's identifying clue explicitly refers to a unique two-part full name in the same document, look up the full name first. Reuse its surname reading only if both parts are verified and the findings or source gloss supply the kana. Keep the evidence with the shorter span and record `reused_from` in its lookup receipt. Ambiguous clues, conflicting source readings and incomplete evidence still trigger an individual search.

Names accepted from the model's knowledge display the informational footnote `著名人判定（検索なし）` while the displayed readings match the accepted name. Repeated mentions share the footnote number within a sentence.

When a name search identifies the person but supplies no URL citation, the pipeline can use an explicit reading beside that exact name in the source document. The full reading must match, including the division into parts where the source gives one. A conflicting reading or an incomplete match leaves the ordinary review path in place. The footnote quotes the source with its sentence number and covers the whole name.

For linked expressions, the document inventory runs before reading assignment. The pipeline reads one representative occurrence, applies its reading to the other occurrences' boundaries, and searches the full expression once if reading review calls for a search. It attaches the same evidence to occurrences that retain the verified reading. If an occurrence cannot use that reading with its current boundaries, it remains a review point and retains the group's reading for reference. Dictionary review makes one decision for the linked spelling and reading in the document. Each occurrence keeps its own split and review controls.

The importer combines adjacent marks for detailed review. It asks once per linked expression and relative range in a document, then shares the proposed boundaries, readings, explanation and sources across matching occurrences. Separate marked ranges within the same expression get separate answers. The importer groups the marks before splitting requests into batches. Detached occurrences, ranges extended outside the group and later comments get independent reviews.

A search that leaves a displayed reading provisional adds the footnote `検索で読みを確認できなかったため、暫定です。` The reading still requires review.

### Targeted reading review and web lookup

Run this stage on the draft reading and rendaku receipts. Sol with low reasoning sees each flagged unit in its sentence, up to two neighboring sentences on each side, and the draft and dictionary candidates. It can choose a contextual reading, request a specific lookup, or leave the unit for review. For a lookup, the same model receives the complete source document with the target marked at its verified offset.

When the reading API proposed ナド for a standalone `等` and it remains ナド after review, Sol gets the full sentence with that occurrence marked. It prefers トウ when either reading is natural and can retain ナド in context. The alternate reading stays selectable. The call uses the shared API cache, and a malformed response leaves the existing reading in place.

```sh
umask 077
python scripts/yomi_reading_review.py readings.json rendaku-review.json source-documents.json reviewed-readings.json \
  --html reviewed-readings.html
```

The source manifest contains a `documents` array. Each document has a `sentences` array of `{"number": ..., "start": ..., "end": ...}` entries, using the draft sentence IDs and Unicode code-point offsets. Provide the original full `text` and optional `url` for documents cleared for lookup. A document can carry sentence offsets alone for contextual review. If the full text is unavailable or the document has a privacy hold, a lookup request stays in review.

The output preserves the original reading response and saves the triage reason, Japanese search findings, citations, and actual search actions. Page opens are counted separately from search queries. A provisional search reading ending in `?` stays in review. Before updating a draft, the stage checks visible kana and rebuilds ruby for the affected sentences.

### Readings eligible to skip lookup

This section records the exploratory shortlist. Reading assignment sends all eligible units to the API and uses the same numbered form for common and uncommon readings.

Consider a list of about 100,000 entries whose readings can be assigned without case-by-case lookup. Each entry would give the written form and its approved katakana reading. Start with candidates such as `義務 → ギム` and `国際 → コクサイ`. Treat a spelling like `健康` as ambiguous on its own because it also occurs as a personal name. If a reading is safe only in a specific use, require positive evidence for that use before skipping lookup. An uncertain match follows the ordinary reading workflow.

Use the prepared sentences to estimate the fraction of reading units this would cover. Once the regular lookup cost is known, compare the savings with the effort to build and maintain the list. Measure any increase in reading errors that escape review on held-out examples, especially names and compounds. The 100,000-entry figure is a provisional target. Expand the list as far as the measured savings and error rate justify.

Limit the default-reading shortlist to kanji and kana, including the prolonged sound and kana or kanji iteration marks. Leave digit-by-digit kanji sequences of two or more characters to the numeric or contextual reading rules. This includes `一二三八`, `二〇二四`, and forms with `○` or `◯` used as zero. Forms with place-value units such as `十` or `千`, for example `二千二十四`, are outside this particular exclusion and still follow the ordinary numeric rules. Lexical uses such as `七五三` and the given name in `加藤一二三` can still receive readings through contextual annotation. [Numeric rules](numbers-and-repair.md)

A local shortlist uses prepared units from the 100,000-sentence FineWeb2 draw and folds width variants. Apply each approval to the exact written form, including its inflection. Distinct verbs can produce the same written inflection. For example, `勝つ`（カツ） and `勝る`（マサル） can both be written `勝って`, with readings カッテ and マサッテ. Give the inflected form its own ambiguity test. Keep surfaces with exactly one distinct Sudachi reading for the first test. A cutoff of 20 occurrences across at least 10 documents yields 3,077 candidates and 247,135 occurrences, about 43.6% of units containing a reading target. At 50 and 100 occurrences the same document cutoff yields 1,355 and 644 candidates respectively. `義務` occurs 44 times across 35 documents, and `国際` occurs 110 times across 82 documents.

A comparison against exact unit spans in the 7,000-sentence BCCWJ set found 17 divergent readings across three of the 2,696 candidate surfaces attested there. For example, `1日` had only `ツイタチ` in the exact dictionary lookup and also appeared as `イチニチ` in the benchmark. Treat dictionary uniqueness as a shortlist criterion. Test the resulting words across independent contexts, with extra attention to dates, names, and other contexts where a common reading can have an alternative.

The [merge-aware shortlist command](../scripts/yomi_single_reading_candidates.py) replays current preparation and recovers the original Sudachi parts of each exact written form. It checks alternate readings of each part with the same grammatical role and inflection, even when they belong to different base verbs. It combines this evidence with whole-form dictionary entries, reviewed numeric readings, and optional BCCWJ readings. `勝って` is excluded because `勝っ` can be カッ or マサッ. The annotation Sudachi user dictionary supplies the missing カ- entries for `描く` and its modern godan inflections. Both readings are available to candidate lookup, with a slightly higher word cost for the new entries so the initial Sudachi analysis keeps its previous preference. The shortlist uses the new dictionary entries directly. `描写` is assessed on its own. [漢字ペディア on 描く（かく）](https://www.kanjipedia.jp/sakuin/doukunigi/items/0000923000)

At 20 occurrences in at least 10 documents, the merge-aware replay yielded 3,459 candidates covering 272,256 reading-target units (48.1%). Of these candidates, 378 had merge evidence and no whole-form dictionary entry, including `思います` and `食べた`. `健康` remains a control for the later contextual reading test. The shortlist records the evidence for each form and its alternatives.

A surface-only GPT‑6.2 Sol pilot checked the 100 most frequent forms plus `健康` (rank 108), in batches of up to ten and with Sudachi readings hidden. It flagged five forms with alternative readings and passed `健康`. A separate prompt focused on real personal names returned three review flags and also passed `健康`. Independent records attest `健康` as タケヤス and confirm the name-focused review flag for `先生` (surname センジョウ). Keep both spellings out of unconditional lookup shortcuts. The API verdicts are screening evidence. A passing verdict still needs validation on held-out occurrences before it can approve a shortcut. [Okinawa Prefectural College of Nursing](https://www.okinawa-nurs.ac.jp/gp/houkatsu/siryo/H24%20%E6%88%90%E6%9E%9C%E5%A0%B1%E5%91%8A%E6%9B%B8%EF%BC%88%E5%88%86%E5%89%B2%EF%BC%89PDF%E7%89%88/34%20%E8%B3%87%E6%96%99%EF%BC%98%E3%82%B7%E3%83%B3%E3%83%9D%E3%82%B8%E3%82%A6%E3%83%A0%E9%85%8D%E5%B8%83%E8%B3%87%E6%96%99%40.pdf) · [Shinano Grandserows roster](https://www.grandserows.co.jp/wp/wp-content/uploads/2018/01/ea740d38faeb837066dd8551cbd44477.pdf)

The follow-up ran GPT‑6.2 Astra on the same 101 forms, again with Sudachi readings hidden. The short prompt asked whether a lexical alternative could appear on first mention without ruby in modern Japanese, including specialist writing. A personal-name alternative required a real bearer regardless of ruby. Astra returned 75 passes, nine failures, and 17 reviews, with 24 verdict changes against the general Sol pass. `健康` moved from pass to review without Astra identifying タケヤス. `点` moved from fail to review because Astra supplied no clear use of a different reading for that exact unit. These changes reflect both a different model and a different prompt.

Manual adjudication changes Astra's verdict on `以下` from fail to pass for modern lexical usage. The historical dictionary dates the spread of イカ to around the end of the medieval period and records イゲ as the older reading. Astra's `以下略` example lacks evidence of modern use with イゲ. In future screening, require a contemporary usage example for a lexical failure, including for specialist readings. Classical quotations and historical dictionary entries can document a reading's history. [Seisenban Nihon Kokugo Daijiten](https://kotobank.jp/word/%E4%BB%A5%E4%B8%8B-430846)

An Astra rerun on the same 101 forms excluded historical or exceptionally rare lexical readings and kept the separate test for attested personal names at any frequency. It returned 94 passes, five failures, and two reviews, with 20 verdict changes. `以下` and `点` moved to pass. The new prompt also passed `健康`, missing the independently attested タケヤス, and identified センジョウ for `先生` without confirming a bearer. Both name collisions retain their independently confirmed status. The raw model verdicts measure the prompt's behavior and leave shortcut approval to separate validation.

## Repairs and the benchmark editor

Open the sentence with paragraph context. A tap selects a dictionary candidate, direct entry supplies a missing reading, and a long press rejects a reading. Let the reviewer expand the selected region when the correction crosses a boundary, undo a change, or request a targeted API repair on eligible sources. Preserve which source spans the reviewer actually inspected. A proposed repair may change morpheme boundaries inside that region. Accept it only when the replacement spans exactly cover the selected original text and the resulting ruby can be reconstructed. A corrected reading of 一日 becomes another candidate for future occurrences. [Reference interaction and repair](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/docs/PIPELINE_DESIGN.md#L1941-L1996) · [Reference correction reuse](https://github.com/hiroshi-manabe/yomi-corpus/blob/774b5230de4c4f0530502cdb2e33d17502b3cb60/docs/WORKING_PIPELINE.md#L3384-L3415)

For benchmark work, the editor needs a blind pass that hides model predictions and production highlights, followed by comparison and adjudication. Keep imported readings, dictionary suggestions, unresolved cases, human decisions and accepted variants distinguishable. Score the whole reading and its ruby placement separately. A correct reading with ruby on the wrong character is a display error. Record ordinary review routing before the blind audit so that an error first spotted by the auditor counts as an error that escaped ordinary review.

Let benchmark annotators mark the reference correction groups on the original text, including multiple groups inside one morpheme. For 社会保障, one decision concerns 社会 and the other concerns 保障. Match a production review action to the affected group or groups by source range and the reading actually offered for correction. Different numbers of taps for the same correction leave its scoring weight unchanged. [Correction-unit examples and scoring](bccwj-and-benchmark.md#measure-errors-that-never-reach-review)

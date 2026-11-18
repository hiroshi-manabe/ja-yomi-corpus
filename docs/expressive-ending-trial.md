# Recovering expressive Japanese sentence endings

The automatic grammatical-ending check excludes a complete utterance if its last spoken characters are an expressive っ, a small hiragana vowel, or a hiragana followed by ー, 〜 or ～. Both the ordinary body route and every recovery route need a recognized predicate at the end. Closing quotation marks and punctuation can be removed for that test. These characters cannot. Separately reviewed additions can still include them.

Constructed three-turn conversations isolate this effect. The original guarded, polished and precision policies and both pre-cap filters retained `明日も楽しみだな。`, `「びっくりしたよ！」` and `「明日も来てくださいね。」`. The marked variants `明日も楽しみだなぁ。`, `「びっくりしたよっ！」` and `「明日も来てくださいね～。」` all failed at the guarded stage. The spellings can survive before a comma, as in `「あっ、そうなんだね。」`, `「ねぇ、どうしたのかな。」` and `「ね～、もう行くのかな。」`. Removing the marker from `また来てね～。` still leaves a natural て＋ね ending that the original finite patterns miss. [Synthetic checks](../scripts/test_expressive_ending_trial.py) · [Published source and selection frequencies](colloquial-spelling-audit.md)

## Trial

The alternative first tries the normal predicate. If that fails, it can ignore one or two terminal expressive characters for that test alone. The small vowel or length mark must follow hiragana; っ can also follow a kanji. The sentence, its neighbors, all coordinates, and the spelling used downstream remain the original source. All existing body and dialogue prerequisites still apply. The comparison arm starts with every ending that matches the published orthography audit on the same pages.

We used only the two fixed development cohorts. Of the 11,104 reserved rows, 3,129 privacy-screened pages had a saved polished sentence and supplied 147,892 original fragments. An existing polished sentence establishes that the whole source passed the pinned semantic campaign screen. The trial also rechecked the original whole-source qualification, private-context and surface rules, masked neighbors under the candidate grammar, the precision policy including its actual per-source fluency outcome, the line-wrap boundary rule, and the exact corroborated campaign. The separate document-cap result ranks the complete alternative set of body-eligible spans with the original three-per-document seed before intersection with the subsequent checks. The eventual global identical-surface cap and addition of reviewed supplements are outside this trial. [Rules and replay](../scripts/expressive_ending_trial.py)

## Results

| Terminal form | Every match on cleared pages | Every match after common final checks | Alternate grammar and final checks, before document cap | Alternate grammar, final checks and document cap |
|---|---:|---:|---:|---:|
| っ | 206 | 200 | 1 on 1 site | 1 on 1 site |
| Hiragana plus ー／〜／～ | 1,141 | 1,114 | 100 on 44 sites | 57 on 35 sites |
| Hiragana plus ぁ／ぃ／ぅ／ぇ／ぉ | 388 | 374 | 50 on 24 sites | 25 on 14 sites |

The original automatic selection had zero terminal matches. Source decisions for all 594 pages containing potential matches could be recovered from their actual polished and precision entries. A retained precision entry outside explicit fluency exceptions establishes that the source passed the fluency check. If the precision stage removed every such entry that otherwise qualified, the source failed fluency. The result is checked against **all** recorded entries on that page. Site counts use the same grouped hostnames as the coverage report. Counts for different spellings can include the same site or document. [Counts by occurrence, document and site](expressive-ending-trial.json)

### Blind contextual review

Two AI reviewers independently rated the same 61 centers, with up to two original fragments on each side and the selection arm hidden. A deterministic hash draw selected at most twelve distinct documents from each spelling in each arm. The sample excluded all primary groups in shards 0–3, the previously displayed documents from the two orthography audits, and the documents from their quotation census. This left one eligible terminal っ in the alternate-grammar review and twelve each of the other two forms. The second arm samples only the additional matches admitted when the alternate grammar and passage requirements are dropped; it represents the marginal cost of relaxing those checks. Both arms keep the common whole-source and final exclusion checks.

| Blind arm | Reviewer 1 usable | Reviewer 2 usable |
|---|---:|---:|
| Alternate grammar and final checks, before cap | 22/25 | 25/25 |
| Additional unrestricted fragments passing common final checks | 21/36 | 20/36 |

Both reviewers accepted the recovered terminal っ. For length marks they accepted 11/12 and 12/12, and for small vowels 10/12 and 12/12. The three disputed cases in this arm involved a prefixed explanatory label, a repeated particle within a parenthesis, and two thoughts run together. Relaxing the passage and grammar requirements brought back broken quotations and fragments of a following sentence, affiliate navigation, and list headings. Both reviewers agreed on 56 of 61 detailed labels. The arm sizes are small and deliberately stratified by form; they do not estimate a corpus-wide error rate. Review labels and sites are reported in aggregate.

These results support a separately checked recovery path for the two vowel-lengthening spellings. The alternate grammar still missed so many terminal っ expressions that individually reviewed supplements offer stronger coverage of that form. The intact response `また来てね～。` illustrates one limitation: its ordinary grammatical form itself falls outside the finite-ending vocabulary. The trial does not resolve whether a larger production rescue would attain the observed quality in different source cohorts.

### Replay

Run from the project checkout with the environment and state directory described in the production runbook. The command repeats the aggregate measurement and deterministic draw. Add `--review` for a fresh blind review. The second reviewer in this study received the same shuffled contexts through a FIFO in a private temporary directory. Only aggregate verdicts and an ordered-draw digest were saved. [Environment](reproduce-selection.md)

```sh
"$py" -B scripts/expressive_ending_trial.py "$work" --semantic-model "$ruri" --precision-model "$rinna" --output /tmp/ending-trial.json
"$py" -B -m unittest discover -s scripts -p 'test_expressive_ending_trial.py'
```

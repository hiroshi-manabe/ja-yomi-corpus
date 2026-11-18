# Colloquial spelling and dialogue in the precision selection

Across **5,817 privacy-cleared q5 sentences**, 113 contained parenthesized laughter, 80 ended in Latin or fullwidth `w`, and 34 put a question or exclamation mark immediately before a Japanese closing quote. None ended in expressive hiragana **っ**, a hiragana character followed by **ー／〜／～**, or hiragana followed by **ぁ／ぃ／ぅ／ぇ／ぉ**. The same absence was already present in q4. These are counts in two development cohorts from nine completed shards. A corpus-wide census is separate. [Full counts, document and site support](colloquial-spelling-audit.json)

The two disjoint cohorts contain 11,104 previously reserved source documents. They combine the original 6,912-row line-wrap validation with 768 precision-preflight rows and 3,424 conservatively reserved line-wrap neighborhoods. Q4 saved 6,664 occurrences and q5 saved 5,944. Reapplying whole-page qualification, q5 privacy checks and fragment screening leaves 6,531 and 5,817 occurrences respectively. The source comparison uses all 147,892 original fragments on just the 3,129 cleared pages that contributed at least one q4 sentence. The q5 examples precede the global identical-surface cap. Sample frequencies are occurrence-weighted and source domains can repeat across cohorts.

| Surface feature | Original fragments on q4-contributing pages | q4 saved and cleared | q5 saved and cleared |
|---|---:|---:|---:|
| Contains hiragana っ anywhere | 38,049 | 2,680 | 2,405 |
| Hiragana っ at the utterance ending | 206 | 0 | 0 |
| Hiragana plus length mark at the utterance ending | 1,141 | 0 | 0 |
| Hiragana plus small vowel at the utterance ending | 388 | 0 | 0 |
| Hiragana plus length mark before an internal or final pause | 1,325 | 6 | 6 |
| Hiragana plus small vowel before an internal or final pause | 631 | 14 | 14 |
| Parenthesized 笑 | 861 | 116 | 113 |
| Terminal w or ｗ after Japanese text | 571 | 83 | 80 |
| Terminal question mark | 5,336 | 345 | 325 |
| Terminal exclamation mark | 10,558 | 240 | 226 |
| Question/exclamation immediately before 」 or 』 | 1,173 | 35 | 34 |
| Terminal 。 | 85,069 | 5,453 | 4,789 |

**What the characters are doing.** A retained gardener’s comment stretches an interjection before a comma, then ends with laughter. A comment on choosing a gift stretches the inner thought before returning to the reporting verb. These demonstrate the spellings inside usable sentences. In the terminal rows, the marked sound must be the last spoken content, allowing following punctuation, closing quotes, parenthesized laughter and terminal w. The `w` count requires a Japanese letter or punctuation mark immediately before it. General lexical uses such as a past verb with っ or the word 笑顔 are broader categories.

**What the dialogue looks like.** One center per source document was read for all 18 documents in the primary cohort with a question/exclamation before a closing Japanese quote. At least five had an actual adjacent exchange, including an interview about the size of a bicycle wheel, a question about visiting a hall, a proposed trip upstairs, and dialogue in fiction. Other examples were a recruitment pitch, a headline, hypothetical objections or fragments of a longer sentence containing a quotation. The second cohort also included an exchange about a fishing venue. Quotation marks alone cannot measure conversation. Independently, a retained hands-on repair explanation ended with parenthesized laughter, and a reader replied directly to a food reviewer using terminal ｗ.

**How splitting affects the denominator.** The original extractor attaches a consecutive run of `。！？!?` and recognized closing quotes or parentheses to the preceding text. A line that begins with stops, or consists of them, can still create a punctuation-only fragment. We counted 146 such raw fragments and zero in q4 or q5. The three rare endings each occurred on many source documents. Their absence among saved centers cannot be explained by counting punctuation as a separate saved sentence. The body and recovery routes require an explicit finite-predicate spelling at the end of a candidate. Forms such as `ねぇ` and `だっ` can fall outside those patterns even when the utterance is complete. [Extractor](../scripts/fineweb_pilot.py) · [Body predicate gate](../scripts/body_selection.py) · [Recovery routes](../scripts/body_recovery.py)

The final uniform quality panel has 120 FineWeb2 occurrences. If the proportions in these two development cohorts carried over, it would average roughly 2.3 parenthesized-laughter marks and 0.7 question/exclamation marks immediately before closing quotes. These figures make no prediction about the actual sealed draw. The reviewed counts and source meanings distinguish common informal writing from the three terminal spellings for which this sample provides no retained witness. The final contextual review separately codes usable dialogue and informal writing. [Final register review](context-register-review.md)

To repeat the counts, pass the private state directory and use `--frame primary` or `--frame additional` with `--output FILE`. The optional `--show` displays only previously reserved, privacy-screened contexts in the terminal. [Diagnostic](../scripts/audit_colloquial_spellings.py)

## Reviewed alternatives for the three missing endings

Nine optional FineWeb2 sentences give three examples of each ending, each from three distinct coarse sites. Together they come from eight pages on seven coarse sites. One film review supplies two different forms. A separate blog shares the same hosting domain. The writer's marked sound is the last spoken character in every case, followed by punctuation. [Candidate coordinates and review record](colloquial-ending-candidates.json) · [Source replay counts](colloquial-ending-candidate-replay.json)

| Ending | What the source actually says |
|---|---|
| Hiragana っ | A Nagasaki traveler imagines a jump into the Bakumatsu period, a fictional character tells herself to forget something, and a film reviewer questions a character’s action. |
| Hiragana followed by ー or ～ | A motorcycle hobbyist replies about a tire scratch, a manga reviewer addresses a fictional character, and a film reviewer stretches the last syllable of an enthusiastic verdict. |
| Hiragana followed by a small vowel | A keyboard reviewer objects to the feel of a keypad, a blogger recalls keeping a notebook, and a writer wonders about urban housing shortages. These examples cover ぇ and ぁ. |

The search used the previously reserved 6,912-document cohort. I read each proposed sentence in its original paragraph and reviewed the full page for its purpose and any sensitive personal material. The replay checks the pinned source and original fragment, the public-source and privacy screens, q5 precision checks, line-wrap and locality checks, and the surface/site digests. All nine were absent from the existing q5 coordinates and from the 23 earlier web additions. A further short-listed sentence about blogging failed the precision check and was dropped. This is targeted coverage of forms already observed to be missing. It cannot estimate how often these spellings occur in good Japanese web prose.

With the private selection state and its existing model, the following command reproduces the aggregate receipt. The proposal is separate from the running selection and can be considered at assembly after independent contextual review. [Replay utility](../scripts/verify_colloquial_supplements.py)

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
"$state/runtime/selection-py311/bin/python" -B scripts/verify_colloquial_supplements.py \
    "$state" docs/colloquial-ending-candidates.json
```

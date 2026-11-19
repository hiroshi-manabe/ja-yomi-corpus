# Two technical spellings after the reviewed quality corrections

The exact spelling **ユーザーエクスペリエンス** survives in six precision-selected sentences at six sites outside the initial sample. The three-copy limit preserves all six. One occurrence on a previously reserved page could also be verified as coherent technical writing.

## Initial matched sample

ユーザーエクスペリエンス appeared 28 times on 14 of 54,000 original FineWeb2 pages. None of the 27,496 precision-selected sentences from those pages contained it. The comparison spelling **テクノロジー** survived in ten sentences from ten sites. Neither of the two individually reviewed malformed occurrences belonged to these groups. [Reviewed corrections](precision-production-preflight.md) · [Occurrence fingerprints](reviewed-malformed-omissions.json)

| Exact spelling | Original occurrences | Original pages | Original sites | Precision occurrences | Precision sentences | Precision pages | Precision sites |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| ユーザーエクスペリエンス | 28 | 14 | 14 | 0 | 0 | 0 | 0 |
| テクノロジー | 540 | 349 | 312 | 10 | 10 | 10 | 10 |

The spelling disappeared at the initial guarded selection (Q2). Nine of the 14 source pages supplied no selected sentence. The other five supplied sentences from elsewhere on the page. All five still contributed at least one sentence at Q5. Across the same groups, the control spelling テクノロジー appeared in 14 guarded sentences, 12 polished sentences (Q4) and 10 precision sentences (Q5), each time on as many distinct sites. The three selections contained 41,484, 30,904 and 27,496 sentences overall.

The frame uses the previously specified matched group in each of FineWeb2 Japanese shards 0–53, selected by `group_number` with seed `20261119730` at revision `af9c13333eb981300149d5ca60a8e9d659b276b9`. For the source counts, examine the complete original page. For a saved selection, recover each sentence by its source offsets, verify its digest and examine only that sentence. Count matches from `kana_balance.CARRIERS.finditer(text)` equal to the literal spelling before normalization. Each repeated use counts as an occurrence. Distinct page counts measure how widely a spelling appears, and grouped hostnames approximate distinct sites. Q5 contributed 13,007 pages. These counts describe the original 54 groups before final assembly. [Matched frame definition](../scripts/compare_precision_coverage.py) · [Katakana run boundaries](../scripts/kana_balance.py) · [Site grouping](../scripts/register_audit.py)

The Digital Agency writes 「このように、ユーザーエクスペリエンスは、それ自体を直接デザインすることはできません。」 on PDF page 16 of its October 2025 usability guide. This independently published example confirms the exact spelling in complete technical prose. [デジタル庁『ユーザビリティ導入ガイドブック』DS-671.1, PDF p. 16](https://www.digital.go.jp/assets/contents/node/basic_page/field_ref_resources/e2a06143-ed29-4f1d-9c31-0f06fca67afc/91365885/20251016_introduction_to_usability.pdf#page=16)

## Search beyond the matched sample

In 755 further previously assessed groups across 20 completed shards, 181,083 of 755,000 source pages contributed 383,485 precision-selected sentences. Seven sentences contained the exact spelling. One was the independently diagnosed malformed occurrence. The verified line-wrap mask and place-substitution rule removed none of the seven. The six eligible occurrences each came from a different page and a different grouped site. [Aggregate counts and source commitments](selected-ux-spelling.json)

Each of the six complete sentence texts occurred exactly once among all 3,497,082 polished entries in 175 shards. None occurred in the 65 approved web additions. Precision selects a subset of the polished entries, so no duplicate can displace any of these six under the configured three-copy limit. The recorded proof establishes a lower bound of six occurrences at six sites under that recipe. Direct membership in a completed assembled inventory is a separate check. [Full duplicate-count proof](ux-exact-run-cap-bound.json)

One of the six pages was already reserved from the fresh quality review. After whole-page and surrounding-text privacy checks, a reader verified that its selected sentence was complete and coherent. In an announcement for a website-building workshop, the writer discusses user experience alongside mobile-first design and writing for readers. The prose uses elaborate honorifics typical of an event announcement. The five other occurrences establish spelling and site support through source offsets and digests. They have no contextual quality verdict.

The search traversed at most the first 24 completed shards in numerical order. Within each shard it gave priority to groups containing more pages in the auditor’s fixed historical reservation, breaking ties by group number. It omitted the matched group and the register, preflight, prospective and final rejection groups. It stopped after completing the first group that supplied the sixth distinct site. Because the sample size depended on the number of hits, estimating corpus-wide frequency would require a separate sample. Each witness matched the complete katakana run in both the stored sentence and the unsliced source page, with one code-point boundary check on each side and no normalization. [Source replay](../scripts/verify_selected_katakana_run.py)

Run from the project root with the existing private selection state. The first command verifies the original groups in memory and writes an aggregate receipt and a private list of positive hashes. The second checks duplicate competition across all polished shards locally.

```sh
state="$HOME/Library/Application Support/ja-yomi-corpus"
out="$(mktemp -d)"
py="$state/runtime/selection-py311/bin/python"
"$py" -B scripts/verify_selected_katakana_run.py "$state" \
  --spelling 'ユーザーエクスペリエンス' --output "$out/summary.json" --commitments "$out/hits.json"
cmp "$out/summary.json" docs/selected-ux-spelling.json
"$py" -B scripts/verify_katakana_survival.py --state "$state" "$out/summary.json" "$out/hits.json" \
  --output "$out/cap.json"
cmp "$out/cap.json" docs/ux-exact-run-cap-bound.json
```

Once assembly finishes, use the completed selection and work directories from the reproduction guide to check all six original occurrence identities directly. The private hash list below has the same canonical fingerprint as the replay-generated `hits.json`. [Selection paths](reproduce-selection.md) · [Offline membership check](../scripts/verify_katakana_survival.py)

```sh
"$py" -B scripts/verify_katakana_survival.py --assembled "$final" docs/selected-ux-spelling.json \
  "$state/release-candidate-02/ux-exact-run-witnesses.json" --output "$work/ux-exact-run-final.json"
```

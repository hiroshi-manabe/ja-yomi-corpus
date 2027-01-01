# Offline Japanese analyzer

Use `yomi_analyzer.Analyzer` to get the same local predictions as the [corpus benchmark](../scripts/benchmark_yomi_local.py). These are automatic comparison defaults. API answers and final human annotations can differ.

## Setup

From the repository root, use Python 3.11 and the pinned Sudachi packages. An existing environment with these versions works too.

```sh
repo="$(pwd -P)"
python3.11 -m venv "$repo/local-data/runtime/analyzer"
py="$repo/local-data/runtime/analyzer/bin/python"
"$py" -m pip install 'SudachiPy==0.6.11' 'SudachiDict-core==20260428'
export PYTHONPATH="$repo/scripts"
```

Analysis runs offline. A checkout with `scripts/` and `lexicon/` is sufficient. The first reviewed run builds the patched core and user dictionary under `local-data/lexicon/`, which must be writable for a cold start. Later workers reuse the generated files. A working corpus installation can also have local lexicon edits and saved B splits in `local-data/review-import/state.json`. A fresh clone uses the committed lexicon and no local decisions.

## Example from another working directory

```sh
cd /tmp
"$py" -B - <<'PY'
from yomi_analyzer import Analyzer

analyzer = Analyzer(reviewed=True)
r = analyzer.analyze("室内利用が主となる。", explain=True)
print(r.config_id)
for change in r.events:
    if change.after[0].surface == "主":
        print(change.rule, change.before[0].reading, "->", change.after[0].reading)

texts = ["交通の便が良い。", "朝の便に乗る。", "写真を撮りたい。"]
for r in analyzer.analyze_many(texts, level="untuned"):
    for u in r.units:
        if u.surface in {"便", "撮りたい"}:
            print(u.start, u.end, u.surface, u.reading, [t.surface for t in u.tokens])
PY
```

After the configuration ID the output is

```text
contextual-readings.json[right:と] ヌシ -> シュ
3 4 便 ベン ['便']
2 3 便 ビン ['便']
3 7 撮りたい トリタイ ['撮り', 'たい']
```

For a noun-pair or collocation miner, consume `r.units` and use `u.tokens` to obtain all contributing B tokens. For example, `[t.pos for t in u.tokens]` returns the POS sequence. In 撮りたい, `u.tokens[0].dictionary_form` is 撮る and the second token is the auxiliary たい. Choose a head according to the consumer's POS policy. The analyzer gives no single POS to a joined unit.

## Modes

| `level` | Boundaries | Readings |
|---|---|---|
| `"raw"` | Sudachi B as emitted | Original Sudachi readings, including symbol and unknown-token values |
| `"untuned"` | Deterministic preparation, including inflections, approved joins, numbers and kaomoji | Local defaults, lookup, compound and visible-kana rules, omissions and final numeric rules |
| `"tuned"` (default) | Also apply the learned boundary table | Also recover unambiguous dictionary entries, apply contextual preferences and the local classifier before finalization |

`Analyzer(reviewed=True)` uses the benchmark's reviewed Sudachi dictionary. `reviewed=False` selects stock core for tokenization and lookup in all three modes, including hyphenated designations. Both postprocessed modes still apply the corpus's shared rules and spelling corrections.

The benchmark and `analyze_spans(text, tuned=False)` disable both tuning passes for training export. To compare just the reading pass on identical prepared spans, set `boundary_tuned` explicitly in both runs. Compare by the source interval, since numeric finalization can still depend on the reading.

```python
text = "この他にも例があります。"
for level in ("untuned", "tuned"):
    r = analyzer.analyze(text, level=level, boundary_tuned=True)
    print({(u.start, u.end): u.reading for u in r.prepared_units})
```

Both runs give ホカ for 他. Use `boundary_tuned=False` for fixed deterministic boundaries. Raw mode has no boundary override.

## Interpreting results

- `r.tokens` holds all original tokens. Each has `start`, `end`, `surface`, `reading`, the full six-field `pos`, `pos_id`, `dictionary_form`, `dictionary_id` and `is_oov`.
- `r.prepared_units` shows the values before the final reading view and numeric decisions. `r.units` gives final values. In raw mode both views show the raw tokens. All offsets use Python's `text[start:end]`, including whitespace and supplementary characters. A token split across multiple units appears in each unit's `tokens`. A zero-width expansion such as ガイシャ in ㍿ stays attached to the preceding character.
- Final readings include visible kana. `reading is None` can mean an unresolved target (`method == "missing"`), intentional omission (`intentionally_unannotated_kanji_numeral` or a silent `w_reading`), or `no_reading_target`, e.g. punctuation or a bare digit. Keep those units when reconstructing the text. The empty string yields no units.
- `explain=True` records `r.events` in order. Each event gives `stage`, `rule` and `before` / `after` tuples covering the same text. Boundary events describe layouts before reading assignment. Reading and numeric events include the old and new values. For example, 3年間 has a `quantity_readings` event from 年間（ネンカン） to 年（ネン） and 間（カン）. With tracing off, `events` is empty.
- `analyzer.analyze_spans(text, tuned=True)` is the benchmark's fast path when only the final `{(start, end): reading}` map is needed.

## Workers and reproducibility

Create one analyzer inside each worker and reuse it. Each worker owns a tokenizer and a bounded lookup cache. Pass an iterator to `analyze_many` to process one string at a time in input order. Each string is a single Sudachi input. SudachiPy 0.6.11 limits it to 49,149 UTF-8 bytes. Choose sentence boundaries upstream for longer documents. The analyzer never silently truncates or chunks text.

`analyze` raises the original exception. `analyze_many` stops on the first failed analysis and raises `yomi_analyzer.AnalysisError` with the zero-based `index` and local `__cause__`. To continue past bad inputs, call `analyze` inside your own per-input exception handler.

Save `r.config_id` with derived data. `analyzer.config_id(level="tuned")` also returns it before processing any text. The identifier covers the format version, dictionary variant, tuning switches, Python and Unicode versions, Sudachi packages, native binary and resources, core dictionary, local source and lexicon inputs, active reviewed B splits and enabled models. It excludes checkout paths, cache timestamps and explanation mode. Keep files fixed while workers run and restart workers after changes. Model tables are loaded once per process on first use.

## Verification

```sh
cd "$repo"
"$py" -B -m unittest test_yomi_analyzer test_yomi_reading_rules test_yomi_local_defaults test_yomi_learned_boundaries
```

For a local Pages bundle, compare both modes and optionally export the untuned training data to a **new** file.

```sh
"$py" -B scripts/benchmark_yomi_local.py "$bundle" --compare
"$py" -B scripts/benchmark_yomi_local.py "$bundle" --export "$new_jsonl"
```

The initial compatibility check compared against `83b4c1a` using 13 IME probes, 29 edge cases, 284 fixture strings and 1,000 local sentences. All 2,652 final maps matched under the same dictionary and B decisions, including missing readings. The CLI comparison, trial model, range and export outputs also matched byte for byte.

On the same 1,000 local sentences, one warm-up pass followed by five timed passes gave these median rates in sentences per second. The full result column includes converting the units back to the benchmark map. Explanations were off.

| Mode | Original benchmark | Shared span map | Full result |
|---|---:|---:|---:|
| Untuned | 2,322 | 2,248 | 2,099 |
| Tuned | 2,133 | 2,097 | 1,981 |

The measured worker used Python 3.11.13 on macOS arm64. Its tuned ID with local reviews was `yomi-1:reviewed:tuned-b1:eff7a6be3a7db6d347a4c8f02dc9e9b008fdd41a3654ae61bc1a8216eb90c5b0`. With the committed lexicon alone the tuned ID was `yomi-1:reviewed:tuned-b1:283e1a35d4f6cb7ff2b46c1cd7b0003783367b51fc0b35d0af7c23b9306095f3`. The original and shared implementations agreed in both environments.

## Contextual defaults for 主 and 種

After the compatibility check, the tuned pass gained context rules for two words in the [IME probes](../scripts/test_yomi_analyzer.py). These run before the learned neighbor preferences. Raw and untuned readings are unchanged.

| Context | Default | Contrast |
|---|---|---|
| 室内利用が主となる, 通信販売を主としている | シュ | 家の主と話す keeps ヌシ |
| 一国一城の主 | アルジ | The [fixed expression](https://kotobank.jp/word/一国一城の主-434099) keeps this reading in 一国一城の主となる as well |
| 収入は年金が主です | オモ | Both reviewed examples of が主です use オモ. This is a default for the predominant item, with an exception for personal subjects such as 私が主です |
| 別の種に分類される, 生物の種を分類する | シュ | 花の種を分類する keeps タネ. 分類 by itself is insufficient |
| 種をまく, 鞘から種を取り出す | タネ | A count such as ２種 still uses シュ |

Replaying 64,041 completed sentences at corpus-data revision `5f553ba0` against analyzer `168ace8` gave 15 additional matching readings in 14 sentences. All other readings and all boundaries stayed the same. Of 113 matching single-character spans, agreement rose from 15/30 to 24/30 for 主 and from 74/83 to 80/83 for 種. Sentence 44769 had a different boundary around 一粒種 and was excluded from those counts. These are development results. The reviewed corpus informed both the original tables and the new rules.

Nine aligned differences remain. For example, 屋敷の主 has a reviewed アルジ, and some uses of 主 for the Lord lack a religious clue in the sentence. A separate check of the local BCCWJ reference found 13 newly matching readings and two new disagreements across 90 aligned spans. Both examples of 一国一城の主 now match アルジ. Both disagreements involve sowing seeds, where this analyzer prefers タネ over the reference シュ.

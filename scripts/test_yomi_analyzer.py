"""Offline analyzer contract, including the IME comparison inputs."""
import pickle
import unittest
from unittest.mock import patch

from sudachipy import Dictionary, SplitMode

from yomi_analyzer import Analyzer, AnalysisError


# IME probes cover both the original errors and the controls.
PROBES = (
    "室内利用が主となるだけに", "彼は一国一城の主となる。", "通信販売を主としている。",
    "その館の主として客を迎えた。", "家の主と話す。", "この家の主が帰る。", "収入は年金が主です。",
    "悩みの種となる。", "この昆虫は別の種に分類される。", "研究者は生物の種を分類する。",
    "花の種をまいた。", "この種の製品は安い。", "この他にも例があります。",
)


def layout(units):
    return [(u.start, u.end, u.surface) for u in units]


class AnalyzerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.analyzer = Analyzer()

    def test_probes_against_benchmark_in_both_modes(self):
        texts = (*PROBES, "そうかも！", "エコツーリズム", "1杯半、3本。", "１日", "3年間", "",
                 " \t𠮷野家で\n写真を撮りたい。　", "か\u3099っこう", "㍻㍿㌔㎏", "(*´ω｀*)")
        for level in ("tuned", "untuned"):
            for text, r in zip(texts, self.analyzer.analyze_many(iter(texts), level=level), strict=True):
                with self.subTest(text=text, level=level):
                    self.assertEqual(r, self.analyzer.analyze(text, level=level))
                    traced = self.analyzer.analyze(text, level=level, explain=True)
                    self.assertEqual(traced._replace(events=()), r)
                    self.assertEqual({(u.start, u.end): u.reading for u in r.units},
                                     self.analyzer.analyze_spans(text, tuned=level == "tuned"))
                    for stage in (r.tokens, r.prepared_units, r.units):
                        self.assertEqual("".join(u.surface for u in stage), text)
                        cursor = 0
                        for u in stage:
                            self.assertEqual(u.start, cursor)
                            self.assertEqual(text[u.start:u.end], u.surface)
                            cursor = u.end
                    original = [t for t in r.tokens if t.start < t.end]
                    current = layout(original)
                    for event in traced.events:
                        self.assertTrue(event.rule)
                        self.assertNotEqual(event.before, event.after)
                        self.assertEqual("".join(u.surface for u in event.before),
                                         "".join(u.surface for u in event.after))
                        if event.stage != "reading":
                            i = current.index(layout(event.before)[0])
                            self.assertEqual(current[i:i + len(event.before)], layout(event.before))
                            current[i:i + len(event.before)] = layout(event.after)
                    self.assertEqual(current, layout(r.units))

    def test_raw_core_and_original_tokens(self):
        with patch("yomi_analyzer.annotation_dictionary", side_effect=AssertionError), \
             patch("yomi_segmentation._designation_dictionary", side_effect=AssertionError):
            core = Analyzer(reviewed=False)
            text = "㍿🌸 Wi-Fiで写真を撮りたい。"
            raw = core.analyze(text, level="raw")
            final = core.analyze(text)
        sudachi = Dictionary(dict="core").create().tokenize(text, SplitMode.B)
        self.assertEqual(raw.tokens, final.tokens)
        self.assertEqual(raw.tokens, tuple(u.tokens[0] for u in raw.units))
        self.assertEqual([tuple(t) for t in raw.tokens], [
            (m.begin(), m.end(), m.surface(), m.reading_form(), m.part_of_speech(), m.dictionary_form(),
             m.part_of_speech_id(), m.is_oov(), m.dictionary_id()) for m in sudachi])
        self.assertNotEqual(core.config_id(), self.analyzer.config_id())
        self.assertEqual(final.units[0].tokens, raw.tokens[:2])
        self.assertEqual(final.units[0].reading, "カブシキガイシャ")
        self.assertEqual(final.units[1].tokens, raw.tokens[2:3])

    def test_contextual_readings_for_ime_probes(self):
        targets = [("主", r) for r in ("シュ", "アルジ", "シュ", "ヌシ", "ヌシ", "ヌシ", "オモ")]
        targets.extend(("種", r) for r in ("タネ", "シュ", "シュ", "タネ", "シュ"))
        targets.append(("他", "ホカ"))
        for text, (word, expected) in zip(PROBES, targets, strict=True):
            with self.subTest(text=text):
                start = text.index(word)
                r = self.analyzer.analyze(text)
                self.assertEqual(self.analyzer.analyze_spans(text)[start, start+1], expected)
                self.assertEqual([u.reading for u in r.units if u.surface == word], [expected])

    def test_sense_rules_apply_only_in_tuned_mode(self):
        for text, word, before, after, rule in (
            ("一国一城の主である。", "主", "ヌシ", "アルジ", "主:一国一城の主"),
            ("家の外の確認が主です。", "主", "ヌシ", "オモ", "主:predicative"),
            ("日曜日は主の日。", "主", "ヌシ", "シュ", "主:religious"),
            ("研究者は生物の種を分類する。", "種", "タネ", "シュ", "種:species"),
            ("種をまくと、芽が出る。", "種", "シュ", "タネ", "種:seed"),
        ):
            with self.subTest(text=text):
                untuned = self.analyzer.analyze(text, level="untuned", boundary_tuned=True)
                tuned = self.analyzer.analyze(text, explain=True)
                self.assertEqual(untuned.tokens, tuned.tokens)
                self.assertEqual(layout(untuned.units), layout(tuned.units))
                self.assertEqual([u.reading for u in untuned.units if u.surface == word], [before])
                self.assertEqual([u.reading for u in tuned.units if u.surface == word], [after])
                event, = (e for e in tuned.events if e.rule == rule)
                self.assertEqual((event.before[0].reading, event.after[0].reading), (before, after))

    def test_boundaries_and_reading_tuning_are_independent(self):
        text = "そうかも！室内利用が主となる。"
        fixed = self.analyzer.analyze(text, level="untuned", boundary_tuned=True)
        untuned = self.analyzer.analyze(text, level="untuned")
        tuned = self.analyzer.analyze(text, explain=True)
        reading_only = self.analyzer.analyze(text, boundary_tuned=False)
        self.assertEqual(layout(tuned.prepared_units), layout(fixed.prepared_units))
        self.assertEqual(layout(untuned.prepared_units), layout(reading_only.prepared_units))
        self.assertNotEqual(layout(tuned.prepared_units), layout(untuned.prepared_units))
        self.assertEqual(len({r.config_id for r in (fixed, untuned, tuned, reading_only)}), 4)
        self.assertEqual(tuned.config_id, self.analyzer.config_id(boundary_tuned=True))
        self.assertIn("learned-boundaries.json", [e.rule for e in tuned.events])
        event, = (e for e in tuned.events if e.rule == "contextual-readings.json[right:と]")
        self.assertEqual(event.before[0].reading, "ヌシ")
        self.assertEqual(event.after[0].reading, "シュ")
        self.assertIn(event.before[0][:4], [u[:4] for u in fixed.prepared_units])
        self.assertIn(event.after[0][:4], [u[:4] for u in tuned.units])
        other = self.analyzer.analyze(PROBES[-1], level="untuned", explain=True)
        self.assertIn(("local_defaults", "他", "ホカ"),
                      [(e.rule, e.after[0].surface, e.after[0].reading) for e in other.events])

    def test_joins_and_splits_keep_sources(self):
        r = self.analyzer.analyze("写真を撮りたい。", explain=True)
        joined = r.units[2]
        self.assertEqual((joined.surface, joined.reading), ("撮りたい", "トリタイ"))
        self.assertEqual([t.surface for t in joined.tokens], ["撮り", "たい"])
        self.assertEqual(joined.tokens[0].dictionary_form, "撮る")
        self.assertIn("verb_ending", [e.rule for e in r.events])
        a, b = self.analyzer.analyze("エコツーリズム").units
        self.assertEqual((a.surface, b.surface), ("エコ", "ツーリズム"))
        self.assertIs(a.tokens[0], b.tokens[0])

    def test_finalization_and_omissions(self):
        transport, flight = self.analyzer.analyze_many(["交通の便が良い。", "朝の便に乗る。"], level="untuned")
        self.assertEqual((transport.units[2].reading, flight.units[2].reading), ("ベン", "ビン"))
        self.assertEqual(transport.units[2].method, "fixed_compound_reading")
        view = self.analyzer.analyze("交通の便が良い。", level="untuned", explain=True)
        event, = (e for e in view.events if e.rule == "fixed_compound_reading")
        self.assertEqual((event.before[0].reading, event.after[0].reading), ("ビン", "ベン"))
        self.assertEqual([(u.surface, u.reading) for u in self.analyzer.analyze("1杯半、3本。").units],
                         [("1", None), ("杯", "パイ"), ("半", "ハン"), ("、", None),
                          ("3", None), ("本", "ボン"), ("。", None)])
        r = self.analyzer.analyze("3年間", explain=True)
        self.assertEqual([u.surface for u in r.prepared_units], ["3", "年間"])
        self.assertEqual([u.surface for u in r.units], ["3", "年", "間"])
        self.assertEqual(r.events[-1].rule, "quantity_readings")
        self.assertEqual([u.reading for u in r.events[-1].after], ["ネン", "カン"])
        duration = self.analyzer.analyze("１日", explain=True)
        self.assertEqual(duration.units[-1].method, "is_one_day_duration")
        self.assertEqual([u.reading for u in duration.units], [None, "ニチ"])
        for text, method in (("𠮷", "missing"), ("三〇五", "intentionally_unannotated_kanji_numeral"),
                             ("。", "no_reading_target")):
            unit, = self.analyzer.analyze(text).units
            self.assertEqual((unit.reading, unit.method), (None, method))

    def test_export_baseline_does_not_load_tuned_models(self):
        with patch("yomi_analyzer._model_digest", side_effect=AssertionError), \
             patch("yomi_learned_boundaries.rules", side_effect=AssertionError), \
             patch("yomi_reading_rules.rules", side_effect=AssertionError), \
             patch("yomi_reading_classifier.model", side_effect=AssertionError):
            text = "室内利用が主となる。"
            r = self.analyzer.analyze(text, level="untuned")
            self.assertEqual(self.analyzer.analyze_spans(text, tuned=False),
                             {(u.start, u.end): u.reading for u in r.units})

    def test_batch_is_lazy_and_failure_identifies_input(self):
        inputs = iter(["猫", None, "犬"])
        stream = self.analyzer.analyze_many(inputs)
        self.assertEqual(next(stream).text, "猫")
        with self.assertRaises(AnalysisError) as failure:
            next(stream)
        self.assertEqual(failure.exception.index, 1)
        self.assertIsInstance(failure.exception.__cause__, TypeError)
        self.assertEqual(pickle.loads(pickle.dumps(failure.exception)).index, 1)
        self.assertEqual(next(inputs), "犬")
        with self.assertRaises(ValueError):
            self.analyzer.analyze("猫", level="raw", boundary_tuned=False)
        with self.assertRaises(ValueError):
            list(self.analyzer.analyze_many([], level="tund"))

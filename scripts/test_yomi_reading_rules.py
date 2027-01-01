"""Training safeguards and end-to-end checks on local comparison cues."""
from copy import deepcopy
import unittest
from unittest.mock import patch

from build_yomi_pages import SUDACHI_READING_CHANGE, prepared_readings, refresh_comparison_baseline
from train_yomi_reading_rules import learn, observations
from yomi_reading_rules import predict, tuned_defaults
from yomi_test_fixtures import fixed_sudachi_dictionary


class ReadingRulesTest(unittest.TestCase):
    def test_reading_preferences_match_both_unit_and_context(self):
        for word, form, left, right, expected in (
            ("餃子", "ギョーザ", "", "の", "ギョウザ"),
            ("餃子", "チャオズ", "", "の", None),
            ("一期", "イチキ", "", "一会", "イチゴ"),
            ("一期", "イチキ", "", "分", None),
            ("日", "ヒ", "配送", "を", "ビ"),
            ("所", "ショ", "案内", "へ", "ジョ"),
            ("一", "イチ", "二人", "組", "ヒト"),
            ("一", "イチ", "年", "組", None),
            ("一", "イチ", "第", "期生", "イッ"),
            ("使い", "ツカイ", "回", "ました", None),
            ("分間", "フンカン", "３", "", "プンカン"),
            ("Ｌ", "リットル", "５", "２", None),
            ("Ｇ", "グラム", "の", "１", None),
            ("Ｈ", "エッチ", "の", "２", "エイチ"),
        ):
            with self.subTest(word=word, left=left, right=right):
                self.assertEqual(predict({}, word, form, left, right), expected)

    def test_use_the_extra_neighbor_only_where_needed(self):
        def at(words, index, old):
            spans = [(i, i+1, w) for i, w in enumerate(words)]
            key = (index, index+1)
            return tuned_defaults(spans, {key: old}).get(key)

        self.assertEqual(at(["徒歩", "3", "分", "の", "道"], 2, "ブン"), "プン")
        self.assertIsNone(at(["約", "3", "分", "の", "1"], 2, "ブン"))
        self.assertEqual(at(["５", "円", "位"], 2, "イ"), "クライ")
        self.assertIsNone(at(["第", "５", "位"], 2, "イ"))
        self.assertEqual(at(["月", "2", "回"], 0, "ガツ"), "ツキ")
        self.assertIsNone(at(["3", "月", "2", "日"], 1, "ガツ"))
        self.assertEqual(at(["交通", "の", "便"], 2, "ビン"), "ベン")
        self.assertIsNone(at(["明日", "の", "便"], 2, "ビン"))

    def test_owner_topic_and_religious_senses(self):
        for text, baseline, expected in (
            ("投稿 主 と して", "シュ", "ヌシ"),
            ("一国一城 の 主 と なる", "ヌシ", "アルジ"),
            ("一国 一城 の 主 に なれる", "ヌシ", "アルジ"),
            ("一国一城 の 主", "シュ", "アルジ"),
            ("家 の 主 と 話す", "ヌシ", "ヌシ"),
            ("かなり の 数 の 主 と して 実務者", "ヌシ", "シュ"),
            ("この 場合 の 主 と 従", "ヌシ", "シュ"),
            ("交流 が 主 に なって いる", "ヌシ", "オモ"),
            ("私 が 主 です", "ヌシ", "ヌシ"),
            ("主 の 日記", "ヌシ", "ヌシ"),
            ("主 の 日本語", "ヌシ", "ヌシ"),
            ("主 なる 神", "オモ", "シュ"),
            ("主 イエス は 、 主 が", "ヌシ", "シュ"),
            ("屋敷 の 主 と して", "アルジ", "アルジ"),
            ("もの が 主 生成 物", "ヌシ", "シュ"),
        ):
            self.assert_sense(text, "主", baseline, expected)

    def test_seeds_species_and_counters(self):
        for text, baseline, expected in (
            ("鞘 から 種 を 取り出す", "シュ", "タネ"),
            ("種 を 取り 輪切り に する", "シュ", "タネ"),
            ("種 を 取り巻く 環境", "シュ", "シュ"),
            ("２ 種 を 取り出す", "シュ", "シュ"),
            ("種 を 撒かれた", "シュ", "タネ"),
            ("花 の 種 を 分類 する", "シュ", "タネ"),
            ("別 の 種 に 分類 される", "シュ", "シュ"),
            ("淡水 性 の 種", "タネ", "シュ"),
            ("植物 の 種 を まく", "シュ", "タネ"),
            ("ある 種 の 皮肉", "タネ", "シュ"),
        ):
            self.assert_sense(text, "種", baseline, expected)

    def assert_sense(self, text, target, baseline, expected):
        units = []
        cursor = 0
        for word in text.split():
            units.append((cursor, cursor + len(word), word))
            cursor += len(word)
        span = next((a, b) for a, b, w in reversed(units) if w == target)
        self.assertEqual(tuned_defaults(units, {span: baseline}).get(span, baseline), expected, text)

    def test_same_span_and_target_only(self):
        rows = [(1, 9, [("この", "コノ"), ("度", "ド"), ("の", "ノ"), ("他", "タ")],
                 [("この", "コノ", 0), ("度", "タビ", 1), ("の他", "ノホカ", 1)])]
        self.assertEqual(list(observations(rows)), [(1, 9, "度", "ド", "タビ", "この", "の")])

    def test_require_independent_docs_and_veto_conflicts(self):
        examples = [(i, 1, "度", "ド", "タビ", "この", "") for i in range(3)]
        self.assertEqual(learn(examples[:2] * 8), {})
        self.assertEqual(learn(examples), {"度": {"ド": {"left:この": "タビ"}}})
        self.assertEqual(learn(examples + [(0, 2, "度", "ド", "ド", "この", "")]), {})
        self.assertIsNone(predict(learn(examples), "度", "ド", "一", ""))

    def test_require_more_support_for_general_context(self):
        examples = [(i, 1, "口", "コウ", "クチ", str(i), "") for i in range(4)]
        self.assertEqual(learn(examples[:3]), {})
        self.assertEqual(learn(examples), {"口": {"コウ": {"counter": "クチ"}}})
        self.assertEqual(learn([(i, 1, "心", "シン", "ゴコロ", "", "を") for i in range(4)]), {})

    def test_conflicting_contexts_and_explicit_exclusions(self):
        table = {"種": {"シュ": {"left:の": "タネ", "right:の": "グサ"}}}
        self.assertIsNone(predict(table, "種", "シュ", "の", "の"))
        self.assertIsNone(predict({}, "会社", "カイシャ", "オンライン", "説明会"))
        self.assertIsNone(predict({}, "会社", "カイシャ", "各", "と"))
        self.assertEqual(predict({}, "不足", "フソク", "運動", "です"), "ブソク")

    def test_fallback_only_for_unambiguous_targets(self):
        row = dict(units=[(0, 1, "甲"), (1, 2, "乙"), (2, 5, "一昨年"), (5, 6, "三")])
        lookup = {"甲": ["コウ"], "乙": ["オツ", "キノト"], "一昨年": ["オトトシ"], "三": ["サン"]}
        self.assertEqual(prepared_readings(row, lookup.get), {(0, 1): "コウ"})
        self.assertEqual(prepared_readings(row, lookup.get, tuned=False), {})

    @patch("yomi_segmentation.approved_boundary_joins", return_value=())
    @patch("yomi_boundary_joins.dictionary_join_index", return_value={})
    def test_backfill_preserves_other_cues_and_skips_name_ranges(self, *_):
        units = [dict(start=0, end=2, surface="ヨル", reading="ヨル", changes=[]),
                 dict(start=2, end=3, surface="川", reading="ガワ", target=True,
                      changes=[SUDACHI_READING_CHANGE, "Reading review"])]
        row = dict(text="ヨル川", number=4, status="draft", units=units)
        doc = dict(state="bulk", sentences=[row])
        tokenizer = fixed_sudachi_dictionary().create()
        untouched = deepcopy(doc)
        with patch("build_yomi_pages.prepared_readings",
                   side_effect=lambda *args, tuned=True, **kw: {(2, 3): "ガワ" if tuned else "カワ"}):
            self.assertEqual(refresh_comparison_baseline(doc, tokenizer, None, {"4": [[0, 3, True]]}), 0)
            self.assertEqual(doc, untouched)
            self.assertEqual(refresh_comparison_baseline(doc, tokenizer, None), 1)
            self.assertEqual(units[1]["changes"], ["Reading review"])
            self.assertEqual(refresh_comparison_baseline(doc, tokenizer, None), 0)

    @patch("yomi_segmentation.approved_boundary_joins", return_value=())
    @patch("yomi_boundary_joins.dictionary_join_index", return_value={})
    def test_backfill_checks_the_entire_katakana_split(self, *_):
        tokenizer = fixed_sudachi_dictionary().create()
        units = [dict(start=0, end=4, reading="ローカル", changes=["Boundary correction"]),
                 dict(start=4, end=6, reading="パス", changes=["Boundary correction", "Reading review"])]
        row = dict(text="ローカルバス", status="draft", units=units)
        doc = dict(state="bulk", sentences=[row])
        self.assertEqual(refresh_comparison_baseline(doc, tokenizer, lambda _: ()), 0)
        units[1]["reading"] = "バス"
        self.assertEqual(refresh_comparison_baseline(doc, tokenizer, lambda _: ()), 2)
        self.assertEqual([u["changes"] for u in units], [[], ["Reading review"]])

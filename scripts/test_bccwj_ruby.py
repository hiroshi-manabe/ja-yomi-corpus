from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bccwj_ruby import alignments, dictionary_readings, load_ruby_dictionary, project
from update_ruby_dictionary import update
from yomi_lexicon import annotation_dictionary
from yomi_segmentation import prepare_annotation, sudachi_b


class RubyAlignmentTest(unittest.TestCase):
    def test_visible_kana_anchors(self):
        self.assertEqual(project("未だ","イマダ",Counter()), ("unique",((0,1,"イマ"),)))
        self.assertEqual(project("持ち上げ","モチアゲ",Counter()), ("unique",((0,1,"モ"),(2,3,"ア"))))
        self.assertEqual(project("１つ","ヒトツ",Counter()), ("unique",((0,1,"ヒト"),)))
        self.assertEqual(project("３ツ","ミッツ",Counter()), ("unique",((0,1,"ミッ"),)))
        self.assertEqual(project("４ｯﾂ","ヨッツ",Counter()), ("unique",((0,1,"ヨ"),)))
        self.assertEqual(project("ヶ月","カゲツ",Counter()), ("unique",((1,2,"ゲツ"),)))

    def test_dictionary_ranks_repeated_anchor_with_tie_deferred(self):
        self.assertEqual(project("好き嫌い","スキキライ",Counter())[0],"ambiguous_alignment")
        evidence=Counter({("好","ス"):2,("嫌","キラ"):4})
        self.assertEqual(project("好き嫌い","スキキライ",evidence),
                         ("dictionary_ranked",((0,1,"ス"),(2,3,"キラ"))))

    def test_reviewed_dictionary_surface_can_contain_punctuation(self):
        self.assertEqual(project("「真」実","シンジツ",Counter()),
                         ("visually_reviewed",((1,2,"シン"),(3,4,"ジツ"))))
        self.assertEqual(project("「真」実","マコト",Counter()), ("no_alignment",()))

    def test_alphabetic_readings_and_original_visible_kana(self):
        self.assertEqual(project("Ａ子","エーコ",Counter()), ("visually_reviewed",((0,1,"エー"),(1,2,"コ"))))
        self.assertEqual(project("ＣＯ２","シーオーツー",Counter()), ("unique",((0,3,"シーオーツー"),)))
        self.assertEqual(project("物ほしみ","モノホシミ",Counter()), ("unique",((0,1,"モノ"),)))

    def test_width_variants_share_ruby_rules_without_changing_offsets(self):
        from bccwj_ruby import width_key

        self.assertEqual(width_key("ＡＢＣ１２ｶﾞ　"), "ABC12ガ ")
        self.assertEqual(width_key("①"), "①")
        for surface in ("Ａ子", "A子"):
            self.assertEqual(project(surface,"エーコ",Counter()),
                             ("visually_reviewed",((0,1,"エー"),(1,2,"コ"))))
        self.assertEqual(project("ｶﾞ月","ガゲツ",Counter()), ("unique",((2,3,"ゲツ"),)))

    def test_reviewed_name_spans_and_kana_anchor_variants(self):
        for surface in ("四ツ谷", "四ッ谷"):
            self.assertEqual(project(surface, "よつや", Counter()),
                             ("visually_reviewed", ((0, 1, "ヨ"), (2, 3, "ヤ"))))
        for surface in ("八ツ場", "八ッ場"):
            self.assertEqual(alignments(surface, "やんば"), (((0, 3, "ヤンバ"),),))
        for surface in ("峰ヶ谷", "峰ケ谷"):
            self.assertEqual(project(surface, "ミネガヤ", Counter()),
                             ("unique", ((0, 1, "ミネ"), (2, 3, "ヤ"))))
            self.assertEqual(project(surface, "ミネケヤ", Counter()),
                             ("unique", ((0, 1, "ミネ"), (2, 3, "ヤ"))))
        self.assertEqual(alignments("五ッ谷", "ゴツヤ"), (((0, 1, "ゴ"), (2, 3, "ヤ")),))

    def test_annotation_dictionary_applies_reviewed_kana_corrections(self):
        from sudachipy import SplitMode

        lexicon = annotation_dictionary()
        self.assertEqual(dictionary_readings("名セリフ", lexicon), ("メイセリフ",))
        self.assertEqual(dictionary_readings("名ゼリフ", lexicon), ("メイゼリフ",))
        self.assertEqual(dictionary_readings("或いは", lexicon), ("アルイハ",))
        tokens = lexicon.create().tokenize("八ッ場ダムと八ツ場ダム。", SplitMode.B)
        self.assertEqual([(m.surface(), m.reading_form()) for m in tokens if m.surface().endswith("場")],
                         [("八ッ場", "ヤンバ"), ("八ツ場", "ヤンバ")])

    def test_annotation_dictionary_keeps_both_draw_verb_readings(self):
        from sudachipy import SplitMode

        dictionary = annotation_dictionary()
        model = dictionary.create()
        for surface, modern_form, readings in (
            ("描く", "終止形-一般", {"エガク", "カク"}),
            ("描き", "連用形-一般", {"エガキ", "カキ"}),
            ("描い", "連用形-イ音便", {"エガイ", "カイ"}),
            ("描け", "仮定形-一般", {"エガケ", "カケ"}),
        ):
            with self.subTest(surface=surface, inflection=modern_form):
                entries = [m for m in dictionary.lookup(surface)
                           if m.part_of_speech()[4:] == ("五段-カ行", modern_form)]
                self.assertEqual({m.reading_form() for m in entries}, readings)
                self.assertTrue(all(m.dictionary_form() == "描く" for m in entries))
        word, = [m for m in model.tokenize("将来像を描く。", SplitMode.B) if m.surface() == "描く"]
        self.assertEqual(word.reading_form(), "エガク")

    def test_annotation_dictionary_registers_nannraka_and_oshikise(self):
        tokenize = sudachi_b(reviewed=True)
        for surface, reading in (
            ("なんらか", "ナンラカ"), ("何らか", "ナンラカ"), ("何等か", "ナンラカ"),
            ("おしきせ", "オシキセ"), ("お仕着せ", "オシキセ"), ("御仕着せ", "オシキセ"),
        ):
            with self.subTest(surface=surface):
                first = tokenize(surface + "の例。")[0]
                self.assertEqual((first.surface(), first.reading_form()), (surface, reading))
        self.assertEqual(project("何等か", "ナンラカ", Counter()),
                         ("visually_reviewed", ((0, 1, "ナン"), (1, 2, "ラ"))))
        self.assertEqual(project("お仕着せ", "オシキセ", Counter()),
                         ("visually_reviewed", ((1, 3, "シキ"),)))

    def test_annotation_dictionary_costs_preserve_contextual_boundaries(self):
        tokenize = sudachi_b(reviewed=True)
        for text, prefix in (
            ("特に放置自転車の問題は深刻だ。", ["特に", "放置", "自転車"]),
            ("胸腰部椎間板ヘルニアを診る。", ["胸", "腰部", "椎間板", "ヘルニア"]),
            ("悪徳業者ではない。", ["悪徳", "業者"]),
            ("市長名でお礼状をいただきました。", ["市長", "名"]),
            ("さくら市長久保を歩いた。", ["さくら市", "長久保"]),
            ("茨城県水戸市長岡町の交差点を右折する。", ["茨城県", "水戸市", "長岡町"]),
            ("副市長が市長選に立候補した。", ["副市長", "が", "市長選"]),
            ("販売業者と製造業者、事業者を対象とします。",
             ["販売業", "者", "と", "製造業", "者", "、", "事業者"]),
        ):
            with self.subTest(text=text):
                units = [surface for _, _, surface in prepare_annotation(text, tokenize)["units"]]
                self.assertEqual(units[:len(prefix)], prefix)
                self.assertEqual("".join(units), text)

    def test_annotation_dictionary_costs_keep_the_core_a_units(self):
        from sudachipy import Dictionary, SplitMode

        core = Dictionary(dict="core")
        tokenize = sudachi_b(reviewed=True)
        for surface in ("椎間板", "副市長", "市長選"):
            with self.subTest(surface=surface):
                actual, = tokenize(surface)
                expected, = core.lookup(surface)
                self.assertNotEqual(actual.dictionary_id(), expected.dictionary_id())
                self.assertEqual(actual.reading_form(), expected.reading_form())
                actual_parts = [(part.surface(), part.part_of_speech(), part.reading_form())
                                for part in actual.split(SplitMode.A)]
                core_parts = [(part.surface(), part.part_of_speech(), part.reading_form())
                              for part in expected.split(SplitMode.A)]
                self.assertEqual(actual_parts, core_parts)

    def test_ruby_dictionary_can_refresh_with_more_words(self):
        with TemporaryDirectory() as scratch:
            output = Path(scratch) / "ruby.jsonl"
            new = Path(scratch) / "words.jsonl"
            row = {"surface": "確認用語カイ", "reading": "カクニンヨウゴカイ"}
            new.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
            update(output, [new])
            new.write_text('{"surface":"四ツ谷"}\n', encoding="utf-8")
            update(output, [new])
            index = load_ruby_dictionary(output)
            self.assertEqual(index["確認用語カイ", "カクニンヨウゴカイ"], ((0, 4, "カクニンヨウゴ"),))
            rows = [json.loads(line) for line in output.read_text(encoding="utf-8").splitlines()]
            self.assertIn(dict(surface="四ツ谷", reading="ヨツヤ", status="reviewed",
                               ruby=[[0, 1, "ヨ"], [2, 3, "ヤ"]], supplied=True), rows)

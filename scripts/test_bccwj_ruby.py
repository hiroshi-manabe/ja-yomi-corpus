from collections import Counter
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from bccwj_ruby import alignments, dictionary_readings, load_ruby_dictionary, project
from build_yomi_pages import refresh_ruby_alignments
from update_ruby_dictionary import update
from yomi_lexicon import annotation_dictionary
from yomi_dictionary_reading_cues import dictionary_reading_annotations, first_reading_cues
from yomi_segmentation import prepare_annotation, sudachi_b
from yomi_test_fixtures import fixed_sudachi_dictionary


class RubyAlignmentTest(unittest.TestCase):
    def test_japanese_spelling_aliases_and_core_reading_repairs(self):
        from sudachipy import SplitMode

        dictionary = annotation_dictionary()
        tokenizer = dictionary.create()
        prefix = tokenizer.tokenize("拙ブログで", SplitMode.B)[0]
        self.assertEqual((prefix.surface(), prefix.reading_form(), prefix.part_of_speech()[0]),
                         ("拙", "セツ", "接頭辞"))
        for surface, reading in (
            ("拙い", "ツタナイ"), ("拙著", "セッチョ"),
            ("頬かむり", "ホオカムリ"), ("頰かむり", "ホオカムリ"),
            ("つっかえ棒", "ツッカエボウ"), ("アテンダンス", "アテンダンス"),
            ("或いは", "アルイハ"), ("若しくは", "モシクハ"), ("若くは", "モシクハ"),
            ("数百", "スウヒャク"), ("一回", "イッカイ"),
            ("足踏み", "アシブミ"), ("陶板", "トウバン"),
        ):
            with self.subTest(surface=surface):
                token = tokenizer.tokenize(surface, SplitMode.B)[0]
                self.assertEqual((token.surface(), token.reading_form()), (surface, reading))
        for text in ("そう言う。", "よく言うことだ。", "結論から言うと。"):
            readings = [m.reading_form() for m in tokenizer.tokenize(text, SplitMode.B)
                        if m.surface() == "言う"]
            self.assertEqual(readings, ["イウ"])
        self.assertEqual(dictionary_readings("数百", dictionary), ("スウヒャク", "スウヒャッ"))
        self.assertEqual(tokenizer.tokenize("数百万円", SplitMode.B)[0].reading_form(), "スウヒャク")
        self.assertEqual(dictionary_readings("頰かむり", dictionary), ("ホオカムリ",))
        from yomi_kanji_variants import spelling_variants

        self.assertEqual(set(spelling_variants("頰髙")), {"頰髙", "頬高", "頬髙", "頰高"})
        for surface in ("舊字体", "旧字体", "国", "國", "中国語", "汉字", "漢字"):
            self.assertEqual(spelling_variants(surface), (surface,))

    def test_crescent_moon_is_a_common_noun_in_sudachi_b(self):
        tokenize = sudachi_b(reviewed=True)
        for text in ("三日月", "三日月が見える。"):
            with self.subTest(text=text):
                token = tokenize(text)[0]
                self.assertEqual((token.surface(), token.reading_form()), ("三日月", "ミカヅキ"))
                self.assertEqual(prepare_annotation(text, tokenize)["units"][0], (0, 3, "三日月"))
        self.assertEqual(tokenize("三日月さん")[0].part_of_speech()[1:4], ("固有名詞", "人名", "姓"))

    def test_first_reading_cue_uses_confirmed_counts_and_exact_dictionary_pairs(self):
        with TemporaryDirectory() as temporary:
            bundle = Path(temporary)
            (bundle / "documents").mkdir()
            index = {"documents": []}

            def unit(surface, reading, start=0, review=()):
                return dict(surface=surface, reading=reading, start=start, review=review, target=True)

            def write(number, state, units, skipped=False):
                index["documents"].append(dict(number=number, state=state))
                doc = dict(skipped=skipped, sentences=[dict(number=number, status="draft", units=units)])
                (bundle / "documents" / f"{number}.json").write_text(json.dumps(doc))

            for number in range(1, 11):
                units = [unit("一部", "イチブ"), unit("下", "シタ"), unit("A", "エー")] * 2
                units += [unit("話", "ハナシ")] * (3 if number <= 9 else 0)
                units += [unit("分", "ブン")] * (1 if number == 10 else 2)
                write(number, "completed", units + [unit("一部", "イブ", review=["uncertain"])])
            write(11, "completed", [unit("一部", "イブ"), unit("分", "ブン")], skipped=True)
            write(12, "bulk", [unit("一部", "イブ"), unit("下", "モト", 2), unit("話", "ハ", 3),
                               unit("分", "ブブ", 4), unit("一部", "イチブ", 5),
                               unit("A", "アンペア", 7), unit("Ａ", "アンペア", 8), unit("A", "エエエ", 9)])
            self.assertEqual(first_reading_cues(bundle, index, fixed_sudachi_dictionary()), {"12:12:0": (20, 10), "12:12:9": (20, 10)})

    def test_dictionary_cue_exempts_compositional_variants_and_offers_reading_additions(self):
        examples = (("一部", "イブ"), ("施術", "セジュツ"), ("その後", "ソノゴ"),
                    ("一日", "イチニチ"), ("二人", "ニニン"))
        rows = [dict(number=i, status="draft", units=[
            dict(start=0, end=len(surface), surface=surface, reading=reading, target=True, review=[])])
                for i, (surface, reading) in enumerate(examples)]
        doc = dict(state="bulk", sentences=rows)
        refresh = dictionary_reading_annotations(fixed_sudachi_dictionary())
        self.assertTrue(refresh(doc))
        self.assertEqual(rows[0]["units"][0]["dictionary_mismatch"], ["イチブ"])
        self.assertTrue(all("dictionary_mismatch" not in row["units"][0] for row in rows[1:]))
        entry, = rows[1]["dictionary"]
        self.assertEqual(entry["decision"]["proposal"]["reading"], "セジュツ")
        self.assertEqual(entry["reading_addition"]["origin"], "assigned")
        self.assertFalse(refresh(doc))

    def test_inflection_mismatch_is_a_warning_only(self):
        text = "予定時間を上って活発な質疑応答がなされました。"
        start = text.index("上って")
        unit = dict(start=start, end=start + 3, surface="上って", reading="ウワマワッテ", target=True,
                    review=[], changes=["Reading differs from prepared Sudachi"])
        original = unit.copy()
        row = dict(number=60435, status="draft", text=text, units=[unit])
        doc = dict(state="bulk", sentences=[row])
        refresh = dictionary_reading_annotations(fixed_sudachi_dictionary())
        self.assertTrue(refresh(doc))
        self.assertEqual(unit, dict(original, inflection_mismatch=["アガッテ", "ノボッテ"]))
        self.assertEqual(row["status"], "draft")
        self.assertNotIn("dictionary", row)
        self.assertFalse(refresh(doc))
        unit["reading"] = "アガッテ"
        self.assertTrue(refresh(doc))
        self.assertNotIn("inflection_mismatch", unit)

    def test_inflection_warning_accepts_alternate_stems_and_preserves_exemptions(self):
        refresh = dictionary_reading_annotations(fixed_sudachi_dictionary())
        for word, reading in (("行って", "オコナッテ"), ("通って", "カヨッテ"), ("活かせて", "イカセテ"),
                              ("観られて", "ミラレテ"), ("ブチ切れて", "ブチギレテ"), ("上って", "ノボッテ"),
                              ("向います", "ムカイマス")):
            unit = dict(start=0, end=len(word), surface=word, reading=reading, target=True)
            row = dict(number=1, status="draft", text=word, units=[unit])
            with self.subTest(word=word):
                refresh(dict(state="bulk", sentences=[row]))
                self.assertNotIn("inflection_mismatch", unit)
        for fields in ({"web_evidence": {"reading": "ウワマワッテ"}}, {"target": False},
                       {"kanji_counter_review_key": "counter"}, {"linking_no": True}):
            unit = dict(start=0, end=3, surface="上って", reading="ウワマワッテ", target=True) | fields
            row = dict(number=1, status="draft", text="上って", units=[unit])
            refresh(dict(state="bulk", sentences=[row]))
            self.assertNotIn("inflection_mismatch", unit)

    def test_joined_verb_warning_checks_the_conjugation_and_leaves_skips_alone(self):
        unit = dict(start=0, end=4, surface="来ました", reading="コマシタ", target=True)
        row = dict(number=1, status="skip_source", text="来ました",
                   restorable=dict(status="draft", units=[unit]))
        refresh = dictionary_reading_annotations(fixed_sudachi_dictionary())
        self.assertTrue(refresh(dict(state="bulk", sentences=[row])))
        self.assertEqual(unit["inflection_mismatch"], ["キマシタ"])
        self.assertEqual(row["status"], "skip_source")

    def test_visible_kana_anchors(self):
        self.assertEqual(project("未だ","イマダ",Counter()), ("unique",((0,1,"イマ"),)))
        self.assertEqual(project("持ち上げ","モチアゲ",Counter()), ("unique",((0,1,"モ"),(2,3,"ア"))))
        self.assertEqual(project("１つ","ヒトツ",Counter()), ("unique",((0,1,"ヒト"),)))
        self.assertEqual(project("３ツ","ミッツ",Counter()), ("unique",((0,1,"ミッ"),)))
        self.assertEqual(project("ヶ月","カゲツ",Counter()), ("unique",((1,2,"ゲツ"),)))

    def test_dictionary_ranks_repeated_anchor_with_tie_deferred(self):
        self.assertEqual(project("好き嫌い","スキキライ",Counter())[0],"ambiguous_alignment")
        evidence=Counter({("好","ス"):2,("嫌","キラ"):4})
        self.assertEqual(project("好き嫌い","スキキライ",evidence),
                         ("dictionary_ranked",((0,1,"ス"),(2,3,"キラ"))))
        stored = ((0,1,"スキ"),(2,3,"ラ"))
        self.assertEqual(project("好き嫌い", "スキキライ", evidence,
                                 ruby_dictionary={("好き嫌い", "スキキライ"): stored}),
                         ("dictionary_exact", stored))

    def test_reviewed_dictionary_surface_can_contain_punctuation(self):
        self.assertEqual(project("「真」実","シンジツ",Counter()),
                         ("visually_reviewed",((1,2,"シン"),(3,4,"ジツ"))))
        self.assertEqual(project("「真」実","マコト",Counter()), ("unique",((0,4,"マコト"),)))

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

    def test_kana_free_units_get_whole_unit_ruby(self):
        for surface, reading in (("σ", "シグマ"), ("π", "パイ"), ("α", "アルファ"), ("Ω", "オメガ")):
            self.assertEqual(project(surface, reading, {}), ("unique", ((0, 1, reading),)))
        for surface, reading in (("B型", "ビーガタ"), ("Ｂ型", "ビガタ"), ("AB型", "エービーガタ"),
                                 ("Ｗ杯", "ワールドカップ"), ("携帯", "ケイタイ")):
            self.assertEqual(project(surface, reading, {}), ("unique", ((0, len(surface), reading),)))
        self.assertEqual(project("123", "ヒャクニジュウサン", {}), ("no_alignment", ()))

    def test_refresh_removes_placement_flags_and_preserves_reading_uncertainty(self):
        unit = dict(surface="Ｗ杯", reading="ワールドカップ", target=True, ruby=[],
                    choices=[dict(reading="ワールドカップ", ruby=[])],
                    review=["ambiguous_alignment", "uncertain_reading"])
        doc = dict(number=1, sentences=[dict(restorable=dict(units=[unit]))])
        self.assertEqual(refresh_ruby_alignments([doc]), {1})
        self.assertEqual(unit["ruby"], [[0, 2, "ワールドカップ"]])
        self.assertEqual(unit["choices"][0]["ruby"], unit["ruby"])
        self.assertEqual(unit["review"], ["uncertain_reading"])
        self.assertEqual(refresh_ruby_alignments([doc]), set())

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

    def test_counter_ko_has_ruby_only_on_the_corresponding_kana(self):
        for counter in ("ケ", "ヶ"):
            self.assertEqual(project(counter + "口", "こぐち", {}),
                             ("unique", ((0, 1, "コ"), (1, 2, "グチ"))))
            self.assertEqual(project("一" + counter + "あたり", "イッコアタリ", {}),
                             ("unique", ((0, 1, "イッ"), (1, 2, "コ"))))
            for reading in ("カ", "ガ", "ケ"):
                self.assertEqual(project(counter + "口", reading + "グチ", {}),
                                 ("unique", ((1, 2, "グチ"),)))
        self.assertEqual(project("け口", "コグチ", {}), ("no_alignment", ()))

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
                # Check dictionary costs before annotation rules shift 販売業｜者 to 販売｜業者.
                units = [token.surface() for token in tokenize(text)]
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

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from sudachipy import Dictionary, SplitMode

from bccwj_ruby import dictionary_readings, project
from build_yomi_pages import prepared_readings, refresh_compatibility_symbol_readings
from yomi_alphabet_intake import alphabet_targets
from yomi_api_cache import APIQueryCache
from yomi_lexicon import annotation_dictionary
from yomi_reading_pilot import assign_isolated, attach_reading, prepared_alphabet_readings, project_drafts, reading_view, sudachi_baseline_metadata, tentative_boundary
from yomi_segmentation import MIDDLE_DOT_WORDS, annotation_postprocess, prepare_annotation, sudachi_b
from yomi_sudachi_core import excluded_headwords, system_reading_corrections
from yomi_test_fixtures import fixed_sudachi_dictionary, prepare_fixed_annotation


class ReadingPilotTest(unittest.TestCase):
    def test_historical_kana_change_the_reading_only(self):
        for surface, expected in (("よゐこ", "ヨイコ"), ("ゑびす", "エビス"), ("ヰ", "イ"),
                                  ("ヱヴァンテリヲン", "エヴァンテリヲン"), ("カフヱ・オゥ・レェ", "カフエオゥレェ"),
                                  ("を", "ヲ"), ("ぢづ", "ヂヅ")):
            with self.subTest(surface=surface):
                view, (unit,) = reading_view(prepare_fixed_annotation(surface), [(0, len(surface), surface)])
                self.assertEqual(view, surface)
                self.assertEqual((unit["surface"], unit["reading"], unit["method"]),
                                 (surface, expected, "visible_kana"))
                self.assertNotIn("number", unit)

    def test_historical_kana_anchor_in_a_mixed_word(self):
        for raw in ("ハタエ?", "ハタヱ?"):
            unit = dict(surface="波多ゑ", span=(6, 9), number="1", method="api")
            attach_reading(unit, raw)
            row = dict(status="draft", units=[unit])
            project_drafts([row])
            self.assertEqual((unit["api_reading"], unit["reading"]), (raw, "ハタエ"))
            self.assertEqual(unit["review"], ["uncertain_reading"])
            self.assertEqual(row["ruby"], [dict(span=(6, 8), reading="ハタ")])
        attach_reading(unit, "ハタイ")
        self.assertIn("visible_kana_mismatch", unit["review"])

    def test_reviewed_b_units_leave_short_and_long_modes_intact(self):
        tokenizer = fixed_sudachi_dictionary().create()
        for text, expected in [
            ("見た目", ("見|た|目", "見た目", "見た目")),
            ("日本初", ("日本|初", "日本|初", "日本初")),
        ]:
            self.assertEqual(tuple("|".join(t.surface() for t in tokenizer.tokenize(text, mode))
                                   for mode in (SplitMode.A, SplitMode.B, SplitMode.C)), expected)

    def test_reviewed_boundaries_respect_neighboring_words(self):
        for expected in (
            "見た目|通り", "犬|を|見た|目撃者", "夢|を|見た|目覚め", "最後|に|見た|目黒|川",
            "日本|初|の|公演", "日本|初演", "デザイン|学科", "錦糸町駅", "瀬戸|内海",
            "管弦|楽団", "紀伊國屋|書店", "お|玉ねぎ", "お玉|を|取る", "法案", "立法|案",
            "糖質|量", "一期|一会", "第|一|期生", "画用紙", "採用|紙",
            "お|願い|し|ます|っ|！", "ま|で|すっかり", "お|ねがい|し|まーす|！",
        ):
            with self.subTest(expected):
                row = prepare_fixed_annotation(expected.replace("|", ""))
                self.assertEqual("|".join(w for _, _, w in row["units"]), expected)

    def test_at_kana_words_project_only_the_sign(self):
        for surface, reading, pos in [("＠コスメ", "アットコスメ", 0), ("@コスメ", "アットコスメ", 0),
                                      ("かな＠", "カナアット", 2)]:
            prepared = prepare_fixed_annotation(surface)
            _, units = reading_view(prepared, [(0, len(surface), surface)])
            unit, = units
            self.assertEqual(unit["reading"], reading)
            self.assertNotIn("number", unit)
            row = dict(status="draft", units=units)
            project_drafts([row])
            self.assertEqual(row["ruby"], [dict(span=(pos, pos+1), reading="アット")])
            old = dict(surface=surface, reading=None, target=False, ruby=[])
            doc = dict(sentences=[dict(text=surface, units=[old])])
            self.assertTrue(refresh_compatibility_symbol_readings(doc))
            self.assertEqual(old["ruby"], [[pos, pos+1, "アット"]])
            self.assertEqual(old["reading"], reading)
            self.assertFalse(refresh_compatibility_symbol_readings(doc))
        for sign in ("@", "＠"):
            _, units = reading_view(prepare_fixed_annotation(sign), [(0, 1, sign)])
            self.assertEqual(units[0]["method"], "no_reading_target")

    def test_person_counter_before_group_and_ride(self):
        from yomi_segmentation import numeric_postprocess
        for number in ("1", "１", "2", "２"):
            for suffix in ("組", "乗り", "分"):
                text = number + "人" + suffix
                prepared = prepare_fixed_annotation(text)
                self.assertEqual([u[2] for u in prepared["units"]], [number + "人", suffix])
                self.assertEqual(numeric_postprocess(text, prepared["units"])[0], prepared["units"])
        for text in ("12人組", "3人乗り", "2人称", "第2人称", "1.2人組"):
            self.assertFalse(any(u[2] in ("1人", "2人") for u in prepare_fixed_annotation(text)["units"]))

    def test_portion_counters(self):
        from yomi_segmentation import numeric_postprocess
        for text in ("1人前", "２人前", "12人前", "一人前", "二人前", "三人前", "十一人前"):
            p = prepare_fixed_annotation(text)
            self.assertEqual([w for _, _, w in p["units"]][-2:], ["人", "前"], text)
            self.assertEqual(numeric_postprocess(text, p["units"])[0], p["units"])
        for text in ("一人前の寿司", "一人前ずつ", "一人前にぎり"):
            self.assertEqual([w for _, _, w in prepare_fixed_annotation(text)["units"]][:3], ["一", "人", "前"])
        self.assertEqual([w for _, _, w in prepare_fixed_annotation("1人1人前")["units"]],
                         ["1人", "1", "人", "前"])
        for text in ("一人前に口を利く", "一人前の弁護士", "一人前だ"):
            self.assertEqual(prepare_fixed_annotation(text)["units"][0][2], "一人前")
        for text, first in (("人前で話す", "人前"), ("2人前後", "2人"), ("1人分", "1人")):
            self.assertEqual(prepare_fixed_annotation(text)["units"][0][2], first)

    def test_repeated_hitori(self):
        from yomi_segmentation import HITORI, numeric_postprocess
        tokenize = annotation_dictionary().create(SplitMode.B).tokenize
        for left in HITORI:
            for right in HITORI:
                word = left + right
                with self.subTest(word=word):
                    p = prepare_annotation("お客様" + word + "に", tokenize)
                    _, units = reading_view(p, p["units"])
                    unit, = [u for u in units if u["surface"] == word]
                    self.assertEqual(unit["reading"], "ヒトリヒトリ")
                    self.assertNotIn("number", unit)
                    self.assertEqual(numeric_postprocess(p["text"], p["units"])[0], p["units"])
        for text in ("11人1人", "1人1人前", "1人1日"):
            self.assertNotIn("1人1人", [u[2] for u in prepare_annotation(text, tokenize)["units"]])

    def test_circle_only_units_are_symbols(self):
        from yomi_optional_readings import optional_reading_choices
        from yomi_segmentation import kanji_digit_runs
        from yomi_masking_intake import masking_candidate
        from apply_yomi_review_issue import span_edit_matches
        for surface in ("〇〇", "○○", "◯◯", "○〇◯", "〇️○"):
            self.assertFalse(list(kanji_digit_runs(surface)))
            self.assertIsNone(optional_reading_choices(surface))
            _, (unit,) = reading_view(dict(text=surface, kaomoji_spans=[], kanji_digit_runs=[]),
                                      [(0, len(surface), surface)])
            self.assertEqual(unit["method"], "no_reading_target")
            self.assertFalse(masking_candidate(unit))
            self.assertTrue(span_edit_matches(dict(unit, target=False), "mark_symbol"))
        self.assertTrue(masking_candidate(dict(surface="〇〇糖", method="api")))
        for surface in ("二〇二六", "一○八", "○〇三", "零零"):
            self.assertTrue(list(kanji_digit_runs(surface)))
            self.assertEqual(optional_reading_choices(surface), ())

    def test_fixed_boundaries_keep_dates_names_and_particles_separate(self):
        for text, expected in (
            ("教育における課題。", ["教育", "に", "おける", "課題", "。"]),
            ("専門店ならでは。", ["専門店", "ならでは", "。"]),
            ("一昨日と一昨年。", ["一昨日", "と", "一昨年", "。"]),
            ("太平洋と日本海側。", ["太平洋", "と", "日本海", "側", "。"]),
            ("日本海軍の船。", ["日本", "海軍", "の", "船", "。"]),
            ("ＰＳ３版とPS5。", ["ＰＳ３", "版", "と", "PS5", "。"]),
            ("PS4/PS5。", ["PS4", "/", "PS5", "。"]),
        ):
            with self.subTest(text=text):
                self.assertEqual([u[2] for u in prepare_fixed_annotation(text)["units"]], expected)

    def test_contextual_defaults_still_request_api_readings(self):
        text = "３月１５日（水）、4/7（月）、いつの間にか気に入って何をしたか、何より。"
        prepared = prepare_fixed_annotation(text)
        _, units = reading_view(prepared, prepared["units"])
        expected = [("日", "ニチ"), ("水", "スイ"), ("月", "ゲツ"), ("間", "マ"),
                    ("入って", "イッテ"), ("何", "ナニ"), ("何", "ナニ")]
        self.assertEqual([(u["surface"], u["prepared_reading"]) for u in units if "prepared_reading" in u], expected)
        for unit in units:
            if "prepared_reading" in unit:
                self.assertIn("number", unit)
                self.assertNotIn("fixed_reading", unit)
                self.assertEqual(prepared_readings(prepared)[unit["span"]], unit["prepared_reading"])
        text = "（水）を加えて佳境に入って行く。"
        prepared = prepare_fixed_annotation(text)
        self.assertFalse(any("prepared_reading" in u for u in reading_view(prepared, prepared["units"])[1]))

    def test_date_weekday_defaults_cover_each_weekday(self):
        for day, reading in zip("月火水木金土日", ("ゲツ", "カ", "スイ", "モク", "キン", "ド", "ニチ"), strict=True):
            with self.subTest(day=day):
                prepared = prepare_fixed_annotation(f"4/7（{day}）に開催します。")
                unit, = [u for u in reading_view(prepared, prepared["units"])[1] if u["surface"] == day]
                self.assertEqual(unit["prepared_reading"], reading)
                self.assertIn("number", unit)

    def test_sudachi_recommendation_cost_keeps_distinct_honorific_separate(self):
        tokenize = sudachi_b(reviewed=True)
        for word in ("おすすめ", "お勧め", "お薦め", "お奨め"):
            with self.subTest(word=word):
                self.assertEqual(tokenize(word + "します。")[0].surface(), word)
        self.assertEqual([m.surface() for m in tokenize("お進めください。")][:2], ["お", "進め"])

    def test_sudachi_cost_adjustments_favor_existing_b_entries_in_context(self):
        tokenize = annotation_dictionary().create().tokenize
        for sentence, expected in (
            ("ヤドリギは光合成をしている。", ("光合成", "コウゴウセイ")),
            ("レジ袋の代わりにごみ収集用の袋を使う。", ("レジ袋", "レジブクロ")),
            ("多数の下等者がいた。", ("下等", "カトウ")),
        ):
            with self.subTest(sentence=sentence):
                self.assertIn(expected, [(m.surface(), m.reading_form())
                                         for m in tokenize(sentence, SplitMode.B)])

    def test_shift_productive_noun_tails(self):
        for stem, tail in (("建設", "業者"), ("広告", "業界"), ("経済", "学部"), ("国文", "学科")):
            text = stem + tail
            self.assertEqual(annotation_postprocess(text, [(0, 3, text[:3]), (3, 4, text[3:])]),
                             [(0, 2, stem), (2, 4, tail)])
        self.assertEqual(prepared_readings({"units": [(0, 2, "国文"), (2, 4, "学科")]})[2, 4], "ガッカ")
        for text in ("物理学者", "建設業法", "吹奏楽部", "鱻鱻学科"):
            units = [(0, 3, text[:3]), (3, 4, text[3:])]
            self.assertEqual(annotation_postprocess(text, units), units)

    def test_productive_kaku_prefix_uses_a_components_in_b_only(self):
        tokenize = annotation_dictionary().create().tokenize
        for noun, reading in [("会社", "カイシャ"), ("企業", "キギョウ"), ("方面", "ホウメン"),
                              ("期間", "キカン"), ("球団", "キュウダン")]:
            text = "各" + noun + "の"
            for mode in (SplitMode.A, SplitMode.B, SplitMode.C):
                with self.subTest(text=text, mode=mode):
                    expected = ([("各" + noun, "カク" + reading)] if mode == SplitMode.C
                                else [("各", "カク"), (noun, reading)])
                    self.assertEqual([(m.surface(), m.reading_form()) for m in tokenize(text, mode)],
                                     expected + [("の", "ノ")])
        for surface in ("各社", "各務原市"):
            self.assertEqual([m.surface() for m in tokenize(surface, SplitMode.B)], [surface])

    def test_sudachi_compound_overrides_keep_a_splits(self):
        dictionary = annotation_dictionary()
        tokenize = dictionary.create().tokenize
        for sentence, surface, reading, a_split in (
            ("それなら一石二鳥だ。", "一石二鳥", "イッセキニチョウ", ["一石", "二鳥"]),
            ("二度手間にならずに済む。", "二度手間", "ニドデマ", ["二度", "手間"]),
            ("焼き海苔を添える。", "焼き海苔", "ヤキノリ", ["焼き", "海苔"]),
            ("芋焼酎もいただいた。", "芋焼酎", "イモジョウチュウ", ["芋", "焼酎"]),
        ):
            with self.subTest(surface=surface):
                unit, = [m for m in tokenize(sentence, SplitMode.B) if m.surface() == surface]
                self.assertEqual(unit.reading_form(), reading)
                self.assertEqual([m.surface() for m in unit.split(SplitMode.A)], a_split)

    def test_model_reading_corrections_match_the_exact_unit_and_reading(self):
        for surface, raw, expected, flags in (
            ("一部", "イブ", "イチブ", []),
            ("一部始終", "イブシジュウ", "イチブシジュウ", []),
            ("一部", "イブ?", "イチブ", ["uncertain_reading"]),
            ("一部", "イチブ", "イチブ", []),
            ("一部", "イップ", "イップ", []),
            ("一部分", "イブ", "イブ", []),
            ("伊部", "イブ", "イブ", []),
            ("軽やか", "カルヤカ", "カロヤカ", []),
            ("軽やかに", "カルヤカニ?", "カロヤカニ", ["uncertain_reading"]),
            ("軽んじる", "カルンジル", "カロンジル", []),
            ("軽んじられて", "カルンジラレテ", "カロンジラレテ", []),
            ("軽んずる", "カルンズル", "カロンズル", []),
            ("軽んぜず", "カルンゼズ", "カロンゼズ", []),
            ("軽い", "カルイ", "カルイ", []),
            ("軽やか", "カロヤカ", "カロヤカ", []),
        ):
            with self.subTest(surface=surface, raw=raw):
                unit = {"surface": surface}
                attach_reading(unit, raw)
                self.assertEqual(unit, dict(surface=surface, reading=expected, api_reading=raw, review=flags))

    def test_counter_initial_small_tsu(self):
        from yomi_rendaku_review import record_astra
        pair = dict(surface="分", draft="フン", compound="COUNTER")
        record_astra(pair, "ップン", "fresh")
        self.assertEqual(pair["voicing"]["accepted_reading"], "プン")
        self.assertEqual(pair["astra"]["api_reading"], "ップン")

    def test_dictionary_backed_model_spelling(self):
        for surface, raw, expected in (("手続き", "テツズキ", "テツヅキ"),
                                       ("手続き", "ッテツズキ?", "テツヅキ"),
                                       ("手続き", "ッテツヅキ", "テツヅキ"),
                                       ("分", "ップン", "プン"),
                                       ("っ子", "ッコ", "ッコ"),
                                       ("っ気", "ッケ", "ッケ"),
                                       ("っ放し", "ッパナシ", "ッパナシ"),
                                       ("安曇野", "アズミノ", "アヅミノ")):
            unit = dict(surface=surface)
            attach_reading(unit, raw)
            self.assertEqual(unit["api_reading"], raw)
            self.assertEqual(unit["reading"], expected)
            self.assertEqual(unit["review"], ["uncertain_reading"] if raw.endswith("?") else [])

    @patch("yomi_model_spelling._correction_dictionary")
    @patch("yomi_model_spelling.dictionary_readings")
    def test_model_spelling_guardrails(self, lookup, _):
        for raw, known, expected in (
                ("ジズ", ("ヂズ",), "ヂズ"),
                ("ジズ", ("ヂズ", "ジヅ"), "ジズ"),
                ("ジズ", ("ジズ", "ヂヅ"), "ジズ"),
                ("ヂヅ", ("ジズ",), "ヂヅ"),
                ("ッカ", ("カ", "ッカ"), "ッカ"),
                ("ッカ", (), "ッカ"),
                ("カッタ", ("カタ",), "カッタ")):
            lookup.return_value = known
            unit = dict(surface="例")
            attach_reading(unit, raw)
            self.assertEqual(unit["reading"], expected)
            attach_reading(unit, raw, model_spelling=False)
            self.assertEqual(unit["reading"], raw)

    def test_hundred_yen_shop_has_a_local_whole_word_reading(self):
        for surface in ("100均", "１００均", "1０0均"):
            with self.subTest(surface=surface):
                view, (unit,) = reading_view(dict(text=surface, kaomoji_spans=[], kanji_digit_runs=[]),
                                             [(0, len(surface), surface)])
                self.assertEqual(view, surface)
                self.assertEqual(unit["reading"], "ヒャッキン")
                row = dict(status="draft", units=[unit])
                project_drafts([row])
                self.assertEqual(unit["review"], [])
                self.assertEqual(row["ruby"][0]["span"], (0, 4))

    def test_mixed_arabic_numerals_get_a_reading_without_a_digit_sound_check(self):
        for surface in ("123", "１２３", "6.1", "１，２３４"):
            with self.subTest(surface=surface):
                _, (unit,) = reading_view(dict(text=surface, kaomoji_spans=[], kanji_digit_runs=[]),
                                          [(0, len(surface), surface)])
                self.assertNotIn("number", unit)
                self.assertIsNone(unit["reading"])

        for surface, correct, incomplete, ruby in (
            ("たこたこ２", "タコタコツー", "タコタコ", [(4, 5, "ツー")]),
            ("PS3", "ピーエススリー", "ピーエス", [(0, 3, "ピーエススリー")]),
            ("H2O", "エイチツーオー", "エイチオー", [(0, 3, "エイチツーオー")]),
            ("AKB48", "エーケービーフォーティーエイト", "エーケービーフォー",
             [(0, 5, "エーケービーフォーティーエイト")]),
            ("２つ", "フタツ", "ツ", [(0, 1, "フタ")]),
        ):
            with self.subTest(surface=surface):
                view, (unit,) = reading_view(dict(text=surface, kaomoji_spans=[], kanji_digit_runs=[]),
                                             [(0, len(surface), surface)])
                self.assertEqual(view, f"[1:{surface}]")
                attach_reading(unit, incomplete)
                self.assertEqual(unit["review"], [])
                attach_reading(unit, correct)
                row = dict(status="draft", units=[unit])
                project_drafts([row])
                self.assertEqual(unit["review"], [])
                self.assertEqual([(*base["span"], base["reading"]) for base in row["ruby"]], ruby)
        surface = "めちゃ×2"
        _, (unit,) = reading_view(dict(text=surface, kaomoji_spans=[], kanji_digit_runs=[]),
                                  [(0, len(surface), surface)])
        attach_reading(unit, "メチャメチャ")
        row = dict(status="draft", units=[unit])
        project_drafts([row])
        self.assertEqual(unit["review"], [])
        self.assertEqual(row["ruby"], [{"span": (3, 5), "reading": "メチャ"}])

    def test_elongated_greetings_keep_source_and_derive_one_length_mark(self):
        for surface, reading in (
            ("ひさしぶりー", "ヒサシブリー"),
            ("ひさしぶりーーー", "ヒサシブリー"),
            ("ありがとう〜～ｰ", "アリガトウー"),
            ("ありがとうー", "アリガトウー"),
            ("おつかれー", "オツカレー"),
        ):
            with self.subTest(surface=surface):
                text = "ビラ配り" + surface + "！！"
                prepared = prepare_fixed_annotation(text)
                view, units = reading_view(prepared, prepared["units"])
                unit, = (unit for unit in units if unit["surface"] == surface)
                self.assertEqual(unit["span"], (4, 4 + len(surface)))
                self.assertEqual(unit["reading"], reading)
                self.assertNotIn("number", unit)
                self.assertIn(f" {surface} ", view)
                self.assertEqual("".join(unit["surface"] for unit in units), text)

        for text, expected in (
            ("ありがとう ー", ["ありがとう", " ", "ー"]),
            ("行くー", ["行", "く", "ー"]),
            ("う〜ん", ["う〜ん"]),
        ):
            with self.subTest(text=text):
                self.assertEqual([part for _, _, part in prepare_fixed_annotation(text)["units"]], expected)

    def test_demo_conjunction_competes_with_particle_split(self):
        tokenize = sudachi_b(reviewed=True)
        for text, expected in (
            ("でも車で行けます。", True),
            ("でも。", True),
            ("行きたかった、でも時間がなかった。", True),
            ("誰でも参加できます。", False),
            ("お茶でも飲みましょう。", False),
            ("Messenger でも 受付いたします。", False),
            ("でもある、ということだ。", False),
        ):
            with self.subTest(text=text):
                tokens = tokenize(text)
                conjunctions = [m for m in tokens if m.surface() == "でも"]
                if expected:
                    entry, = conjunctions
                    self.assertGreater(entry.dictionary_id(), 0)
                    self.assertEqual((entry.part_of_speech()[0], entry.reading_form()), ("接続詞", "デモ"))
                else:
                    self.assertFalse(conjunctions)
                    words = [m.surface() for m in tokens]
                    self.assertIn(("で", "も"), zip(words, words[1:]))

    def test_annotation_dictionary_keeps_periods_in_abbreviations(self):
        tokenize = sudachi_b(reviewed=True)
        for text, surface, reading in (
            ("田中Jr.が来た。", "Jr.", "ジュニア"),
            ("Sr. Greenが来た。", "Sr.", "シニア"),
            ("Mrs. Greenが来た。", "Mrs.", "ミセス"),
            ("彼はMt. Fujiに登った。", "Mt.", "マウント"),
            ("Mt.Lewisでの探鳥はこれにて終了。", "Mt.", "マウント"),
        ):
            with self.subTest(text=text):
                entry, = (m for m in tokenize(text) if m.surface() == surface)
                self.assertEqual(entry.reading_form(), reading)
                self.assertGreater(entry.dictionary_id(), 0)
                self.assertIn((entry.begin(), entry.end(), surface), prepare_annotation(text, tokenize)["units"])
        entry = tokenize("Mr. Beanが来た。")[0]
        self.assertEqual((entry.surface(), entry.reading_form(), entry.dictionary_id()), ("Mr.", "ミスター", 0))

    def test_registered_fixed_expressions_keep_source_spelling_and_following_particle(self):
        tokenize = sudachi_b(reviewed=True)
        for surface, reading, following in (
            ("あっという間", "アットイウマ", "に"),
            ("アッという間", "アットイウマ", "に"),
            ("あっと言う間", "アットイウマ", "に"),
            ("あっというま", "アットイウマ", "に"),
            ("ざっと", "ザット", "読ん"),
            ("ザッと", "ザット", "読ん"),
        ):
            with self.subTest(surface=surface):
                text = "資料を" + surface + following + ("終えた。" if following == "に" else "だ。")
                tokens = list(tokenize(text))
                at, = (i for i, token in enumerate(tokens) if token.surface() == surface)
                token = tokens[at]
                self.assertEqual(token.reading_form(), reading)
                self.assertGreater(token.dictionary_id(), 0)
                self.assertEqual(tokens[at + 1].surface(), following)
                self.assertIn((token.begin(), token.end(), surface), prepare_annotation(text, tokenize)["units"])

    def test_toka_joins_only_adjacent_particles_with_supporting_context(self):
        for text, following in (
            ("りんごとかみかんを買った。", "みかん"),
            ("映画とか見る？", "見る"),
            ("理科部とか、物理部にも興味がある。", "、"),
        ):
            with self.subTest(text=text):
                prepared = prepare_fixed_annotation(text)
                raw = [surface for _, _, surface in prepared["sudachi_b"]]
                self.assertIn(("と", "か"), zip(raw, raw[1:]))
                _, records = reading_view(prepared, prepared["units"])
                index = next(i for i, unit in enumerate(records) if unit["surface"] == "とか")
                self.assertEqual(records[index]["reading"], "トカ")
                self.assertEqual(records[index]["method"], "visible_kana")
                self.assertEqual(records[index + 1]["surface"], following)
        for text, expected in (
            ("日本とかなり違う。", ("と", "かなり")),
            ("診断を受けとかないといけない。", ("受けとかない",)),
            ("明日までに解いとかないと。", ("解い", "と", "か", "ない")),
            ("何とかなる。", ("何", "と", "か")),
            ("勉強しているとか。", ("いる", "と", "か", "。")),
        ):
            with self.subTest(text=text):
                surfaces = [surface for _, _, surface in prepare_fixed_annotation(text)["units"]]
                self.assertNotIn("とか", surfaces)
                self.assertIn(expected, zip(*(surfaces[i:] for i in range(len(expected)))))

    def test_tentative_boundary_uses_the_last_valid_units_or_the_baseline_after_a_loop(self):
        text = "盛りだくさん"
        initial = [(0, 2, "盛り"), (2, 6, "だくさん")]
        only = [(0, 6, text)]
        repair = dict(initial_units=initial, units=only, rounds=[
            dict(target=dict(spans=[[0, 6]])), dict(target=dict(spans=[[2, 6]]))])
        self.assertEqual(tentative_boundary(text, repair, None), dict(units=only, spans=[[2, 6]]))
        loop = dict(repair, reason="segmentation_loop")
        self.assertEqual(tentative_boundary(text, loop, None), dict(units=initial, spans=[[0, 6]]))

    def test_reading_defaults_preserve_dictionary_provenance_and_compounds(self):
        dictionary = annotation_dictionary()
        tokenizer = dictionary.create()
        text = "私には、日本の日本銀行が見えます。"
        tokens = tokenizer.tokenize(text, SplitMode.B)
        meta = sudachi_baseline_metadata(text, tokens, tokenizer)
        self.assertEqual([(m["reading"], m.get("prepared_reading"), m["user_dictionary"])
                          for token, m in zip(tokens, meta) if token.surface() in {"私", "日本"}],
                         [("ワタクシ", "ワタシ", False), ("ニッポン", "ニホン", False), ("ニッポン", None, False)])
        text = "そう言う。"
        tokens = tokenizer.tokenize(text, SplitMode.B)
        meta = sudachi_baseline_metadata(text, tokens, tokenizer)
        self.assertEqual(meta[1], dict(reading="イウ", user_dictionary=False))
        for surface, readings in (("私", {"ワタシ", "ワタクシ", "アタシ"}), ("日本", {"ニホン", "ニッポン"}),
                                  ("言う", {"イウ"})):
            entries = dictionary.lookup(surface)
            self.assertTrue(all(entry.dictionary_id() == 0 for entry in entries))
            self.assertLessEqual(readings, {entry.reading_form() for entry in entries})

    def test_fixed_expression_variants_keep_spelling_and_project_ruby(self):
        for surface, reading, ruby in (
            ("皆様", "ミナサマ", [(0, 2, "ミナサマ")]),
            ("皆さま", "ミナサマ", [(0, 1, "ミナ")]),
            ("みな様", "ミナサマ", [(2, 3, "サマ")]),
            ("みなさま", "ミナサマ", []),
            ("皆さん", "ミナサン", [(0, 1, "ミナ")]),
            ("みなさん", "ミナサン", []),
            ("神様", "カミサマ", [(0, 2, "カミサマ")]),
            ("神さま", "カミサマ", [(0, 1, "カミ")]),
            ("かみさま", "カミサマ", []),
            ("おじいちゃん", "オジイチャン", []),
            ("お祖母ちゃん", "オバアチャン", [(1, 3, "バア")]),
            ("お母ちゃん", "オカアチャン", [(1, 2, "カア")]),
            ("おばさん", "オバサン", []),
            ("お土産", "オミヤゲ", [(1, 3, "ミヤゲ")]),
            ("おもてなし", "オモテナシ", []),
            ("ごちそうさま", "ゴチソウサマ", []),
            ("ご褒美", "ゴホウビ", [(1, 3, "ホウビ")]),
        ):
            with self.subTest(surface=surface):
                baseline = prepare_fixed_annotation(surface + "に。")
                self.assertEqual(baseline["units"][0], (0, len(surface), surface))
                _, units = reading_view(baseline, baseline["units"], target_spans={(0, len(surface))})
                unit = units[0]
                self.assertEqual(prepared_readings(baseline)[unit["span"]], reading)
                if "number" in unit:
                    self.assertEqual(unit["prepared_reading"], reading)
                    attach_reading(unit, reading)
                self.assertEqual(unit["reading"], reading)
                row = dict(status="draft", units=units)
                project_drafts([row])
                self.assertEqual([(a, b, item["reading"]) for item in row["ruby"] for a, b in [item["span"]]], ruby)
        for text, expected in (
            ("かみ様に。", ["かみ", "様", "に", "。"]),
            ("女神様に。", ["女神", "様", "に", "。"]),
            ("おばあちゃんたち。", ["おばあちゃん", "たち", "。"]),
            ("おじいちゃんねる。", ["お", "じい", "ちゃんねる", "。"]),
            ("必ずお守りいただきます。", ["必ず", "お", "守り", "いただきます", "。"]),
        ):
            with self.subTest(text=text):
                self.assertEqual([part for _, _, part in prepare_fixed_annotation(text)["units"]], expected)

    def test_annotation_dictionary_removes_list_and_decorative_headwords(self):
        original = Dictionary(dict="core")
        dictionary = annotation_dictionary()
        for surface in excluded_headwords():
            with self.subTest(surface=surface):
                self.assertTrue(original.lookup(surface))
                self.assertFalse(dictionary.lookup(surface))
        tokenize = dictionary.create()
        for text, expected in (
            ("私自身に", ["私", "自身", "に"]),
            ("小・中学校", ["小", "・", "中学校"]),
            ("日・祝日", ["日", "・", "祝日"]),
            ("不・思・議", ["不", "・", "思", "・", "議"]),
            ("カフェ・オ・レ", ["カフェ・オ・レ"]),
            ("サントメ・プリンシペ", ["サントメ・プリンシペ"]),
        ):
            with self.subTest(text=text):
                self.assertEqual([m.surface() for m in tokenize.tokenize(text, SplitMode.B)], expected)

    def test_te_joins_the_verb_before_a_separate_wa(self):
        for text, expected in (
            ("ご依頼につきましては、", ["ご", "依頼", "に", "つきまして", "は", "、"]),
            ("開催に当たりましては、", ["開催", "に", "当たりまして", "は", "、"]),
            ("食べてはいけません。", ["食べて", "は", "いけません", "。"]),
            ("書いては消す。", ["書いて", "は", "消す", "。"]),
            ("ましてや本人は知りません。", ["まして", "や", "本人", "は", "知りません", "。"]),
        ):
            with self.subTest(text=text):
                self.assertEqual([unit[2] for unit in prepare_fixed_annotation(text)["units"]], expected)

    def test_middle_dot_katakana_exceptions_keep_the_word_and_derive_the_reading(self):
        for surface in sorted(MIDDLE_DOT_WORDS | {"ｶﾌｪ･ｵ･ﾚ"}):
            with self.subTest(surface=surface):
                text = f"「{surface}」"
                baseline = prepare_fixed_annotation(text)
                self.assertEqual([w for _, _, w in baseline["units"]], ["「", surface, "」"])
                _, units = reading_view(baseline, baseline["units"])
                word = units[1]
                self.assertEqual(word["method"], "visible_kana")
                self.assertNotIn("number", word)
                self.assertNotRegex(word["reading"], "[・･]")
        for text, expected in (
            ("パ・リーグ", ["パ", "・", "リーグ"]),
            ("セ・リーグ", ["セ", "・", "リーグ"]),
            ("サントメ・プリンシペ", ["サントメ", "・", "プリンシペ"]),
        ):
            with self.subTest(text=text):
                baseline = prepare_fixed_annotation(text)
                self.assertEqual([w for _, _, w in baseline["units"]], expected)

    def test_weekend_day_list_keeps_the_dot_and_projects_separate_ruby(self):
        for text, expected in (
            ("土・日曜", [("土", "ド"), ("・", None), ("日曜", "ニチヨウ")]),
            ("土･日曜日", [("土", "ド"), ("･", None), ("日曜日", "ニチヨウビ")]),
        ):
            with self.subTest(text=text):
                baseline = prepare_fixed_annotation(text)
                _, units = reading_view(baseline, baseline["units"])
                self.assertEqual([(u["surface"], u["reading"]) for u in units], expected)
                row = dict(status="draft", units=units)
                project_drafts([row])
                self.assertEqual([item["reading"] for item in row["ruby"]], [expected[0][1], expected[2][1]])
        baseline = prepare_fixed_annotation("土を掘る。")
        _, units = reading_view(baseline, baseline["units"])
        self.assertEqual(units[0]["method"], "api")

    def test_invalid_reading_batches_keep_valid_sentences(self):
        rows = [dict(number=i, api_view="[1:漢字]", units=[dict(number="1", surface="漢字", reading=None)])
                for i in range(1, 11)]

        def respond(endpoint, body, **kwargs):
            numbers = json.loads(body["messages"][1]["content"])
            content = "bad JSON" if "2" in numbers else json.dumps({n: {"1": "カンジ"} for n in numbers})
            return dict(choices=[dict(finish_reason="stop", message=dict(content=content))], usage={})

        with (TemporaryDirectory() as tmp,
              patch("yomi_api_cache.batch_transport", side_effect=respond) as transport):
            calls = assign_isolated(rows, APIQueryCache(Path(tmp) / "test.sqlite3"))
        self.assertEqual(transport.call_count, len(calls))
        self.assertEqual([c.get("validation_retry", 0) for c in calls if "2" in c["numbers"]], [0, 1, 2])
        self.assertEqual([row["units"][0]["reading"] for row in rows], ["カンジ", None] + ["カンジ"] * 8)
        self.assertEqual(rows[1]["units"][0]["review"], ["no_candidate"])

    @patch("yomi_reading_pilot.chat_query")
    def test_partial_reading_response_keeps_other_units_in_the_same_sentence(self, query):
        def respond(cache, body, parse, *, cacheable, validation_retries):
            self.assertEqual(validation_retries, 0)
            result = parse(dict(choices=[dict(finish_reason="stop", message=dict(
                content=json.dumps({"7": {"1": "カンジ", "3": "ヨム"}})))], usage={}))
            self.assertFalse(cacheable(result))
            return result, False

        query.side_effect = respond
        units = [dict(number=str(i), surface=surface, reading=None)
                 for i, surface in enumerate(("漢字", "xyz", "読む"), 1)]
        assign_isolated([dict(number=7, api_view="[1:漢字] [2:xyz] [3:読む]", units=units)], None)
        self.assertEqual(query.call_count, 3)
        prompts = [call.args[1]["messages"][0]["content"] for call in query.call_args_list]
        self.assertEqual(len(set(prompts)), 3)
        for prompt in prompts[1:]:
            self.assertIn('{"7": ["2"]}', prompt)
        self.assertEqual([unit["reading"] for unit in units], ["カンジ", None, "ヨム"])
        self.assertEqual(units[1]["review"], ["no_candidate"])

    def test_each_reading_retry_targets_only_remaining_failures(self):
        units = [dict(number=str(i), surface=surface, reading=None)
                 for i, surface in enumerate(("漢字", "読む", "名前", "何"), 1)]
        answers = [{"1": "カンジ?", "2": "ドク", "4": None}, {"1": "ジ", "2": "ヨム", "3": "name"},
                   {"2": "ドク", "3": "ナマエ"}]
        replies = [dict(choices=[dict(finish_reason="stop", message=dict(content=json.dumps({"7": answer})))],
                        usage={}) for answer in answers]
        with (TemporaryDirectory() as tmp,
              patch("yomi_api_cache.batch_transport", side_effect=replies) as transport):
            calls = assign_isolated([dict(number=7, api_view="[1:漢字] [2:読む] [3:名前] [4:何]", units=units)],
                                    APIQueryCache(Path(tmp) / "test.sqlite3"))
        self.assertEqual([c.get("validation_retry", 0) for c in calls], [0, 1, 2])
        self.assertIn('{"7": ["2", "3"]}', transport.call_args_list[1].args[1]["messages"][0]["content"])
        self.assertIn('{"7": ["3"]}', transport.call_args_list[2].args[1]["messages"][0]["content"])
        self.assertEqual([unit["reading"] for unit in units], ["カンジ", "ヨム", "ナマエ", None])
        self.assertEqual([unit["review"] for unit in units], [["uncertain_reading"], [], [], ["no_candidate"]])

    @patch("yomi_reading_pilot.chat_query")
    def test_valid_reading_retry_matches_a_valid_first_response(self, query):
        from copy import deepcopy

        rows = [dict(number=7, api_view="[1:アッという間] [2:読む] [3:名前]", units=[
            dict(number="1", surface="アッという間", reading=None),
            dict(number="2", surface="読む", reading=None),
            dict(number="3", surface="名前", reading=None),
        ])]
        immediate, retried = deepcopy(rows), deepcopy(rows)
        replies = iter((
            {"1": "アットイウマ", "2": "ヨム", "3": None},
            {"1": "アッという間", "2": "ヨム", "3": None},
            {"1": "アットイウマ", "2": "ドク", "3": "ナマエ"},
        ))

        def respond(cache, body, parse, *, cacheable, validation_retries):
            self.assertEqual(validation_retries, 0)
            answer = next(replies)
            result = parse(dict(choices=[dict(finish_reason="stop", message=dict(
                content=json.dumps({"7": answer})))], usage={}))
            self.assertEqual(cacheable(result), answer["1"] != "アッという間")
            return result, False

        query.side_effect = respond
        assign_isolated(immediate, None)
        first, retry = assign_isolated(retried, None)
        self.assertEqual(immediate, retried)
        self.assertEqual(first["invalid_readings"], {"7": {"1": "アッという間"}})
        self.assertTrue(retry["validation_retry"])

    def test_mijika_uses_conventional_ruby_including_older_baselines(self):
        tokenize = sudachi_b(reviewed=True)
        tokens = tokenize("身近な課題です。")
        self.assertEqual((tokens[0].surface(), tokens[0].reading_form()), ("身近", "ミヂカ"))
        old = dict(units=[(0, 2, "身近")], sudachi_b=[(0, 2, "身近")],
                   sudachi_meta=[dict(reading="ミジカ")])
        self.assertEqual(prepared_readings(old), {(0, 2): "ミヂカ"})

    def test_core_ruby_spellings_keep_inflections_and_distinct_readings(self):
        patched = fixed_sudachi_dictionary()
        upstream = Dictionary(dict="core")
        corrections = system_reading_corrections()
        for surface, old in corrections:
            with self.subTest(surface=surface):
                before = upstream.lookup(surface)
                after = patched.lookup(surface)
                self.assertTrue(any(word.reading_form() == old for word in before))
                self.assertEqual(
                    [(word.word_id(), word.part_of_speech(), word.dictionary_form(), word.reading_form()) for word in after],
                    [(word.word_id(), word.part_of_speech(), word.dictionary_form(),
                      corrections.get((surface, word.reading_form()), word.reading_form())) for word in before],
                )
        for surface, reading in (("間近く", "マヂカク"), ("手近かった", "テヂカカッタ"),
                                 ("近々", "チカヂカ"), ("鼻血", "ハナヂ"),
                                 ("散りぢり", "チリヂリ"), ("短い", "ミジカイ"), ("添え字", "ソエジ"),
                                 ("十日", "トオカ"), ("十を数える", "ジュウヲカゾエル")):
            with self.subTest(text=surface):
                self.assertEqual("".join(token.reading_form() for token in sudachi_b(reviewed=True)(surface)), reading)

    def test_iu_inflections_use_written_ruby(self):
        tokenize = sudachi_b(reviewed=True)
        for text, surface, reading in (
            ("そう言います。", "言い", "イイ"),
            ("何も言わない。", "言わ", "イワ"),
            ("そう言った。", "言っ", "イッ"),
            ("そう言えばいい。", "言え", "イエ"),
            ("本当のことを言えない。", "言え", "イエ"),
            ("先に言おう。", "言おう", "イオウ"),
        ):
            with self.subTest(text=text):
                self.assertEqual([token.reading_form() for token in tokenize(text)
                                  if token.surface() == surface], [reading])

    def test_registered_digit_letter_word_survives_numeric_postprocessing(self):
        tokenize = sudachi_b(reviewed=True)
        for text, surfaces in (
            ("3Dプリンター", ["3D", "プリンター"]),
            ("３Ｄ映像", ["３Ｄ", "映像"]),
            ("13D", ["13", "D"]),
            ("10kg", ["10", "kg"]),
        ):
            with self.subTest(text=text):
                prepared = prepare_annotation(text, tokenize)
                self.assertEqual([surface for _, _, surface in prepared["units"]], surfaces)
                _, units = reading_view(prepared, prepared["units"])
                self.assertEqual("number" in units[0], text.startswith(("3D", "３Ｄ")))

    def test_registered_degree_name_bypasses_symbol_split_without_changing_temperature(self):
        import yomi_segmentation as seg
        with patch.object(seg, "_designation_dictionary") as factory:
            item = factory.return_value.lookup.return_value[0]
            item.reading_form.return_value = "キュート"
            factory.return_value.lookup.side_effect = lambda key: [item] if key == "℃-ute" else []
            seg._hyphenated_reading.cache_clear()
            self.addCleanup(seg._hyphenated_reading.cache_clear)
            for name in ("℃-ute", "°C-ute", "℃－ＵＴＥ", "°Ｃ‐ｕｔｅ"):
                text = name + "の曲。"
                prepared = prepare_fixed_annotation(text)
                _, units = reading_view(prepared, prepared["units"])
                self.assertEqual((units[0]["surface"], units[0]["prepared_reading"]), (name, "キュート"))
            self.assertIn((2, 3, "℃"), prepare_fixed_annotation("30℃です。")["units"])

    def test_hyphenated_designations_use_source_exact_units_and_reading_defaults(self):
        for text, expected in (
            ("Ｅ－３。", [("Ｅ", "イー"), ("－", None), ("３", None)]),
            ("M-1グランプリ。", [("M-1", "エムワン"), ("グランプリ", None)]),
            ("M-1の部品。", [("M", "エム"), ("-", None), ("1", None), ("の", None), ("部品", None)]),
            ("7-Eleven。", [("7-Eleven", "セブンイレブン")]),
            ("Wi‑Fi。", [("Wi‑Fi", "ワイファイ")]),
            ("non-no。", [("non-no", "ノンノ")]),
            ("ＮＯＮ－ＮＯ。", [("ＮＯＮ－ＮＯ", "ノンノ")]),
            ("e‐learning。", [("e‐learning", "イーラーニング")]),
            ("K-POP。", [("K-POP", "ケーポップ")]),
            ("J-POP。", [("J-POP", "ジェーポップ")]),
            ("G-SHOCK。", [("G-SHOCK", "ジーショック")]),
        ):
            with self.subTest(text=text):
                prepared = prepare_fixed_annotation(text)
                _, units = reading_view(prepared, prepared["units"])
                self.assertEqual([(u["surface"], u.get("prepared_reading")) for u in units[:-1]], expected)
                self.assertTrue(all("number" not in u for u in units if u["surface"].isdecimal()))

    def test_native_count_spelling_variants_use_the_expected_reading_path(self):
        prepared = prepare_fixed_annotation("３ツとよっつ。")
        view, units = reading_view(prepared, prepared["units"])
        self.assertIn("[1:３ツ]", view)
        self.assertEqual(next(unit for unit in units if unit["surface"] == "よっつ")["reading"], "ヨッツ")

    def test_native_count_ordinals_split_the_fused_suffix_and_project_digit_ruby(self):
        for text, count, suffix, reading in (
            ("まず1つめは、", "1つ", "め", "ヒトツ"),
            ("2つめは、", "2つ", "め", "フタツ"),
            ("3つめは", "3つ", "め", "ミッツ"),
            ("１ツメです。", "１ツ", "メ", "ヒトツ"),
            ("２ﾂﾒです。", "２ﾂ", "ﾒ", "フタツ"),
        ):
            with self.subTest(text=text):
                prepared = prepare_fixed_annotation(text)
                _, units = reading_view(prepared, prepared["units"])
                self.assertEqual("".join(unit["surface"] for unit in units), text)
                index = next(i for i, unit in enumerate(units) if unit["surface"] == count)
                unit = units[index]
                self.assertEqual(units[index + 1]["surface"], suffix)
                self.assertIn("number", unit)
                attach_reading(unit, reading)
                row = dict(status="draft", units=units)
                project_drafts([row])
                start, _ = unit["span"]
                self.assertEqual(row["ruby"], [dict(span=(start, start + 1), reading=reading[:-1])])
        for text, expected in (("21つめ", ["21", "つめ"]), ("1.2つめ", ["1.2", "つめ"]),
                               ("1つめた", ["1", "つめた"]), ("第1つめ", ["第", "1", "つめ"])):
            with self.subTest(text=text):
                morphology = prepare_fixed_annotation(text)
                self.assertEqual([unit[2] for unit in morphology["units"]], expected)

    def test_copied_wave_marks_are_normalized_only_for_the_source_unit(self):
        for marks in ("〜〜", "～", "〜～"):
            raw = "ホメラレマシタ" + marks
            unit = dict(surface="褒められました" + marks)
            attach_reading(unit, raw)
            self.assertEqual((unit["api_reading"], unit["reading"], unit["review"]),
                             (raw, "ホメラレマシター", []))
            attach_reading(unit, raw + "?")
            self.assertEqual(unit["review"], ["uncertain_reading"])
            attach_reading(unit, raw + "!")
            self.assertEqual(unit["review"], ["invalid_reading"])
        unit = dict(surface="褒められました")
        attach_reading(unit, "ホメラレマシタ〜〜")
        self.assertEqual(unit["review"], ["invalid_reading"])

    def test_common_letters_and_quantity_readings_preserve_source_units(self):
        text = "Ｍを購入し、２．５ｔの荷物を10 m運ぶ。"
        prepared = prepare_fixed_annotation(text)
        _, units = reading_view(prepared, prepared["units"])
        self.assertEqual("".join(unit["surface"] for unit in units), text)
        self.assertEqual({unit["surface"]: unit["prepared_reading"] for unit in units
                          if "prepared_reading" in unit},
                         {"Ｍ": "エム", "ｔ": "トン", "m": "メートル"})
        self.assertTrue(all("number" not in unit for unit in units if unit["surface"] in {"２．５", "10"}))
        unit = next(u for u in units if u["surface"] == "Ｍ")
        attach_reading(unit, None)
        self.assertEqual((unit["reading"], unit["review"]), ("エム", ["no_candidate"]))
        attach_reading(unit, "メートル")
        self.assertEqual((unit["reading"], unit["review"]), ("メートル", []))

    def test_parenthesized_laugh_has_local_ruby_and_no_api_target(self):
        for marker in ("(笑)", "（笑）", "(笑）", "（笑)"):
            with self.subTest(marker=marker):
                prepared = prepare_fixed_annotation(f"良い寝顔です事〜{marker}。")
                view, units = reading_view(prepared, prepared["units"])
                self.assertEqual(view, f"[1:良い] [2:寝顔] です [3:事] 〜 {marker} 。")
                row = dict(status="draft", units=units)
                project_drafts([row])
                self.assertEqual(row["ruby"], [dict(span=(9, 10), reading="ワライ")])
                laugh, = (u for u in units if u["surface"] == marker)
                self.assertNotIn("number", laugh)
                self.assertEqual(laugh["review"], [])

    def test_only_exact_markers_bypass_reading_assignment(self):
        prepared = prepare_fixed_annotation("笑（笑）笑（笑い）（月）(株主)")
        view, _ = reading_view(prepared, prepared["units"])
        self.assertEqual(view, "[1:笑] （笑） [2:笑] （ [3:笑い] ） （ [4:月] ） ( [5:株主] )")

    def test_parenthesized_markers_preserve_source_and_project_only_inside(self):
        markers = {"笑": "ワライ", "泣": "ナキ", "汗": "アセ", "涙": "ナミダ", "爆笑": "バクショウ",
                   "苦笑": "ニガワライ", "株": "カブ", "有": "ユウ", "代": "ダイ", "資": "シ"}
        extra = {"株": ("カブシキガイシャ",), "苦笑": ("クショウ",)}
        for left, right in ("()", "（）", "(）", "（)"):
            words = [left + word + right for word in markers]
            prepared = prepare_fixed_annotation("".join(words))
            view, units = reading_view(prepared, prepared["units"])
            self.assertEqual(view, " ".join(words))
            self.assertEqual([u["surface"] for u in units], words)
            self.assertEqual([u["reading"] for u in units], list(markers.values()))
            self.assertEqual(prepared_readings(prepared), {u["span"]: u["reading"] for u in units})
            for word in words:
                readings = dictionary_readings(word, fixed_sudachi_dictionary())
                self.assertEqual(readings, (markers[word[1:-1]], *extra.get(word[1:-1], ())))
                for reading in readings:
                    self.assertEqual(project(word, reading, {})[1], ((1, len(word) - 1, reading),))

    def test_laughter_runs_and_standalone_variables_have_different_defaults(self):
        for text, surface, expected in (
            ("それは無理w", "w", None),
            ("笑ったｗ。", "ｗ", None),
            ("これは無理www。", "www", None),
            ("だなｗでも、次はどうかな。", "ｗ", None),
            ("ちゃったw 客の心を掴む。", "w", None),
            ("運転しましょうｗｗｗ（補足）", "ｗｗｗ", None),
            ("感想ですｗｗ Ｖさんも。", "ｗｗ", None),
            ("ｗ これぞクラン対戦だー", "ｗ", None),
            ("もう皆さんおなじみのｗさもえどんさん", "ｗ", None),
            ("配牌（ｗ）でも", "ｗ", None),
            ("コマンドキーとｗキー", "ｗ", "ダブリュー"),
            ("幅w。", "w", "ダブリュー"),
            ("w=10。", "w", "ダブリュー"),
        ):
            with self.subTest(text=text):
                prepared = prepare_fixed_annotation(text)
                _, units = reading_view(prepared, prepared["units"])
                optional, = (unit for unit in units if unit.get("allow_no_reading"))
                self.assertEqual((optional["surface"], optional["reading"]), (surface, expected))
                self.assertNotIn("number", optional)
                self.assertNotIn(surface, alphabet_targets(text))
                self.assertEqual("".join(unit["surface"] for unit in units), text)

        url = "URLはwww.example.comです。"
        prepared = prepare_fixed_annotation(url)
        _, units = reading_view(prepared, prepared["units"])
        self.assertIn("www.example.com", alphabet_targets(url))
        self.assertFalse(any(unit.get("allow_no_reading") for unit in units))

    def test_api_laughter_is_an_explicit_omission(self):
        from yomi_reading_review import update_reading
        from apply_yomi_review_issue import replace_review_range
        for surface, raw in (("w", "ワラ"), ("ｗ", "わらい"), ("www", "ワラワラワラ?"), ("ｗw", "ワライワライ")):
            unit = dict(surface=surface, reading="ダブリュー", review=["uncertain_reading"])
            attach_reading(unit, raw)
            self.assertEqual((unit["api_reading"], unit["reading"], unit["review"]), (raw, None, []))
            self.assertTrue(unit["allow_no_reading"])
            self.assertTrue(update_reading(unit, raw))
            self.assertIsNone(unit["reading"])
        for surface, raw in (("笑い", "ワライ"), ("W", "ワラ"), ("w", "ワット"), ("ｗ", "ダブリュー")):
            unit = dict(surface=surface)
            attach_reading(unit, raw)
            self.assertEqual(unit["reading"], raw)
        row = dict(text="w", units=[dict(start=0, end=1, surface="w", reading="ダブリュー", review=[])])
        for model, expected in ((True, None), (False, "ワラ")):
            result, = replace_review_range(row, [0, 1], [dict(surface="w", reading="ワラ")],
                                           fixed_sudachi_dictionary(), lambda _: (), model=model)
            self.assertEqual((result["reading"], result["review"]), (expected, []))

    def test_literal_w_not_laughter(self):
        from yomi_optional_readings import laughter_spans
        for text in ("600wで加熱", "11000ｗでした", "8w4d", "重みwを指定", "変数（w）",
                     "関数f(w)", "「ｗ」のキー", "これはwww.example.comです", "幅Ｗ", "w=10", "３６ｗの蛍光管"):
            with self.subTest(text=text):
                self.assertFalse(list(laughter_spans(text)))

    def test_kanji_digits_separate_an_explicit_omission_from_an_unknown_reading(self):
        text = "二〇二六年の七五三に加藤一二三が来た。"
        prepared = prepare_fixed_annotation(text)
        _, units = reading_view(prepared, prepared["units"])
        digits, celebration, name = [unit for unit in units if unit.get("allow_no_reading")]
        self.assertEqual((digits["surface"], digits["reading"]), ("二〇二六", None))
        self.assertNotIn("number", digits)
        self.assertIn("number", celebration)
        self.assertIn("number", name)
        attach_reading(celebration, None)
        self.assertEqual(celebration["review"], ["no_candidate"])
        attach_reading(celebration, "NO_READING")
        self.assertIsNone(celebration["reading"])
        self.assertEqual(celebration["review"], [])
        attach_reading(celebration, "シチゴサン")
        attach_reading(name, "ヒフミ")
        row = dict(status="draft", units=[digits, celebration, name])
        project_drafts([row])
        self.assertEqual(row["ruby"], [dict(span=celebration["span"], reading="シチゴサン"),
                                       dict(span=name["span"], reading="ヒフミ")])

    def test_compatibility_symbol_readings_are_local_and_source_exact(self):
        text = ("5㎜、13.5㎡、60℃(140℉)、№１。5㎝、100㎞、1㎥、20㏄、2ℓ。"
                "㈱㊑㈲㊒㈳㊓㈶㊖㈿㈻㈹㈾㍿。㍾㍽㍼㍻㋿。させていただき〼。")
        expected = {"㎜": "ミリ", "㎡": "ヘイホウメートル", "℃": "ド", "℉": "カシド",
                    "№": "ナンバー", "㎝": "センチ", "㎞": "キロメートル", "㎥": "リッポウメートル",
                    "㏄": "シーシー", "ℓ": "リットル", "〼": "マス", "㈱": "カブ", "㊑": "カブ",
                    "㈲": "ユウ", "㊒": "ユウ", "㈳": "シャ", "㊓": "シャ", "㈶": "ザイ", "㊖": "ザイ",
                    "㈿": "キョウ", "㈻": "ガク", "㈹": "ダイ", "㈾": "シ", "㍿": "カブシキガイシャ",
                    "㍾": "メイジ", "㍽": "タイショウ", "㍼": "ショウワ", "㍻": "ヘイセイ", "㋿": "レイワ"}
        prepared = prepare_fixed_annotation(text)
        _, units = reading_view(prepared, prepared["units"])
        symbols = [unit for unit in units if unit["surface"] in expected]
        self.assertEqual({unit["surface"]: unit["reading"] for unit in symbols}, expected)
        baseline = prepared_readings(prepared)
        for unit in symbols:
            self.assertNotIn("number", unit)
            self.assertEqual(baseline[unit["span"]], unit["reading"])
        self.assertEqual("".join(unit["surface"] for unit in units), text)
        row = dict(status="draft", units=units)
        project_drafts([row])
        self.assertEqual(row["ruby"], [dict(span=unit["span"], reading=unit["reading"]) for unit in symbols])

        missing = dict(surface="㎜", reading=None, ruby=[], review=["missing_required_ruby"])
        edited = dict(surface="㎜", reading="ミリメートル", ruby=[[0, 1, "ミリメートル"]])
        doc = dict(sentences=[dict(units=[missing, edited])])
        self.assertEqual(refresh_compatibility_symbol_readings(doc), {"㎜": 1})
        self.assertEqual(missing["ruby"], [[0, 1, "ミリ"]])
        self.assertTrue(missing["target"])
        self.assertEqual(missing["review"], [])
        self.assertEqual(edited["reading"], "ミリメートル")
        self.assertFalse(refresh_compatibility_symbol_readings(doc))

    def test_weekday_symbols_need_dates_and_use_no_reading_request(self):
        for glyphs, prefix in (("㈪㈫㈬㈭㈮㈯㈰", "４月３日　"), ("㊊㊋㊌㊍㊎㊏㊐", "4/3")):
            for glyph, reading in zip(glyphs, "ゲツ カ スイ モク キン ド ニチ".split(), strict=True):
                with self.subTest(glyph=glyph):
                    prepared = prepare_fixed_annotation(prefix + glyph + "に開催。")
                    _, units = reading_view(prepared, prepared["units"])
                    unit, = [u for u in units if u["surface"] == glyph]
                    self.assertNotIn("number", unit)
                    self.assertEqual(unit["reading"], reading)
                    self.assertEqual(prepared_readings(prepared)[unit["span"]], reading)
                    row = dict(status="draft", units=units)
                    project_drafts([row])
                    self.assertIn(dict(span=unit["span"], reading=reading), row["ruby"])
        prepared = prepare_fixed_annotation("木造DE㊍RUでコストメリット。㊗㊙")
        _, units = reading_view(prepared, prepared["units"])
        self.assertFalse(any(u["method"] == "compatibility_symbol" for u in units))

    def test_symbol_backfill_preserves_context_and_review_choices(self):
        text = "㈱と4/3㊐、DE㊍RU"
        company, sunday, brand = units = [dict(surface=c, start=i, end=i + 1, reading=None, ruby=[])
                                          for i, c in enumerate(text) if c in "㈱㊐㊍"]
        doc = dict(sentences=[dict(text=text, restorable=dict(units=units))])
        self.assertEqual(refresh_compatibility_symbol_readings(doc), {"㈱": 1, "㊐": 1})
        self.assertEqual([c["reading"] for c in company["choices"]], ["カブ", "カブシキガイシャ"])
        self.assertEqual(sunday["ruby"], [[0, 1, "ニチ"]])
        self.assertEqual(brand["ruby"], [])
        self.assertFalse(refresh_compatibility_symbol_readings(doc))

    def test_kilogram_fallback_uses_the_exact_source_unit(self):
        for text, surface in (
            ("10kg増えた。", "kg"),
            ("単位はkgです。", "kg"),
            ("10kg/m²です。", "kg"),
            ("比重は10g/kgです。", "kg"),
            ("単位はｋｇです。", "ｋｇ"),
            ("10㎏増えた。", "㎏"),
        ):
            with self.subTest(text=text):
                prepared = prepare_fixed_annotation(text)
                _, units = reading_view(prepared, prepared["units"])
                unit, = (u for u in units if u["surface"] == surface)
                self.assertIn("number", unit)
                self.assertEqual(prepared_readings(prepared)[unit["span"]], "キログラム")
                self.assertEqual("".join(u["surface"] for u in units), text)
                row = dict(status="draft", units=[unit])
                for api_reading, expected in ((None, "キログラム"), ("kg", "キログラム"), ("キロ", "キロ")):
                    attach_reading(unit, api_reading)
                    project_drafts([row])
                    self.assertEqual(unit["reading"], expected)
                    self.assertEqual(row["ruby"], [dict(span=unit["span"], reading=expected)])

        text = "型番はABkgCDです。"
        prepared = prepare_fixed_annotation(text)
        _, units = reading_view(prepared, prepared["units"])
        identifier, = (u for u in units if u["surface"] == "ABkgCD")
        self.assertNotIn("prepared_reading", identifier)

    def test_split_day_in_numeric_range_uses_the_regular_reading(self):
        text = "2～5日間、4〜14日間、５、６日、14日間。"
        prepared = prepare_fixed_annotation(text)
        _, units = reading_view(prepared, prepared["units"])
        self.assertEqual("".join(unit["surface"] for unit in units), text)
        days = [unit for unit in units if unit["surface"] == "日"]
        self.assertEqual([text[unit["span"][0] - 1] for unit in days], ["5", "4", "６"])
        baseline = prepared_readings(prepared)
        for unit, reply in zip(days, ("カ", "カ?", None), strict=True):
            attach_reading(unit, reply)
            self.assertEqual((unit["reading"], unit["api_reading"], unit["review"]), ("ニチ", reply, []))
            self.assertEqual(baseline[unit["span"]], "ニチ")
        single = next(unit for unit in units if unit["surface"] == "14日")
        attach_reading(single, "ジュウヨッカ")
        self.assertNotIn("fixed_reading", single)
        self.assertEqual(single["reading"], "ジュウヨッカ")
        projectable = dict(status="draft", units=[*days, single])
        project_drafts([projectable])
        self.assertEqual([item["reading"] for item in projectable["ruby"]], ["ニチ"] * 3 + ["ジュウヨッカ"])

    def test_compound_reading_prefills_only_matching_units(self):
        dictionary = annotation_dictionary()
        tokenizer = dictionary.create()
        text = "楽天市場と他の市場を比べた。"
        raw = tokenizer.tokenize(text, SplitMode.B)
        prepared = prepare_annotation(text, lambda _: raw)
        prepared["sudachi_meta"] = sudachi_baseline_metadata(text, raw, tokenizer)
        view, units = reading_view(prepared, prepared["units"])
        markets = [unit for unit in units if unit["surface"] == "市場"]
        first, second = markets
        self.assertEqual((first["reading"], first["method"]), ("イチバ", "fixed_compound_reading"))
        self.assertNotIn("number", first)
        self.assertIn("number", second)
        self.assertIn("] 市場 と", view)
        row = dict(status="draft", units=[first])
        project_drafts([row])
        self.assertEqual([ruby["reading"] for ruby in row["ruby"]], ["イチバ"])

        merged = [(0, 4, "楽天市場"), *prepared["units"][2:]]
        _, updated = reading_view(prepared, merged)
        self.assertNotIn("fixed_compound_reading", [unit["method"] for unit in updated])

        for meta, raw_unit in zip(prepared["sudachi_meta"], prepared["sudachi_b"]):
            if raw_unit == (2, 4, "市場"):
                meta["reading"] = "イチバ"
        _, updated = reading_view(prepared, prepared["units"])
        self.assertNotIn("fixed_compound_reading", [unit["method"] for unit in updated])

    def test_few_days_readings_are_prefilled_without_numbering_the_units(self):
        text = "数日前、数日間、5日、日数、日が昇る。"
        prepared = prepare_fixed_annotation(text)
        view, units = reading_view(prepared, prepared["units"])
        readings = [("数", "スウ"), ("日", "ジツ"), ("数日間", "スウジツカン")]
        local = [unit for unit in units if unit["method"] == "fixed_duration"]
        self.assertEqual([(unit["surface"], unit["reading"]) for unit in local], readings)
        self.assertTrue(all("number" not in unit for unit in local))
        self.assertIn("数 日", view)
        self.assertRegex(view, r"\[\d+:日\]")
        self.assertTrue(all("number" in unit for unit in units if unit["surface"] in {"5日", "日数"}))
        baseline = prepared_readings(prepared)
        self.assertEqual([baseline[unit["span"]] for unit in local], [kana for _, kana in readings])
        row = dict(status="draft", units=units)
        project_drafts([row])
        self.assertEqual([item["reading"] for item in row["ruby"]], [kana for _, kana in readings])

    def test_repeated_stretch_normalizes_api_reading_and_preserves_ruby_offsets(self):
        for surface in ("抜けたーーーーー", "抜けた〜〜〜", "抜けたｰ～ー"):
            with self.subTest(surface=surface):
                unit = dict(surface=surface, span=(0, len(surface)), reading=None, number="1")
                attach_reading(unit, "ヌケターーーーー")
                row = dict(status="draft", text=surface, units=[unit])
                project_drafts([row])
                self.assertEqual(unit["surface"], surface)
                self.assertEqual(unit["reading"], "ヌケター")
                self.assertEqual(unit["api_reading"], "ヌケターーーーー")
                self.assertEqual(unit["review"], [])
                self.assertEqual(row["ruby"], [dict(span=(0, 1), reading="ヌ")])

    def test_short_symbols_keep_contextual_uses_available(self):
        text = "145NとLow-E、Ｈな話、2m+3=7と80 m/sを例示し、Hなどの文字を書く。"
        readings = prepared_alphabet_readings(text)
        self.assertEqual({(text[a:b], kana) for (a, b), kana in readings.items()},
                         {("H", "エイチ"), ("E", "イー")})

    def test_number_only_reading_targets_and_preserve_original_text(self):
        text = "Ａ子と二○二四年に会った(^^)。"
        prepared = prepare_fixed_annotation(text)
        view, records = reading_view(prepared, prepared["units"])
        self.assertEqual("".join(u["surface"] for u in records), text)
        self.assertNotIn("(^^)", view)
        self.assertIn("二○二四", view)
        self.assertNotIn("二○二四]", view)
        self.assertTrue(all("number" in u for u in records if "Ａ" in u["surface"]))
        self.assertEqual(next(u for u in records if u["surface"] == "(^^)")["reading"], "カオモジ")

    def test_check_katakana_and_preserve_uncertain_reading_as_a_suggestion(self):
        for surface, answer, reading, flags in (
            ("健康", "タケヤス?", "タケヤス", ["uncertain_reading"]),
            ("健康", None, None, ["no_candidate"]),
            ("健康", "けんこう", None, ["invalid_reading"]),
            ("読み", "ヨム", "ヨム", ["visible_kana_mismatch"]),
            ("四ツ谷", "ヨツヤ", "ヨツヤ", []),
        ):
            with self.subTest(surface=surface, answer=answer):
                unit = dict(surface=surface, reading=None)
                attach_reading(unit, answer)
                self.assertEqual((unit["reading"], unit["review"]), (reading, flags))


class LinkedAllocationTest(unittest.TestCase):
    def test_local_first_and_sol_validation(self):
        from yomi_reading_pilot import apply_repeated_readings

        for reply, expected, calls in [(None, "ケンギョウ", 0), ("キショウ ケンギョウ", "ケンギョウ", 1),
                                       ("?", None, 1), ("キショウケンギョウ", None, 3), ("キショウ ギョウ", None, 3)]:
            with (self.subTest(reply=reply), TemporaryDirectory() as tmp,
                  patch("yomi_api_cache.batch_transport") as query):
                def respond(endpoint, body, **kwargs):
                    self.assertEqual(body["model"], "gpt-6.2-sol")
                    return dict(choices=[dict(message=dict(content=reply), finish_reason="stop")])

                query.side_effect = respond
                owner = dict(surface="輝匠建業", span=[0, 4], reading="キショウケンギョウ", method="api")
                parts = [dict(surface=word, number=i+1, span=[2*i, 2*i+2], reading=None,
                              repeated_reading_peer=True) for i, word in enumerate(("輝匠", "建業"))]
                readings = {"建業": ["ケンギョウ"]}
                if reply is None:
                    readings["輝匠"] = ["キショウ"]
                apply_repeated_readings({1: dict(units=[owner]), 2: dict(units=parts)},
                                        [dict(owner=[1, 0, 4], peers=[[2, 0, 4]])],
                                        lookup=lambda s: readings.get(s, []), api_cache=APIQueryCache(Path(tmp) / "test.sqlite3"))
                self.assertEqual(query.call_count, calls)
                self.assertEqual(parts[1]["reading"], expected)
                self.assertEqual(parts[0].get("repeated_reading"), None if expected else owner["reading"])

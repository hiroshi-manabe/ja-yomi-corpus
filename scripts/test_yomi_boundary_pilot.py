import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from yomi_api_cache import APIQueryCache
from yomi_boundary_pilot import (
    BOUNDARY_QUOTE_INSTRUCTION, MASKING_BOUNDARY_INSTRUCTION, SOURCE_CONFIRMATION_INSTRUCTION,
    SHORT_DESIGNATION_BOUNDARY, SOURCE_SCREEN_INSTRUCTION, boundary_requests, boundary_results, boundary_target, boundary_view,
    boundary_retry_prompt, checked_spans, confirm_source, grammar_then_boundary, run, suppress_supported_b_splits,
    verify_source_evidence,
)
from yomi_segmentation import prepare_annotation, sudachi_b
from yomi_test_fixtures import fixed_sudachi_dictionary, prepare_fixed_annotation


class BoundaryPilotTest(unittest.TestCase):
    def test_masking_hint_is_limited_to_views_with_candidate_symbols(self):
        views = {"1": "資料 を 読む 。", "2": "山 ○ さん", "3": "正解 に ○ を つける 。"}
        self.assertEqual(boundary_requests(views), [
            (BOUNDARY_QUOTE_INSTRUCTION, {"1": views["1"]}),
            (MASKING_BOUNDARY_INSTRUCTION, {"2": views["2"], "3": views["3"]}),
        ])

    def test_generated_potentials_keep_inflections_together(self):
        tokenize = sudachi_b(reviewed=True)
        for text, expected in (
            ("無駄をなくせる。", ["無駄", "を", "なくせる", "。"]),
            ("無駄を無くせた。", ["無駄", "を", "無くせた", "。"]),
            ("手間をなくせない。", ["手間", "を", "なくせない", "。"]),
            ("納得できるまで迷える。", ["納得", "できる", "まで", "迷える", "。"]),
            ("この対策で業績を持ち直せる。", ["この", "対策", "で", "業績", "を", "持ち直せる", "。"]),
        ):
            with self.subTest(text=text):
                self.assertEqual([word for _, _, word in prepare_annotation(text, tokenize)["units"]], expected)
        stem = next(m for m in tokenize("無駄を無くせた。") if m.surface() == "無くせ")
        self.assertEqual((stem.dictionary_form(), stem.reading_form()), ("無くせる", "ナクセ"))

    def test_generated_potentials_yield_to_existing_readings_and_particles(self):
        tokenize = sudachi_b(reviewed=True)
        self.assertEqual([(m.surface(), m.reading_form(), m.dictionary_id()) for m in tokenize("糸が切れる。")
                          if m.surface() == "切れる"], [("切れる", "キレル", 0)])
        for text, expected in (
            ("ここで軽食もとれる。", ["ここ", "で", "軽食", "も", "とれる", "。"]),
            ("今後はいずれ変わる。", ["今後", "は", "いずれ", "変わる", "。"]),
        ):
            with self.subTest(text=text):
                self.assertEqual([word for _, _, word in prepare_annotation(text, tokenize)["units"]], expected)

    def test_short_designations_get_a_separate_boundary_instruction(self):
        ((instruction, views),) = boundary_requests({"1": "録音機 の Ｔ ３ を 試した 。"})
        self.assertIn(SHORT_DESIGNATION_BOUNDARY, instruction)
        self.assertEqual(views, {"1": "録音機 の Ｔ ３ を 試した 。"})

    def test_underscore_kaomoji_keeps_the_following_sound_effect_separate(self):
        for face in ("(o_ _)o", "（ｏ＿　＿）ｏ", "(__)", "（_ _;)", "_(._.)_", "(°_°)"):
            with self.subTest(face=face):
                prefix = "転んだ。"
                text = prefix + face + "ドテッ！"
                prepared = prepare_fixed_annotation(text)
                self.assertEqual(prepared["kaomoji_spans"], [(len(prefix), len(prefix + face))])
                self.assertTrue(any(surface == face for _, _, surface in prepared["units"]))
                self.assertTrue(any(surface == "ドテッ" for _, _, surface in prepared["units"]))
        text = "func(__)やabc(o_ _)oは識別子です。"
        self.assertEqual(prepare_fixed_annotation(text)["kaomoji_spans"], [])

    def test_v_eyes_and_decorated_faces(self):
        for face in ("(*v.v)", "（＊ｖ．ｖ）", "(v.v)", "(*v v)", "(*v_v*)", "(v_v｡)",
                     "m(v_v)m", "(⋈◍＞◡＜◍)", "(◍•ᴗ•◍)"):
            with self.subTest(face=face):
                row = prepare_fixed_annotation("です" + face + "❤ペコリ")
                self.assertEqual(row["kaomoji_spans"], [(2, 2 + len(face))])
                self.assertIn(face, [s for _, _, s in row["units"]])
        for text in ("func(v.v)", "item(v_v)m", "文字列(vv)", "値(v.2)"):
            self.assertFalse(prepare_fixed_annotation(text)["kaomoji_spans"], text)

    def test_compact_faces_keep_their_exact_source_spans(self):
        for prefix, face, suffix in (
            ("結局どれが自分かわからなかった", "(/_<。)", ""),
            ("", "ヾ(≧▽≦)ﾉ", "ﾔｯﾀｰ！"),
            ("", "Σ(･ω･ﾉ)ﾉ", "！"),
            ("", "ヾ(｡>ｖ<｡)ﾉﾞ*。", ""),
            ("", "ヾ(｡･ω･)ﾉﾟ.+:｡", " ｲｲｼﾞｬﾅｰｲ"),
            ("", "ヽ(*´∀)ﾉﾟ.:｡+ﾟ", "ありがとう！"),
            ("", "（。・ω・。）ノ゛＊。", "！"),
            ("", "(･ω･)*。", "またね"),
            ("", "(･ω･)ﾉﾞ", "。"),
            ("", "(･ω･)ﾉ", "。。。。"),
            ("", "(･ω･)ﾉﾞ", "！"),
            ("", "(｡☉౪ ⊙｡)ﾉﾞ", "おはよう"),
            ("", "(｡･∀･)ﾉﾞ", "おはよう"),
            ("", "(｡･ω･)ﾉﾞ", "ちわん♪"),
            ("", "（。・ω・。）ノ゛", "こんにちは"),
            ("", "(･ω･)ノ\u3099", "ハロー"),
            ("", "(｡･ω･)", "ノート"),
            ("", "(＞.)ヾ", "ちーんっ!"),
            ("", "（＞．）ヾ", "ちーんっ!"),
            ("と叱るかも", "f(-_-;)", "。"),
            ("staff", "(-_-;)", "です"),
            ("何が悪ーい", "(∩´∀｀)∩", "って感じです。"),
            ("乾きそうです", "(｡ゝｪ･b)b", "洗濯竿"),
            ("ツヤツヤしてて", ".*･ﾟ(0ﾟ`･ω･´｡0).ﾟ･*.", "大きく"),
            ("", "(¯∀¯;)", "。"),
            ("飲めた", "(≧▽≦)", "鼻から"),
            ("", "(-_-#)", "傷ついた。"),
            ("", "(≧◇≦)", "！！！！"),
            ("・・・", "(=_=)", "まぁ"),
            ("Style", "ヾ(*・∀・)/", " は"),
        ):
            with self.subTest(face=face):
                text = prefix + face + suffix
                start, end = len(prefix), len(prefix + face)
                prepared = prepare_fixed_annotation(text)
                self.assertEqual(prepared["kaomoji_spans"], [(start, end)])
                self.assertIn((start, end, face), prepared["units"])
                self.assertEqual("".join(surface for a, _, surface in prepared["units"] if a >= end), suffix)

    def test_angle_brackets_separate_labels_but_can_still_form_a_face(self):
        for text in ("＜入門（かつての基礎）＞＜応用＞＜プロ＞コース", "<入門><応用>"):
            prepared = prepare_fixed_annotation(text)
            self.assertFalse(prepared["kaomoji_spans"])
            brackets = [s for _, _, s in prepared["units"] if s[0] in "<>＜＞"]
            self.assertEqual(brackets, [c for c in text if c in "<>＜＞"])
        self.assertEqual(prepare_fixed_annotation("面白い＞＜ケーキ")["kaomoji_spans"], [(3, 5)])
        self.assertFalse(prepare_fixed_annotation("関数f(x)と値(10)∩集合")["kaomoji_spans"])

    def test_stacked_tears_preserve_original_offsets(self):
        for eye, count in (("°", 8), ("°", 24), ("•", 11)):
            tear = eye + "\u0325" * count
            face = f"(´{tear}ω{tear}｀)"
            prefix = "なんだか体調悪いです"
            end = len(prefix + face)
            prepared = prepare_fixed_annotation(prefix + face + "。")
            self.assertEqual(prepared["kaomoji_spans"], [(len(prefix), end)])
            self.assertEqual(prepared["units"][-2:], [(len(prefix), end, face), (end, end + 1, "。")])
        self.assertFalse(prepare_fixed_annotation("(a" + "\u0325" * 40 + "b)")["kaomoji_spans"])

    def test_gesture_only_faces_need_a_hand(self):
        for text in ("記号(｡☉౪ ⊙｡)です", "関数(x)ノート", "サイズ(大)ﾉﾞ", "func(｡☉౪ ⊙｡)ﾉﾞ"):
            self.assertFalse(prepare_fixed_annotation(text)["kaomoji_spans"], text)

    def test_verified_faces_and_gestures_keep_adjacent_words_outside(self):
        for face, tail in (
            ("^_^", "またね。"), ("orz", "残念。"), ("(〃ω〃)", "うれしい。"),
            ("(/∀\\)", "やった。"), ("_(┐「ε:)_", "ぐったり。"),
            ("Σ(ﾟдﾟlll)", "びっくり。"), ("٩(ˊᗜˋ*)و", "ﾔｯﾀｰｰ"),
            ("ヾ(*ΦωΦ)ﾉ", "またね。"), ("(ToT)/~~~", "ない。。"),
            ("(・∀・)b", "生理期間"), ("(･･;)", "照明のせいかな？"),
            ("(^_^)", "ノート"), ("(´；ω；｀)", "ﾌﾞﾜｯ"), ("(o_ _)o", "ドテッ！"),
            ("(*- -)ノヽ", "△ポイッ"), ("(^^♪", "いつもありがとう。"),
            ("(^-^ゞ", "了解です。"), ("(ノﾟДﾟ)八(ﾟДﾟ )ノ", "わーい。"),
        ):
            with self.subTest(face=face, tail=tail):
                prefix = "感想"
                text = prefix + face + tail
                prepared = prepare_fixed_annotation(text)
                end = len(prefix + face)
                self.assertEqual(prepared["kaomoji_spans"], [(len(prefix), end)])
                self.assertEqual("".join(surface for start, _, surface in prepared["units"] if start >= end), tail)
        for text in ("「モデル:D」", "コロン（:）を使います。", "6/3（月）～7/10（水）", "（一一）", "org_orz"):
            with self.subTest(text=text):
                self.assertEqual(prepare_fixed_annotation(text)["kaomoji_spans"], [])

    def test_compact_faces_and_running_figures_keep_their_exact_source_spans(self):
        for prefix, face, suffix in (
            ("坊っちゃんは すでに", "(ρ_-)", "ネムネム顔。"),
            ("", "（－＿ρ）", "ねむい。"),
            ("", "ε=┏( ・_・)┛", "早く帰ってこなきゃね。"),
            ("急げ", "ε＝ε≡┌（°Д°）┘", "ﾀﾞｯ!!"),
            ("", "(#ﾟﾛﾟ#)", "びっくり。"),
            ("嬉しい", "(ﾟ∀。)", "よね。"),
            ("", "(´･ω･`)", "悩んでいます。"),
        ):
            with self.subTest(face=face):
                start, end = len(prefix), len(prefix + face)
                prepared = prepare_fixed_annotation(prefix + face + suffix)
                self.assertEqual(prepared["kaomoji_spans"], [(start, end)])
                self.assertIn((start, end, face), prepared["units"])
                view, _ = boundary_view(prepared)
                self.assertNotIn(face, view)
        for text in ("変数（ρ）を使う。", "func(ρ_-)の宣言", "ε=┌(x+y)┘", "(新開地区)の記事。"):
            with self.subTest(text=text):
                self.assertEqual(prepare_fixed_annotation(text)["kaomoji_spans"], [])

    def test_kaomoji_is_omitted_and_a_neighboring_quote_keeps_its_offsets(self):
        text = "昨日は三日月(>_<)。"
        prepared = prepare_fixed_annotation(text)
        view, tokens = boundary_view(prepared)
        self.assertEqual(view, "昨日 は 三 日 月 。")
        self.assertEqual(prepared["kaomoji_spans"], [(6, 11)])
        self.assertEqual(checked_spans(["三 日 月", "月 。"], tokens),
                         [{"quote": "三 日 月", "span": [3, 6]},
                          {"quote": "月 。", "span": None}])

    def test_repeated_and_changed_quotes_stay_unresolved(self):
        tokens = [(0, 1, "あ", False), (1, 2, "あ", False)]
        self.assertEqual(checked_spans("OK", tokens), [])
        self.assertEqual(checked_spans(["あ", "ああ"], tokens),
                         [{"quote": "あ", "span": None}, {"quote": "ああ", "span": None}])
        self.assertEqual(boundary_target("REVIEW: あ", tokens), {"quote": "あ", "spans": [[0, 1], [1, 2]]})
        with self.assertRaisesRegex(ValueError, "invalid_screening_quote"):
            boundary_target("REVIEW: ああ", tokens)

    @patch("yomi_boundary_pilot.APIQueryCache")
    @patch("yomi_boundary_pilot.chat_query")
    def test_partial_quote_retry_recovers_distinct_whole_token_ranges(self, query, _):
        text = "寂地峡は紅葉の名所で、渓谷を流れる清流・寂地川は「名水百選」のひとつ。"
        def respond(cache, body, parse, **kwargs):
            prompt, payload = (message["content"] for message in body["messages"])
            data = json.loads(payload)
            if prompt == SOURCE_SCREEN_INSTRUCTION:
                value = "OK"
            elif prompt == BOUNDARY_QUOTE_INSTRUCTION:
                value = "REVIEW: 寂 地"
            else:
                self.assertEqual(data["1"]["quote"], "寂 地")
                self.assertEqual(data["1"]["candidates"], [[1, 2], [14, 15]])
                self.assertEqual([data["1"]["tokens"][k] for k in ("1", "2", "14", "15")],
                                 ["寂", "地峡", "寂", "地川"])
                value = [[14, 15], [1, 2]]
            response = {"choices": [{"finish_reason": "stop", "message": {"content": json.dumps({"1": value})}}],
                        "usage": {}}
            return parse(response), False

        query.side_effect = respond
        report = run([text], "gpt-6.2-sol", "en", 10, 1, labels_only=True, grammar=True)
        row, = report["rows"]
        self.assertNotIn("format_error", row)
        self.assertEqual(row["answer"]["boundary"], "REVIEW: 寂 地峡")
        self.assertEqual(row["boundary_recovery"], [
            {"quote": "寂 地峡", "spans": [[0, 3]]},
            {"quote": "寂 地川", "spans": [[20, 23]]},
        ])
        self.assertTrue(report["batches"][-1]["partial_quote_retry"])
        self.assertEqual(query.call_count, 3)
        self.assertTrue(all(call.kwargs["validation_retries"] == 0 for call in query.call_args_list))

    @patch("yomi_boundary_pilot.APIQueryCache")
    @patch("yomi_boundary_pilot.chat_query")
    def test_grammar_gate_runs_before_quoted_boundary_screening(self, query, _):
        clean = "昨日は三日月(>_<)。"
        defective = "資料をを机に置いた。"
        awkward = "今日は少し早く帰れたら。"
        requests = []
        source_screen = SOURCE_SCREEN_INSTRUCTION + "\nTreat kaomoji as expressive punctuation. Do not flag or correct the kaomoji."

        def respond(cache, body, parse, **kwargs):
            prompt, payload = (m["content"] for m in body["messages"])
            requests.append(prompt)
            sent = json.loads(payload)
            if prompt == source_screen:
                self.assertEqual(sent, {"1": clean, "2": defective, "3": awkward})
                answers = {"1": "OK", "2": "REVIEW", "3": "REVIEW"}
            elif prompt == SOURCE_CONFIRMATION_INSTRUCTION:
                self.assertEqual(sent, {"2": defective, "3": awkward})
                answers = {"2": {"before": "をを", "after": "を", "reason": "Duplicated particle"}, "3": "OK"}
            elif prompt == BOUNDARY_QUOTE_INSTRUCTION:
                self.assertEqual(prompt, BOUNDARY_QUOTE_INSTRUCTION)
                self.assertEqual(sent, {"1": "昨日 は 三 日 月 。",
                                        "3": boundary_view(prepare_fixed_annotation(awkward))[0]})
                answers = {"1": "REVIEW: 三 日 月", "3": "REVIEW: missing span"}
            else:
                self.assertIn(prompt, [boundary_retry_prompt(BOUNDARY_QUOTE_INSTRUCTION, n) for n in (1, 2)])
                self.assertEqual(set(sent), {"3"})
                answers = {"3": "REVIEW: still missing"}
            return parse({"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(answers)}}],
                          "usage": {}}), False

        query.side_effect = respond
        with patch("yomi_boundary_pilot.prepare_annotation", lambda text, _: prepare_fixed_annotation(text)):
            report = run([clean, defective, awkward], "gpt-6.2-sol", "en", 10, 1, labels_only=True, grammar=True)
        self.assertEqual(requests, [source_screen, SOURCE_CONFIRMATION_INSTRUCTION,
                                    BOUNDARY_QUOTE_INSTRUCTION,
                                    boundary_retry_prompt(BOUNDARY_QUOTE_INSTRUCTION, 1),
                                    boundary_retry_prompt(BOUNDARY_QUOTE_INSTRUCTION, 2)])
        rows = report["rows"]
        self.assertEqual(rows[0]["answer"], {"grammar": "OK", "boundary": "REVIEW: 三 日 月"})
        self.assertEqual(rows[1]["answer"], {"grammar": "REVIEW", "boundary": None})
        self.assertEqual(rows[2]["answer"]["grammar"], "OK")
        self.assertTrue(rows[2]["format_error"])

    @patch("yomi_boundary_pilot.chat_query")
    def test_source_skip_checks_keep_kaomoji_but_boundary_request_omits_it(self, query):
        texts = ["うれしい(^_^)ありがとう。", "ありがとう(^_^)資料をを置いた。"]
        items = []
        for number, text in enumerate(texts, 1):
            prepared = prepare_fixed_annotation(text)
            view, tokens = boundary_view(prepared)
            items.append((number, prepared, view, tokens))
        replies = iter([
            {"1": "REVIEW", "2": "REVIEW"},
            {"1": dict(before="(^_^)", after="", reason="顔文字"),
             "2": dict(before="をを", after="を", reason="助詞の重複")},
            {"1": "OK"},
        ])

        def respond(cache, body, parse, **kwargs):
            return parse({"choices": [{"finish_reason": "stop",
                                       "message": {"content": json.dumps(next(replies))}}], "usage": {}}), False

        query.side_effect = respond
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = grammar_then_boundary(items, "gpt-6.2-sol", 10, pool, None)
        requests = [call.args[1]["messages"] for call in query.call_args_list]
        self.assertEqual([json.loads(request[1]["content"]) for request in requests],
                         [dict(zip(("1", "2"), texts))] * 2 + [{"1": items[0][2]}])
        self.assertNotIn("(^_^)", items[0][2])
        self.assertEqual([row["answer"]["grammar"] for row in result["rows"]], ["OK", "REVIEW"])

    @patch("yomi_boundary_pilot.chat_query")
    def test_invalid_source_confirmation_leaves_only_that_sentence_for_review(self, query):
        def respond(cache, body, parse, *, cacheable, validation_retries):
            self.assertEqual(validation_retries, 0)
            answers = {key: "OK" if key == "1" else "REVIEW" for key in json.loads(body["messages"][1]["content"])}
            result = parse({"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(answers)}}],
                            "usage": {}})
            self.assertFalse(cacheable(result))
            return result, False

        query.side_effect = respond
        rows = [dict(number=n, text="原文です。", kaomoji_spans=[], answer={"grammar": "REVIEW"})
                for n in (1, 2)]
        reports = confirm_source(None, "gpt-6.2-sol", rows)
        self.assertEqual([report["numbers"] for report in reports], [[1, 2], [2], [2]])
        self.assertEqual(rows[0]["answer"]["grammar"], "OK")
        self.assertTrue(rows[1]["format_error"])
        self.assertNotIn("source_confirmation", rows[1])

    @patch("yomi_api_cache.batch_transport")
    def test_source_checks_retry_only_bad_ids_and_count_parse_failures(self, transport):
        items = []
        for number, text in enumerate(("資料です。", "資料をを置いた。"), 1):
            prepared = prepare_fixed_annotation(text)
            items.append((number, prepared, *boundary_view(prepared)))
        evidence = dict(before="をを", after="を", reason="助詞の重複")
        contents = ['{"1":"OK"}', '{', '{"2":"REVIEW"}', '{"2":"REVIEW"}',
                    json.dumps({"2": evidence}), '{"1":"OK"}']
        transport.side_effect = [
            dict(choices=[dict(finish_reason="stop", message=dict(content=content))], usage={})
            for content in contents
        ]
        with TemporaryDirectory() as tmp, ThreadPoolExecutor(max_workers=1) as pool:
            cache = APIQueryCache(Path(tmp) / "requests.sqlite3")
            result = grammar_then_boundary(items, "gpt-6.2-sol", 10, pool, cache)

        self.assertEqual(result["requests"], len(contents))
        self.assertEqual([r["numbers"] for r in result["grammar_batches"]], [[1, 2], [2], [2]])
        self.assertTrue(result["grammar_batches"][1]["format_error"])
        self.assertEqual(result["grammar_batches"][2]["validation_retry"], 2)
        self.assertEqual([r["numbers"] for r in result["source_confirmation_batches"]], [[2], [2]])
        self.assertEqual(result["rows"][1]["source_confirmation"], evidence)
        self.assertEqual(result["rows"][0]["answer"], {"grammar": "OK", "boundary": "OK"})
        self.assertEqual(result["rows"][1]["answer"], {"grammar": "REVIEW", "boundary": None})

    @patch("yomi_boundary_pilot.chat_query")
    def test_saved_skip_draft_keeps_source_verdict_but_runs_boundary_check(self, query):
        text = "資料をを机に置いた。"
        prepared = prepare_fixed_annotation(text)
        view, tokens = boundary_view(prepared)
        verdicts = iter(("REVIEW", dict(before="をを", after="を", reason="Duplicated particle"), "OK"))

        def respond(cache, body, parse, **kwargs):
            return parse({"choices": [{"finish_reason": "stop",
                                       "message": {"content": json.dumps({"5": next(verdicts)})}}],
                          "usage": {}}), False

        query.side_effect = respond
        with ThreadPoolExecutor(max_workers=1) as pool:
            result = grammar_then_boundary([(5, prepared, view, tokens)], "gpt-6.2-sol", 10, pool, None,
                                           continue_after_source_skip=True)
        row, = result["rows"]
        self.assertEqual(row["answer"], {"grammar": "REVIEW", "boundary": "OK"})
        self.assertEqual(row["text"], text)
        self.assertEqual(query.call_count, 3)

    def test_dictionary_suppresses_only_supported_b_splits(self):
        cases = [
            ("置き土産として作成しました。", "置き 土産", True),
            ("ホテルには露天風呂もありました。", "露天 風呂", True),
            ("三日月が山に沈んだ。", "三 日 月", False),
            ("確かに名刀正宗で切りつけられたような気持ちになります。", "正 宗", False),
            ("日本とブラジルの国共にある滝です。", "国共 に", False),
        ]
        rows = []
        for text, quote, _ in cases:
            _, tokens = boundary_view(prepare_fixed_annotation(text))
            flags = checked_spans([quote], tokens)
            self.assertIsNotNone(flags[0]["span"], text)
            rows.append({"text": text, "flags": flags})

        with patch("yomi_boundary_pilot.annotation_dictionary", fixed_sudachi_dictionary):
            suppress_supported_b_splits(rows)
        for row, (text, quote, suppressed) in zip(rows, cases, strict=True):
            with self.subTest(text=text):
                key = "suppressed_dictionary_splits" if suppressed else "flags"
                self.assertEqual([f["quote"] for f in row[key]], [quote])
                self.assertEqual(bool(row["flags"]), not suppressed)

    def test_grammar_labels_stay_independent_of_boundary_labels(self):
        numbered = {"1": "資料 を を 置いた", "2": "三 日 月", "3": "例"}
        answer = {
            "1": {"boundary": "OK", "grammar": "REVIEW"},
            "2": {"boundary": "REVIEW", "grammar": "OK"},
            "3": {"boundary": "OK"},
        }
        batch = [(int(number), {"text": view, "kaomoji_spans": []}, view, [])
                 for number, view in numbered.items()]
        response = {"model": "test", "usage": {}, "choices": [
            {"finish_reason": "stop", "message": {"content": json.dumps(answer)}}
        ]}
        rows = boundary_results(batch, numbered, response, labels_only=True, grammar=True)["rows"]
        self.assertEqual([row["answer"] for row in rows], list(answer.values()))
        self.assertEqual([row.get("format_error", False) for row in rows], [False, False, True])

    def test_source_evidence_distinguishes_conversion_from_spelling_and_notation(self):
        for text, before, after, expected in (
            ("国共にある。", "国共", "国境", True),
            ("終わったいうこと。", "ったいう", "ったという", True),
            ("ジョッギングをする。", "ジョッギング", "ジョギング", False),
            ("午前12時過ぎまで。", "午前12時過ぎ", "正午過ぎ", False),
        ):
            with self.subTest(text=text):
                evidence = {"before": before, "after": after, "reason": "Test evidence."}
                self.assertEqual(verify_source_evidence(text, evidence), expected)
        with self.assertRaisesRegex(ValueError, "does not quote"):
            verify_source_evidence("原文", {"before": "誤字", "after": "語句", "reason": "Test."})

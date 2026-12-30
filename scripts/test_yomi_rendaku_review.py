from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from yomi_rendaku_review import (ASTRA, COMPOUND_PROMPT, COUNTER_PROMPT, KANJI_COUNTER_PROMPT, READING_PROMPT, cache_key,
                                 candidate_pairs, confirm_compounds, initial_alternatives, is_counter_pair,
                                 run, voicing_decision)
from yomi_reading_review import apply_rendaku
from yomi_rendaku_overrides import record_overrides
from yomi_rendaku_review import (HUMAN_RENDAKU_CONFLICT, confirmed_whole_key, kanji_counter_override,
                                 kanji_counter_review_key, whole_override_values)
from yomi_reading_pilot import attach_reading, reading_view, split_counter_suffixes
from yomi_segmentation import prepare_annotation, sudachi_b


def draft(number, left, target, reading):
    return {"number": number, "text": left + target, "units": [
        *([{"surface": left, "span": (0, len(left))}] if left else []),
        {"surface": target, "span": (len(left), len(left) + len(target)), "number": "1", "reading": reading},
    ]}


class RendakuReviewTest(unittest.TestCase):
    def test_split_counter_before_voicing(self):
        from yomi_numeric_readings import COUNTER_SUFFIX_PARTS

        for word, variants in COUNTER_SUFFIX_PARTS.items():
            if word == "年代":
                continue
            for parts in variants:
                row = draft(1, "３", word, "".join(parts))
                row["units"][1].update(method="api", review=[])
                split_counter_suffixes(row)
                split_counter_suffixes(row)
                counter, suffix = row["units"][1:]
                self.assertEqual((counter["reading"], suffix["reading"]), parts)
                self.assertEqual(counter["number"], "1")
                self.assertNotIn("number", suffix)
        row = draft(2, "3", "分間", "フンカン")
        row["units"][1].update(method="api", review=["uncertain_reading"])
        row["tentative_boundary"] = dict(units=[(0, 1, "3"), (1, 3, "分間")])
        split_counter_suffixes(row)
        self.assertEqual(row["tentative_boundary"]["units"][-1], (2, 3, "間"))
        self.assertEqual(row["units"][1]["review"], ["uncertain_reading"])
        pair, = candidate_pairs([row], lambda w: ("フン", "プン") if w == "分" else (),
                                is_counter=lambda w: w == "分")
        self.assertTrue(is_counter_pair(pair, lambda w: w == "分"))
        self.assertEqual(pair["marked"], "⟦3｜分⟧間")
        self.assertEqual(tuple(pair["span"]), (1, 2))

    def test_preserve_unrelated_and_unresolved_units(self):
        for prefix, word, reading in (("3", "年代", "ネンダイ"), ("3", "週間", "シュウカン"),
                                      ("の", "年間", "ネンカン"), ("3", "分間", None)):
            row = draft(1, prefix, word, reading)
            row["units"][1].update(method="api", review=[])
            split_counter_suffixes(row)
            self.assertEqual(row["units"][1]["surface"], word)

    def test_compound_exemptions_preserve_counters_and_chuu(self):
        options = dict(台="ダイ タイ", 分="ブン フン プン", 大="ダイ タイ", 具="グ ク",
                       辺="ヘン ペン", 様="サマ ザマ", 版="バン ハン", 風="フウ プウ", 中="チュウ ヂュウ")
        rows = [draft(i, "例", word, readings.split()[0]) for i, (word, readings) in enumerate(options.items())]
        rows.extend([draft(10, "18", "分", "プン"), draft(11, "十", "分", "プン")])
        rows[-1]["units"][0].update(number="0", reading="ジュッ")
        pairs = candidate_pairs(rows, lambda s: options[s].split(), is_counter=lambda s: s == "分")
        self.assertEqual([p["surface"] for p in pairs], ["中", "分", "分"])
        self.assertIn("number_span", pairs[-1])

    def test_exempt_pending_review_keeps_unrelated_flags(self):
        from build_yomi_pages import clear_exempt_rendaku, FIRST_RENDAKU_REVIEW
        u = dict(surface="台", reading="ダイ", changes=[FIRST_RENDAKU_REVIEW, "Boundary correction"],
                 rendaku_override_key="old")
        self.assertTrue(clear_exempt_rendaku(u))
        self.assertEqual(u, dict(surface="台", reading="ダイ", changes=["Boundary correction"], rendaku_separate=True))
        self.assertFalse(clear_exempt_rendaku(u))
        self.assertFalse(clear_exempt_rendaku(dict(surface="分", changes=["Counter checked by Astra"])))

    @patch("yomi_rendaku_review.APIQueryCache")
    @patch("yomi_rendaku_review.ask")
    def test_kana_counter_checks_the_kanji_side_and_reuses_only_the_ending(self, ask, _):
        tokenize = sudachi_b(reviewed=True)
        rows = {}
        def add(number, surface, raw):
            prepared = prepare_annotation(surface, tokenize)
            _, units = reading_view(prepared, prepared["units"])
            left, right = units
            attach_reading(left, raw)
            self.assertEqual(right["method"], "visible_kana")
            self.assertNotIn("number", right)
            rows[number] = dict(number=number, text=surface, units=units, status="draft")

        add(1, "二十キロ", "ニジュウ")
        add(2, "三十キロ", "サンジュウ")
        add(3, "三百キロ", "サンヒャク")
        add(4, "六百キロ", "ロクヒャク")
        add(5, "八百キロ", "ハッピャク")
        add(6, "数十キロ", "スウジュウ")
        def respond(pairs, model, instruction, payload, *args, **kwargs):
            if not pairs:
                return {}, []
            self.assertEqual((model, instruction), (ASTRA, KANJI_COUNTER_PROMPT))
            self.assertEqual([payload(p) for p in pairs], ["⟦二十｜キロ⟧", "⟦三百｜キロ⟧"])
            values = {p["id"]: [r, "キロ"] for p, r in zip(pairs, ["ニジュッ", "サンビャッ"], strict=True)}
            return values, [dict(ids=list(values), cached=False)]
        ask.side_effect = respond
        with TemporaryDirectory() as temp:
            path = Path(temp) / "compounds.sqlite3"
            report = run(dict(rows=list(rows.values())), compound_cache_path=path, overrides={})
            self.assertEqual(report["counter_sources"], {"fresh": 2, "compound_cache": 4})
            apply_rendaku(rows, report)
            self.assertEqual([row["units"][0]["reading"] for row in rows.values()],
                             ["ニジュッ", "サンジュッ", "サンビャッ", "ロッピャッ", "ハッピャッ", "スウジュッ"])
            self.assertIn("ニジュウ", {a["reading"] for a in rows[1]["units"][0]["reading_alternatives"]})
            for row in rows.values():
                self.assertEqual(row["units"][1]["reading"], "キロ")
                self.assertNotIn("number", row["units"][1])
            add(7, "四十ｷﾛ", "ヨンジュウ")
            add(8, "百キロ", "ヒャク")
            ask.side_effect = lambda pairs, *_: self.fail("Unexpected API call") if pairs else ({}, [])
            second = run(dict(rows=[rows[7], rows[8]]), compound_cache_path=path, overrides={})
            self.assertEqual([p["kanji_counter_readings"] for p in second["pairs"]],
                             [["ヨンジュッ", "キロ"], ["ヒャッ", "キロ"]])
            key, vote = kanji_counter_override("二十", "キロ", "ニジュウ", "キロ")
            corrected = run(dict(rows=[rows[7]]), compound_cache_path=path, overrides={key: {"1": vote}})
            self.assertEqual(corrected["pairs"][0]["kanji_counter_readings"], ["ヨンジュウ", "キロ"])
            self.assertEqual(corrected["counter_sources"], {"human_override": 1})
            conflict = run(dict(rows=[rows[7]]), compound_cache_path=path,
                           overrides={key: {"1": vote, "2": '["ジュッ","キロ"]'}})
            self.assertEqual(conflict["pairs"][0]["voicing"]["status"], HUMAN_RENDAKU_CONFLICT)

    def test_kana_counter_requires_an_adjacent_number_and_dictionary_counter(self):
        rows = []
        for i, surface in enumerate(("キロ", "ファン", "か", "メートル", "キロ", "キロ"), 1):
            row = draft(i, "二十", surface, surface)
            left, right = row["units"]
            right.pop("number")
            right["method"] = "visible_kana"
            left.update(number="1", reading="ニジュウ")
            if i == 4:
                left["span"] = (0, 1)
            if i == 5:
                left["repeated_reading_peer"] = True
            if i == 6:
                left["surface"] = "20"
            rows.append(row)
        pairs = candidate_pairs(rows, lambda _: (), is_counter=lambda word: word != "ファン")
        self.assertEqual([p["number"] for p in pairs], [1])

    @patch("yomi_rendaku_review.APIQueryCache")
    @patch("yomi_rendaku_review.ask")
    def test_unsafe_or_uncertain_counter_result_cannot_spread(self, ask, _):
        rows = []
        for i, word in enumerate(("二十", "三十", "四十", "五十"), 1):
            row = draft(i, word, "キロ", "キロ")
            left, right = row["units"]
            left.update(number="1", reading="ジュウ")
            right.pop("number")
            right["method"] = "visible_kana"
            rows.append(row)
        replies = iter((["ニジュッ", "キロメートル"], ["サンジュッ?", "キロ"], ["シジュウ", "キロ"], ["ゴジュッ", "キロ"]))
        ask.side_effect = lambda pairs, *_: ({p["id"]: next(replies) for p in pairs}, [])
        with TemporaryDirectory() as temp:
            report = run(dict(rows=rows), compound_cache_path=Path(temp) / "cache", overrides={})
            again = run(dict(rows=rows[2:]), compound_cache_path=Path(temp) / "cache", overrides={})
            self.assertEqual(again["pairs"][0]["kanji_counter_readings"], ["シジュウ", "キロ"])
        self.assertEqual([p.get("kanji_counter_readings") for p in report["pairs"]],
                         [None, None, ["シジュウ", "キロ"], ["ゴジュッ", "キロ"]])
        apply_rendaku({row["number"]: row for row in rows}, report)
        for row in rows[:2]:
            self.assertTrue(all(u["rendaku"]["source"] == "unresolved" for u in row["units"]))
            self.assertEqual(row["units"][1]["reading"], "キロ")
        self.assertNotEqual(kanji_counter_review_key("二十", "歳", "ニジュッ", "サイ"),
                            kanji_counter_review_key("三十", "歳", "サンジュッ", "サイ"))

    def test_lexical_readings_do_not_consult_the_numeric_cache(self):
        rows = []
        for i, (word, a, b) in enumerate([("一行", "イッ", "コウ"), ("十分", "ジュウ", "ブン"),
                                          ("一行", "イチ", "ギョウ"), ("十分", "ジュッ", "プン")], 1):
            row = draft(i, word[0], word[1], b)
            row["units"][0].update(number="2", reading=a, method="api")
            row["units"][1].update(method="api")
            rows.append(row)
        pairs = candidate_pairs(rows, lambda _: (), is_counter=lambda _: True)
        self.assertEqual([p["number"] for p in pairs], [3, 4])

    @patch("yomi_rendaku_review.APIQueryCache")
    @patch("yomi_rendaku_review.ask")
    def test_kanji_counter_pairs_cache_both_readings_by_exact_surface(self, ask, _):
        examples = [
            ("十", "個", "ジュウ", "コ", ["ジュッ", "コ"]),
            ("十", "本", "ジュウ", "ポン", ["ジュッ", "ポン"]),
            ("十", "匹", "ジュウ", "ヒキ", ["ジュッ", "ピキ"]),
            ("四", "時", "ヨン", "ジ", ["ヨ", "ジ"]),
            ("七", "時", "ナナ", "ジ", ["シチ", "ジ"]),
            ("九", "時", "キュウ", "ジ", ["ク", "ジ"]),
        ]
        rows = {}
        for i, (numeral, counter, left, right, _) in enumerate(examples, 1):
            row = draft(i, numeral, counter, right)
            row["units"][0].update(number="2", reading=left)
            rows[i] = row

        def respond(pairs, model, instruction, payload, valid, api_cache, **kwargs):
            if not pairs:
                return {}, []
            self.assertEqual((model, instruction), (ASTRA, KANJI_COUNTER_PROMPT))
            self.assertEqual([payload(pair) for pair in pairs], [
                f"⟦{numeral}｜{counter}⟧" for numeral, counter, *_ in examples])
            values = {pair["id"]: examples[pair["number"] - 1][-1] for pair in pairs}
            self.assertTrue(all(valid(readings) for readings in values.values()))
            return values, [dict(ids=list(values), cached=False)]

        ask.side_effect = respond
        with TemporaryDirectory() as temp:
            path = Path(temp) / "compounds.sqlite3"
            first = run({"rows": list(rows.values())}, compound_cache_path=path, overrides={})
            self.assertEqual(first["counter_sources"], {"fresh": 6})
            # The same pair should hit even in a different sentence.
            for row in rows.values():
                row["text"] += "です。"
            second = run({"rows": list(rows.values())}, compound_cache_path=path, overrides={})
        self.assertEqual(second["calls"], [])
        self.assertEqual(second["counter_sources"], {"compound_cache": 6})
        self.assertEqual(apply_rendaku(rows, second), set(rows))
        self.assertEqual([[unit["reading"] for unit in row["units"]] for row in rows.values()],
                         [expected for *_, expected in examples])

    @patch("yomi_rendaku_review.APIQueryCache")
    @patch("yomi_rendaku_review.ask")
    def test_human_pair_overrides_existing_astra_cache_after_sol_and_preserves_conflicts(self, ask, _):
        row = draft(1, "人形", "遣い", "ヅカイ")
        with TemporaryDirectory() as temp:
            path = Path(temp) / "compounds.sqlite3"
            ask.side_effect = [({"1.1": "COMPOUND"}, []), ({"1.1": "ヅカイ"}, [])]
            original = run({"rows": [row]}, compound_cache_path=path, overrides={})
            key = original["pairs"][0]["override_key"]
            self.assertEqual(original["pairs"][0]["voicing"]["accepted_reading"], "ヅカイ")
            ask.reset_mock()
            ask.side_effect = [({"1.1": "COMPOUND"}, []), ({"1.1": "COMPOUND"}, []),
                               ({"1.1": "SEPARATE"}, []), ({"1.1": "COMPOUND"}, [])]
            values = {"1:2:2:4": "ツカイ"}
            edited = run({"rows": [row]}, compound_cache_path=path, overrides={key: values})
            self.assertEqual(edited["pairs"][0]["voicing"]["accepted_reading"], "ツカイ")
            self.assertEqual(edited["pairs"][0]["astra_source"], "human_override")
            conflict = run({"rows": [row]}, compound_cache_path=path,
                           overrides={key: {**values, "2:3:2:4": "ヅカイ"}})
            self.assertEqual(conflict["pairs"][0]["voicing"], {"status": HUMAN_RENDAKU_CONFLICT})
            separate = run({"rows": [row]}, compound_cache_path=path, overrides={key: values})
            self.assertNotIn("voicing", separate["pairs"][0])
            cached = run({"rows": [row]}, compound_cache_path=path, overrides={})
            self.assertEqual(cached["pairs"][0]["voicing"]["accepted_reading"], "ヅカイ")
            self.assertEqual(cached["pairs"][0]["astra_source"], "compound_cache")
            self.assertEqual(ask.call_count, 4)

    def test_whole_word_override_requires_an_attested_internal_voicing_change(self):
        known = {"人形遣い": ("ニンギョウヅカイ",), "人形": ("ニンギョウ",), "遣い": ("ヅカイ", "ツカイ")}
        lookup = lambda surface: known.get(surface, ())
        whole, voiced, unvoiced = "人形遣い", "ニンギョウヅカイ", "ニンギョウツカイ"
        before = dict(number=1, status="draft", text=whole, units=[
            dict(start=0, end=len(whole), surface=whole, reading=voiced)])
        after = dict(before, units=[dict(before["units"][0], reading=unvoiced)])
        state = {}
        edits = [dict(op="replace_units", doc=7, sentence=1)]
        self.assertTrue(record_overrides(state, {(7, 1): before}, {7: {"sentences": [after]}}, edits, lookup))
        self.assertEqual(whole_override_values(whole, voiced, state["rendaku_overrides"]), {unvoiced})
        self.assertFalse(whole_override_values("人形使い", voiced, state["rendaku_overrides"]))
        self.assertIsNone(confirmed_whole_key(whole, voiced, "ニンギョウカイ", lookup))
        self.assertTrue(record_overrides(state, {}, {}, [dict(op="exclude", doc=7, sentence=1)], lookup))
        self.assertNotIn("rendaku_overrides", state)

    def test_only_initial_voicing_changes_are_candidates(self):
        self.assertEqual(initial_alternatives("ハコ", ["バコ", "パコ", "ハコ", "バコウ", "ザコ"]), ["バコ", "パコ"])
        self.assertEqual(initial_alternatives("ブソク", ["フソク"]), ["フソク"])

    def test_sentence_start_and_punctuation_do_not_form_a_pair(self):
        rows = [draft(1, "", "不足", "フソク"), draft(2, "、", "不足", "ブソク"),
                draft(3, "人手", "不足", "フソク"), draft(4, "（笑）", "不足", "フソク"),
                draft(5, "(株)", "会社", "カイシャ")]
        pair, = candidate_pairs(rows, {"不足": ["ブソク", "フソク"], "会社": ["カイシャ", "ガイシャ"]}.get)
        self.assertEqual(pair["id"], "3.1")
        self.assertEqual(pair["marked"], "⟦人手｜不足⟧")

    def test_only_adjacent_honorific_o_or_go_prefix_is_exempt(self):
        kanji = draft(2, "御", "寺", "テラ")
        kanji["text"] += "に行く"
        spaced = draft(4, "お", "寺", "テラ")
        spaced["text"] = "お 寺"
        spaced["units"][1]["span"] = (2, 3)
        rows = [draft(1, "お", "寺", "テラ"), kanji, draft(3, "古", "寺", "デラ"), spaced,
                draft(5, "ご", "祈祷", "キトウ"), draft(6, "御", "祈祷", "キトウ")]
        readings = {"寺": ["テラ", "デラ"], "祈祷": ["キトウ", "ギトウ"]}
        self.assertEqual([p["number"] for p in candidate_pairs(rows, readings.__getitem__)], [3, 4])

    @patch("yomi_rendaku_review.APIQueryCache")
    @patch("yomi_rendaku_review.ask")
    def test_kata_compounds_reuse_confirmed_reading_across_drafts(self, ask, _):
        first = draft(2, "先生", "方", "ガタ")
        later = draft(3, "先生", "方", "ホウ")
        standalone = draft(4, "行く", "方", "ホウ")
        honorific = draft(1, "お", "方", "ホウ")
        honorific["text"] += "です。"
        with TemporaryDirectory() as temp:
            path = Path(temp) / "compounds.sqlite3"
            ask.side_effect = [({"2.1": "COMPOUND"}, []), ({"2.1": "ガタ"}, [])]
            original = run({"rows": [first]}, compound_cache_path=path)
            self.assertEqual(original["pairs"][0]["astra_source"], "fresh")
            ask.reset_mock()
            ask.side_effect = [({"3.1": "COMPOUND", "4.1": "SEPARATE"}, [])]
            report = run({"rows": [honorific, later, standalone]}, compound_cache_path=path)
        ask.assert_called_once()
        self.assertEqual(report["pairs"][1]["astra_source"], "compound_cache")
        apply_rendaku({row["number"]: row for row in (honorific, later, standalone)}, report)
        self.assertEqual(honorific["units"][-1]["reading"], "カタ")
        self.assertEqual(honorific["units"][-1]["context_reading"], "カタ")
        self.assertEqual(later["units"][-1]["reading"], "ガタ")
        self.assertEqual(later["units"][-1]["context_reading"], "ガタ")
        self.assertNotIn("context_reading", standalone["units"][-1])

    def test_a_change_beyond_initial_voicing_is_pending_escalation(self):
        self.assertEqual(voicing_decision("ショウチュウ", {"reading": "ジョウチュウ"}),
                         {"status": "initial_voicing_variant", "initial_voicing": "voiced",
                          "accepted_reading": "ジョウチュウ"})
        self.assertEqual(voicing_decision("フソク", {"reading": "フソク"}),
                         {"status": "same_reading", "initial_voicing": "unvoiced",
                          "accepted_reading": "フソク"})
        self.assertEqual(voicing_decision("フソク", {"reading": "ブソウ"}),
                         {"status": "escalation_pending", "reason": "reading_differs_beyond_initial_voicing"})
        self.assertEqual(voicing_decision("フソク", {"reading": None}), {"status": "unresolved"})

    @patch("yomi_rendaku_review.APIQueryCache")
    @patch("yomi_rendaku_review.ask")
    def test_only_compound_labels_are_forwarded(self, ask, _):
        rows = [draft(1, "人手", "不足", "フソク"), draft(2, "に", "箱", "ハコ")]
        ask.side_effect = [({"1.1": "COMPOUND", "2.1": "SEPARATE"}, []), ({"1.1": "ブソク?"}, [])]
        with TemporaryDirectory() as temp:
            first, second = run({"rows": rows}, compound_cache_path=Path(temp) / "compound.sqlite3")["pairs"]
        self.assertEqual([pair["id"] for pair in ask.call_args_list[1].args[0]], ["1.1"])
        self.assertEqual(first["draft"], "フソク")
        self.assertEqual(first["astra"]["reading"], "ブソク")
        self.assertEqual(first["astra"]["review"], ["uncertain_reading"])
        self.assertEqual(first["voicing"], {"status": "initial_voicing_variant", "initial_voicing": "voiced"})
        self.assertNotIn("astra", second)
        self.assertEqual((first["compound"], second["compound"]), ("COMPOUND", "SEPARATE"))

    @patch("yomi_rendaku_review.ask")
    def test_resolved_decisions_are_cached_and_uncertain_ones_are_retried(self, ask):
        rows = [draft(1, "人手", "不足", "フソク"), draft(2, "人手", "不足", "ブソク"),
                draft(3, "人手", "不足", "フソク")]
        pairs = candidate_pairs(rows, lambda _: ["フソク", "ブソク"])
        ask.side_effect = [({"1.1": "ブソク?"}, [dict(cached=True, ids=["1.1"])]),
                           ({"2.1": "ブソク"}, [dict(cached=False, ids=["2.1"])])]
        with TemporaryDirectory() as temp:
            path = Path(temp) / "compound.sqlite3"
            calls = confirm_compounds(pairs, object(), path)
            self.assertEqual(len(calls), 2)
            self.assertEqual([p["astra_source"] for p in pairs], ["request_cache", "fresh", "compound_cache"])
            self.assertNotIn("accepted_reading", pairs[0]["voicing"])
            self.assertEqual(pairs[2]["voicing"]["accepted_reading"], "ブソク")
            self.assertEqual(confirm_compounds(pairs, object(), path), [])
            self.assertEqual([p["astra_source"] for p in pairs], ["compound_cache"] * 3)
            self.assertEqual(ask.call_count, 2)

    def test_kanji_counter_after_a_place_is_not_standalone_hitori(self):
        rows = []
        for i, (prefix, counter) in enumerate([("", "人"), ("二十", "人"), ("二十", "本")], 1):
            row = draft(i, "一", counter, "ニン" if counter == "人" else "ポン")
            row["units"][0].update(number="2", reading="イチ")
            row["text"] = prefix + row["text"]
            for u in row["units"]:
                u["span"] = tuple(pos + len(prefix) for pos in u["span"])
            if prefix:
                row["units"].insert(0, dict(surface=prefix, span=(0, len(prefix)), reading="ニジュウ", number="3"))
            rows.append(row)
        pairs = candidate_pairs(rows, lambda s: (), is_counter=lambda s: s in {"本", "人"})
        self.assertEqual([(p["marked"], p["number_span"]) for p in pairs],
                         [("二十⟦一｜人⟧", (2, 3)), ("二十⟦一｜本⟧", (2, 3))])

    def test_counter_check_requires_a_split_number_and_preserves_date_exceptions(self):
        rows = [draft(1, "1", "杯", "ハイ"), draft(2, "₁", "杯", "ハイ"),
                draft(3, "１４", "日", "ビ"), draft(4, "17", "日", "ビ")]
        pairs = candidate_pairs(rows, lambda surface: ["ハイ", "パイ"] if surface == "杯" else ["ヒ", "ビ"])
        self.assertEqual([p["number"] for p in pairs if is_counter_pair(p, lambda _: True)], [1, 4])

    @patch("yomi_rendaku_review.ask")
    def test_compound_cache_separates_the_following_kanji_run(self, ask):
        rows = [draft(n, "インターネット", "会社", "カイシャ") for n in range(1, 5)]
        for row, following in zip(rows, ("で", "説明会も", "説明会を", " 説明会"), strict=True):
            row["text"] += following
        plain, extended, repeat, spaced = candidate_pairs(rows, lambda _: ["カイシャ", "ガイシャ"])
        self.assertEqual(cache_key(extended, READING_PROMPT), cache_key(repeat, READING_PROMPT))
        self.assertEqual(cache_key(plain, READING_PROMPT), cache_key(spaced, READING_PROMPT))
        self.assertNotEqual(cache_key(plain, READING_PROMPT), cache_key(extended, READING_PROMPT))
        ask.side_effect = [({"1.1": "ガイシャ"}, []), ({"2.1": "カイシャ"}, [])]
        with TemporaryDirectory() as temp:
            path = Path(temp) / "compound.sqlite3"
            confirm_compounds([plain], object(), path)
            confirm_compounds([extended, repeat, spaced], object(), path)
        self.assertEqual(ask.call_count, 2)
        self.assertEqual([p["astra_source"] for p in (extended, repeat, spaced)],
                         ["fresh", "compound_cache", "compound_cache"])
        self.assertEqual([p["voicing"]["accepted_reading"] for p in (extended, repeat, spaced)],
                         ["カイシャ", "カイシャ", "ガイシャ"])

    def test_additional_counters_and_departures(self):
        from yomi_rendaku_review import counter_lookup, UNCACHED_COUNTERS
        is_counter = counter_lookup(None)
        self.assertIn("色", UNCACHED_COUNTERS)
        for prefix in ("13:", "１３：", "13時", ""):
            pair = dict(previous="50", surface="発", marked=prefix + "⟦50｜発⟧")
            self.assertEqual(is_counter_pair(pair, is_counter), not prefix)
        self.assertTrue(is_counter_pair(dict(previous="3", surface="敗"), is_counter))
        for suffix in ("章", "冊", "班", "色"):
            row = draft(1, "八", suffix, "ショウ")
            row["units"][0].update(number="0", reading="ハチ")
            pair, = candidate_pairs([row], lambda s: (), is_counter=is_counter)
            self.assertIn("number_span", pair)

    def test_company_names_share_kabushiki_gaisha_key(self):
        rows = [draft(n, "株式", "会社", "カイシャ") for n in range(1, 4)]
        for row, tail in zip(rows, ("で", "三協に", "東京會舘の"), strict=True):
            row["text"] += tail
        pairs = candidate_pairs(rows, lambda _: ["カイシャ", "ガイシャ"])
        self.assertEqual(len(pairs), 3)
        self.assertEqual(len({cache_key(p, READING_PROMPT) for p in pairs}), 1)

    def test_counter_cache_keys_use_the_last_digit_or_spoken_place(self):
        groups = [
            ("0", "０"), ("1", "3万1", "3万21", "30,021"), ("3", "３万２３"),
            ("10", "3万20", "3万2十"), ("100", "3万200", "3万2百"),
            ("1000", "3万2000", "3万2千"), ("万", "７，０５０万", "30万", "100,000", "2千3万"),
            ("億", "2億", "20億", "200,000,000"), ("2.1",), ("001",), ("3万20百",),
        ]

        def key(numeral, surface):
            pair = dict(surface=surface, previous=numeral, marked=f"⟦{numeral}｜{surface}⟧",
                        draft="ホン", alternatives=["ボン", "ポン"])
            return cache_key(pair, COUNTER_PROMPT)

        for surface in ("本", "杯", "匹"):
            keys = [{key(numeral, surface) for numeral in group} for group in groups]
            self.assertTrue(all(len(group) == 1 for group in keys), keys)
            self.assertEqual(len(set.union(*keys)), len(groups))
        self.assertNotEqual(key("1", "本"), key("1", "杯"))
        self.assertEqual(key("21", "人"), key("31", "人"))
        self.assertNotEqual(key("1", "人"), key("21", "人"))
        self.assertNotEqual(key("20", "歳"), key("10", "歳"))
        self.assertNotEqual(key("24", "日"), key("4", "日"))
        day = dict(surface="日", previous="1", draft="ヒ", alternatives=["ビ"])
        self.assertNotEqual(cache_key(dict(day, marked="4月⟦1｜日⟧です。"), COUNTER_PROMPT),
                            cache_key(dict(day, marked="⟦1｜日⟧かかります。"), COUNTER_PROMPT))

    @patch("yomi_rendaku_review.APIQueryCache")
    @patch("yomi_rendaku_review.ask")
    def test_counter_check_uses_the_whole_quantity_across_magnitude_units(self, ask, _):
        rows = [draft(1, "７，０５０万", "本", "ポン"), draft(2, "3万", "本", "ホン"),
                draft(3, "3万1", "本", "ポン"), draft(4, "1", "本", "ホン"),
                draft(5, "3万21", "杯", "ハイ"), draft(6, "1", "杯", "ハイ")]
        rows[0]["units"][:1] = [dict(surface="７，０５０", span=(0, 5)), dict(surface="万", span=(5, 6))]
        rows[1]["units"][:1] = [dict(surface="3", span=(0, 1)), dict(surface="万", span=(1, 2))]
        rows[2]["units"][:1] = [dict(surface="3", span=(0, 1)), dict(surface="万", span=(1, 2)),
                               dict(surface="1", span=(2, 3))]
        rows[0]["text"] += "を超えました。"

        def respond(pairs, model, instruction, payload, *_):
            if not pairs:
                return {}, []
            self.assertEqual((model, instruction), (ASTRA, COUNTER_PROMPT))
            self.assertEqual([payload(pair) for pair in pairs],
                             ["⟦７，０５０万｜本⟧を超えました。", "⟦3万1｜本⟧", "⟦3万21｜杯⟧"])
            return {"1.1": "ボン", "3.1": "ポン", "5.1": "パイ"}, []

        ask.side_effect = respond
        with TemporaryDirectory() as temp:
            report = run({"rows": rows}, compound_cache_path=Path(temp) / "compound.sqlite3")
        self.assertEqual([pair["previous"] for pair in report["pairs"]],
                         ["７，０５０万", "3万", "3万1", "1", "3万21", "1"])
        self.assertEqual(report["counter_sources"], {"fresh": 3, "compound_cache": 3})
        apply_rendaku({row["number"]: row for row in rows}, report)
        self.assertEqual([row["units"][-1]["reading"] for row in rows],
                         ["ボン", "ボン", "ポン", "ポン", "パイ", "パイ"])

    @patch("yomi_rendaku_review.ask")
    def test_ambiguous_arabic_counters_are_queried_without_caching(self, ask):
        rows = [draft(1, "1", "品", "ヒン"), draft(2, "1", "間", "ケン"), draft(3, "7", "色", "ショク")]
        readings = {"品": ["ヒン", "ピン"], "間": ["ケン", "ゲン", "マ"], "色": ["ショク", "イロ"]}
        pairs = candidate_pairs(rows, readings.__getitem__)
        ask.return_value = ({"1.1": "ピン", "2.1": "ケン", "3.1": "ショク"}, [])
        with TemporaryDirectory() as temp:
            path = Path(temp) / "compound.sqlite3"
            for _ in range(2):
                confirm_compounds(pairs, object(), path, counter=True)
                self.assertEqual([p["astra_source"] for p in pairs], ["fresh", "fresh", "fresh"])
            self.assertEqual(ask.call_count, 2)
            self.assertTrue(all(not call.kwargs["cache_response"] for call in ask.call_args_list))

    @patch("yomi_rendaku_review.APIQueryCache")
    @patch("yomi_rendaku_review.ask")
    def test_shina_is_cached_in_compounds_but_not_after_numerals(self, ask, _):
        compound = draft(1, "農産", "品", "ヒン")
        kanji = draft(2, "三", "品", "ヒン")
        kanji["units"][0].update(number="2", reading="サン")
        arabic = draft(3, "3", "品", "ヒン")
        rows = [compound, kanji, arabic]
        for row in rows:
            row["text"] += "を並べる。"
        calls = []

        def respond(pairs, model, instruction, payload, *_args, **kwargs):
            if not pairs:
                return {}, []
            calls.append((instruction, kwargs.get("cache_response", True)))
            answers = {COMPOUND_PROMPT: "COMPOUND", READING_PROMPT: "ヒン",
                       KANJI_COUNTER_PROMPT: ["サン", "シナ"], COUNTER_PROMPT: "シナ"}
            return {pair["id"]: answers[instruction] for pair in pairs}, []

        ask.side_effect = respond
        with TemporaryDirectory() as temp:
            path = Path(temp) / "compounds.sqlite3"
            first = run({"rows": rows}, compound_cache_path=path, overrides={})
            self.assertEqual([p["astra_source"] for p in first["pairs"]], ["fresh"] * 3)
            compound["text"] = "農産品を出荷する。"
            second = run({"rows": rows}, compound_cache_path=path, overrides={})
        self.assertEqual([p["astra_source"] for p in second["pairs"]], ["compound_cache", "fresh", "fresh"])
        self.assertEqual(second["pairs"][0]["voicing"]["accepted_reading"], "ヒン")
        self.assertEqual(second["pairs"][1]["kanji_counter_readings"], ["サン", "シナ"])
        self.assertEqual(calls.count((READING_PROMPT, True)), 1)
        self.assertEqual(calls.count((KANJI_COUNTER_PROMPT, False)), 2)
        self.assertEqual(calls.count((COUNTER_PROMPT, False)), 2)

    @patch("yomi_rendaku_review.APIQueryCache")
    @patch("yomi_rendaku_review.ask")
    def test_kanji_counter_bypasses_an_existing_reading_from_another_context(self, ask, _):
        length = draft(1, "四", "間", "ケン")
        room = draft(2, "四", "間", "ケン")
        for row, suffix in [(length, "の幅"), (room, "のうち和室は一間だけ")]:
            row["units"][0].update(number="2", reading="ヨン")
            row["text"] += suffix
        readings = {"1.1": ["ヨン", "ケン"], "2.1": ["ヨ", "マ"]}
        ask.side_effect = lambda pairs, *_args, **_kwargs: (
            {pair["id"]: readings[pair["id"]] for pair in pairs}, [])
        with TemporaryDirectory() as temp:
            path = Path(temp) / "compounds.sqlite3"
            with patch("yomi_rendaku_review.UNCACHED_COUNTERS", {"品"}):
                run({"rows": [length]}, compound_cache_path=path, overrides={})
            report = run({"rows": [room, length]}, compound_cache_path=path, overrides={})
            repeat = run({"rows": [room]}, compound_cache_path=path, overrides={})
        self.assertEqual(report["counter_sources"], {"fresh": 2})
        self.assertEqual(repeat["counter_sources"], {"fresh": 1})
        self.assertEqual([pair["kanji_counter_readings"] for pair in report["pairs"]],
                         [["ヨ", "マ"], ["ヨン", "ケン"]])
        calls = [call for call in ask.call_args_list if call.args[0]]
        self.assertEqual(len(calls), 3)
        self.assertTrue(all(not call.kwargs["cache_response"] for call in calls[1:]))

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from build_yomi_pages import restore_confirmed_reading_searches
from yomi_api_cache import APIQueryCache
from yomi_reading_review import move_linking_no, confirmed_search_evidence, finalize_numeric_units, parse_search, run, web_evidence_index


def draft(number, surface, reading):
    return dict(number=number, text=surface, status="draft",
                units=[dict(surface=surface, span=[0, len(surface)], number="1",
                            reading=reading, api_reading=reading+"?", review=["uncertain_reading"])])


class ReadingReviewTest(unittest.TestCase):
    @staticmethod
    def number_row(*parts):
        row = dict(number=1, text="", units=[], ruby=[])
        for surface, reading in parts:
            start = len(row["text"])
            row["text"] += surface
            span = (start, len(row["text"]))
            method = "visible_kana" if surface == "つ" else "api"
            row["units"].append(dict(surface=surface, reading=reading, span=span, method=method))
            if method == "api":
                row["ruby"].append(dict(span=span, reading=reading))
        return row

    def test_kanji_dates_use_the_complete_assigned_reading(self):
        examples = [
            (("一", "イッ"), ("日", "ピ")),
            (("十", "ジュウ"), ("四", "ヨッ"), ("日", "カ")),
            (("二十", "ハツ"), ("日", "カ")),
            (("二十", "ニジュウ"), ("四", "ヨッ"), ("日", "カ")),
            (("二", "ニ"), ("十", "ジュウ"), ("四", "ヨッ"), ("日", "カ")),
            (("二十", "ニジュウ"), ("四日", "ヨッカ")),
        ]
        examples.extend(((n, kana), ("日", "カ")) for n, kana in zip(
            "二三四五六七八九十", "フツ ミッ ヨッ イツ ムイ ナノ ヨウ ココノ トオ".split(), strict=True))
        for parts in examples:
            with self.subTest(parts=parts):
                row = self.number_row(*parts)
                span = (0, len(row["text"]))
                reading = "".join(k for _, k in parts)
                self.assertEqual(finalize_numeric_units(row), [span])
                unit, = row["units"]
                self.assertEqual((unit["surface"], unit["reading"]), (row["text"], reading))
                self.assertEqual(row["ruby"], [dict(span=span, reading=reading)])
                self.assertFalse(finalize_numeric_units(row))

    def test_kanji_dates_protect_longer_numbers_words_and_individual_evidence(self):
        for parts in (
            (("二十", "ニジュウ"), ("一", "ツイ"), ("日", "タチ")),
            (("百", "ヒャク"), ("十", "ジュウ"), ("四", "ヨッ"), ("日", "カ")),
            (("三", "ミッ"), ("日月", "カヅキ")),
            (("三", "サン"), ("日", "ニチ")),
            (("二十", None), ("四", "ヨッ"), ("日", "カ")),
        ):
            self.assertFalse(finalize_numeric_units(self.number_row(*parts)))
        row = self.number_row(("二十", "ニジュウ"), ("四", "ヨッ"), ("日", "カ"))
        self.assertFalse(finalize_numeric_units(row, searched={(1, (2, 3))}))
        row["units"][1]["review"] = ["uncertain_reading"]
        self.assertFalse(finalize_numeric_units(row))

    def test_native_counts_keep_visible_tsu_and_adjacent_units(self):
        row = self.number_row(("十", "トオ"), ("日", "カ"), ("恵比須", "エビス"),
                              ("三", "ミッ"), ("つ", "ツ"), ("四", "ヨ"), ("つ", "ツ"))
        self.assertEqual(finalize_numeric_units(row), [(0, 2), (5, 7), (7, 9)])
        self.assertEqual([(u["surface"], u["reading"]) for u in row["units"]],
                         [("十日", "トオカ"), ("恵比須", "エビス"), ("三つ", "ミッツ"), ("四つ", "ヨツ")])
        self.assertEqual([(u["span"], u["reading"]) for u in row["ruby"]],
                         [((0, 2), "トオカ"), ((2, 5), "エビス"), ((5, 6), "ミッ"), ((7, 8), "ヨ")])

    def test_counter_like_verbs_keep_the_number_separate(self):
        for prefix, stem, reading, ending, kana in (
                ("Q2", "行", "イ", "って", "ッテ"), ("240", "回", "マワ", "って", "ッテ"),
                ("１０", "返", "カエ", "って", "ッテ"), ("三", "割", "ワ", "った", "ッタ")):
            start = len(prefix)
            left = dict(surface=prefix, span=[0, start], reading=None)
            verb = dict(surface=stem, span=[start, start+1], reading=reading, method="api")
            tail = dict(surface=ending, span=[start+1, start+3], reading=kana)
            row = dict(number=1, text=prefix+stem+ending, units=[left, verb, tail],
                       ruby=[dict(span=verb["span"], reading=reading)])
            self.assertFalse(finalize_numeric_units(row, searched={(1, tuple(verb["span"]))}))
            self.assertEqual(finalize_numeric_units(row), [(start, start+3)])
            self.assertEqual(row["units"][0], left)
            self.assertEqual(row["units"][1]["surface"], stem+ending)
            self.assertEqual(row["units"][1]["reading"], reading+kana)
            self.assertEqual(row["ruby"], [dict(span=(start, start+1), reading=reading)])
            self.assertFalse(finalize_numeric_units(row))

    def test_counter_particle_is_not_a_verb(self):
        for stem, reading in (("行", "ギョウ"), ("回", "カイ"), ("返", "ペン"), ("割", "ワリ"),
                              ("点", "テン"), ("通", "ツウ")):
            row = dict(number=1, text="2"+stem+"って", units=[
                dict(surface=stem, reading=reading, span=[1, 2]),
                dict(surface="って", reading="ッテ", span=[2, 4])])
            self.assertFalse(finalize_numeric_units(row))

    def test_linking_no(self):
        known = {"周防": ["スオウノ"], "国": ["クニ"], "大隅": ["オオスミノ"],
                 "典子": ["ノリコ"], "命": ["ミコト"]}
        for x, a, y, b, move in [
            ("周防", "スオウ", "国", "ノクニ", True),
            ("玉依姫", "タマヨリヒメ", "命", "ノミコト", True),
            ("大隅", "オオスミ", "典子", "ノリコ", False),
            ("山", "ヤマ", "国", "ノクニ", False),
            ("の", "ノ", "命", "ノミコト", False),
        ]:
            left = dict(surface=x, reading=a, span=[0, len(x)])
            right = dict(surface=y, reading=b, span=[len(x), len(x)+len(y)])
            lookup = lambda surface: known.get(surface, ())
            self.assertEqual(move_linking_no([left, right], lookup), move)
            self.assertEqual(left["reading"], a + "ノ" if move else a)
            self.assertEqual(left["reading"] + right["reading"], a + b)
            self.assertFalse(move_linking_no([left, right], lookup))
        known["国"].append("ノクニ")
        self.assertFalse(move_linking_no([dict(surface="周防", reading="スオウ", span=[0, 2]),
                                          dict(surface="国", reading="ノクニ", span=[2, 3])], lookup))

    def test_numeric_homographs_follow_the_resolved_reading_only(self):
        for surface, quantity, lexical in (
            ("何時", ("ナン", "ジ"), ("ナン", "ドキ")),
            ("何人", ("ナン", "ニン"), ("ナン", "ピト")),
            ("何分", ("ナン", "プン"), ("ナニ", "ブン")),
            ("何本", ("ナン", "ボン"), ("ナニ", "モト")),
            ("何色", ("ナン", "ショク"), ("ナニ", "イロ")),
            ("一行", ("イチ", "ギョウ"), ("イッ", "コウ")),
            ("一幕", ("イチ", "マク"), ("ヒト", "マク")),
            ("一足", ("イッ", "ソク"), ("ヒト", "アシ")),
            ("一日", ("イチ", "ニチ"), ("ツイ", "タチ")),
            ("十分", ("ジュッ", "プン"), ("ジュウ", "ブン")),
            ("十分", ("ジッ", "プン"), ("ジュウ", "ブン")),
            ("万人", ("マン", "ニン"), ("バン", "ニン")),
        ):
            with self.subTest(surface=surface, quantity=quantity):
                row = dict(number=1, units=[
                    dict(span=(0, 2), surface=surface, reading="".join(quantity), method="api"),
                    dict(span=(2, 3), surface=surface[0], reading=lexical[0], method="api"),
                    dict(span=(3, 4), surface=surface[1], reading=lexical[1], method="api"),
                    dict(span=(4, 5), surface="。", reading=None, method="no_reading_target"),
                ], tentative_boundary=dict(units=[]), ruby=[dict(span=(0, 2), reading="".join(quantity))])
                self.assertEqual(finalize_numeric_units(row), [(0, 2), (2, 4)])
                self.assertEqual([(u["surface"], u["reading"]) for u in row["units"]],
                                 [*zip(surface, quantity), (surface, "".join(lexical)), ("。", None)])
                self.assertEqual([r["reading"] for r in row["ruby"]], [*quantity, "".join(lexical)])
                self.assertEqual(row["tentative_boundary"]["units"], [(*u["span"], u["surface"]) for u in row["units"]])
                self.assertFalse(finalize_numeric_units(row))

    def test_decades_require_an_adjacent_number(self):
        for prefix, split in (("70", True), ("昭和２０", True), ("一九八〇", True), ("七十", True),
                              ("", False), ("どの", False), ("幅広い", False), ("70の", False)):
            with self.subTest(prefix=prefix):
                row = dict(number=1, text=prefix + "年代", units=[
                    dict(span=(len(prefix), len(prefix) + 2), surface="年代", reading="ネンダイ", method="api")],
                    ruby=[])
                finalize_numeric_units(row)
                expected = [("年", "ネン"), ("代", "ダイ")] if split else [("年代", "ネンダイ")]
                self.assertEqual([(u["surface"], u["reading"]) for u in row["units"]], expected)
                self.assertFalse(finalize_numeric_units(row))

    def test_counter_suffix_after_numerals_preserves_counter_reading(self):
        from yomi_numeric_readings import COUNTER_SUFFIX_PARTS, local_numeric_boundary, quantity_readings

        for word, variants in COUNTER_SUFFIX_PARTS.items():
            for pair in variants:
                reading = "".join(pair)
                self.assertEqual(quantity_readings(word, reading, preceding="２"), pair)
                self.assertIsNone(quantity_readings(word, reading, preceding="の"))
                self.assertTrue(local_numeric_boundary(word, reading))
        for word, reading in (("週間", "シュウカン"), ("時間", "ジカン"), ("年度", "ネンド"),
                              ("周年", "シュウネン"), ("番手前", "バンテマエ"), ("分間", "ブンカン")):
            self.assertIsNone(quantity_readings(word, reading, preceding="3"))
        row = dict(number=1, text="十分間", units=[
            dict(span=(1, 3), surface="分間", reading="プンカン", method="api", context_reading="プンカン",
                 rendaku=dict(counter=True, reading="プンカン", source="fresh"))])
        finalize_numeric_units(row)
        first, second = row["units"]
        self.assertEqual((first["surface"], first["reading"], second["reading"]), ("分", "プン", "カン"))
        self.assertEqual(first["rendaku"]["reading"], first["context_reading"])
        self.assertNotIn("rendaku", second)

    def test_nan_counters_require_an_exact_quantity_reading(self):
        for word, kana in (("何回", "カイ"), ("何個", "コ"), ("何日", "ニチ")):
            row = dict(number=1, units=[dict(span=(0, 2), surface=word, reading="ナン" + kana, method="api")],
                       ruby=[])
            finalize_numeric_units(row)
            self.assertEqual([(u["surface"], u["reading"]) for u in row["units"]],
                             [("何", "ナン"), (word[1], kana)])
        for word, kana in (("何度", "ナンド"), ("何時", "イツ"), ("何人", "ナニジン"),
                           ("何人", "ナニビト"), ("何時間", "ナンジカン")):
            row = dict(number=1, units=[dict(span=(0, len(word)), surface=word, reading=kana, method="api")],
                       ruby=[])
            self.assertFalse(finalize_numeric_units(row))

    def test_numeric_homographs_leave_unresolved_names_and_part_evidence_intact(self):
        for kana, extra in (("イチギョウ", {"review": ["uncertain_reading"]}),
                            ("イチギョウ", {"method": "verified_name"}), ("ヒトクダリ", {}), ("カズユキ", {})):
            unit = dict(surface="一行", span=[0, 2], reading=kana, method="api")
            unit.update(extra)
            self.assertFalse(finalize_numeric_units(dict(number=1, units=[unit])))
        left = dict(surface="十", span=[0, 1], reading="ジュウ", method="api")
        right = dict(surface="分", span=[1, 2], reading="ブン", method="api")
        self.assertFalse(finalize_numeric_units(dict(number=1, units=[left, right]), searched={(1, (0, 1))}))
        for extra in (dict(span=[2, 3]), dict(review=["counter_review"]), dict(method="verified_name"),
                      dict(rendaku=dict(override_key="test")), dict(surface="分間", span=[1, 3])):
            self.assertFalse(finalize_numeric_units(dict(number=1, units=[left, dict(right, **extra)])))

    def test_fused_quantity_split_depends_on_resolved_reading(self):
        for kana, method, review, expected in (
            ("サンゼンネン", "api", [], [("三千", "サンゼン"), ("年", "ネン")]),
            ("ミチトシ", "api", [], [("三千年", "ミチトシ")]),
            ("サンゼンネン", "verified_name", [], [("三千年", "サンゼンネン")]),
            ("サンゼンネン", "api", ["uncertain_reading"], [("三千年", "サンゼンネン")]),
        ):
            with self.subTest(kana=kana, method=method, review=review):
                row = draft(1, "三千年", kana)
                row["units"][0].update(method=method, review=review)
                row["ruby"] = [dict(span=(0, 3), reading=kana)]
                row["tentative_boundary"] = dict(units=[(0, 3, "三千年")])
                finalize_numeric_units(row)
                self.assertEqual([(u["surface"], u["reading"]) for u in row["units"]], expected)
                self.assertEqual([(r["span"], r["reading"]) for r in row["ruby"]],
                                 [(tuple(u["span"]), u["reading"]) for u in row["units"]])
                self.assertEqual(row["tentative_boundary"]["units"], [(*u["span"], u["surface"]) for u in row["units"]])

    @patch("yomi_reading_review.APIQueryCache")
    @patch("yomi_reading_review.search")
    @patch("yomi_reading_review.triage_batch")
    def test_repeated_expression_searches_once_for_all_parts_and_preserves_each_layout(self, triage, search, _):
        text = "千葉学園"
        owner, peer = draft(1, text, "チバガクエン"), draft(2, text, "チバガクエン")
        owner["units"] = [dict(draft(1, part, kana)["units"][0], span=span, number=str(i), method="api")
                          for i, (part, kana, span) in enumerate(
                              [("千葉", "チバ", [0, 2]), ("学園", "ガクエン", [2, 4])], 1)]
        peer["units"][0].update(method="api", repeated_reading_peer=True)
        documents = dict(documents=[dict(text=text * 2, sentences=[
            dict(number=1, start=0, end=4), dict(number=2, start=4, end=8)])])
        plan = dict(owner=[1, 0, 4], peers=[[2, 0, 4]])

        def classify(batch, _cache):
            self.assertEqual(list(batch), ["1.1", "1.2"])
            return {key: dict(decision="SEARCH", reading=None, search=key + " source") for key in batch}, {}

        triage.side_effect = classify
        search.return_value = dict(reading="チバガクエン", search_count=1, findings_ja="公式資料で確認。",
                                   citations=[dict(url="https://example.com/", title="Source")])
        result = run(dict(rows=[owner, peer], repeated_reading_plans=[plan]), {"pairs": []}, documents)
        search.assert_called_once()
        self.assertEqual(search.call_args.args[0]["document"], "⟦千葉学園⟧千葉学園")
        self.assertEqual([[u["reading"] for u in row["units"]] for row in result["rows"]],
                         [["チバ", "ガクエン"], ["チバガクエン"]])
        public = dict(sentences=[dict(number=row["number"], text=row["text"], units=[
            dict(start=u["span"][0], end=u["span"][1], reading=u["reading"], surface=u["surface"], target=True,
                 review=u["review"]) for u in row["units"]]) for row in result["rows"]])
        self.assertEqual(restore_confirmed_reading_searches(public, result), 2)
        self.assertEqual([row["search_evidence"][0]["reading"] for row in public["sentences"]],
                         ["チバガクエン", "チバガクエン"])

    def test_bad_triage_item_is_retried_without_losing_valid_neighbors(self):
        rows = [draft(1, "漢字", "カンジ"), draft(2, "xyz", "エックスワイゼット")]
        rows[1]["units"][0].update(reading=None, api_reading=None, review=["no_candidate"])
        partial = {"1.1": dict(decision="DECIDE", reading="カンジ", reason="Context", search=None),
                   "2.1": dict(decision="DECIDE", reading="xyz", reason="Unusable", search=None)}
        replies = [dict(choices=[dict(finish_reason="stop", message=dict(content=value))], usage={})
                   for value in (json.dumps(partial), "bad JSON", "bad JSON")]
        with (TemporaryDirectory() as tmp,
              patch("yomi_reading_review.APIQueryCache", return_value=APIQueryCache(Path(tmp) / "test.sqlite3")),
              patch("yomi_api_cache.batch_transport", side_effect=replies) as transport):
            result = run({"rows": rows}, {"pairs": []}, {"documents": []})
        messages = [call.args[1]["messages"] for call in transport.call_args_list]
        self.assertEqual(len({m[0]["content"] for m in messages}), 3)
        self.assertEqual([list(json.loads(m[1]["content"])) for m in messages], [["1.1", "2.1"], ["2.1"], ["2.1"]])
        self.assertEqual([c.get("validation_retry", 0) for c in result["reading_review"]["calls"]], [0, 1, 2])
        self.assertEqual(result["reading_review"]["counts"], {"resolved": 1, "review": 1})
        unresolved = result["rows"][1]["units"][0]
        self.assertEqual((unresolved["reading"], unresolved["review"]), (None, ["no_candidate"]))

    def test_malformed_then_partial_triage_uses_one_budget(self):
        rows = [draft(1, "漢字", "カンジ"), draft(2, "名前", "ナマエ")]
        hold = dict(decision="REVIEW", reading=None, reason="Uncertain", search=None)
        decide = dict(decision="DECIDE", reading="ナマエ", reason="Context", search=None)
        replies = [dict(choices=[dict(finish_reason="stop", message=dict(content=json.dumps(value)))], usage={})
                   for value in (None, {"1.1": hold}, {"1.1": decide, "2.1": decide})]
        with (TemporaryDirectory() as tmp,
              patch("yomi_reading_review.APIQueryCache", return_value=APIQueryCache(Path(tmp) / "test.sqlite3")),
              patch("yomi_api_cache.batch_transport", side_effect=replies) as transport):
            result = run({"rows": rows}, {"pairs": []}, {"documents": []})
        self.assertEqual(transport.call_count, 3)
        calls = result["reading_review"]["calls"]
        self.assertTrue(calls[0]["format_error"])
        self.assertEqual([c["ids"] for c in calls], [["1.1", "2.1"], ["1.1", "2.1"], ["2.1"]])
        self.assertEqual(result["rows"][0], rows[0])
        self.assertEqual(result["rows"][1]["units"][0]["review"], [])

    @patch("yomi_reading_review.APIQueryCache")
    @patch("yomi_reading_review.chat_query")
    def test_standalone_nado_gets_a_contextual_tie_breaker(self, query, _):
        def row(number, text, surface, reading):
            item = draft(number, surface, reading)
            start = text.index(surface)
            item["text"] = text
            item["units"][0].update(span=[start, start + len(surface)], api_reading=reading, review=[])
            return item

        rows = [
            row(1, "書籍・雑誌等を扱う。", "等", "ナド"),
            row(2, "そんなことをする等とは思わなかった。", "等", "ナド"),
            row(3, "私等が行く。", "等", "ラ"),
            row(4, "費用等を見直す。", "等", "トウ"),
            row(5, "書籍等々を扱う。", "等々", "ナド"),
            row(6, "各種手数料等を示す。", "等", "ナド"),
        ]

        def respond(cache, body, parse):
            sentence = body["messages"][-1]["content"]
            answer = {"書籍・雑誌⟦等⟧を扱う。": "トウ",
                      "そんなことをする⟦等⟧とは思わなかった。": "ナド",
                      "各種手数料⟦等⟧を示す。": "invalid"}[sentence]
            return parse(dict(choices=[dict(finish_reason="stop", message=dict(content=answer))], usage={})), False

        query.side_effect = respond
        result = run({"rows": rows}, {"pairs": []}, {"documents": []})
        self.assertEqual(query.call_count, 3)
        self.assertEqual([row["units"][0]["reading"] for row in result["rows"]],
                         ["トウ", "ナド", "ラ", "トウ", "ナド", "ナド"])
        self.assertEqual(result["rows"][0]["units"][0]["api_reading"], "ナド")
        self.assertEqual([r["units"][0].get("nado_review_reading") for r in result["rows"]],
                         ["トウ", "ナド", None, None, None, None])
        self.assertEqual(result["rows"][0]["units"][0]["reading_alternatives"][0]["reading"], "ナド")
        self.assertEqual(result["rows"][0]["ruby"], [dict(span=(5, 6), reading="トウ")])
        self.assertTrue(result["reading_review"]["calls"][-1]["format_error"])

    def test_public_evidence_requires_a_resolved_cited_reading(self):
        result = dict(reading="マサル", search_count=1,
                      findings_ja="原作にルビがあります。 ([例](https://example.test/book))",
                      citations=[dict(url="https://example.test/book", title="原作"),
                                 dict(url="javascript:alert(1)")])
        record = dict(number=2, span=[4, 5], surface="勝", reading="マサル", status="resolved", web=result)
        provisional = dict(record, number=3, status="review", web=dict(result, reading="マサル?"))
        evidence = web_evidence_index(dict(reading_review=dict(decisions={"2.1": record, "3.1": provisional})))
        self.assertEqual(evidence, {(2, (4, 5), "勝", "マサル"): dict(
            reading="マサル", note_ja="原作にルビがあります。",
            sources=[dict(url="https://example.test/book", title="原作")])})

    def test_restore_search_evidence_only_for_matching_public_units(self):
        web = dict(reading="アサヒ", search_count=1, findings_ja="原文に読みがあります。",
                   citations=[dict(url="https://example.test/story", title="原文")])
        unit = dict(start=0, end=1, surface="陽", target=True, reading="アサヒ", review=[])
        rows = [
            dict(number=1, text="陽です。", units=[dict(unit)]),
            dict(number=2, text="陽です。", restorable=dict(units=[dict(unit)])),
            dict(number=3, text="陽です。", units=[dict(unit, reading="ヨウ")]),
            dict(number=4, text="陽でした。", units=[dict(unit)]),
            dict(number=5, text="陽です。", units=[dict(unit, web_evidence={"manual": True})]),
        ]
        reviewed = dict(rows=[dict(number=n, text="陽です。") for n in range(1, 6)],
                        reading_review=dict(decisions={
                            f"{n}.1": dict(number=n, span=[0, 1], status="resolved", web=web,
                                          surface="陽", reading="アサヒ") for n in range(1, 6)
                        }))
        doc = dict(sentences=rows)
        self.assertEqual(restore_confirmed_reading_searches(doc, reviewed), 2)
        self.assertEqual(rows[0]["units"][0]["web_evidence"]["reading"], "アサヒ")
        self.assertEqual(rows[1]["restorable"]["units"][0]["web_evidence"]["sources"], web["citations"])
        self.assertNotIn("web_evidence", rows[2]["units"][0])
        self.assertNotIn("web_evidence", rows[3]["units"][0])
        self.assertEqual(rows[4]["units"][0]["web_evidence"], {"manual": True})
        self.assertEqual(restore_confirmed_reading_searches(doc, reviewed), 0)

    def test_markdown_link_is_preserved_for_display_but_is_not_a_citation(self):
        findings = "別資料も参照。 ([資料](https://example.test/other))"
        result = dict(reading="マサル", search_count=1, findings_ja=findings)
        self.assertIsNone(confirmed_search_evidence(result, "マサル"))
        evidence = confirmed_search_evidence(
            dict(result, citations=[dict(url="https://example.test/book")]), "マサル")
        self.assertEqual(evidence["note_ja"], findings)
        self.assertEqual([source["url"] for source in evidence["sources"]], ["https://example.test/book"])

    @patch("yomi_reading_review.APIQueryCache")
    @patch("yomi_reading_review.search")
    @patch("yomi_reading_review.triage_batch")
    def test_search_receives_the_full_document_only_for_a_search_verdict(self, triage, search, _):
        readings = {"rows": [draft(1, "飯", "メシ"), draft(2, "勝", "マサル"), draft(3, "行き", "イキ")]}
        documents = {"documents": [{"text": "飯\n未選定\n勝\n行き", "url": "https://example.test",
                                    "sentences": [{"number": 1, "start": 0, "end": 1},
                                                  {"number": 2, "start": 6, "end": 7},
                                                  {"number": 3, "start": 8, "end": 10}]}]}
        triage.return_value = ({
            "1.1": dict(decision="DECIDE", reading="メシ", reason="Context", search=None),
            "2.1": dict(decision="SEARCH", reading=None, reason="Name", search="Find ruby for the character"),
            "3.1": dict(decision="REVIEW", reading=None, reason="Insufficient context", search=None),
        }, {})
        search.return_value = {"reading": "マサル?", "findings_ja": "読みを確認できなかった。"}
        result = run(readings, {"pairs": []}, documents)
        batch = triage.call_args.args[0]
        self.assertEqual(batch["2.1"]["preceding"], ["飯"])
        self.assertEqual(batch["2.1"]["following"], ["行き"])
        self.assertEqual(batch["2.1"]["sentence"], "⟦勝⟧")
        search.assert_called_once()
        payload = search.call_args.args[0]
        self.assertEqual(payload["document"], "飯\n未選定\n⟦勝⟧\n行き")
        self.assertEqual(payload["search_lead"], "Find ruby for the character")
        self.assertEqual(result["reading_review"]["counts"], {"resolved": 1, "review": 2})
        self.assertEqual(result["rows"][0]["units"][0]["api_reading"], "メシ?")
        self.assertEqual(result["rows"][0]["units"][0]["review"], [])
        self.assertEqual(result["rows"][1]["units"][0]["review"], ["uncertain_reading"])
        self.assertEqual(readings["rows"][0]["units"][0]["review"], ["uncertain_reading"])
        search.reset_mock()
        without_search = run(readings, {"pairs": []}, documents, allow_web_search=False)
        search.assert_not_called()
        decision = without_search["reading_review"]["decisions"]["2.1"]
        self.assertTrue(decision["search_deferred"])
        self.assertEqual(decision["status"], "review")
        self.assertEqual(without_search["rows"][1]["units"][0]["reading"], "マサル")

    def test_search_count_comes_from_trace_and_uncited_answer_stays_provisional(self):
        message = {"type": "output_text", "text": json.dumps(
            dict(reading="スー・チー", search_count=2, findings_ja="スー・チーの表記を確認。")), "annotations": []}
        response = {"status": "completed", "model": "gpt-6.2-sol", "usage": {}, "output": [
            {"type": "web_search_call", "status": "completed", "action": {"type": "search"}},
            {"type": "web_search_call", "status": "completed", "action": {"type": "open_page"}},
            {"type": "message", "content": [message]},
        ]}
        parsed = parse_search(response)
        self.assertEqual((parsed["search_count"], parsed["reported_search_count"]), (1, 2))
        self.assertEqual(parsed["reading"], "スーチー?")
        self.assertEqual(parsed["findings_ja"], "スー・チーの表記を確認。")
        message["annotations"].append({"type": "url_citation", "url": "https://example.test/source"})
        self.assertEqual(parse_search(response)["reading"], "スーチー")
        message["text"] = json.dumps(dict(reading="スー･チー?", search_count=2, findings_ja="原作を調べた。"))
        self.assertEqual(parse_search(response)["reading"], "スーチー?")
        message["text"] = json.dumps(dict(reading="ハタヱ?", search_count=1, findings_ja="波多ゑの表記。"))
        self.assertEqual(parse_search(response, "⟦波多ゑ⟧")["reading"], "ハタエ?")
        message["text"] = json.dumps(dict(reading="ホメラレマシタ〜〜?", search_count=2, findings_ja="暫定。"))
        self.assertEqual(parse_search(response, "⟦褒められました〜〜⟧！")["reading"], "ホメラレマシター?")
        with self.assertRaises(ValueError):
            parse_search(response, "⟦褒められました⟧〜〜")
        for invalid in ("・", "スー (Su) チー", "スー?・", "スー・チー??"):
            with self.subTest(reading=invalid):
                message["text"] = json.dumps(dict(reading=invalid, search_count=2, findings_ja="原作を調べた。"))
                with self.assertRaisesRegex(ValueError, "Invalid reading search response"):
                    parse_search(response)

    @patch("yomi_reading_review.APIQueryCache")
    @patch("yomi_reading_review.search")
    @patch("yomi_reading_review.triage_batch")
    def test_held_source_is_omitted_from_review_context(self, triage, search, _):
        readings = {"rows": [draft(1, "勝", "マサル"), {"number": 2, "status": "privacy_review"}]}
        documents = {"documents": [{"text": "勝\n非公開", "url": "https://example.test",
                                    "sentences": [{"number": 1, "start": 0, "end": 1},
                                                  {"number": 2, "start": 2, "end": 5}]}]}
        triage.return_value = ({"1.1": dict(decision="SEARCH", reading=None, reason="Name", search="Find ruby")}, {})
        result = run(readings, {"pairs": []}, documents)
        case = triage.call_args.args[0]["1.1"]
        self.assertEqual((case["source_url"], case["following"]), (None, []))
        search.assert_not_called()
        self.assertEqual(result["reading_review"]["decisions"]["1.1"]["search_error"], "source_document_unavailable")

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from build_yomi_pages import (build, known_name_notes, record_name_search_ranges, record_unconfirmed_reading_searches,
                              record_unverified_name_searches, refresh_known_name_notes, restore_confirmed_reading_searches)
from yomi_name_readings import (NAME_SEARCH_UNVERIFIED, document_names, name_parts, unverified_name_occurrences,
                               unverified_name_spans, wikipedia_prediction)
from yomi_reading_pilot import assign_prepared_rows, prefill_name_readings, project_drafts, reading_view
from yomi_reading_review import run as review_readings


def draft(number, surfaces):
    text = "".join(surfaces)
    units = []
    for surface in surfaces:
        start = units[-1][1] if units else 0
        units.append((start, start + len(surface), surface))
    view, readings = reading_view(dict(text=text, kaomoji_spans=[], kanji_digit_runs=[]), units)
    return dict(number=number, text=text, status="draft", units=readings, api_view=view)


class NameReadingTest(unittest.TestCase):
    @patch("yomi_api_cache.batch_transport")
    def test_lookup_retries_malformed_output_but_accepts_unverified(self, transport):
        from yomi_api_cache import APIQueryCache
        from yomi_name_readings import lookup

        answer = dict(identity="UNVERIFIED", readings=[""], evidence_ja="特定できず。")
        output = [dict(type="web_search_call", status="completed", action=dict(type="search")),
                  dict(type="message", content=[dict(type="output_text", text=json.dumps(answer))])]
        transport.side_effect = [dict(status="completed", output=None), dict(status="completed", output=output)]
        with TemporaryDirectory() as tmp:
            cache = APIQueryCache(Path(tmp) / "cache.sqlite3")
            entry = dict(parts=["黒田"], lines=["1"], clue="")
            result = lookup("黒田", entry, {"1": "黒田さん。"}, cache)
            self.assertEqual(result["identity"], "UNVERIFIED")
            self.assertTrue(lookup("黒田", entry, {"1": "黒田さん。"}, cache)["cached"])
        self.assertEqual(transport.call_count, 2)

    @patch("yomi_reading_pilot.chat_query")
    def test_verified_name_preserves_linking_no_and_skips_unit_requests(self, query):
        from yomi_rendaku_review import candidate_pairs

        row = draft(46563, ["早天羅", "比売", "神", "の"])
        kana = "サデラノヒメノカミ"
        evidence = dict(identity="MATCHED", readings=[kana], findings_ja="作品の読み", citations=[], search_count=1)
        lookup = {"早天羅": (), "比売": ("ヒメ", "ビメ"), "神": ("カミ", "ガミ")}.__getitem__
        prefill_name_readings([row], {"46563": {(0, 6): (kana, (0, 6), evidence)}},
                              lookup=lookup, api_cache=object())
        query.assert_not_called()
        self.assertEqual(row["api_view"], "早天羅 比売 神 の")
        self.assertEqual(candidate_pairs([row], lookup), [])
        self.assertEqual([u["reading"] for u in row["units"]], ["サデラノ", "ヒメノ", "カミ", "ノ"])
        self.assertEqual([u["surface"] for u in row["units"] if u.get("linking_no")], ["早天羅", "比売"])

    @patch("yomi_reading_pilot.chat_query")
    def test_verified_name_fallback_must_preserve_total_and_verified_offsets(self, query):
        # The search supplies a two-character family name and a given name.
        evidence = dict(identity="MATCHED", readings=["タナカ", "マコト"], search_count=1,
                        citations=[], findings_ja="氏名の読み")
        matches = {(0, 2): ("タナカ", (0, 3), evidence), (2, 3): ("マコト", (0, 3), evidence)}
        for answer, valid in (("タ ナカ マコト", True), ("タ ナカマ コト", False), ("タ ナカ シン", False)):
            def reply(cache, body, parse):
                self.assertEqual(json.loads(body["messages"][1]["content"])[0], "タナカマコト")
                return parse(dict(choices=[dict(finish_reason="stop", message=dict(content=answer))])), False

            query.side_effect = reply
            row = draft(1, ["田", "中", "誠"])
            prefill_name_readings([row], {"1": matches}, lookup=lambda _: (), api_cache=object())
            self.assertEqual("number" not in row["units"][0], valid)
            if not valid:
                for u, reading in zip(row["units"], ("デン", "チュウ", "マコト")):
                    u.update(reading=reading, review=[])
            reviewed = review_readings(dict(rows=[row]), dict(pairs=[]), dict(documents=[]), overrides={})
            first = reviewed["rows"][0]["units"][0]
            self.assertEqual(first["review"], [] if valid else ["name_reading_mismatch"])
            self.assertEqual(first["name_evidence"]["reading"], "タナカマコト")
        self.assertEqual(query.call_count, 3)

    @patch("yomi_reading_pilot.chat_query")
    def test_verified_name_does_not_move_a_bare_digits_reading_to_its_neighbors(self, query):
        row = draft(1, ["男性", "１", "号"])
        kana = "ダンセイイチゴウ"
        evidence = dict(identity="MATCHED", readings=[kana])
        prefill_name_readings([row], {"1": {(0, 4): (kana, (0, 4), evidence)}}, api_cache=object())
        query.assert_not_called()
        self.assertEqual(row["api_view"], "[1:男性] １ [2:号]")
        self.assertIsNone(row["units"][1]["reading"])

    def test_verified_name_footnote_covers_all_units_and_replaces_component_searches(self):
        name = "早天羅比売神"
        source = dict(url="https://example.org/story", title="『峠鬼』")
        kana = "サデラノヒメノカミ"
        evidence = dict(identity="MATCHED", readings=[kana], findings_ja="神名の読みを確認。",
                        search_count=1, citations=[source])
        row = draft(46563, ["早天羅", "比売", "神"])
        prefill_name_readings([row], {"46563": {(0, 6): (kana, (0, 6), evidence)}},
                              lookup={"早天羅": (), "比売": ("ヒメ", "ビメ"), "神": ("カミ", "ガミ")}.__getitem__)
        project_drafts([row])
        units = [(*u["span"], u["surface"]) for u in row["units"]]
        row["sudachi_baseline"] = dict(units=units, sudachi_b=units,
                                       sudachi_meta=[dict(reading=k) for k in ("サデラ", "ヒメ", "カミ")])
        result = dict(rows=[row])
        with TemporaryDirectory() as directory:
            output = Path(directory) / "pages"
            source_rows = dict(rows=[dict(number=46563, text=name, status="ready_for_reading")])
            build(result, result, source_rows, [dict(number=1, sentences=[46563])], output)
            public = json.loads((output / "documents/1.json").read_bytes())
        saved, = public["sentences"]
        self.assertFalse(any("web_evidence" in u for u in saved["units"]))
        note, = saved.pop("search_evidence")
        self.assertEqual(note, dict(span=[0, 6], reading=kana, note_ja=evidence["findings_ja"],
                                    sources=[source]))
        saved["search_evidence"] = [dict(note, span=[3, 5], reading="ヒメ", rendaku_confirmed=True)]
        saved["units"][-1]["web_evidence"] = dict(reading="カミ")
        result["repeated_search_evidence"] = [dict(occurrences=[[46563, 5, 6]], reading="カミ",
                                                    web=dict(evidence, reading="カミ"))]
        self.assertEqual(restore_confirmed_reading_searches(public, result), 1)
        self.assertEqual(saved["search_evidence"], [note])
        self.assertNotIn("web_evidence", saved["units"][-1])
        self.assertEqual(restore_confirmed_reading_searches(public, result), 0)

    def test_mismatched_name_reading_shows_expected_reading_without_claiming_confirmation(self):
        evidence = dict(span=[0, 2], reading="センクウ", search_count=1, findings_ja="資料に明記。",
                        citations=[dict(url="https://example.org/source")])
        receipt = dict(rows=[dict(number=1, text="千空", units=[dict(name_evidence=evidence)])])
        parts = [dict(surface=word, start=i, end=i+1, reading=kana, target=True, review=[])
                 for i, (word, kana) in enumerate([("千", "セン"), ("空", "ソラ")])]
        row = dict(number=1, text="千空", restorable=dict(units=parts))
        public = dict(sentences=[row])
        self.assertEqual(restore_confirmed_reading_searches(public, receipt), 0)
        parts[0]["review"].append("name_reading_mismatch")
        self.assertEqual(restore_confirmed_reading_searches(public, receipt), 1)
        self.assertNotIn("search_evidence", row["restorable"])
        self.assertEqual(parts[0]["name_reading_mismatch"]["reading"], evidence["reading"])
        self.assertEqual(restore_confirmed_reading_searches(public, receipt), 0)
        parts[1]["review"].append("uncertain_reading")
        receipt["reading_review"] = dict(decisions={"1.2": dict(status="review", number=1, surface="空",
                                         span=[1, 2], reading="ソラ", web=dict(search_count=1))})
        unconfirmed = {}
        record_unconfirmed_reading_searches(public, receipt, unconfirmed)
        self.assertFalse(unconfirmed)

    def test_brackets_track_actual_searches_across_parts_and_repeated_mentions(self):
        row = dict(number=1, text="山田太郎と山田太郎、田中と鈴木")
        names = {
            "山田太郎": dict(lines=["1"], parts=["山田", "太郎"], readings=["ヤマダ", "タロウ"],
                           lookup=dict(identity="MATCHED", search_count=2)),
            "田中": dict(lines=["1"], parts=["田中"], readings=[""], lookup=dict(identity="UNVERIFIED", search_count=1)),
            "鈴木": dict(lines=["1"], parts=["鈴木"], readings=["スズキ"], decision="KNOWN"),
        }
        drafts = dict(rows=[row], name_readings=[dict(numbers=["1"], names=names)])
        result = {}
        record_name_search_ranges(dict(sentences=[row]), drafts, result)
        self.assertEqual(result, {"1": [[0, 4, True], [5, 9, True], [10, 12, False]]})

    @patch("yomi_reading_pilot.assign_isolated")
    @patch("yomi_name_readings.lookup")
    @patch("yomi_name_readings.chat_query")
    def test_uncited_lookup_matches_the_names_explicit_source_reading(self, inventory, lookup, assign):
        rows = [draft(35702, ["立崎", "衣織", "さん", "。"]),
                draft(35710, ["立崎衣織", " ", "たちざき", "・", "いおり", "／"])]
        numbers = [row["number"] for row in rows]
        document = dict(number=1, sentences=[dict(number=35702, start=0), dict(number=35710, start=len(rows[0]["text"]))])
        entry = dict(surface="立崎衣織", parts=["立崎", "衣織"], lines=numbers, decision="SEARCH")
        inventory.return_value = (([entry], {}), False)
        lookup.return_value = dict(identity="MATCHED", readings=["タチザキ", "イオリ"], search_count=1,
                                   findings_ja="原文で確認。", citations=[])
        result = assign_prepared_rows(rows, documents={"documents": [document]},
                                      repeated_inventory={"1": ["立崎衣織"]})
        lookup.assert_called_once()
        assign.assert_not_called()
        self.assertEqual(unverified_name_spans(result), {})
        name = result["name_readings"][0]["names"]["立崎衣織"]
        gloss = name["lookup"]["source_gloss"]
        self.assertEqual((gloss["number"], gloss["quote"]), (35710, "立崎衣織 たちざき・いおり"))
        self.assertIn(gloss["quote"], gloss["note_ja"])
        for row in rows:
            self.assertEqual([(u["surface"], u["reading"]) for u in row["units"][:2]],
                             [("立崎", "タチザキ"), ("衣織", "イオリ")])
            baseline = [(*unit["span"], unit["surface"]) for unit in row["units"]]
            row["sudachi_baseline"] = dict(units=baseline, sudachi_b=baseline, sudachi_meta=[
                dict(reading=u["reading"] or u["surface"]) for u in row["units"]])
        with TemporaryDirectory() as directory:
            output = Path(directory) / "pages"
            source = dict(rows=[dict(number=r["number"], text=r["text"], status="ready_for_reading") for r in rows])
            build(result, result, source, [dict(number=1, sentences=numbers)], output)
            published = json.loads((output / "documents/1.json").read_bytes())
        for row in published["sentences"]:
            note, = row["search_evidence"]
            self.assertEqual((note["span"], note["reading"], note["note_ja"], note["sources"]),
                             ([0, 4], "タチザキイオリ", gloss["note_ja"], []))
        edited, skipped = published["sentences"]
        edited.pop("search_evidence")
        edited["units"][1]["reading"] = "イオル"
        expected = skipped.pop("search_evidence")
        skipped["restorable"] = dict(units=skipped.pop("units"))
        reviewed = dict(rows=[rows[0], dict(number=35710, text=rows[1]["text"], restorable=dict(row=rows[1]))])
        self.assertEqual(restore_confirmed_reading_searches(published, reviewed), 1)
        self.assertNotIn("search_evidence", edited)
        self.assertEqual(skipped["restorable"]["search_evidence"], expected)
        self.assertEqual(restore_confirmed_reading_searches(published, reviewed), 0)

    @patch("yomi_name_readings.lookup")
    @patch("yomi_name_readings.chat_query")
    def test_uncited_lookup_requires_complete_unambiguous_adjacent_reading(self, inventory, lookup):
        entry = dict(surface="土鍋 薫", parts=["土鍋", "薫"], lines=[1], decision="SEARCH")
        inventory.return_value = (([entry], {}), False)
        kana = ["ドナベ", "カオル"]
        for text, readings, identity, expected in (
            ("土鍋 薫（どなべかおる）という芸名。", kana, "MATCHED", kana),
            ("土鍋 薫(ドナベ カオル)", kana, "MATCHED", kana),
            ("土鍋 薫（どなべかおる）", kana, "UNVERIFIED", ["", ""]),
            ("土鍋 薫（どなべかおる）", ["ドナベ", ""], "MATCHED", ["", ""]),
            ("土鍋 薫（どな・べかおる）", kana, "MATCHED", ["", ""]),
            ("土鍋 薫（つちなべかおる）", kana, "MATCHED", ["", ""]),
            ("土鍋 薫（どなべかおる）、土鍋 薫（どなべかおり）", kana, "MATCHED", ["", ""]),
            ("土鍋 薫と別人（どなべかおる）", kana, "MATCHED", ["", ""]),
            ("新土鍋 薫（どなべかおる）", kana, "MATCHED", ["", ""]),
        ):
            with self.subTest(text=text, readings=readings, identity=identity):
                lookup.return_value = dict(identity=identity, readings=readings, search_count=1, citations=[],
                                           findings_ja="土鍋 薫（どなべかおる）")
                item = document_names({"1": text, "2": "土鍋 薫（どなべかおる）"}, object())["names"]["土鍋 薫"]
                self.assertEqual(item["readings"], expected)
                self.assertEqual("source_gloss" in item["lookup"], bool(expected[0]))

    def test_split_requires_complete_name_and_preserves_approved_joins(self):
        joined = draft(1, ["舒淇", "さん", "。"])
        joined["tentative_boundary"] = {"units": [(0, 2, "舒淇"), (2, 4, "さん"), (4, 5, "。")]}
        protected = draft(2, ["舒淇", "さん"])
        protected["approved_name_join_spans"] = [(0, 2)]
        partial = draft(3, ["舒淇", "さん"])
        wider = draft(4, ["舒淇さん"])
        full = {(0, 1): ("スー", (0, 2), None), (1, 2): ("チー", (0, 2), None)}
        rows = [joined, protected, partial, wider]
        prefill_name_readings(rows, {"1": full, "2": full, "3": {(1, 2): full[1, 2]}, "4": full})
        self.assertEqual(joined["api_view"], "舒 淇 さん 。")
        self.assertEqual(joined["tentative_boundary"]["units"][:2], [(0, 1, "舒"), (1, 2, "淇")])
        self.assertTrue(all(u["name_boundary_split"] for u in joined["units"][:2]))
        for row in rows[1:]:
            self.assertIn("number", row["units"][0])
        project_drafts([joined])
        self.assertEqual(joined["ruby"], [
            dict(span=(0, 1), reading="スー"), dict(span=(1, 2), reading="チー"),
        ])

    @patch("yomi_name_readings.lookup")
    @patch("yomi_name_readings.chat_query")
    def test_known_name_uses_modern_reading_without_mutating_evidence(self, classify, search):
        item = dict(surface="波多ゑ", parts=["波多ゑ"], lines=["1"], decision="KNOWN", readings=["ハタヱ"], clue="人名")
        classify.return_value = (([item], None), True)
        names = document_names({"1": "波多ゑさん"}, object())["names"]
        self.assertEqual(names["波多ゑ"]["readings"], ["ハタエ"])
        self.assertEqual(names["波多ゑ"]["api_readings"], ["ハタヱ"])
        search.assert_not_called()

    @patch("yomi_name_readings.lookup")
    @patch("yomi_name_readings.chat_query")
    def test_name_spelling_repair_precedes_prefills_and_respects_evidence(self, classify, search):
        item = dict(surface="猪塚健太", parts=["猪塚", "健太"], lines=["1"],
                    decision="KNOWN", readings=["イズカ", "ケンタ"], clue="俳優")
        classify.return_value = (([item], None), True)
        receipt = document_names({"1": "猪塚健太、気合い十二分！"}, object())
        names = receipt["names"]
        self.assertEqual(names["猪塚健太"]["api_readings"], ["イズカ", "ケンタ"])
        for parts in (["猪塚健太"], ["猪塚", "健太"]):
            row = draft(1, parts)
            matches = {span: data for span, *data in name_parts(row["text"], names, "1")}
            prefill_name_readings([row], {"1": matches})
            self.assertEqual([u["reading"] for u in row["units"]], ["イヅカ", "ケンタ"])
            notes = known_name_notes(dict(rows=[row], name_readings=[dict(numbers=["1"], names=names)]))
            self.assertEqual(notes[1][0]["parts"][0], [0, 2, "イヅカ"])
        explicit = document_names({"1": "猪塚健太（いずかけんた）"}, object())
        self.assertEqual(explicit["names"]["猪塚健太"]["readings"][0], "イズカ")
        search.assert_not_called()
        item["decision"] = "SEARCH"
        search.return_value = dict(identity="MATCHED", readings=["イズカ", "ケンタ"],
                                   findings_ja="本人表記", citations=[{}])
        verified = document_names({"1": "猪塚健太"}, object())
        self.assertEqual(verified["names"]["猪塚健太"]["readings"][0], "イズカ")

    def test_known_name_override_warns_only_for_an_unlisted_reading(self):
        from yomi_dictionary_reading_cues import dictionary_reading_annotations
        from yomi_test_fixtures import fixed_sudachi_dictionary

        row = draft(1, ["大出", "優希"])
        names = {"大出優希": dict(parts=["大出", "優希"], readings=["オオデ", "ユキ"],
                                 lines=["1"], decision="KNOWN")}
        prefill_name_readings([row], {"1": {span: data for span, *data in name_parts(row["text"], names, "1")}})
        baseline = [(0, 2, "大出"), (2, 4, "優希")]
        row["sudachi_baseline"] = dict(units=baseline, sudachi_b=baseline,
                                       sudachi_meta=[dict(reading="オオイデ"), dict(reading="ユウキ")])
        notes = known_name_notes(dict(rows=[row], name_readings=[dict(numbers=["1"], names=names)]))
        units = [dict(start=a, end=b, surface=word, target=True, reading=u["reading"], review=[])
                 for (a, b, word), u in zip(baseline, row["units"], strict=True)]
        line = dict(number=1, units=units, text=row["text"], status="draft")
        doc = dict(state="bulk", sentences=[line])
        refresh_known_name_notes(doc, notes)
        refresh = dictionary_reading_annotations(fixed_sudachi_dictionary())
        refresh(doc)
        self.assertEqual(units[0]["dictionary_mismatch"], ["オオイデ"])
        self.assertEqual(units[1]["dictionary_mismatch"], ["ユウキ"])
        self.assertFalse(refresh(doc))
        notes[1][0]["sudachi_overrides"][0][2] = "ナシ"
        refresh(doc)
        self.assertNotIn("dictionary_mismatch", units[0])
        line["text"] = "山崎優希"
        units[0].update(surface="山崎", reading="ヤマザキ")
        notes[1][0]["parts"][0][2] = "ヤマザキ"
        notes[1][0]["sudachi_overrides"][0][2] = "ヤマサキ"
        refresh(doc)
        self.assertNotIn("dictionary_mismatch", units[0])

    def test_known_name_notes_keep_full_repeated_spans_and_require_matching_readings(self):
        row = draft(1, ["夏目", "漱石", "と", "夏目", "漱石", "。"])
        names = {"夏目漱石": dict(parts=["夏目", "漱石"], readings=["ナツメ", "ソウセキ"],
                              lines=["1"], decision="KNOWN")}
        prefills = {span: data for span, *data in name_parts(row["text"], names, "1")}
        prefill_name_readings([row], {"1": prefills})
        report = dict(rows=[row], name_readings=[dict(numbers=["1"], names=names)])
        notes = known_name_notes(report)
        self.assertEqual(notes[1], [
            dict(span=[0, 4], parts=[[0, 2, "ナツメ"], [2, 4, "ソウセキ"]]),
            dict(span=[5, 9], parts=[[5, 7, "ナツメ"], [7, 9, "ソウセキ"]]),
        ])
        units = [dict(start=u["span"][0], end=u["span"][1], reading=u["reading"], review=[])
                 for u in row["units"]]
        public = dict(number=1, units=units)
        doc = dict(sentences=[public])
        self.assertTrue(refresh_known_name_notes(doc, notes))
        self.assertEqual(public["known_names"], notes[1])
        units[1]["reading"] = "ソセキ"
        self.assertTrue(refresh_known_name_notes(doc, notes))
        self.assertEqual(public["known_names"], notes[1][1:])
        names["夏目漱石"]["decision"] = "SEARCH"
        self.assertEqual(known_name_notes(report), {})

    @patch("yomi_name_readings.lookup")
    @patch("yomi_name_readings.chat_query")
    @patch("yomi_name_readings.screen", new=lambda *args: None)
    def test_wikipedia_support_and_conflicts(self, classify, search):
        items = [("田中朋子", ["田中", "朋子"], ""), ("田中", ["田中"], "田中朋子"),
                 ("黒田", ["黒田"], ""), ("佐藤", ["佐藤"], "")]
        classify.return_value = (([dict(surface=s, parts=p, lines=[1], decision="SEARCH",
                                        readings=[], clue=c) for s, p, c in items], {}), False)
        search.return_value = dict(identity="UNVERIFIED")
        row = draft(1, ["田中", "朋子", "、", "田中", "、", "黒田", "、", "佐藤", "（さとうと）"])
        receipt = document_names({"1": row["text"]}, object())
        self.assertEqual({call.args[0] for call in search.call_args_list}, {"黒田", "佐藤"})
        self.assertEqual(receipt["names"]["田中朋子"]["readings"], ["タナカ", "トモコ"])
        self.assertIsNone(wikipedia_prediction(["田中", "一昭"]))
        self.assertIsNone(wikipedia_prediction(["三好"]))
        self.assertEqual(wikipedia_prediction(["三好", "さくら"])[0], ["ミヨシ", "サクラ"])
        prefills = {span: data for span, *data in name_parts(row["text"], receipt["names"], "1")}
        prefill_name_readings([row], {"1": prefills})
        notes = known_name_notes(dict(rows=[row], name_readings=[dict(receipt, numbers=["1"])]))
        self.assertEqual(notes[1][0]["kind"], "wikipedia")
        self.assertEqual(notes[1][0]["support"], [["姓", 1830], ["名", 73]])

    @patch("yomi_name_readings.wikipedia_table", new=lambda: {})
    @patch("yomi_name_readings.lookup")
    @patch("yomi_name_readings.chat_query")
    @patch("yomi_name_readings.screen", new=lambda *args: None)
    def test_standard_surname_requires_the_single_dictionary_reading_and_no_search_clue(self, classify, search):
        row = draft(1, ["黒田", "です", "。"])
        items = [
            ("黒田", ["黒田"], 1, "STANDARD_SURNAME", ["クロダ"], ""),
            ("北沢", ["北沢"], 2, "SEARCH", [], "固有の釣行レポートの署名。"),
            ("河野", ["河野"], 3, "STANDARD_SURNAME", ["コウノ"], ""),
            ("長村", ["長村"], 4, "STANDARD_SURNAME", ["ナガムラ"], ""),
            ("三浦", ["三浦"], 5, "STANDARD_SURNAME", ["ミウラ"], ""),
            ("三浦太郎", ["三浦", "太郎"], 5, "SEARCH", [], "太郎という名。"),
            ("村上", ["村上"], 6, "STANDARD_SURNAME", ["ムラカミ"], "出版社の編集長。"),
        ]
        entries = [dict(surface=surface, parts=parts, lines=[line], decision=decision, readings=readings, clue=clue)
                   for surface, parts, line, decision, readings, clue in items]
        classify.return_value = ((entries, {}), False)
        search.return_value = dict(identity="UNVERIFIED")
        sentences = {"1": row["text"], "2": "北沢の釣行レポート。", "3": "河野です。", "4": "長村です。",
                     "5": "三浦太郎です。三浦と呼んでください。", "6": "編集長の村上です。"}
        receipt = document_names(sentences, object())
        self.assertEqual({call.args[0] for call in search.call_args_list},
                         {"北沢", "河野", "長村", "三浦", "三浦太郎", "村上"})
        self.assertEqual(receipt["names"]["黒田"]["readings"], ["クロダ"])
        prefills = {span: data for span, *data in name_parts(row["text"], receipt["names"], "1")}
        prefill_name_readings([row], {"1": prefills})
        self.assertNotIn("number", row["units"][0])
        self.assertEqual(known_name_notes(dict(rows=[row], name_readings=[dict(receipt, numbers=["1"])])), {
            1: [dict(span=[0, 2], parts=[[0, 2, "クロダ"]], kind="standard_surname")],
        })

    @patch("yomi_reading_review.APIQueryCache")
    @patch("yomi_reading_review.triage_batch")
    def test_failed_name_search_stays_provisional_after_ordinary_review(self, triage, _):
        row = draft(1, ["愛希穂", "さん", "。"])
        row["units"][0].update(reading="アキホ", review=["uncertain_reading"])
        units = [(*item["span"], item["surface"]) for item in row["units"]]
        row["sudachi_baseline"] = dict(units=units, sudachi_b=units, sudachi_meta=[
            dict(reading=kana) for kana in ("アキホ", "サン", "。")
        ])
        name = dict(parts=["愛希穂"], lines=["1"], readings=[""], decision="SEARCH",
                    lookup=dict(identity="MATCHED", readings=[""], search_count=2))
        drafts = dict(rows=[row], name_readings=[dict(numbers=["1"], names={"愛希穂": name})])
        self.assertEqual(unverified_name_spans(drafts), {1: [(0, 3)]})
        triage.return_value = ({"1.1": dict(decision="DECIDE", reading="アキホ", search=None)}, {})
        reviewed = review_readings(drafts, {"pairs": []}, {"documents": []})
        result = reviewed["rows"][0]["units"][0]
        self.assertEqual((result["reading"], result["review"]), ("アキホ", [NAME_SEARCH_UNVERIFIED]))
        self.assertEqual(reviewed["reading_review"]["decisions"]["1.1"]["status"], "review")
        with TemporaryDirectory() as directory:
            output = Path(directory) / "pages"
            source = {"rows": [dict(number=1, text=row["text"], status="ready_for_reading")]}
            build(reviewed, drafts, source, [dict(number=1, sentences=[1])], output)
            manifest = json.loads((output / "index.json").read_bytes())
            self.assertEqual(manifest["unconfirmed_reading_searches"], {"1": [[0, 3]]})
            self.assertEqual(manifest["unverified_name_searches"], {"1": [[0, 3]]})

    @patch("yomi_reading_review.APIQueryCache")
    @patch("yomi_name_readings.lookup")
    @patch("yomi_name_readings.wikipedia_table", new=lambda: {})
    @patch("yomi_name_readings.inventory")
    def test_skipped_search_requires_review_without_failed_search_note(self, inventory, lookup, _):
        row = draft(1, ["黒田", "です", "。"])
        row["units"][0].update(reading="クロダ", review=[])
        inventory.return_value = ({"黒田": dict(parts=["黒田"], lines=["1"], clue="",
                                               readings=[""], decision="SEARCH")}, {})
        receipt = document_names({"1": row["text"]}, object())
        lookup.assert_not_called()
        self.assertEqual(receipt["names"]["黒田"]["skip_reason"], "introduction")
        self.assertFalse(list(name_parts(row["text"], receipt["names"], "1")))
        drafts = dict(rows=[row], name_readings=[dict(numbers=["1"], **receipt)])
        self.assertFalse(unverified_name_occurrences(drafts))
        result = review_readings(drafts, {"pairs": []}, {"documents": []})
        self.assertEqual(result["rows"][0]["units"][0]["review"], ["name_search_skipped"])

    def test_unverified_part_tracks_repeated_full_names(self):
        drafts = dict(rows=[dict(number=1, text="田中星、田中星。")], name_readings=[dict(
            numbers=["1"], names={"田中星": dict(parts=["田中", "星"], lines=["1"],
                                                readings=["タナカ", ""], lookup=dict(identity="UNVERIFIED"))})])
        occurrences = unverified_name_occurrences(drafts)
        self.assertEqual(occurrences, {1: [((2, 3), (0, 3)), ((6, 7), (4, 7))]})
        doc = dict(sentences=[dict(number=1, units=[dict(start=2, end=3, review=[NAME_SEARCH_UNVERIFIED]),
                                                    dict(start=6, end=7, review=[NAME_SEARCH_UNVERIFIED])])])
        notes = {}
        record_unverified_name_searches(doc, occurrences, notes)
        self.assertEqual(notes, {"1": [(0, 3), (4, 7)]})

    @patch("yomi_reading_pilot.assign_isolated")
    @patch("yomi_name_readings.responses_query")
    @patch("yomi_name_readings.chat_query")
    def test_verified_parts_bypass_ordinary_reading_and_blanks_do_not(self, inventory, search, ordinary):
        rows = [draft(1, ["宇都宮", "啓", "と", "高倉", "ケン太", "。"])]
        documents = {"documents": [{"sentences": [{"number": 1, "start": 0}]}]}
        names = [
            dict(surface="宇都宮啓", parts=["宇都宮", "啓"], lines=[1], decision="SEARCH", readings=[], clue=""),
            dict(surface="高倉ケン太", parts=["高倉", "ケン太"], lines=[1], decision="SEARCH", readings=[], clue=""),
        ]

        def classify(cache, body, parse):
            response = dict(choices=[dict(finish_reason="stop", message=dict(content=json.dumps({"names": names})))])
            return parse(response), False

        def lookup(cache, body, parse):
            payload = json.loads(body["input"])
            kana = ["ウツノミヤ", "オサム"] if payload["surface"] == "宇都宮啓" else ["", "ケンタ"]
            response = dict(status="completed", output=[
                dict(type="web_search_call", status="completed", action=dict(type="search")),
                dict(type="message", content=[dict(type="output_text", text=json.dumps(
                    dict(identity="MATCHED", readings=kana, evidence_ja="出典で確認。")),
                    annotations=[dict(type="url_citation", url="https://example.com/", title="Reference")])]),
            ])
            return parse(response), False

        def assign(batch, cache):
            row, = batch
            self.assertEqual(row["api_view"], "宇都宮 啓 と [3:高倉] ケン太 。")
            unit, = [unit for unit in row["units"] if "number" in unit]
            unit.update(reading="タカクラ", review=[])
            return []

        inventory.side_effect = classify
        search.side_effect = lookup
        ordinary.side_effect = assign
        result = assign_prepared_rows(rows, documents=documents)
        row, = result["rows"]
        self.assertEqual([(u["surface"], u["reading"]) for u in row["units"]],
                         [("宇都宮", "ウツノミヤ"), ("啓", "オサム"), ("と", "ト"),
                          ("高倉", "タカクラ"), ("ケン太", "ケンタ"), ("。", None)])
        self.assertEqual([r["reading"] for r in row["ruby"]], ["ウツノミヤ", "オサム", "タカクラ", "タ"])
        self.assertEqual([u["surface"] for u in row["units"] if "name_evidence" in u], ["宇都宮", "ケン太"])
        self.assertEqual(search.call_count, 2)

        baseline = [(*unit["span"], unit["surface"]) for unit in row["units"]]
        row["sudachi_baseline"] = dict(units=baseline, sudachi_b=baseline, sudachi_meta=[
            dict(reading="ヒロシ" if unit["surface"] == "啓" else unit["reading"] or unit["surface"]) for unit in row["units"]
        ])
        with TemporaryDirectory() as directory:
            output = Path(directory) / "pages"
            source = {"rows": [dict(number=1, text=row["text"], status="ready_for_reading")]}
            build(result, result, source, [dict(number=1, sentences=[1])], output)
            public = json.loads((output / "documents/1.json").read_bytes())["sentences"][0]["units"]
        by_surface = {unit["surface"]: unit for unit in public}
        self.assertTrue(by_surface["啓"]["target"])
        self.assertIn("Reading differs from prepared Sudachi", by_surface["啓"]["changes"])
        self.assertTrue(by_surface["宇都宮"]["web_evidence"]["sources"])


    def test_crossing_unit_stays_ordinary_and_long_names_take_priority(self):
        names = {
            "慎": dict(parts=["慎"], readings=["シン"], lines=["1", "2"]),
            "慎 泰俊": dict(parts=["慎", "泰俊"], readings=["", "テジュン"], lines=["1"]),
        }
        text = "慎 泰俊と慎"
        matches = {span: data for span, *data in name_parts(text, names, "1")}
        self.assertEqual(list(matches), [(2, 4), (5, 6)])
        self.assertEqual(list(name_parts(text, names, "3")), [])
        row = draft(1, ["慎 泰俊", "と", "慎"])
        prefill_name_readings([row], {"1": matches})
        self.assertEqual(row["api_view"], "[1:慎 泰俊] と 慎")
        self.assertEqual(row["units"][0]["method"], "api")
        self.assertEqual(row["units"][-1]["reading"], "シン")

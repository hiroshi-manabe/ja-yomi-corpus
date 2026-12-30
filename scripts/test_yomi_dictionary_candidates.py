import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from apply_yomi_review_issue import candidate_vote_key, proposal_occurrences, register_proposals
from build_yomi_pages import registration_proposals
from yomi_annotation_pipeline import apply_dictionary_join_decisions
from yomi_batch_requests import BatchPending
from yomi_dictionary_candidates import candidate_groups, classify, classify_groups, completed_reading_groups, run, sudachi_pos
from yomi_dictionary_reading_cues import dictionary_reading_annotations
from yomi_lexicon import annotation_dictionary
from yomi_test_fixtures import fixed_sudachi_dictionary
from yomi_segmentation import regular_verb_readings, sudachi_b


class DictionaryResponseTests(unittest.TestCase):
    batch = {"1": dict(surface="トンでも", proposed_reading="トンデモ")}

    def replies(self, *contents):
        messages = []
        responses = iter(contents)

        def respond(cache, body, parse, *, validation_retries):
            self.assertEqual(validation_retries, 0)
            messages.append(json.dumps(body["messages"], sort_keys=True))
            content = next(responses)
            if not isinstance(content, str):
                content = json.dumps(content)
            choice = dict(finish_reason="stop", message=dict(content=content))
            return parse(dict(choices=[choice], usage={})), False

        self.enterContext(patch("yomi_dictionary_candidates.chat_query", side_effect=respond))
        return messages

    def test_quoted_null_on_nullable_fields_uses_original_answer(self):
        batch = {**self.batch, "2": dict(surface="ならでは", proposed_reading="ナラデハ")}
        calls = self.replies({"1": dict(register=False, pos="null", reason="語の一部"),
                              "2": dict(register=False, pos="接尾辞", suffix_type="null", reason="分類困難")})
        answers, _ = classify(batch, None)
        self.assertEqual(len(calls), 1)
        self.assertEqual(answers["1"], dict(register=False, pos=None, lemma=None, reading=None, reason="語の一部"))
        self.assertIsNone(answers["2"]["suffix_type"])

    def test_validation_retries_use_distinct_batch_requests(self):
        calls = self.replies("{", {}, {"1": dict(register=False, pos="副詞", reason="語の一部")})
        answers, call = classify(self.batch, None)
        self.assertEqual(call["validation_retries"], 2)
        self.assertEqual(answers["1"]["pos"], "副詞")
        self.assertEqual(len(set(calls)), 3)

    def test_invalid_decision_stops_after_two_retries(self):
        invalid = {"1": dict(register=False, pos="未定義", reason="語の一部")}
        calls = self.replies(invalid, invalid, invalid)
        with self.assertRaises(ValueError):
            classify(self.batch, None)
        self.assertEqual(len(calls), 3)

    @patch("yomi_dictionary_candidates.chat_query", side_effect=BatchPending)
    def test_waiting_for_batch_does_not_trigger_retry(self, query):
        with self.assertRaises(BatchPending):
            classify(self.batch, None)
        query.assert_called_once()


class DictionaryCandidateTests(unittest.TestCase):
    def test_prefetched_latin_duplicate_preserves_boundary(self):
        from yomi_dictionary_reading_cues import refresh_latin_registration_matches
        dictionary = fixed_sudachi_dictionary()
        unit = dict(surface="Tシャツ", reading="ティーシャツ", start=3, end=7, changes=["Boundary correction"])
        badge = dict(surface="Tシャツ", reading="ティーシャツ", span=[3, 7])
        row = dict(units=[unit.copy()], dictionary=[dict(badge, kind="candidate", decision={})])
        doc = dict(sentences=[row])
        self.assertTrue(refresh_latin_registration_matches(doc, dictionary.lookup))
        self.assertEqual(row["dictionary"], [dict(badge, kind="boundary_match")])
        self.assertEqual(row["units"], [unit])
        self.assertFalse(refresh_latin_registration_matches(doc, dictionary.lookup))

    @patch("yomi_dictionary_candidates.classify")
    def test_latin_variants_already_registered(self, classify):
        from yomi_dictionary_registration import registered, registration_rows
        dictionary = fixed_sudachi_dictionary()
        evidence = dict(document=1, number=1, span=[3, 7], boundary_change=True)
        groups = {(t + "シャツ", "ティーシャツ"): [evidence] for t in "TtＴｔ"}
        report = classify_groups(groups, {1: dict(text="offTシャツ")}, dictionary.lookup,
                                 tokenize=dictionary.create().tokenize)
        self.assertEqual([c["status"] for c in report["candidates"].values()], ["existing_surface"] * 4)
        classify.assert_not_called()
        self.assertFalse(registered(dictionary.lookup, "Tシャツ", "テーシャツ"))
        self.assertEqual(registration_rows(dict(lemma="Tシャツ", reading="ティーシャツ"), None,
                                           dictionary, {}), [])


    @patch("yomi_dictionary_candidates.classify")
    def test_adverbial_noun_inherits_pos_even_after_join(self, classify):
        from yomi_dictionary_registration import TEMPLATES, template_rows
        dictionary = fixed_sudachi_dictionary()
        unit = dict(span=[0, 3], start=0, end=3, surface="その後", reading="ソノゴ",
                    target=True, method="api", review=[], changes=[])
        row = dict(number=1, text="その後", status="draft", units=[unit])
        rows = dict(rows=[row])
        docs = dict(documents=[dict(text=row["text"], sentences=[dict(number=1, start=0, end=3)])])
        repair = dict(number=1, text=row["text"], status="cleared", initial_units=[[0, 2, "その"], [2, 3, "後"]])
        with patch("yomi_dictionary_candidates.annotation_dictionary", return_value=dictionary):
            for repairs in ([], [repair]):
                self.assertFalse(run(rows, rows, dict(rows=repairs), docs)["candidates"])
        classify.assert_not_called()
        refresh = dictionary_reading_annotations(dictionary)
        doc = dict(state="bulk", sentences=[row])
        refresh(doc)
        badge, = row["dictionary"]
        self.assertEqual(badge["reading_addition"]["origin"], "assigned")
        proposal = badge["decision"]["proposal"]
        pos = ["名詞", "普通名詞", "副詞可能", "*", "*", "*"]
        self.assertEqual(proposal, dict(lemma="その後", reading="ソノゴ", pos=pos))
        form, = template_rows(proposal, pos, json.loads(TEMPLATES.read_bytes()))
        self.assertEqual(form["sudachi"]["pos"], pos)
        unit["reading"] = "ソノアト"
        refresh(doc)
        self.assertNotIn("dictionary", row)

    @patch("yomi_dictionary_candidates.classify")
    def test_stem_only_entry_goes_to_pos_classification(self, classify):
        row = dict(number=1, text="拙ブログ", status="draft", units=[
            dict(span=[0, 1], surface="拙", reading="セツ", method="api", review=[])])
        rows = dict(rows=[row])
        docs = dict(documents=[dict(text=row["text"], sentences=[dict(number=1, start=0, end=4)])])
        classify.return_value = ({"1": dict(register=True, pos="接頭辞", lemma="拙", reading="セツ", reason="謙称")}, {})
        with patch("yomi_dictionary_candidates.annotation_dictionary", return_value=fixed_sudachi_dictionary()):
            report = run(rows, rows, dict(rows=[]), docs)
        self.assertEqual(report["candidates"]["1"]["sudachi_pos"][0], "接頭辞")
        self.assertNotIn("reading_addition", report["candidates"]["1"])

    @patch("apply_yomi_review_issue.classify_dictionary_candidates")
    def test_alternate_pos_waits_for_explicit_confirmation(self, classify):
        from uuid import uuid4
        from apply_yomi_review_issue import apply
        classify.return_value = ({"1": dict(register=True, pos="固有名詞", lemma="新開", reading="シンガイ", reason="地名")}, {})
        unit = dict(surface="新開", reading="シンガイ", start=0, end=2, target=True, choices=[], ruby=[], review=[], changes=[])
        badge = dict(kind="candidate", surface="新開", reading="シンガイ", span=[0, 2],
                     decision=dict(proposal=dict(lemma="新開", reading="シンガイ", pos=["名詞", "普通名詞"])),
                     reading_addition=dict(existing=[], origin="assigned"))
        row = dict(number=1, text="新開", status="draft", units=[unit], dictionary=[badge])
        doc = dict(number=1, revision="a", state="bulk", sentences=[row])
        with TemporaryDirectory() as directory, patch("apply_yomi_review_issue.annotation_dictionary",
                                                       return_value=fixed_sudachi_dictionary()):
            bundle = Path(directory)
            (bundle / "documents").mkdir()
            def submit(doc, op, **options):
                (bundle / "documents/1.json").write_text(json.dumps(doc))
                (bundle / "index.json").write_text(json.dumps(dict(documents=[
                    dict(number=1, state=doc["state"], revision=doc["revision"])])))
                issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": doc["revision"]},
                             operations=[dict(doc=1, **op)], **options)
                state = {}
                _, updated = apply(bundle, issue, {}, state, defer_dictionary=True)
                return updated[1], state["submissions"][issue["submission"]].get("dictionary_entries", [])
            detail, forms = submit(doc, dict(op="approve_bulk", reclassify=[candidate_vote_key(badge)]),
                                   dictionary_review=dict(disabled=[], enabled={}))
            self.assertFalse(forms)
            self.assertEqual(detail["state"], "detail")
            note, = detail["sentences"][0]["detail"]
            self.assertEqual(note["proposal"]["pos"][1], "固有名詞")
            self.assertFalse(submit(detail, dict(op="approve_details"))[1])
            final, forms = submit(detail, dict(op="approve_details", accept_pos=[note["approval_id"]]))
            self.assertEqual(final["state"], "completed")
            self.assertEqual(final["sentences"][0]["units"][0]["reading"], "シンガイ")
            self.assertEqual(forms[0]["sudachi"]["pos"][1], "固有名詞")
            classify.assert_called_once()

    @patch("yomi_dictionary_candidates.APIQueryCache")
    @patch("yomi_dictionary_candidates.chat_query")
    def test_declined_adjective_retains_a_validated_form_for_manual_registration(self, query, _):
        def respond(api_cache, body, parse, *, validation_retries):
            self.assertEqual(validation_retries, 0)
            answer = dict(register=False, pos="形容詞", lemma="お忙しい", reading="オイソガシイ", reason="分割できる")
            message = dict(content=json.dumps({"1": answer}))
            return parse(dict(choices=[dict(finish_reason="stop", message=message)], usage={})), False

        query.side_effect = respond
        groups = {("お忙しく", "オイソガシク"): [dict(number=1, document=1, span=[0, 4])]}
        result = classify_groups(groups, {1: dict(text="お忙しく")}, lambda _: [])
        self.assertEqual(result["candidates"]["1"]["status"], "skip")
        badge, = registration_proposals(result)[1].values()
        self.assertFalse(badge["decision"]["register"])
        proposal = badge["decision"]["proposal"]
        self.assertEqual((proposal["lemma"], proposal["reading"]), ("お忙しい", "オイソガシイ"))
        row = dict(number=1, status="draft", text="お忙しく", dictionary=[badge],
                   units=[dict(start=0, end=4, surface="お忙しく", reading="オイソガシク")])
        docs = {1: dict(state="completed", sentences=[row])}
        enabled = {candidate_vote_key(badge): proposal}
        forms, deferred = register_proposals(docs, {1}, proposal_occurrences(docs), set(), {},
                                             fixed_sudachi_dictionary(), enabled)
        self.assertFalse(deferred)
        self.assertIn(("お忙しく", "オイソガシク"), [(f["surface"], f["reading"]) for f in forms])

    def test_confirmed_search_can_propose_an_extra_reading_without_losing_evidence(self):
        evidence = dict(reading="イナ", note_ja="検索で確認", sources=[dict(url="https://example.org/")])
        unit = dict(start=0, end=1, surface="稲", reading="イナ", target=True,
                    web_evidence=evidence, review=["uncertain_reading"])
        row = dict(number=1, text="稲", status="draft", units=[unit])
        doc = dict(state="bulk", sentences=[row])
        refresh = dictionary_reading_annotations(fixed_sudachi_dictionary())
        refresh(doc)
        self.assertNotIn("dictionary", row)
        unit["review"] = []
        self.assertTrue(refresh(doc))
        badge, = row["dictionary"]
        self.assertEqual(badge["reading_addition"]["origin"], "assigned")
        self.assertEqual(badge["decision"]["proposal"]["reading"], "イナ")
        self.assertEqual(unit["web_evidence"], evidence)
        self.assertNotIn("dictionary_mismatch", unit)
        self.assertFalse(refresh(doc))

    def test_automatic_reading_additions_exclude_inflections_even_with_a_homograph(self):
        text, surface, reading = "難しい熟語を何個も並べて、言葉遊びのように歌詞を聴く。", "並べて", "ナラベテ"
        start = text.index(surface)
        span = [start, start + len(surface)]
        proposal = dict(lemma=surface, reading=reading, pos=["副詞", "*", "*", "*", "*", "*"])
        badge = dict(kind="candidate", span=span, surface=surface, reading=reading,
                     reading_addition=dict(confirmation_required=True), decision=dict(proposal=proposal))
        unit = dict(start=span[0], end=span[1], surface=surface, reading=reading, target=True)
        row = dict(number=16192, text=text, status="draft", units=[unit], dictionary=[badge])
        doc = dict(state="bulk", sentences=[row])
        dictionary = annotation_dictionary()
        refresh = dictionary_reading_annotations(dictionary)
        self.assertTrue(refresh(doc))
        self.assertNotIn("dictionary", row)
        self.assertEqual(unit["reading"], reading)
        self.assertFalse(refresh(doc))

        self.assertIn("ナベテ", [entry.reading_form() for entry in dictionary.lookup(surface)])
        unit["reading"] = "ナナベテ"
        self.assertTrue(refresh(doc))
        self.assertEqual(row["dictionary"][0]["reading"], "ナナベテ")

        unit["reading"] = reading
        row["dictionary"] = [badge]
        doc["state"] = "completed"
        docs = {1: doc}
        enabled = {candidate_vote_key(badge): proposal}
        self.assertEqual(register_proposals(docs, {1}, proposal_occurrences(docs), set(), {},
                                            dictionary, enabled), ([], []))
        self.assertNotIn("dictionary", row)

    def test_known_name_can_propose_an_attested_surname_with_a_new_reading(self):
        surname = dict(start=0, end=2, surface="三橋", reading="ミハシ", target=True)
        given = dict(start=2, end=4, surface="美穂", reading="ミホ", target=True)
        name = dict(span=[0, 4], parts=[[0, 2, "ミハシ"], [2, 4, "ミホ"]])
        row = dict(number=1, text="三橋美穂さん。", status="draft", units=[surname, given])
        doc = dict(state="bulk", sentences=[row])
        dictionary = fixed_sudachi_dictionary()
        refresh = dictionary_reading_annotations(dictionary)
        self.assertFalse(refresh(doc))

        row["known_names"] = [name]
        surname["reading"] = "ミツハシ"
        self.assertFalse(refresh(doc))
        surname["reading"] = "ミハシ"
        self.assertTrue(refresh(doc))
        self.assertFalse(refresh(doc))
        badge, = row["dictionary"]
        proposal = badge["decision"]["proposal"]
        self.assertEqual(proposal, dict(lemma="三橋", reading="ミハシ",
                                        pos=["名詞", "固有名詞", "人名", "姓", "*", "*"]))
        self.assertIn("三橋美穂", badge["decision"]["reason"])
        self.assertEqual({entry["reading"] for entry in badge["reading_addition"]["existing"]}, {"ミツハシ"})

        docs = {1: doc}
        evidence = proposal_occurrences(docs)
        enabled = {candidate_vote_key(badge): proposal}
        self.assertEqual(register_proposals(docs, set(), evidence, set(), {}, dictionary, enabled), ([], []))
        doc["state"] = "completed"
        forms, deferred = register_proposals(docs, {1}, evidence, set(), {}, dictionary, enabled)
        self.assertFalse(deferred)
        form, = forms
        self.assertEqual((form["surface"], form["reading"], form["sudachi"]["pos"]),
                         ("三橋", "ミハシ", proposal["pos"]))

    def test_given_and_standalone_names_use_existing_person_entries(self):
        refresh = dictionary_reading_annotations(fixed_sudachi_dictionary())
        for text, parts, expected in [
            ("平野歩夢", [[0, 2, "ヒラノ"], [2, 4, "アユム"]], "名"),
            ("山里", [[0, 2, "ヤマサト"]], "姓"),
            ("朋", [[0, 1, "トモ"]], "名"),
        ]:
            units = [dict(start=a, end=b, surface=text[a:b], reading=k, target=True) for a, b, k in parts]
            row = dict(text=text, status="draft", units=units, known_names=[dict(span=[0, len(text)], parts=parts)])
            doc = dict(state="bulk", sentences=[row])
            self.assertTrue(refresh(doc))
            self.assertFalse(refresh(doc))
            badge, = row["dictionary"]
            self.assertEqual(badge["reading"], parts[-1][2])
            self.assertEqual(badge["decision"]["proposal"]["pos"][3], expected)
            self.assertEqual(badge["reading_addition"]["origin"], "assigned")

    def test_unwritten_no_in_a_verified_name_is_not_a_dictionary_reading(self):
        text = "早天羅比売神"
        parts = [(0, 3, "サデラノ"), (3, 5, "ヒメノ"), (5, 6, "カミ")]
        row = dict(number=46563, text=text, status="draft", units=[
            dict(span=[a, b], surface=text[a:b], reading=kana, method="verified_name", linking_no=b < len(text))
            for a, b, kana in parts])
        rows = dict(rows=[row])
        docs = dict(documents=[dict(text=text, sentences=[dict(number=46563, start=0, end=len(text))])])
        repair = dict(number=46563, text=text, status="cleared",
                      initial_units=[[0, 1, "早"], [1, 3, "天羅"], [3, 5, "比売"], [5, 6, "神"]])
        self.assertEqual(candidate_groups(rows, rows, dict(rows=[repair]), docs), {})

        row["units"] = [dict(start=a, end=b, surface=text[a:b], reading=kana, target=True, linking_no=b < len(text))
                        for a, b, kana in parts]
        self.assertFalse(dictionary_reading_annotations(fixed_sudachi_dictionary())(
            dict(state="bulk", sentences=[row])))
        self.assertNotIn("dictionary", row)

    def test_post_review_pass_uses_current_readings_from_completed_documents(self):
        def sentence(number, surface, reading, alternate, status="draft"):
            return dict(number=number, text=surface, status=status, units=[
                dict(start=0, end=len(surface), surface=surface, reading=reading, target=True,
                     choices=[dict(reading=reading), dict(reading=alternate)])])

        documents = [
            dict(number=1, revision="approved", state="completed", sentences=[
                sentence(1, "手続き", "テツヅキ", "テツズキ"),
                sentence(2, "社名", "ヤシロナ", "シャメイ"),
                sentence(3, "地名", "チメ", "チメイ", "skip_human"),
                dict(number=6, text="比売神", status="draft", units=[
                    dict(start=0, end=2, surface="比売", reading="ヒメノ", target=True, linking_no=True),
                    dict(start=2, end=3, surface="神", reading="カミ", target=True),
                ]),
            ]),
            dict(number=2, revision="draft", state="bulk", sentences=[
                sentence(4, "手続き", "テツズキ", "テツヅキ"),
            ]),
            dict(number=3, revision="skipped", state="completed", skipped=True, sentences=[
                sentence(5, "地名", "チメ", "チメイ"),
            ]),
        ]
        known = {"手続き": ("テツヅキ",), "社名": ("シャメイ",), "地名": ("チメイ",), "比売": ("ヒメ", "ビメ")}
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "documents").mkdir()
            index = [{key: doc[key] for key in ("number", "revision", "state")} for doc in documents]
            (root / "index.json").write_text(json.dumps({"documents": index}))
            for doc in documents:
                (root / "documents" / f'{doc["number"]}.json').write_text(json.dumps(doc))
            groups, rows = completed_reading_groups(root, known.get)

        self.assertEqual(list(rows), [1, 2, 6])
        self.assertEqual(groups, {
            ("社名", "ヤシロナ"): [dict(number=2, span=(0, 2), document=1, revision="approved")],
        })

    def test_final_boundary_and_resolved_reading_are_evidence(self):
        def unit(start, end, surface, reading, review=()):
            return dict(span=[start, end], surface=surface, reading=reading, method="api", review=review)

        text = "火振勝光"
        rows = [dict(number=1, status="draft", text=text, units=[
            unit(0, 2, "火振", "ヒブリ"),
            unit(2, 3, "勝", "ショウ"),
            unit(3, 4, "光", "ヒカリ"),
        ])]
        reviewed = [dict(rows[0], units=[
            unit(0, 2, "火振", "ヒブリ"),
            unit(2, 3, "勝", "マサル"),
            unit(3, 4, "光", "コウ", ["uncertain_reading"]),
        ])]
        repairs = [dict(number=1, status="cleared", text=text, initial_units=[
            [0, 1, "火"], [1, 2, "振"], [2, 3, "勝"], [3, 4, "光"],
        ])]
        documents = dict(documents=[dict(text=text, sentences=[dict(number=1, start=0, end=len(text))])])
        groups = candidate_groups(dict(rows=rows), dict(rows=reviewed), dict(rows=repairs), documents)
        self.assertEqual(list(groups), [("火振", "ヒブリ"), ("勝", "マサル")])
        self.assertTrue(groups["火振", "ヒブリ"][0]["boundary_change"])
        self.assertTrue(groups["勝", "マサル"][0]["reading_change"])

    def test_resolved_response_format_error_is_not_a_dictionary_candidate(self):
        surface = "アッという間"
        row = dict(number=1, status="draft", text=surface, units=[
            dict(span=[0, len(surface)], surface=surface, reading="アットイウマ", method="api", review=[]),
        ])
        drafts = dict(rows=[dict(row, units=[dict(row["units"][0], reading=None, review=["invalid_reading"])])])
        documents = dict(documents=[dict(text=surface, sentences=[dict(number=1, start=0, end=len(surface))])])
        self.assertEqual(candidate_groups(drafts, dict(rows=[row]), dict(rows=[]), documents), {})

    def test_cleared_join_can_be_a_candidate_outside_pending_source_confirmation(self):
        text = "千葉学園のインターシップ。"
        initial = [[0, 2, "千葉"], [2, 4, "学園"], [4, 5, "の"],
                   [5, 9, "インター"], [9, 12, "シップ"], [12, 13, "。"]]
        joined = [[0, 4, "千葉学園"], [4, 5, "の"], [5, 12, "インターシップ"], [12, 13, "。"]]
        rows = dict(rows=[dict(number=1, status="draft", text=text, units=[
            dict(span=[0, 4], surface="千葉学園", reading="チバガクエン", method="api", review=[]),
            dict(span=[5, 12], surface="インターシップ", reading="インターシップ", method="visible_kana", review=[]),
        ])])
        repair = dict(number=1, status="review", reason="source_confirmation_pending", text=text,
                      initial_units=initial, units=joined, rounds=[dict(rescreen="OK")],
                      source_confirmation=dict(before="インターシップ"), source_recheck=dict(status="unconfirmed"))
        docs = dict(documents=[dict(text=text, sentences=[dict(number=1, start=0, end=len(text))])])
        groups = candidate_groups(rows, rows, dict(rows=[repair]), docs)
        self.assertEqual(list(groups), [("千葉学園", "チバガクエン")])
        self.assertTrue(groups["千葉学園", "チバガクエン"][0]["boundary_change"])
        for update in (
            dict(rounds=[dict(rescreen="REVIEW: 千葉学園")]),
            dict(rounds=[dict(rescreen="OK", policy_overrides=[dict(span=[0, 4])])]),
            dict(source_confirmation={}),
            dict(source_recheck=dict(status="skip")),
        ):
            with self.subTest(update=update):
                self.assertEqual(candidate_groups(rows, rows, dict(rows=[dict(repair, **update)]), docs), {})

    def test_contextual_formula_one_can_be_proposed_without_a_boundary_edit(self):
        texts = ["Ｆ１日本グランプリを見た。", "F1キーを押した。"]
        rows = [dict(number=i, status="draft", text=text, units=[
            dict(span=[0, 2], surface=text[:2], reading="エフワン", method="api"),
        ]) for i, text in enumerate(texts, 1)]
        documents = dict(documents=[
            dict(text=text, sentences=[dict(number=i, start=0, end=len(text))])
            for i, text in enumerate(texts, 1)
        ])
        groups = candidate_groups(dict(rows=rows), dict(rows=rows), dict(rows=[]), documents)
        self.assertEqual(groups, {
            ("Ｆ１", "エフワン"): [dict(number=1, span=(0, 2), document=1,
                                       boundary_change=False, reading_change=False)],
        })

    @patch("yomi_dictionary_candidates.classify", side_effect=AssertionError("Explicit glosses need no classifier"))
    def test_explicit_source_reading_adds_a_dictionary_candidate_without_boundary_change(self, classify):
        sentence = "新開の路地裏にある。"
        text = "「新開（しんがい）地区」を歩く。" + sentence
        row = dict(number=1, text=sentence, status="draft", units=[
            dict(span=[0, 2], surface="新開", reading="シンガイ", method="api", review=[]),
        ])
        rows = dict(rows=[row])
        document = dict(text=text, sentences=[dict(number=1, start=len(text)-len(sentence), end=len(text))])
        report = run(rows, rows, dict(rows=[]), dict(documents=[document]))
        candidate, = report["candidates"].values()
        self.assertEqual(candidate["status"], "proposed")
        self.assertEqual(candidate["answer"]["reading"], "シンガイ")
        self.assertFalse(candidate["evidence"][0]["boundary_change"])
        self.assertEqual(candidate["reading_addition"]["source"], "新開（しんがい）")
        self.assertEqual({(entry["reading"], tuple(entry["pos"][:4]))
                          for entry in candidate["reading_addition"]["existing"]}, {
            ("シンカイ", ("名詞", "固有名詞", "人名", "姓")),
            ("シンカイ", ("名詞", "普通名詞", "一般", "*")),
        })
        self.assertFalse(report["calls"])
        classify.assert_not_called()

        for prefix in ("「大新開（しんがい）地区」。", "「新開（しんがい）地区」と「新開（しんかい）地区」。"):
            document.update(text=prefix+sentence, sentences=[dict(number=1, start=len(prefix), end=len(prefix+sentence))])
            self.assertFalse(run(rows, rows, dict(rows=[]), dict(documents=[document]))["candidates"])

    @patch("yomi_dictionary_candidates.APIQueryCache")
    @patch("yomi_dictionary_candidates.classify")
    def test_known_verb_endings_are_filtered_only_when_the_reading_matches(self, classify, _):
        rows, repairs, documents = [], [], []
        examples = (
            ("見つけ", "て", "ミツケテ"),
            ("作っ", "たり", "ツクッタリ"),
            ("作っ", "たり", "ヅクッタリ"),
            ("作っ", "たり、1本を読む", "ツクッタリイッポンヲヨム"),
        )
        for number, (stem, ending, reading) in enumerate(examples, 1):
            surface = stem + ending
            text = "これを" + surface + "。"
            start, cut, end = 3, 3 + len(stem), 3 + len(surface)
            rows.append(dict(number=number, text=text, status="draft", units=[
                dict(span=(start, end), surface=surface, reading=reading, method="api"),
            ]))
            repairs.append(dict(number=number, text=text, status="cleared", initial_units=[
                (0, start, "これを"), (start, cut, stem), (cut, end, ending), (end, end + 1, "。"),
            ]))
            documents.append(dict(text=text, sentences=[dict(number=number, start=0, end=len(text))]))

        answer = dict(pos=None, lemma=None, reading=None, reason="No entry proposed.")
        classify.side_effect = lambda batch, _: ({key: answer for key in batch}, {})
        report = run(dict(rows=rows), dict(rows=rows), dict(rows=repairs), dict(documents=documents))
        self.assertEqual([item["status"] for item in report["candidates"].values()],
                         ["existing_inflection", "existing_inflection", "skip", "skip"])
        classify.assert_called_once()
        self.assertEqual([item["proposed_reading"] for item in classify.call_args.args[0].values()],
                         ["ヅクッタリ", "ツクッタリイッポンヲヨム"])

    @patch("yomi_dictionary_candidates.APIQueryCache")
    @patch("yomi_dictionary_candidates.classify")
    def test_standalone_verb_analysis_recovers_from_a_token_crossing_the_span(self, classify, _):
        text = '馬術スペシャルアンバサダーにして櫻坂キャプテンの最新"人馬一体"を観られてよかたー。'
        surface = "観られて"
        start = text.index(surface)
        span = (start, start + len(surface))
        tokenize = sudachi_b(reviewed=True)
        self.assertNotIn(span, regular_verb_readings(text, tokenize))
        evidence = [dict(number=1, span=span, document=1, boundary_change=True)]
        groups = {(surface, reading): evidence for reading in ("ミラレテ", "カンラレテ")}
        answer = dict(pos=None, lemma=None, reading=None, reason="No entry proposed.")
        classify.side_effect = lambda batch, _: ({key: answer for key in batch}, {})
        report = classify_groups(groups, {1: dict(text=text)}, lambda _: [], tokenize=tokenize)
        self.assertEqual([item["status"] for item in report["candidates"].values()],
                         ["existing_inflection", "skip"])
        self.assertEqual([item["proposed_reading"] for item in classify.call_args.args[0].values()],
                         ["カンラレテ"])

    @patch("yomi_dictionary_candidates.APIQueryCache")
    @patch("yomi_dictionary_candidates.chat_query")
    def test_linked_noun_preserves_the_reviewed_pair_in_every_badge(self, query, _):
        rows, repairs, sentences = [], [], []
        text = ""
        for i in range(1, 8):
            sentence = "スペースポート（宙港）。" if i == 1 else "宙港に着いた。"
            start = sentence.index("宙港")
            rows.append(dict(number=i, text=sentence, status="draft", units=[
                dict(span=(start, start + 2), surface="宙港", reading="チュウコウ", method="api")]))
            repairs.append(dict(number=i, text=sentence, status="cleared",
                                initial_units=[(start, start + 1, "宙"), (start + 1, start + 2, "港")]))
            sentences.append(dict(number=i, start=len(text), end=len(text) + len(sentence)))
            text += sentence
        document = dict(number=1, text=text, sentences=sentences)
        reviewed = dict(rows=rows, repeated_expressions={"1": ["宙港"]})
        groups = candidate_groups(dict(rows=rows), reviewed, dict(rows=repairs), dict(documents=[document]))

        def reply(cache, body, parse, *, validation_retries):
            self.assertEqual(validation_retries, 0)
            payload = json.loads(body["messages"][-1]["content"])
            item, = payload.values()
            self.assertEqual((item["surface"], item["proposed_reading"], item["occurrences"]), ("宙港", "チュウコウ", 7))
            self.assertIn("スペースポート（⟦宙港⟧）", item["examples"][0]["sentence"])
            answer = dict(register=True, pos="普通名詞", reason="Reusable term.")
            if lemma:
                answer.update(lemma=lemma, reading="スペースポート")
            message = dict(content=json.dumps({"1": answer}))
            return parse(dict(choices=[dict(finish_reason="stop", message=message)], usage={})), False

        query.side_effect = reply
        tokenize = fixed_sudachi_dictionary().create().tokenize
        for lemma in (None, "宙港", "宇宙港"):
            with self.subTest(lemma=lemma):
                query.reset_mock()
                report = classify_groups(groups, {r["number"]: r for r in rows}, lambda _: [], tokenize=tokenize)
                query.assert_called_once()
                candidate, = report["candidates"].values()
                self.assertTrue(all(item["linked"] for item in candidate["evidence"]))
                self.assertEqual(candidate["status"], "proposed")
                self.assertEqual((candidate["surface"], candidate["reading"]), ("宙港", "チュウコウ"))
                self.assertEqual((candidate["answer"]["lemma"], candidate["answer"]["reading"]), ("宙港", "チュウコウ"))
                if lemma:  # A saved receipt may predate the classifier fix.
                    candidate["answer"].update(lemma=lemma, reading="スペースポート")
                badges = registration_proposals(report)
                self.assertEqual(set(badges), set(range(1, 8)))
                for proposals in badges.values():
                    badge, = proposals.values()
                    proposal = badge["decision"]["proposal"]
                    self.assertEqual((proposal["lemma"], proposal["reading"]), ("宙港", "チュウコウ"))

    @patch("yomi_dictionary_candidates.APIQueryCache")
    @patch("yomi_dictionary_candidates.classify")
    def test_predicate_lemmas_must_generate_the_observed_spelling_and_reading(self, classify, _):
        tokenize = fixed_sudachi_dictionary().create().tokenize
        for surface, reading, pos, lemma, kana, valid in (
            ("取り戻さ", "トリモドサ", "五段動詞", "取り戻す", "トリモドス", True),
            ("立て替え", "タテカエ", "一段動詞", "立て替える", "タテカエル", True),
            ("手っ取り早く", "テットリバヤク", "形容詞", "手っ取り早い", "テットリバヤイ", True),
            ("取り戻さ", "トリモドサ", "五段動詞", "取戻す", "トリモドス", False),
            ("立て替え", "タテカエ", "一段動詞", "立て替える", "タチカエル", False),
            ("手っ取り早く", "テットリバヤク", "形容詞", "手っ取り早い", "テットリハヤイ", False),
        ):
            with self.subTest(surface=surface, lemma=lemma, kana=kana):
                groups = {(surface, reading): [dict(number=1, document=1, span=(0, len(surface)))]}
                classify.return_value = {"1": dict(pos=pos, lemma=lemma, reading=kana, reason="Inflection.")}, {}
                report = classify_groups(groups, {1: dict(text=surface)}, lambda _: [], tokenize=tokenize)
                candidate, = report["candidates"].values()
                self.assertEqual(candidate["status"] == "proposed", valid)
                if valid:
                    self.assertEqual((candidate["answer"]["lemma"], candidate["answer"]["reading"]), (lemma, kana))

    @patch("yomi_dictionary_candidates.APIQueryCache")
    @patch("yomi_dictionary_candidates.classify")
    def test_repeated_suffix_is_classified_once_per_document_in_separate_requests(self, classify, _):
        texts = ["専門店ならではの技。", "この地ならでは。", "専門店ならではの技。", "尾道ならではの風景。"]
        rows = {i: dict(text=text) for i, text in enumerate(texts, 1)}
        occurrences = [dict(number=i, document=1 if i < 4 else 2,
                            span=(text.index("ならでは"), text.index("ならでは") + 4))
                       for i, text in enumerate(texts, 1)]
        answer = dict(pos="接尾辞", suffix_type="形状詞的", lemma="ならでは",
                      reading="ナラデハ", reason="Reusable suffix.")
        classify.side_effect = lambda batch, _: ({key: answer for key in batch}, {})
        report = classify_groups({("ならでは", "ナラデハ"): occurrences}, rows, lambda _: [])
        self.assertEqual(list(report["candidates"]), ["1", "2"])
        self.assertEqual(report["candidates"]["1"]["evidence"], occurrences[:3])
        self.assertEqual(report["candidates"]["2"]["evidence"], occurrences[3:])
        self.assertEqual(report["candidates"]["1"]["status"], "proposed")
        self.assertEqual(report["candidates"]["1"]["sudachi_pos"], ("接尾辞", "形状詞的", "*", "*", "*", "*"))
        self.assertEqual([list(call.args[0]) for call in classify.call_args_list], [["1"], ["2"]])
        proposal = classify.call_args_list[0].args[0]["1"]
        self.assertEqual((proposal["occurrences"], proposal["documents"]), (3, 1))
        self.assertEqual([example["number"] for example in proposal["examples"]], [1, 2])

    @patch("yomi_dictionary_candidates.APIQueryCache")
    @patch("yomi_dictionary_candidates.classify")
    def test_alphanumeric_join_decisions_apply_to_each_occurrence(self, classify, _):
        text = "145Nです。"
        parts = [(0, 3, "145"), (3, 4, "N")]
        rows = [dict(number=n, status="draft", text=text, units=[
            dict(span=[0, 4], surface="145N", method="api", number="1", reading="ヒャクヨンジュウゴエヌ"),
            dict(span=[4, 6], surface="です", method="visible_kana", reading="デス"),
            dict(span=[6, 7], surface="。", method="no_reading_target", reading=None),
        ], ruby=[dict(span=[0, 4], reading="ヒャクヨンジュウゴエヌ")]) for n in range(1, 4)]
        repairs = [dict(number=n, status="cleared", text=text, initial_units=parts + [(4, 6, "です"), (6, 7, "。")])
                   for n in range(1, 4)]
        documents = dict(documents=[
            dict(text=text, sentences=[dict(number=n, start=0, end=len(text))]) for n in range(1, 4)
        ])
        report = dict(rows=rows)
        groups = candidate_groups(report, report, dict(rows=repairs), documents)
        answers = {
            "1": dict(pos="restore_split", lemma=None, reading=None, reason="Ordinary identifier."),
            "2": dict(pos=None, lemma=None, reading=None, reason="Valid join without a reusable entry."),
            "3": dict(pos="review_join", lemma=None, reading=None, reason="Unclear boundary."),
        }
        classify.side_effect = lambda batch, _: ({key: answers[key] for key in batch}, {})
        decisions = classify_groups(groups, {r["number"]: r for r in rows}, lambda _: [])
        self.assertEqual([len(next(iter(call.args[0].values()))["examples"])
                          for call in classify.call_args_list], [1, 1, 1])
        apply_dictionary_join_decisions(report, decisions)
        self.assertEqual([(u["surface"], u["reading"]) for u in rows[0]["units"]],
                         [("145", None), ("N", "エヌ"), ("です", "デス"), ("。", None)])
        self.assertNotIn("number", rows[0]["units"][0])
        self.assertEqual(rows[0]["ruby"], [dict(span=(3, 4), reading="エヌ")])
        self.assertEqual(rows[1]["units"][0]["surface"], "145N")
        self.assertEqual(rows[2]["units"][0]["review"], ["alphanumeric_join_review"])
        self.assertEqual(decisions["split_reading_calls"], [])

    @patch("yomi_dictionary_candidates.classify")
    def test_skip_recovery_restores_a_model_code_with_a_tentative_boundary(self, classify):
        text = "ニチバン１４５Ｎです。"
        initial = [(0, 4, "ニチバン"), (4, 7, "１４５"), (7, 8, "Ｎ"),
                   (8, 10, "です"), (10, 11, "。")]
        joined = [initial[0], (4, 8, "１４５Ｎ"), *initial[3:]]
        row = dict(number=1, status="draft", text=text, units=[
            dict(span=(a, b), surface=s, reading=r, method=m)
            for (a, b, s), r, m in zip(
                joined, ["ニチバン", "イチヨンゴエヌ", "デス", None],
                ["visible_kana", "api", "visible_kana", "no_reading_target"], strict=True
            )
        ], ruby=[dict(span=(4, 8), reading="イチヨンゴエヌ")],
            tentative_boundary=dict(spans=[[4, 8]], units=joined))
        reviewed = dict(rows=[row])
        correction = dict(rows=[dict(number=1, status="review", text=text, initial_units=initial)])
        documents = dict(documents=[dict(text=text, sentences=[dict(number=1, start=0, end=len(text))])])
        result = run(reviewed, reviewed, correction, documents, joins_only=True)
        apply_dictionary_join_decisions(reviewed, result)
        classify.assert_not_called()
        self.assertEqual(result["split_reading_calls"], [])
        self.assertEqual([(u["surface"], u["reading"]) for u in row["units"][1:3]],
                         [("１４５", None), ("Ｎ", "エヌ")])
        self.assertEqual(row["ruby"], [dict(span=(7, 8), reading="エヌ")])
        self.assertEqual(row["tentative_boundary"], dict(spans=[[4, 8]], units=initial))

    def test_sudachi_pos_mapping(self):
        self.assertEqual(sudachi_pos(dict(pos="接続詞", reading="マタハ")), ("接続詞", "*", "*", "*", "*", "*"))
        self.assertEqual(sudachi_pos(dict(pos="副詞", reading="ナントカ")),
                         ("副詞", "*", "*", "*", "*", "*"))
        self.assertEqual(sudachi_pos(dict(pos="間投詞", reading="アレッ")),
                         ("感動詞", "一般", "*", "*", "*", "*"))
        self.assertEqual(sudachi_pos(dict(pos="接頭辞", reading="チョウ")),
                         ("接頭辞", "*", "*", "*", "*", "*"))
        self.assertIsNone(sudachi_pos(dict(pos="接尾辞", suffix_type=None, reading="ナラデハ")))
        self.assertEqual(sudachi_pos(dict(pos="接尾辞", suffix_type="副詞的", reading="ガテラ")),
                         ("接尾辞", "名詞的", "副詞可能", "*", "*", "*"))
        self.assertEqual(sudachi_pos(dict(pos="一段動詞", reading="ケラレル")),
                         ("動詞", "一般", "*", "*", "下一段-ラ行", "終止形-一般"))
        self.assertIsNone(sudachi_pos(dict(pos="一段動詞", reading="ケラル")))


if __name__ == "__main__":
    unittest.main()

import json
from importlib.metadata import version
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from sudachipy import Dictionary, SplitMode

from apply_yomi_review_issue import (apply, candidate_vote_key, preflight_registrations, proposal_occurrences, register_proposals,
                                    store_registrations, update_public_dictionary_history, write_bundle)
from run_yomi_dictionary_worker import check_job, finalize_badges
from yomi_api_cache import json_bytes
from yomi_dictionary_preflight import check_registrations, compare_group
from yomi_dictionary_registration import (HISTORY_ISSUE, TEMPLATES, apply_reviewed_splits, dictionary_history,
                                          proposal_key, template_rows)
from yomi_lexicon import REVIEWED, annotation_dictionary


class DictionaryRegistrationTest(unittest.TestCase):
    def test_history_read_snapshot_leaves_new_versions_and_ok_notices_unacknowledged(self):
        index = dict(documents=[],
                     dictionary_history=[dict(id="registered", revision="1"),
                                         dict(id="changed", revision="2")],
                     dictionary_pending=[dict(submission="waiting")],
                     dictionary_notices_read=["old-ok"])
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            path = root / "index.json"
            path.write_bytes(json_bytes(index))
            issue = dict(format=HISTORY_ISSUE, submission=str(uuid4()), dictionary_actions=[],
                         dictionary_history_read=["registered:1", "changed:1", "pending:waiting"])
            state = {}
            result, docs = apply(root, issue, {}, state)
            self.assertEqual(docs, {})
            self.assertEqual(result["dictionary_history_read"], ["pending:waiting", "registered:1"])
            self.assertEqual(result["dictionary_notices_read"], ["old-ok"])
            self.assertEqual(result["submission_receipts"][issue["submission"]]["status"], "applied")
            path.write_bytes(json_bytes(result))
            issue.update(submission=str(uuid4()), dictionary_history_read=["changed:2"])
            result, _ = apply(root, issue, {}, state)
            self.assertEqual(result["dictionary_history_read"], ["changed:2", "pending:waiting", "registered:1"])

    def test_history_issues_acknowledge_only_prepared_notice_versions(self):
        pos = ["名詞", "普通名詞", "一般", "*", "*", "*"]
        held = dict(id="held", revision="rev1", disabled=True, events=[dict(action="rejected")])
        decline = dict(submission=str(uuid4()), surface="見送り", reading="ミオクリ")
        decline_key = json_bytes([decline[k] for k in ("submission", "surface", "reading")]).decode()
        rows = [dict(surface="試験語", reading="シケンゴ", sudachi=dict(pos=pos))]
        entry, = dictionary_history(rows)
        action = dict(id=entry["id"], revision=entry["revision"], disabled=True)
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            lexicon = root / "reviewed.json"
            lexicon.write_bytes(json_bytes(rows))
            index_path = root / "index.json"
            original = dict(documents=[], dictionary_history=[held], dictionary_declines=[decline])
            index_path.write_bytes(json_bytes(original))
            state = {}
            issue = dict(format=HISTORY_ISSUE, submission=str(uuid4()), dictionary_actions=[],
                         dictionary_notices_read=["held:rev1", decline_key])
            index, documents = apply(root, issue, {}, state, lexicon=lexicon)
            self.assertEqual(documents, {})
            self.assertEqual(set(index["dictionary_notices_read"]), {"held:rev1", decline_key})
            self.assertEqual(index["dictionary_declines"], [decline])
            self.assertEqual(index["submission_receipts"][issue["submission"]]["status"], "applied")
            self.assertIsNone(apply(root, issue, {}, state, lexicon=lexicon))
            held["revision"] = "rev2"
            index_path.write_bytes(json_bytes({**original, "dictionary_notices_read": [decline_key]}))
            issue.update(submission=str(uuid4()), dictionary_actions=[action])
            index, _ = apply(root, issue, {}, state, lexicon=lexicon)
            self.assertEqual(index["dictionary_notices_read"], [decline_key])
            self.assertEqual(state["submissions"][issue["submission"]]["dictionary_changes"], [action])
            issue.update(submission=str(uuid4()), dictionary_actions=[], dictionary_notices_read=[])
            with self.assertRaises(ValueError):
                apply(root, issue, {}, state, lexicon=lexicon)

    def test_background_rejection_preserves_approval_and_reports_both_failures(self):
        surface, reading = "または", "マタハ"
        pos = ["接続詞", "*", "*", "*", "*", "*"]
        proposal = dict(lemma=surface, reading=reading, pos=pos)
        key = proposal_key(proposal)
        badge = dict(kind="candidate", surface=surface, reading=reading, span=[0, 3],
                     decision=dict(label="接続詞", reason="選択を示す。", proposal=proposal))
        unit = dict(surface=surface, reading=reading, start=0, end=3, target=False)
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "documents").mkdir()
            lexicon = root / "reviewed.json"
            lexicon.write_text("[]", encoding="utf-8")
            (root / "index.json").write_bytes(json_bytes(dict(documents=[dict(number=1, revision="r", state="bulk")])))
            (root / "documents/1.json").write_bytes(json_bytes(dict(number=1, state="bulk", revision="r",
                sentences=[dict(number=3, status="draft", text=surface, units=[unit], dictionary=[badge]),
                           dict(number=4, status="draft", text="マタシテモ", units=[
                               dict(surface="マタシテモ", reading="マタシテモ", start=0, end=5, target=False)])])))
            submission = str(uuid4())
            issue = dict(format="ja-yomi-review-issue-v1", submission=submission, revisions={"1": "r"},
                         operations=[dict(op="approve_bulk", doc=1)],
                         dictionary_review={"disabled": [], "enabled": {key: proposal}})
            state = {}
            index, docs = apply(root, issue, {}, state, lexicon=lexicon, defer_dictionary=True)
            self.assertEqual(index["documents"][0]["state"], "completed")
            self.assertEqual(docs[1]["sentences"][0]["dictionary"][0]["pending_registration"], submission)
            self.assertEqual(lexicon.read_text(), "[]")
            # A detail approval can retain a boundary-review row in the completed document.
            docs[1]["sentences"][1]["status"] = "boundary_review"
            (root / "documents/1.json").write_bytes(json_bytes(docs[1]))
            receipt = state["submissions"][submission]
            job = dict(event=dict(submission=submission, date="2026-12-09T00:00:00+00:00", issue=42),
                       rows=receipt["dictionary_entries"], origins=receipt["dictionary_origins"],
                       requests=[[1, 4, 0, 5, "マタシテモ", "マタシテモ"]])
            decision = dict(pos=None, lemma=None, reading=None, reason="品詞を特定できません。")

            def check(source, rows, origins, corpus):
                return check_registrations(source, rows, origins, corpus, review=lambda cases: {
                    key: dict(verdict="REJECT", reason="比較による却下。") for key in cases})

            with (patch("apply_yomi_review_issue.classify_dictionary_candidates", return_value=({"1": decision}, {})),
                  patch("run_yomi_dictionary_worker.preflight_registrations",
                        side_effect=lambda *args: preflight_registrations(*args, check=check))):
                accepted, rejected, declines, badges = check_job(root, index, lexicon, job)
            self.assertFalse(accepted)
            self.assertEqual(len(rejected), 1)
            self.assertEqual([entry["reason"] for entry in declines], [decision["reason"]])
            final = finalize_badges(root, index, job, badges, lexicon)
            self.assertEqual(final[1]["state"], "completed")
            self.assertEqual(final[1]["sentences"][0]["units"], [unit])
            self.assertNotIn("dictionary", final[1]["sentences"][0])
            update_public_dictionary_history(root, index, final, lexicon)
            self.assertEqual(index["dictionary_history"][0]["events"][0]["action"], "rejected")
            self.assertTrue(index["dictionary_history"][0]["disabled"])

    def test_bulk_registration_defers_only_candidates_that_overlap_detailed_review(self):
        pos = ["副詞", "*", "*", "*", "*", "*"]
        def candidate(surface, reading, start):
            span = [start, start + len(surface)]
            proposal = dict(lemma=surface, reading=reading, pos=pos)
            badge = dict(kind="candidate", surface=surface, reading=reading, span=span,
                         decision=dict(label="副詞", reason="定着した副詞。", proposal=proposal))
            return dict(start=span[0], end=span[1], surface=surface, reading=reading), badge

        unrelated_unit, unrelated = candidate("ぴたりと", "ピタリト", 0)
        pending_unit, pending = candidate("ぴくりと", "ピクリト", 4)
        row = dict(number=8, status="draft", units=[unrelated_unit, pending_unit],
                   dictionary=[unrelated, pending], detail=[dict(span=[4, 8])])
        docs = {1: dict(state="detail", sentences=[row])}
        enabled = {candidate_vote_key(b): b["decision"]["proposal"] for b in row["dictionary"]}
        def compile_rows(proposal, pos, dictionary, templates):
            return [proposal]
        with patch("apply_yomi_review_issue.registration_rows", side_effect=compile_rows):
            added, deferred = register_proposals(docs, {1}, proposal_occurrences(docs), set(), {}, None, enabled)
            self.assertEqual([entry["lemma"] for entry in added], ["ぴたりと"])
            self.assertEqual(deferred, [candidate_vote_key(pending)])
            self.assertEqual(row["dictionary"][0]["kind"], "registered")
            self.assertEqual(row["dictionary"][1]["approved_proposal"], pending["decision"]["proposal"])

            row.pop("detail")
            docs[1]["state"] = "completed"
            added, deferred = register_proposals(docs, {1}, proposal_occurrences(docs), set(), {}, None,
                                                 dictionary_review=False)
            self.assertEqual([entry["lemma"] for entry in added], ["ぴくりと"])
            self.assertFalse(deferred)
            self.assertNotIn("approved_proposal", row["dictionary"][1])
            self.assertEqual(row["dictionary"][1]["kind"], "registered")

    def test_unchanged_sudachi_analysis_does_not_request_a_review(self):
        before, after = Mock(), Mock()
        tokens = [("本", "ホン"), ("または", "マタハ"), ("冊子を選ぶ。", "サッシヲエラブ。")]
        for tokenizer, middle_reading in ((before, "マタハ"), (after, "マタワ")):
            tokenizer.tokenize.return_value = [Mock(**{"surface.return_value": surface, "reading_form.return_value":
                                                      middle_reading if surface == "または" else reading})
                                               for surface, reading in tokens]
        review = Mock()
        corpus = [dict(document=1, sentence=1, text="本または冊子を選ぶ。")]
        self.assertEqual(compare_group(corpus, [{"surface": "または"}], [], before, after, review), [])
        review.assert_not_called()

    def test_registered_adjective_keeps_its_b_split_across_inflections(self):
        proposal = dict(lemma="思慮深い", reading="シリョブカイ", pos=["形容詞", "一般", "*", "*", "形容詞", "終止形-一般"])
        dictionary = Dictionary(dict="core")
        for ending, sound in (("深い", "ブカイ"), ("深く", "ブカク"), ("深かった", "ブカカッタ")):
            surface, reading = "思慮" + ending, "シリョ" + sound
            badge = dict(kind="candidate", span=[0, len(surface)], surface=surface, reading=reading,
                         decision=dict(proposal=proposal))
            row = dict(number=72526, status="draft", dictionary=[badge],
                       units=[dict(start=0, end=len(surface), surface=surface, reading=reading)])
            docs = {1: dict(state="completed", sentences=[row])}
            forms, deferred = register_proposals(
                docs, {1}, proposal_occurrences(docs), set(), {}, dictionary, {candidate_vote_key(badge): proposal},
                partitions={(1, 72526, 0, len(surface)): [["思慮", "シリョ"], [ending, sound]]})
            self.assertFalse(deferred, surface)
            self.assertEqual(len(forms), 9)
            for form in forms:
                self.assertEqual(form["sudachi"]["reviewed_parts"],
                                 [["思慮", "シリョ"], [form["surface"][2:], form["reading"][3:]]])

        root = Path(self.enterContext(TemporaryDirectory()))
        lexicon = root / "reviewed.json"
        lexicon.write_text("[]")
        store_registrations(lexicon, forms, directory=root)
        trial = annotation_dictionary(source=lexicon, directory=root).create()
        corpus = []
        for number, text, ending, sound in ((72526, "謙虚で思慮深い", "深い", "ブカイ"),
                                             (50704, "思慮深く、まじめに", "深く", "ブカク")):
            corpus.append(dict(document=1, sentence=number, text=text))
            def tokens(mode):
                return [(m.surface(), m.reading_form()) for m in trial.tokenize(text, mode)
                        if "思慮" in m.surface() or "深" in m.surface()]
            self.assertEqual(tokens(SplitMode.B), [("思慮", "シリョ"), (ending, sound)])
            self.assertEqual(tokens(SplitMode.C), [("思慮" + ending, "シリョ" + sound)])
        review = Mock()
        self.assertEqual(compare_group(corpus, forms, [], dictionary.create(), trial, review), [])
        review.assert_not_called()

    def test_verb_inflections_keep_every_reviewed_prefix_part(self):
        pos = ["動詞", "一般", "*", "*", "五段-マ行", "終止形-一般"]
        forms = template_rows(dict(lemma="再読み込む", reading="サイヨミコム"), pos, json.loads(TEMPLATES.read_bytes()))
        prefix = [["再", "サイ"], ["読み", "ヨミ"]]
        self.assertTrue(apply_reviewed_splits(forms, {("再読み込ん", "サイヨミコン"): [*prefix, ["込ん", "コン"]]}))
        for form in forms:
            parts = form["sudachi"]["reviewed_parts"]
            self.assertEqual(parts[:-1], prefix)
            self.assertEqual(list(map("".join, zip(*parts))), [form["surface"], form["reading"]])

    def test_dependent_or_disagreeing_cuts_do_not_spread(self):
        pos = ["形容詞", "一般", "*", "*", "形容詞", "終止形-一般"]
        lemma = dict(lemma="思慮深い", reading="シリョブカイ")
        for layouts in (
            {("思慮深い", "シリョブカイ"): [["思慮深", "シリョブカ"], ["い", "イ"]]},
            {("思慮深い", "シリョブカイ"): [["思慮", "シリョ"], ["深い", "ブカイ"]],
             ("思慮深く", "シリョブカク"): [["思", "シ"], ["慮", "リョ"], ["深く", "ブカク"]]},
        ):
            forms = template_rows(lemma, pos, json.loads(TEMPLATES.read_bytes()))
            self.assertTrue(apply_reviewed_splits(forms, layouts))
            for form in forms:
                self.assertEqual(form["sudachi"].get("reviewed_parts"),
                                 layouts.get((form["surface"], form["reading"])))
        forms = template_rows(lemma, pos, json.loads(TEMPLATES.read_bytes()))
        self.assertFalse(apply_reviewed_splits(forms, {("思慮深かった", "シリョブカカッタ"):
                                                       [["思慮深かっ", "シリョブカカッ"], ["た", "タ"]]}))

    def test_reviewed_internal_splits_only_hide_the_approved_cuts(self):
        group = [dict(surface="オハナスマイル", sudachi=dict(reviewed_parts=[
            ["オハナ", "オハナ"], ["スマイル", "スマイル"]]))]
        corpus = [dict(document=3398, sentence=47815, text="オハナスマイル祐天寺店限定企画！")]
        before = ["オハナスマイル", "祐天寺", "店", "限定", "企画", "！"]
        after = ["オハナ", "スマイル", *before[1:]]
        review = Mock(return_value={"1": dict(verdict="REJECT", reason="店名の区切り")})

        def compare(trial):
            with patch("yomi_dictionary_preflight.analysis", side_effect=[before, trial]):
                return compare_group(corpus, group, [], None, None, review)

        self.assertEqual(compare(after), [])
        review.assert_not_called()
        changed = [*after[:2], "祐天", "寺", *before[2:]]
        finding, = compare(changed)
        review.assert_called_once_with({"1": dict(before=before, after=["オハナスマイル", *changed[2:]])})
        self.assertEqual(finding["after"], changed)
        unexpected = ["オ", "ハナスマイル", *before[1:]]
        compare(unexpected)
        review.assert_called_with({"1": dict(before=before, after=unexpected)})

    def test_rejected_registration_keeps_comparison_and_can_be_explicitly_enabled(self):
        surface, reading = "または", "マタハ"
        pos = ["接続詞", "*", "*", "*", "*", "*"]
        proposal = dict(lemma=surface, reading=reading, pos=pos)
        key = proposal_key(proposal)
        badge = dict(kind="candidate", surface=surface, reading=reading, span=[1, 4],
                     decision=dict(label="接続詞", reason="選択を示す。", proposal=proposal))
        unit = dict(surface=surface, reading=reading, start=1, end=4, target=False)
        row = dict(number=1, status="draft", text="本または冊子を選ぶ。", units=[unit], dictionary=[badge])
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "documents").mkdir()
            (root / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, revision="r", state="bulk")])))
            (root / "documents/1.json").write_text(json.dumps(dict(number=1, state="bulk", revision="r", sentences=[row])))
            lexicon = root / "reviewed.json"
            lexicon.write_text("[]\n", encoding="utf-8")
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "r"},
                         operations=[dict(op="approve_bulk", doc=1)],
                         dictionary_review={"disabled": [], "enabled": {key: proposal}})
            state = {}
            index, docs = apply(root, issue, {}, state, lexicon=lexicon)
            receipt = state["submissions"][issue["submission"]]
            registrations = receipt["dictionary_entries"]
            model_calls = []

            def review(cases):
                model_calls.append(cases)
                self.assertTrue(all(case["before"] != case["after"] for case in cases.values()))
                return {case_id: dict(verdict="REJECT", reason="テスト用の比較理由。") for case_id in cases}

            def check(source, rows, origins, corpus):
                return check_registrations(source, rows, origins, corpus, review=review)

            rejected = preflight_registrations(root, index, docs, lexicon, receipt, check=check)
            self.assertEqual(len(model_calls), 1)
            self.assertFalse(receipt["dictionary_entries"])
            self.assertEqual(docs[1]["sentences"][0]["units"], [unit])
            self.assertNotIn("dictionary", docs[1]["sentences"][0])
            event = dict(submission=issue["submission"], date="2026-11-29T13:00:00+00:00", issue=42)
            store_registrations(lexicon, registrations, root / "compiled", event=event,
                                origins=receipt["dictionary_origins"], rejected=rejected)
            update_public_dictionary_history(root, index, docs, lexicon)
            entry = next(item for item in index["dictionary_history"] if item["surface"] == surface)
            self.assertTrue(entry["disabled"])
            finding, = entry["events"][0]["findings"]
            self.assertEqual(finding["reason"], "テスト用の比較理由。")
            self.assertIn("または", finding["after"])
            self.assertFalse(annotation_dictionary(source=lexicon, directory=root / "compiled").lookup(surface))
            destination = root / "next"
            write_bundle(root, destination, index, docs, lexicon=lexicon)
            restore = dict(format=HISTORY_ISSUE, submission=str(uuid4()), dictionary_actions=[
                dict(id=entry["id"], revision=entry["revision"], disabled=False)])
            _, changed_docs = apply(destination, restore, {}, state, lexicon=lexicon)
            self.assertEqual(changed_docs, {})
            store_registrations(lexicon, [], root / "compiled", changes=state["submissions"][restore["submission"]]["dictionary_changes"],
                                event={**event, "submission": restore["submission"]})
            self.assertTrue(annotation_dictionary(source=lexicon, directory=root / "compiled").lookup(surface))
            history = dictionary_history(json.loads(lexicon.read_bytes()), lambda *_: False)
            restored = next(item for item in history if item["id"] == entry["id"])
            self.assertEqual([e["action"] for e in restored["events"]], ["rejected", "enabled"])
            self.assertEqual(restored["events"][0]["findings"], [])

    def test_one_issue_registers_a_lemma_and_reading_only_once_across_pos(self):
        docs, enabled = {}, {}
        for i, (surface, reading, pos) in enumerate([
            ("ならでは", "ナラデハ", ["接尾辞", "名詞的", "一般", "*", "*", "*"]),
            ("ならでは", "ナラデハ", ["接尾辞", "形状詞的", "*", "*", "*", "*"]),
        ], 1):
            proposal = dict(lemma="ならでは", reading="ナラデハ", pos=pos)
            entry = dict(kind="candidate", surface=surface, reading=reading, span=[0, len(surface)],
                         decision=dict(proposal=proposal))
            if i == 1:
                enabled[candidate_vote_key(entry)] = proposal
            else:
                entry["approved_proposal"] = proposal
            row = dict(number=i, status="draft", dictionary=[entry],
                       units=[dict(start=0, end=len(surface), surface=surface, reading=reading)])
            docs[i] = dict(state="completed", sentences=[row])
        snapshots = proposal_occurrences(docs)
        rows, deferred = register_proposals(docs, {2, 1}, snapshots, set(), {}, Dictionary(dict="core"), enabled)
        self.assertEqual([(row["surface"], row["reading"], row["sudachi"]["pos"][:2]) for row in rows],
                         [("ならでは", "ナラデハ", ["接尾辞", "名詞的"])])
        self.assertFalse(deferred)
        self.assertTrue(all(doc["sentences"][0]["dictionary"][0]["kind"] == "registered" for doc in docs.values()))

    def test_import_checks_stale_pairs_even_when_another_vote_has_the_same_lemma(self):
        docs, enabled = {}, {}
        noun = ["名詞", "普通名詞", "一般", "*", "*", "*"]
        verb = ["動詞", "一般", "*", "*", "五段-カ行", "終止形-一般"]
        for i, (surface, reading, lemma, kana, pos) in enumerate([
            ("宙港", "チュウコウ", "宙港", "スペースポート", noun),
            ("ろうぼう", "ロウボウ", "廊坊", "ロウボウ", noun),
            ("バタついて", "バタツイテ", "バタつく", "バタツク", verb),
            ("バタついた", "バタツイダ", "バタつく", "バタツク", verb),
        ], 1):
            proposal = dict(lemma=lemma, reading=kana, pos=pos)
            badge = dict(kind="candidate", span=[0, len(surface)], surface=surface, reading=reading,
                         decision=dict(proposal=proposal, reason="登録可", label=pos[0]))
            enabled[candidate_vote_key(badge)] = proposal
            row = dict(number=i, status="draft", dictionary=[badge],
                       units=[dict(start=0, end=len(surface), surface=surface, reading=reading)])
            docs[i] = dict(state="completed", sentences=[row])
        dictionary = Dictionary(dict="core")
        origins = {}
        rows, deferred = register_proposals(docs, set(docs), proposal_occurrences(docs), set(), {},
                                            dictionary, enabled, origins=origins)
        self.assertEqual({tuple(json.loads(key)) for key in deferred}, {
            ("宙港", "チュウコウ"), ("ろうぼう", "ロウボウ"), ("バタついた", "バタツイダ")})
        self.assertEqual([row["surface"] for row in rows if "dictionary_form" not in row["sudachi"]], ["バタつく"])
        self.assertEqual([src["document"] for sources in origins.values() for src in sources], [3])
        self.assertEqual(docs[3]["sentences"][0]["dictionary"][0]["kind"], "registered")
        for i in (1, 2, 4):
            self.assertNotIn("dictionary", docs[i]["sentences"][0])

    def test_history_issue_toggles_all_forms_and_preserves_published_annotation(self):
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            bundle = root / "original"
            (bundle / "documents").mkdir(parents=True)
            source = bundle / "documents/1.json"
            source.write_bytes('{"sentences":[{"number":1,"status":"draft","text":"描きました。"}]}\n'.encode())
            original = source.read_bytes()
            (bundle / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, state="completed")])))
            lexicon = root / "reviewed.json"
            copy2(REVIEWED, lexicon)
            rows = json.loads(lexicon.read_bytes())
            entry = next(item for item in dictionary_history(rows) if item["surface"] == "描く" and item["reading"] == "カク")
            self.assertGreater(entry["forms"], 1)
            state = {}
            stale_issue = None
            for disabled in (True, False):
                issue = dict(format=HISTORY_ISSUE, submission=str(uuid4()), dictionary_actions=[
                    dict(id=entry["id"], revision=entry["revision"], disabled=disabled)])
                if disabled:
                    stale_issue = {**issue, "submission": str(uuid4())}
                index, docs = apply(bundle, issue, {}, state, lexicon=lexicon)
                self.assertEqual(docs, {})
                changes = state["submissions"][issue["submission"]]["dictionary_changes"]
                event = dict(date="2026-11-29T12:00:00+00:00", submission=issue["submission"], issue=3)
                store_registrations(lexicon, [], root / "compiled", changes=changes, event=event)
                retry = {}
                apply(bundle, issue, {}, retry, lexicon=lexicon)
                self.assertEqual(retry["submissions"][issue["submission"]]["dictionary_changes"], [])
                with self.assertRaisesRegex(ValueError, "changed"):
                    apply(bundle, stale_issue, {}, {}, lexicon=lexicon)
                for surface, reading in (("描く", "カク"), ("描い", "カイ")):
                    dictionary = annotation_dictionary(source=lexicon, directory=root / "compiled")
                    self.assertEqual(any(m.dictionary_id() > 0 and m.reading_form() == reading
                                         for m in dictionary.lookup(surface)), not disabled)
                update_public_dictionary_history(bundle, index, docs, lexicon)
                updated = root / ("disabled" if disabled else "enabled")
                write_bundle(bundle, updated, index, docs)
                self.assertEqual((updated / "documents/1.json").read_bytes(), original)
                entry = next(item for item in index["dictionary_history"] if item["id"] == entry["id"])
                self.assertEqual(entry["disabled"], disabled)
                self.assertEqual(entry["events"][-1]["action"], "disabled" if disabled else "enabled")
                bundle = updated

    def test_later_suffix_proposal_does_not_add_existing_spelling_and_reading(self):
        surface, reading = "ならでは", "ナラデハ"
        existing_pos = ["接尾辞", "名詞的", "一般", "*", "*", "*"]
        later_pos = ["接尾辞", "形状詞的", "*", "*", "*", "*"]
        proposal = dict(lemma=surface, reading=reading, pos=later_pos)
        key = proposal_key(proposal)
        badge = dict(kind="candidate", surface=surface, reading=reading, span=[0, len(surface)],
                     decision=dict(label="接尾辞", reason="形状詞的な用法。", proposal=proposal))
        row = dict(number=1, status="draft", text=surface, dictionary=[badge], units=[
            dict(surface=surface, reading=reading, start=0, end=len(surface), target=False)])
        issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "r"},
                     operations=[dict(op="approve_bulk", doc=1)],
                     dictionary_review={"disabled": [], "enabled": {key: proposal}})
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "documents").mkdir()
            (root / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, revision="r")])))
            (root / "documents/1.json").write_text(json.dumps(dict(
                number=1, state="bulk", revision="r", sentences=[row])))
            lexicon = root / "reviewed.json"
            existing = dict(surface=surface, reading=reading,
                            sudachi=dict(connection=5139, cost=7750, pos=existing_pos))
            lexicon.write_text(json.dumps([existing]))
            templates = root / "templates.json"
            templates.write_text(json.dumps(dict(core=version("SudachiDict-core"), templates={
                "/".join(later_pos): {"rows": [["", "", "*", 5139, 5139, 7750]]},
            })))
            state = {}
            with patch("apply_yomi_review_issue.TEMPLATES", templates):
                _, docs = apply(root, issue, {}, state, lexicon=lexicon)
            receipt = state["submissions"][issue["submission"]]
            self.assertEqual(receipt["dictionary_entries"], [])
            self.assertEqual(receipt["dictionary_deferred"], [])
            self.assertEqual(docs[1]["sentences"][0]["dictionary"][0]["kind"], "registered")
            store_registrations(lexicon, receipt["dictionary_entries"], root / "compiled")
            self.assertEqual(json.loads(lexicon.read_bytes()), [existing])
            dictionary = annotation_dictionary(source=lexicon, directory=root / "compiled")
            self.assertEqual([list(m.part_of_speech()) for m in dictionary.lookup(surface)
                              if m.reading_form() == reading], [existing_pos])
            lexicon.write_text(json.dumps([dict(existing, disabled=True)]))
            with patch("apply_yomi_review_issue.TEMPLATES", templates):
                _, docs = apply(root, issue, {}, {}, lexicon=lexicon)
            self.assertNotIn("dictionary", docs[1]["sentences"][0])
            self.assertEqual(list(annotation_dictionary(source=lexicon).lookup(surface)), [])

    def test_document_vote_override_requires_a_supported_proposal(self):
        surface, reading = "試験ぬめ石", "シケンヌメイシ"
        key = json.dumps([surface, reading], ensure_ascii=False, separators=(",", ":"))
        pos = ["名詞", "普通名詞", "一般", "*", "*", "*"]
        proposal = dict(lemma=surface, reading=reading, pos=pos)
        unit = dict(surface=surface, reading=reading, start=0, end=len(surface), target=True)
        positive = dict(label="普通名詞", reason="Reusable noun.", proposal=proposal)
        negative = dict(label=None, reason="Context-specific.")
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "documents").mkdir()
            (root / "index.json").write_text(json.dumps(dict(documents=[
                dict(number=i, revision="r", state="bulk") for i in (1, 2)])))
            for i, decision in enumerate((positive, negative), 1):
                badge = dict(kind="candidate", surface=surface, reading=reading,
                             span=[0, len(surface)], decision=decision)
                row = dict(number=i, status="draft", text=surface, units=[unit], dictionary=[badge])
                (root / f"documents/{i}.json").write_text(json.dumps(dict(
                    number=i, state="bulk", revision="r", sentences=[row])))

            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()),
                         revisions={"1": "r", "2": "r"},
                         operations=[dict(op="approve_bulk", doc=i) for i in (1, 2)])
            for enabled in ({}, {key: None}, {key: proposal}):
                state = {}
                _, docs = apply(root, dict(issue, dictionary_review={"disabled": [], "enabled": enabled}), {}, state)
                result = state["submissions"][issue["submission"]]
                self.assertEqual(len(result["dictionary_entries"]), int(enabled.get(key) is not None))
                self.assertEqual(result["dictionary_deferred"], [key] if enabled == {key: None} else [])
                if enabled.get(key):
                    self.assertTrue(all(d["sentences"][0]["dictionary"][0]["kind"] == "registered" for d in docs.values()))
            with self.assertRaisesRegex(ValueError, "unsupported"):
                apply(root, dict(issue, dictionary_review={"disabled": [], "enabled": {
                    key: {**proposal, "lemma": "別の語"}}}), {}, {})

            partial = dict(issue, submission=str(uuid4()), revisions={"2": "r"},
                           operations=[dict(op="approve_bulk", doc=2)],
                           dictionary_review={"disabled": [], "enabled": {key: proposal},
                                              "support": {key: [dict(doc=1, revision="r")]}})
            state = {}
            _, docs = apply(root, partial, {}, state)
            self.assertEqual(set(docs), {2})
            self.assertEqual(docs[2]["sentences"][0]["dictionary"][0]["kind"], "registered")
            self.assertEqual(len(state["submissions"][partial["submission"]]["dictionary_entries"]), 1)

            state = {}
            first_issue = dict(issue, submission=str(uuid4()), revisions={"1": "r"},
                               operations=[dict(op="approve_bulk", doc=1)],
                               dictionary_review={"disabled": [], "enabled": {}, "support": {}})
            index, docs = apply(root, first_issue, {}, state)
            (root / "index.json").write_text(json.dumps(index))
            (root / "documents/1.json").write_text(json.dumps(docs[1]))
            self.assertNotIn("dictionary", docs[1]["sentences"][0])
            _, docs = apply(root, partial, {}, state)
            self.assertEqual(docs[2]["sentences"][0]["dictionary"][0]["kind"], "registered")

    def test_only_enabled_unchanged_proposals_enter_sudachi(self):
        allow = ("試験ぬめ石", "シケンヌメイシ")
        deny = ("試験すべり石", "シケンスベリイシ")
        change = ("試験こおり石", "シケンコオリイシ")
        pos = ["名詞", "普通名詞", "一般", "*", "*", "*"]
        catalog, rows = {}, []
        for number, (surface, reading) in enumerate((allow, deny, deny, change), 1):
            badge = dict(kind="proposed", surface=surface, lemma=surface, reading=reading, span=[0, len(surface)])
            catalog[proposal_key(badge)] = pos
            unit = dict(surface=surface, reading=reading, start=0, end=len(surface), target=True,
                        choices=[dict(reading="ベツヨミ", ruby=[])])
            if number == 4:
                unit["web_evidence"] = dict(reading=reading, note_ja="元の読みの根拠", sources=[])
            rows.append(dict(number=number, status="draft", text=surface, units=[unit], dictionary=[badge]))
        disabled = proposal_key(rows[1]["dictionary"][0])
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "documents").mkdir()
            lexicon = root / "reviewed.json"
            copy2(REVIEWED, lexicon)
            (root / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, display_number=2, revision="r")],
                                                           dictionary_proposals=catalog)))
            (root / "documents/1.json").write_text(json.dumps(dict(
                number=1, state="bulk", revision="r", sentences=rows)))
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "r"},
                         operations=[dict(op="reading", doc=1, sentence=4, span=[0, len(change[0])],
                                          prior=change[1], reading="ベツヨミ"), dict(op="approve_bulk", doc=1)],
                         dictionary_review={"disabled": [disabled]})
            state = {}
            index, docs = apply(root, issue, {}, state, lexicon=lexicon)
            self.assertEqual(index["documents"][0]["display_number"], 2)
            self.assertEqual(docs[1]["sentences"][0]["dictionary"][0]["kind"], "registered")
            self.assertTrue(all("dictionary" not in row for row in docs[1]["sentences"][1:]))
            self.assertNotIn("web_evidence", docs[1]["sentences"][3]["units"][0])
            additions = state["submissions"][issue["submission"]]["dictionary_entries"]
            self.assertEqual([(row["surface"], row["reading"]) for row in additions], [allow])
            event = dict(date="2026-11-29T12:00:00+00:00", issue=17, submission=issue["submission"])
            origins = state["submissions"][issue["submission"]]["dictionary_origins"]
            store_registrations(lexicon, additions, root / "compiled", event=event, origins=origins)
            history = dictionary_history(json.loads(lexicon.read_bytes()), lambda doc, sentence: (doc, sentence) == (1, 1))
            entry = next(item for item in history if item["surface"] == allow[0])
            self.assertEqual(entry["events"], [dict(action="registered", issue=17, date=event["date"],
                                                    sources=[dict(document=1, sentence=1)])])
            dictionary = annotation_dictionary(source=lexicon, directory=root / "compiled")
            for surface, reading in (allow, deny, change):
                self.assertEqual(any(m.dictionary_id() > 0 and m.reading_form() == reading
                                     for m in dictionary.lookup(surface)), (surface, reading) == allow)
            self.assertIsNone(apply(root, issue, {}, state, lexicon=lexicon))


if __name__ == "__main__":
    unittest.main()

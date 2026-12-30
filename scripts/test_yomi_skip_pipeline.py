import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import yomi_annotation_pipeline as pipeline
from yomi_reading_pilot import attach_reading


class ReversibleSkipTest(unittest.TestCase):
    @patch("yomi_api_cache._api_query", side_effect=AssertionError("Unexpected live API call"))
    def test_full_annotation_precedes_reversible_skips(self, _query):
        numbers = [11, 22, 33, 44]
        source = dict(rows=[dict(number=n, text="勝", status="ready_for_reading") for n in numbers])
        documents = dict(documents=[dict(text="勝", sentences=[dict(number=n, start=0, end=1)]) for n in numbers])
        def foreign(rows, skips):
            self.assertEqual(rows[1]["units"][0]["reading"], "マサル")
            self.assertNotIn(22, skips)
            skips[22] = dict(status="skip_alphabet")
            return {}

        evidence = dict(before="勝", after="正", reason="表記の誤り")

        def labels(_cache, _model, views, prompt, *args, **kwargs):
            grammar = prompt == pipeline.boundary.SOURCE_SCREEN_INSTRUCTION
            return ({key: "REVIEW" if grammar and key == "3" else "OK" for key in views}, [],
                    dict(numbers=list(map(int, views)), cached=True))

        def confirm(_cache, _model, rows):
            for row in rows:
                if row["answer"]["grammar"] == "REVIEW":
                    row["source_confirmation"] = evidence
            return []

        def assign(batch, _cache):
            self.assertEqual([r["number"] for r in batch], numbers)
            for row in batch:
                attach_reading(row["units"][0], "マサル?")
            return []

        def triage(batch, _cache):
            return {key: dict(decision="SEARCH", reading=None, search="Find ruby") for key in batch}, {}

        result = dict(reading="マサル", findings_ja="読みを確認。", search_count=1,
                      citations=[dict(url="https://example.test/ruby")])
        masking = dict(rows=[dict(number=n, skip=True) for n in numbers[2:]])
        with (
            TemporaryDirectory() as tmp,
            patch.object(pipeline.content, "run", return_value=(source, documents, {})),
            patch.object(pipeline.foreign_review, "screen", side_effect=foreign),
            patch.object(pipeline.boundary, "screen_labels", side_effect=labels),
            patch.object(pipeline.boundary, "confirm_source", side_effect=confirm),
            patch.object(pipeline.repeated, "inventories", return_value={}) as inventories,
            patch.object(pipeline.reading, "screen_masking", return_value=masking),
            patch.object(pipeline.reading, "name_reading_prefills", return_value=({}, [])) as names,
            patch.object(pipeline.reading, "assign_isolated", side_effect=assign) as readings,
            patch.object(pipeline.rendaku, "run", return_value=dict(pairs=[])) as voiced,
            patch.object(pipeline.review, "triage_batch", side_effect=triage),
            patch.object(pipeline.review, "search", return_value=result) as search,
            patch.object(pipeline.dictionary_candidates, "run", return_value=dict(candidates={})) as candidates,
            patch.object(pipeline.kana_boundary, "run", return_value={}) as kana,
            patch.object(pipeline.katakana_boundary, "run", return_value={}) as katakana,
        ):
            path = Path(tmp) / "receipts"
            pipeline.run(source, documents, path, verbose=False, link_repeated=True)
            reviewed = json.loads((path / "06-reading-review.json").read_bytes())
            saved = json.loads((path / "08-skip-restore.json").read_bytes())
            screening = json.loads((path / "02-screening.json").read_bytes())
        inventories.assert_called_once_with(documents, set(numbers))
        names.assert_called_once()
        self.assertEqual([r["number"] for r in names.call_args.args[0]], numbers)
        for stage in (readings, voiced, candidates, kana, katakana):
            stage.assert_called_once()
        self.assertEqual(search.call_count, 4)
        self.assertEqual(screening["batches"][0]["numbers"], numbers)
        self.assertEqual([r["status"] for r in reviewed["rows"]],
                         ["draft", "skip_alphabet", "skip_source", "skip_masking"])
        self.assertEqual(reviewed["rows"][2]["reason"], evidence)
        restored = [r["restorable"]["row"] for r in reviewed["rows"][1:]]
        self.assertEqual(saved["reviewed"]["rows"], restored)
        for row in [reviewed["rows"][0], *restored]:
            self.assertEqual(row["status"], "draft")
            self.assertNotIn("tentative_boundary", row)
            self.assertEqual(row["units"][0]["reading"], "マサル")
            self.assertEqual(row["units"][0]["review"], [])
            key = str(row["number"]) + ".1"
            self.assertEqual(reviewed["reading_review"]["decisions"][key]["web"], result)

    def test_foreign_review_uses_final_readings_and_preserves_other_skips(self):
        foreign = pipeline.foreign_review
        rows = [dict(number=n, text="Messengerです。", units=[
            dict(surface="Messenger", reading="メッセンジャー", review=["uncertain"])]) for n in range(3)]
        skips = {1: dict(status="skip_source")}

        def respond(cache, body, parse):
            self.assertIn("Messenger/メッセンジャー?", json.dumps(body, ensure_ascii=False))
            return parse(dict(choices=[dict(finish_reason="stop", message=dict(content='{"1":"S","0":"K"}'))], usage={})), False

        with patch.object(foreign, "chat_query", side_effect=respond), patch.object(foreign, "APIQueryCache"):
            foreign.screen(rows, skips)
        self.assertEqual(skips, {1: dict(status="skip_source"), 2: dict(status="skip_alphabet")})
        self.assertEqual(rows[0]["units"][0]["review"], ["uncertain"])


class ContactSkipTest(unittest.TestCase):
    def test_bare_japanese_organization_domains(self):
        for suffix in ("ac", "ad", "co", "ed", "go", "gr", "lg", "ne", "or"):
            self.assertEqual(pipeline.contact_skip(f"場合はbee-net.{suffix}.jpのドメイン"), "skip_url")
        for text in ("ｂｅｅ－ｎｅｔ．ｃｏ．ｊｐ", "参照：news.example.CO.JP/path"):
            self.assertEqual(pipeline.contact_skip(text), "skip_url")
        for text in ("co.jp", "例.co.jp", "example.jp", "example.co.jp.com", "example.ne.jpg",
                     "@example.co.jp", "-example.co.jp", "example-.co.jp"):
            self.assertIsNone(pipeline.contact_skip(text))

    def test_explicit_links_and_addresses(self):
        for text in ("参照 https://example.org/a", "ＨＴＴＰ：／／例え.jp", "こちらｗｗｗ．ｅｘａｍｐｌｅ．ｊｐへ"):
            self.assertEqual(pipeline.contact_skip(text), "skip_url")
        for text in ("連絡はa.b+tag@mail.example.co.jpへ", "ＡＢＣ＠ｅｘａｍｐｌｅ．ｃｏｍ"):
            self.assertEqual(pipeline.contact_skip(text), "skip_email")
        for text in ("価格.com", "Yahoo!", "example.com", "＠コスメ", "@user.name", "笑www.", "https://"):
            self.assertIsNone(pipeline.contact_skip(text))

    def test_restoration_keeps_source_and_readings(self):
        from yomi_source_skips import mark_contact_skips
        from apply_yomi_review_issue import restore_skipped_rows

        text = "連絡はａ＠ｅｘａｍｐｌｅ．ｊｐ"
        row = dict(number=1, text=text, status="draft", units=[dict(surface="連絡", reading="レンラク")])
        doc = dict(state="bulk", sentences=[row])
        reviewed = dict(rows=[row])
        pipeline.apply_reversible_skips(reviewed, dict(rows=[row]), {1:dict(status=pipeline.contact_skip(text))})
        self.assertEqual(reviewed["rows"][0]["restorable"]["row"], row)
        self.assertEqual(mark_contact_skips(doc), [1])
        self.assertEqual(row["status"], "skip_email")
        restore_skipped_rows({1:doc}, [dict(op="unskip", doc=1, sentence=1)])
        self.assertEqual((row["status"], row["text"], row["units"][0]["reading"]), ("draft", text, "レンラク"))
        self.assertFalse(mark_contact_skips(doc))

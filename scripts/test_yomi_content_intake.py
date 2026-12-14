import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from yomi_api_cache import APIQueryCache
from yomi_content_intake import PROMPT, classify, run


def response(decisions):
    return dict(choices=[dict(finish_reason="stop", message=dict(content=json.dumps(decisions)))], usage={})


class ContentIntakeTests(unittest.TestCase):
    def test_screens_only_selected_cleared_text_and_applies_document_verdict(self):
        source = dict(rows=[
            dict(number=10, status="ready_for_reading", text="一文目です。"),
            dict(number=11, status="excluded"),
            dict(number=12, status="ready_for_reading", text="二文目です。"),
            dict(number=20, status="ready_for_reading", text="一般的な解説です。"),
        ])
        documents = dict(documents=[
            dict(number=42, url="https://example.invalid/one", text="選定範囲外の本文",
                 sentences=[dict(number=12, start=15), dict(number=11, start=10), dict(number=10, start=0)]),
            dict(url="https://example.invalid/two", text="二つ目の原文",
                 sentences=[dict(number=20, start=0)]),
        ])

        reason = "未成年の関与が明示されている。"

        def assess(endpoint, body, **kwargs):
            self.assertEqual(body["messages"][0]["content"], PROMPT)
            payload = json.loads(body["messages"][1]["content"])
            self.assertEqual(payload, {"1": ["一文目です。", "二文目です。"], "2": ["一般的な解説です。"]})
            return response({"1": dict(label="MINOR_SEXUAL", reason_ja=reason), "2": "KEEP"})

        with (TemporaryDirectory() as tmp,
              patch("yomi_content_intake.APIQueryCache", return_value=APIQueryCache(Path(tmp) / "test.sqlite3")),
              patch("yomi_api_cache.batch_transport", side_effect=assess) as transport):
            cleared, safe, receipt = run(source, documents)
            replay = run(source, documents)[2]
        transport.assert_called_once()
        self.assertTrue(replay["calls"][0]["cached"])
        self.assertEqual(replay["exclusions"], receipt["exclusions"])
        self.assertEqual(receipt["verdicts"], {"MINOR_SEXUAL": 1, "KEEP": 1})
        self.assertEqual(receipt["exclusions"], [
            dict(document=42, sentences=[10, 12], label="MINOR_SEXUAL", reason_ja=reason)])
        self.assertNotIn(reason, str((cleared, safe)))
        self.assertEqual(cleared["rows"][:3], [dict(number=n, status="excluded") for n in (10, 11, 12)])
        self.assertEqual(cleared["rows"][3], source["rows"][3])
        self.assertIsNone(safe["documents"][0]["text"])
        self.assertIsNone(safe["documents"][0]["url"])
        self.assertEqual(safe["documents"][1], documents["documents"][1])
        self.assertEqual(receipt["excluded_documents"], 1)
        self.assertEqual(receipt["excluded_sentences"], 2)

    def test_word_salad_retains_full_text_and_annotation_inputs(self):
        source = dict(rows=[dict(number=3, status="ready_for_reading", text="本文。")])
        docs = dict(documents=[dict(number=7, text="本文。", sentences=[dict(number=3, start=0)])])
        decision = dict(label="WORD_SALAD", reason_ja="誤訳が繰り返されている。")
        with patch("yomi_content_intake.APIQueryCache"), patch("yomi_content_intake.classify",
                return_value=({"1": decision}, {})):
            kept, original, receipt = run(source, docs)
        self.assertEqual((kept, original), (source, docs))
        self.assertEqual(receipt["exclusions"], [])
        self.assertEqual(receipt["skips"], [dict(document=7, sentences=[3], **decision)])

    def test_retries_invalid_reasons_with_distinct_batch_requests(self):
        payload = {"1": ["テスト。"], "2": ["別の文。"]}
        good = {"1": dict(label="HARM_INSTRUCTIONS", reason_ja="危険な手順の具体的な説明。"),
                "2": dict(label="BOTH", reason_ja="両方の除外条件を満たす。")}
        bad = [response({"1": value, "2": "KEEP"}) for value in ("MINOR_SEXUAL", dict(label="BOTH", reason_ja=""))]
        with (TemporaryDirectory() as tmp,
              patch("yomi_api_cache.batch_transport", side_effect=[*bad, response(good)]) as transport):
            decisions, _ = classify(payload, APIQueryCache(Path(tmp) / "test.sqlite3"))
        self.assertEqual(decisions, good)
        self.assertEqual(len({call.args[1]["messages"][0]["content"] for call in transport.call_args_list}), 3)

    def test_invalid_exclusions_never_turn_into_approval(self):
        for value in ({"1": dict(label="BOTH", reason_ja="English only")},
                      {"1": dict(label="BOTH", reason_ja="文" * 81)},
                      {"1": dict(label="UNKNOWN", reason_ja="不明。")},
                      {"1": dict(label="KEEP", reason_ja="対象外。")}, {}):
            with (self.subTest(value=value), TemporaryDirectory() as tmp,
                  patch("yomi_api_cache.batch_transport", return_value=response(value)) as transport):
                with self.assertRaises(ValueError):
                    classify({"1": ["テスト。"]}, APIQueryCache(Path(tmp) / "test.sqlite3"))
                self.assertEqual(transport.call_count, 3)

    def test_no_call_when_no_document_has_cleared_rows(self):
        source = dict(rows=[dict(number=1, status="privacy_review")])
        documents = dict(documents=[dict(sentences=[dict(number=1, start=0)])])
        with patch("yomi_content_intake.classify") as classify:
            cleared, safe, receipt = run(source, documents)
        classify.assert_not_called()
        self.assertEqual(cleared, source)
        self.assertEqual(safe, documents)
        self.assertEqual(receipt["screened_documents"], 0)
        self.assertEqual(receipt["exclusions"], [])


if __name__ == "__main__":
    unittest.main()

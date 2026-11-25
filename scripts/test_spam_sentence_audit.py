import gzip
import json
from pathlib import Path
import tempfile
import unittest

from draw_spam_sentence_audit import draw
from spam_audit_patterns import CorroboratedCopies, reason
from spam_precision_policy import SourceRecovery
from spam_source_evidence import SourceEvidence


class AuditPatternTests(unittest.TestCase):
    def test_templated_book_pitch_versus_book_review(self):
        template = (
            "試し読みはこちら。BookLive!の無料サンプルは公式ページのコチラ。"
            "表紙クリックで続きはコチラ。ブックライブの決済や品揃えをご案内。"
        )
        review = "BookLive!で試し読みをしました。書店で買った本で、雪山の場面が忘れられません。"
        self.assertEqual(reason(template, "https://example.org/"), "repeated_ebook_affiliate_funnel")
        self.assertIsNone(reason(review, "https://example.org/"))

    def test_stock_codes_in_a_real_finance_article_are_not_catalog_evidence(self):
        text = "商品の売上も好調です。保有する銘柄は次のとおりです。" + " 123456" * 16
        self.assertIsNone(reason(text, "https://example.org/archives/1070295768.html"))

    def test_copy_requires_three_distinct_sentences_from_one_source(self):
        first = "候補商品の名称に合わせて見出しを変えると、申込みの準備ができたという案内が並びます"
        second = "よく出る質問を別の販売ページでも用意してから、次の手続きに進むよう読み手に知らせます"
        third = "入口から遠い奥の席にいる人にまで届くように声を出すと、後ろにいる人も振り向きました"
        fourth = "約束していた待ち合わせの場所に着いたはずでしたが、知り合いはまだそこの広場に見当たりませんでした"
        complete = "。".join((first, second, third, fourth))
        matcher = CorroboratedCopies([(1, complete)])
        self.assertTrue(matcher.contains_copy(complete))
        self.assertFalse(matcher.contains_copy("。".join([first] * 5)))
        split = CorroboratedCopies([(1, first + "。" + second), (2, third + "。" + fourth)])
        self.assertFalse(split.contains_copy(complete))


class SourceEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.sources = SourceEvidence({"revision": "fixed", "scopes": [
            {"host": "example.org", "prefix": "/novels/", "register": "fiction"},
        ]}, "fixed")

    def test_vetted_source_scope_respects_the_path_boundary(self):
        text = "ここから物語が始まります。"
        self.assertEqual(self.sources.lane(
            {"url": "https://www.example.org/novels/chapter", "text": text}), "fiction")
        self.assertIsNone(self.sources.lane({"url": "https://example.org/novels-other/", "text": text}))

    def test_japanese_institution_suffix_requires_host_boundary(self):
        text = "新しい授業の案内です。"
        self.assertEqual(self.sources.lane({"url": "https://school.ac.jp/info", "text": text}),
                         "public_and_education")
        self.assertIsNone(self.sources.lane({"url": "https://school.ac.jp.example.org/info", "text": text}))

    def test_stricter_source_requires_context_for_generic_institutional_site(self):
        sources = SourceEvidence({
            "revision": "fixed", "scopes": [], "require_japanese_context": True,
        }, "fixed")
        url = "https://example.co.jp/story"
        self.assertEqual(sources.lane({"url": url, "text": "先日、私が地元で使ってみた感想を書きます。"}),
                         "organization")
        self.assertIsNone(sources.lane({"url": url, "text": "独自のブランドを幅広く取り揃えています。"}))


class SentenceDrawTests(unittest.TestCase):
    def test_publisher_recovery_preserves_spam_overlays(self):
        frozen = {"revision": "fixed"}
        clean = "昨日、私が読んだ本について感想を書きます。"
        spam = (
            "試し読みはこちら。BookLive!の無料サンプルは公式ページのコチラ。"
            "表紙クリックで続きはコチラ。ブックライブの決済や品揃えをご案内。"
        )
        records = [
            {"text": text, "url": f"https://publisher{row}.example/", "dump": "CC-MAIN-2020-01"}
            for row, text in enumerate((clean, spam), 1)
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            scopes = root / "scopes.json"
            scopes.write_text(json.dumps({"revision": "fixed", "scopes": []}))
            outcomes = {
                str(row): {"row": row, "entries": [[0, len(record["text"])]]}
                for row, record in enumerate(records, 1)
            }
            (root / "outcomes.json").write_text(json.dumps(outcomes))
            (root / "frozen.json").write_text(json.dumps(frozen))
            (root / "receipt.json").write_text(json.dumps({"frozen": frozen}))
            with gzip.open(root / "scan-000-0000.json.gz", "wt") as checkpoint:
                json.dump({"pages": [
                    {"row": row, "record": record} for row, record in enumerate(records, 1)
                ]}, checkpoint)
            result = draw(root, 5, set(), 1, audit_patterns=True, source_evidence=scopes,
                          recovery=SourceRecovery(100))
        self.assertEqual(result["population"], 1)
        self.assertEqual(result["sentences"][0]["text"], clean)
        self.assertEqual(result["sentences"][0]["source_lane"], "recovered_publisher_rejection")

    def test_audit_uses_sentence_offsets_and_respects_excluded_sources(self):
        frozen = {"revision": "fixed"}
        record = {"text": "一文目。二文目。三文目。", "url": "https://school.ac.jp/", "dump": "CC-MAIN-2020-01"}
        outcomes = {
            "1": {"row": 1, "entries": [[0, 4], [4, 8]]},
            "2": {"row": 2, "entries": [[8, 12]]},
            "3": {"row": 3, "reason": "earlier_rule"},
        }
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "outcomes.json").write_text(json.dumps(outcomes))
            (root / "frozen.json").write_text(json.dumps(frozen))
            (root / "receipt.json").write_text(json.dumps({"frozen": frozen}))
            with gzip.open(root / "scan-000-0000.json.gz", "wt") as checkpoint:
                json.dump({"pages": [{"row": row, "record": record} for row in (1, 2)]}, checkpoint)
            result = draw(root, 5, {2}, 2)
        self.assertEqual(result["population"], 2)
        self.assertEqual(result["unique_source_rows"], 1)
        self.assertEqual({entry["text"] for entry in result["sentences"]}, {"一文目。", "二文目。"})


if __name__ == "__main__":
    unittest.main()

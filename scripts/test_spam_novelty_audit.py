import gzip
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from draw_spam_novelty_audit import draw
from spam_family_review import FAMILY_VERSION, FamilyReview, FamilyReviews, families
from spam_regional_specialist import regional_route
from spam_reprint_specialist import ReprintCampaignScreen, reprint_signature


class SpamNoveltyAuditTests(unittest.TestCase):
    def test_native_hashing_matches_reference_sparse_values(self):
        import spam_recall_model as recall

        if recall.binary_columns is None:
            self.skipTest("Optional native spam hashing extension is absent")
        from numpy.testing import assert_array_equal

        head = "台所の窓から通りを見た。"
        overlap = "空が晴れたので、𠮷田さんは傘を置いて出かけた。"
        tail = "道の向こうに🌸が咲いていた。"
        texts = ("", "あ", "か\u3099  😃\x00 \n\u3000文字", "a b\t\n c", "𠮷𠮟られた",
                 "商品紹介を読む。商品紹介を再度読む。", "long-prefix-" * 200,
                 head + "🌳朝\n" + overlap + tail,
                 head + overlap + "\t\n帰宅🌹" + tail,
                 head + "𠮷田さんは帰宅した。" + tail,
                 head + "𠮟られた。" + tail,
                 head, head + tail, tail, "", "𠮷")
        actual = recall.hashed_contexts(texts)
        with patch.object(recall, "binary_columns", None):
            expected = recall.hashed_contexts(texts)
        self.assertEqual(actual.shape, expected.shape)
        for name in ("indices", "indptr", "data"):
            assert_array_equal(getattr(actual, name), getattr(expected, name))

    def test_family_ensemble_prepares_shared_contexts_once(self):
        class FeatureRows(list):
            def __getitem__(self, indices):
                return [list.__getitem__(self, i) for i in indices]

        first = SimpleNamespace(
            models={"catalog": (0.5, "first", None), "rewrite": (0.5, "rewrite", None)},
            threshold=lambda kind: 0.5,
        )
        second = SimpleNamespace(
            models={"catalog": (0.8, "second", None)},
            threshold=lambda kind: 0.8,
        )
        records = [
            {"text": "商品", "route": {"catalog"}},
            {"text": "記事", "route": {"catalog", "rewrite"}},
            {"text": "日記", "route": set()},
        ]
        pool = [(row, 0, 2, "", record) for row, record in enumerate(records)]
        scores = {"first": [0.4, 0.6], "second": [0.9, 0.7], "rewrite": [0.9]}
        with (patch("spam_family_review.families", side_effect=lambda record: record["route"]) as route,
              patch("spam_family_review.context", side_effect=lambda record, *_: record["text"]) as context,
              patch("spam_family_review.matrix",
                    side_effect=lambda rows: (FeatureRows(rows), FeatureRows(rows))) as matrix,
              patch("spam_family_review.score", side_effect=lambda model, *_: scores[model])):
            flags = FamilyReviews([first, second]).flags(iter(pool))

        self.assertEqual(flags, {(0, 0, 2): {"catalog"}, (1, 0, 2): {"catalog", "rewrite"}})
        self.assertEqual(route.call_count, 3)
        self.assertEqual(context.call_count, 2)
        matrix.assert_called_once_with(["商品", "記事"])

    def test_holds_out_old_peers_and_explained_spans(self):
        with TemporaryDirectory() as directory:
            frame = Path(directory)
            frozen = {"revision": "fixed"}
            pages = []
            texts = {
                1: "これは以前に見たサイトと似ているので対象外になる文章です。",
                2: "これは既知の判別器で説明できる文章です。続く別の文も候補にあります。",
                3: "この文章は既存の判別器でまだ説明されていない文章です。",
                4: "この文章は既存の判別器でまだ説明されていない文章です。",
                5: "これも新しい出典に含まれる候補で本文には問題のない文章です。",
            }
            for row, text in texts.items():
                pages.append({"row": row, "entries": [[0, len(text)]], "record": {
                    "url": f"https://source{row}.example/{row}", "text": text, "dump": "test",
                }})
            for name, value in {
                "frozen": frozen,
                "receipt": {"frozen": frozen},
                "outcomes": {str(p["row"]): p for p in pages},
                "structural-changes": {"affected": {}},
                "discovery-pairs": [{"a": {"row": 10, "host": "old.example"},
                                     "b": {"row": 1, "host": "source1.example"}, "witnesses": []}],
            }.items():
                (frame / f"{name}.json").write_text(json.dumps(value), encoding="utf-8")
            with gzip.open(frame / "scan-000-0000.json.gz", "wt", encoding="utf-8") as stream:
                json.dump({"pages": pages}, stream)
            earlier = [{"row": 10, "url": "https://old.example/10", "text": "前の文"}]
            scope = {"revision": "fixed", "scopes": []}
            refs = {"revision": "fixed", "pages": []}
            with patch("draw_spam_novelty_audit.specialist_overlays",
                       return_value={2: {"known": [(1, 4)]}}):
                result = draw(frame, refs, scope, [], earlier, 42, 2, group_limit=1)
                recall = TestRecall()
                family = TestFamily()
                remaining = draw(frame, refs, scope, [], earlier, 42, 1, group_limit=1,
                                 family=family, recall=recall)
                flagged = draw(frame, refs, scope, [], earlier, 42, 1, family=family,
                               recall=recall, model_flagged=True)
                supplemented = draw(frame, refs, scope, [], earlier, 42, 1, family=family,
                                    recall=TestRecall(.1), supplemental_recall=recall, model_flagged=True)
            selected = {c["row"] for c in result["cases"]}
            self.assertEqual(len(selected & {3, 4}), 1)
            self.assertIn(5, selected)
            self.assertEqual(result["exclusions"], {"earlier_review": 1, "known_specialist_evidence": 1})
            self.assertIn(remaining["cases"][0]["row"], {3, 4})
            self.assertEqual(flagged["cases"][0]["row"], 5)
            self.assertEqual(supplemented["cases"][0]["row"], 5)
            self.assertEqual(supplemented["exclusions"]["recall_model_review"], 0)
            self.assertEqual(supplemented["exclusions"]["supplemental_recall_review"], 1)
            self.assertEqual(remaining["exclusions"]["recall_model_review"], 1)

    def test_family_review_requires_scope_evidence(self):
        diary = {"url": "https://example.jp/daily", "text": "道の角で猫を見た。ゆっくりと歩いて家に帰った。"}
        catalog = {"url": "https://example.jp/retails/8128", "text": "メーカー。商品名。価格。送料無料。"}
        self.assertEqual(families(diary), set())
        self.assertIn("catalog", families(catalog))

    def test_family_threshold_override_leaves_other_thresholds_in_place(self):
        models = {
            "rewrite": (.4, None, None),
            "affiliate": (.8, None, None),
        }
        fake_joblib = SimpleNamespace(load=lambda path: (FAMILY_VERSION, models))
        with TemporaryDirectory() as directory, patch.dict("sys.modules", {"joblib": fake_joblib}):
            path = Path(directory) / "test-model"
            path.touch()
            family = FamilyReview(path, .5, {"rewrite": .25})
            self.assertEqual(family.receipt()["families"], {"rewrite": .1, "affiliate": .4})
            with self.assertRaises(ValueError):
                FamilyReview(path, .5, {"catalog": .25})

    def test_reprint_needs_a_distinct_attributed_body_from_the_same_host(self):
        prose = "長く続いた旅の途中で町の人たちと出会いました。" * 12
        page = {"url": "https://mirror.example/archives/1", "text": "旅行日記。\n" + prose + "\nSource: 旅の日記"}
        peer = {"url": "https://mirror.example/archives/2", "text": "料理日記。\n" + prose + "\nSource: 食の日記"}
        own = "記事のURLはこちら→ https://mirror.example/articles/50\n" + prose
        self.assertIsNone(reprint_signature(own, page["url"]))
        with TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / "sample.json.gz"
            with gzip.open(source, "wt", encoding="utf-8") as stream:
                json.dump({"pages": [{"row": 2, "record": peer}]}, stream)
            archive = base / "archive.db"
            with sqlite3.connect(archive) as db:
                db.execute("CREATE TABLE pages (row INTEGER, host TEXT, file TEXT)")
                db.execute("INSERT INTO pages VALUES (?,?,?)", (2, "mirror.example", str(source)))
            db.close()
            screen = ReprintCampaignScreen(archive)
            try:
                self.assertEqual(screen.overlays({1: page}), {1: [(0, len(page["text"]))]})
                self.assertEqual(screen.overlays({2: peer}), {})
                self.assertEqual(screen.overlays({1: dict(page, url="https://other.example/archives/1")}), {})
            finally:
                screen.archive.close()

    def test_regional_witnesses_accept_verified_prefecture_segments(self):
        self.assertEqual(regional_route("https://example.org/40代/京都府/評判"), ("京都府",))
        self.assertIsNone(regional_route("https://example.org/40代/山田府/評判"))
        self.assertEqual(regional_route("https://example.org/愛知県/蒲郡市/評判"), ("愛知県", "蒲郡市"))


class TestRecall:
    threshold = .25

    def __init__(self, value=.9):
        self.value = value

    def scores(self, pool):
        assert all(entry[0] == 5 for entry in pool)
        return {entry[:3]: self.value for entry in pool}

    def receipt(self):
        return {"threshold": self.threshold}


class TestFamily:
    def applies(self, record):
        return "source5.example" not in record["url"]

    def flags(self, pool):
        return {}

    def receipt(self):
        return {}


if __name__ == "__main__":
    unittest.main()

import unittest
import json
import tempfile
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import Mock, patch

import audit_publisher_coverage as coverage
import publisher_body_match as body
import publisher_body_html as markup
import publisher_structure_replay as replay
import selection_manifest as manifest
import source_snapshot as source


class PublisherReplayTest(unittest.TestCase):
    def test_distinct_source_denominator_and_positive_only_commitments(self):
        phrases = ["この合成テストには一つ目の十分に長い文があります。", "こちらは二つ目の十分に長い合成の例文です。"]
        html = ('<div class="viewer"><div class="main"><div class="main-body"><div class="body">'
                '<div class="content">' + "".join(f"<p>{s}</p>" for s in phrases) + "</div>" * 5)
        text = "".join(phrases)
        entries = [manifest.Entry.from_text(2, 0, len(phrases[0]), text),
                   manifest.Entry.from_text(2, len(phrases[0]), len(text), text)]
        rows = [(entries, phrases, "available", html, html, "https://estar.jp/novels/10/viewer?page=1"),
                ([manifest.Entry.from_text(3, 0, len(phrases[0]), text)], phrases[:1], "available", html, None,
                 "https://estar.jp/novels/10/viewComments")]
        prior = {"publisher_check_utc_date": "date", "ordered_polished_sample_sha256": "fixture",
                 "ordered_public_fetches_sha256": "fixture"}
        actual = replay.summarize({"estar": rows}, prior)["by_publisher"]["estar"]
        self.assertEqual(actual["confirmed_documents"], 1)
        self.assertEqual(len(actual["confirmed_sentence_id_sha256"]), 2)
        self.assertEqual(actual["counts"]["current_occurrence/unverified_reader_route"], 1)
        self.assertTrue(all(v == ["current", "exact_capture"] for v in actual["confirmed_sentence_id_sha256"].values()))

    def test_verified_reader_chain_excludes_notes_duplicates_and_joined_lines(self):
        a, b, c = "この合成テストには一つ目の十分に長い文があります。", "これは二つ目の長い検証用文字列です。", "異なる段落をまたいで一文を作ることはできません。"
        tree = '<div class="viewer"><div class="main"><div class="main-body"><div class="body"><div class="content">'
        ending = "</div>" * 5
        inside = f"<p>{a}</p><div class='authorAfterword'>{b}</div><p>{c[:5]}</p><p>{c[5:]}</p>"
        check = lambda html, surfaces: markup.classify_with_regions("estar", html, surfaces, verified_layout=True)
        self.assertEqual(check(tree + inside + ending, [a, b, c]),
                         ("marked", ["body", "outside_body", "absent"], ["body", "nonstory", "none"]))
        self.assertEqual(check(tree + inside + ending + f"<nav>{a}</nav>", [a])[1], ["ambiguous"])
        self.assertEqual(check(tree + f"<p>{a}</p><p>{a}</p>" + ending, [a])[1], ["ambiguous"])
        self.assertEqual(check(tree.replace('class="main-body"', 'class="intro"') + inside + ending, [a])[1], ["outside_body"])
        self.assertEqual(check(f'<script type="application/ld+json">{{"@type":"Novel","articleBody":"{a}"}}</script>', [a])[1], ["absent"])

    def test_validated_routes_exclude_unrelated_reader_descendants(self):
        self.assertTrue(body.strict_reader_route("estar", "https://estar.jp/novels/101/viewer?page=12"))
        self.assertFalse(body.strict_reader_route("estar", "https://estar.jp/novels/101/viewComments"))
        self.assertFalse(body.strict_reader_route("estar", "https://estar.jp/novels/101/viewer?page=2&login=1"))
        self.assertTrue(body.strict_reader_route("alphapolis", "https://www.alphapolis.co.jp/novel/1/2/episode/3"))
        self.assertFalse(body.strict_reader_route("alphapolis", "https://www.alphapolis.co.jp/novel/1/2/episode/3/comments"))

    def test_only_unsealed_hit_group_uses_source_urls(self):
        def write(path, obj):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(obj))

        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp)
            directory = state / "candidate-04-polished/candidates"
            code = manifest.initialize(directory, {"method": "fixture"})
            shard = source.Shard(0, 0, "unused.parquet", 100, 6, 3, 8, "a" * 64)
            geos = [source.Group(n, n * 2, 2) for n in range(3)]
            with manifest.ShardManifest(directory, shard, code) as db:
                for g in geos:
                    entry = manifest.Entry.from_text(g.first_row, 0, 2, "合成")
                    db.write_group(g, [entry], visited_rows=2)
                summary = db.summary(frame={0, 1, 2})
            inventory = {"shards": [summary]}
            write(directory / "provenance/000.json", {"refined": summary})
            write(state / "release-candidate-02/polished-inventory.json", inventory)
            plan = coverage.chapter.digest({"plan": "fixture"})
            baseline = state / "literary-frame/expanded-v2/cache" / plan
            write(baseline / "plan.json", {"plan": "fixture"})
            key = {"plan": plan, "shard": 0, "groups_sha256": coverage.chapter.digest([0, 1, 2])}
            data = {"groups_scanned": 3, "documents": 6, "hit_groups": [0, 1],
                    "raw_documents": {"hameln": 1, "kakuyomu-episode": 1}}
            write(baseline / "baseline/000.json", {"data": data, "identity": key,
                                                  "sha256": coverage.chapter.digest([key, data])})
            reader = Mock(groups=geos)
            reader.source.bytes_received = 1
            reader.rows.return_value = [(0, {"url": "https://kakuyomu.jp/works/12/episodes/34"}),
                                        (1, {"url": "https://example.org/"})]
            with (patch.object(coverage, "POLISHED", code), patch.object(coverage.ratings, "PLAN", plan),
                  patch.object(coverage, "INVENTORY", coverage.chapter.digest(inventory)),
                  patch.object(coverage, "BASELINE", coverage.chapter.digest([coverage.chapter.digest(data)])),
                  patch.object(source, "shards", return_value=[shard]),
                  patch.object(coverage.audit, "frame_group", return_value=(1, None)),
                  patch.object(manifest, "expected_frame", return_value={0, 1, 2}),
                  patch.object(source, "open_shard", return_value=nullcontext(reader))):
                result, panel = coverage.scan(state, workers=1)
                self.assertEqual(coverage.unsealed_polished_occurrences(state), 2)
            reader.rows.assert_called_once_with(0, columns=("url",))
            self.assertEqual(result["groups"]["sealed_hit"], 1)
            self.assertEqual(len(panel["kakuyomu-episode"]), 1)
            self.assertEqual(result["url_counts"]["hameln"]["unsealed_documents"], 0)

    def test_same_work_different_episode_or_page_cannot_confirm_the_center(self):
        original = "https://estar.jp/novels/123/viewer?page=5"
        self.assertNotEqual(body.episode_key(original), body.episode_key(original.replace("page=5", "page=4")))
        session = Mock()
        response = Mock(is_redirect=True, headers={"Location": "/novels/123"})
        session.get.return_value.__enter__ = lambda _: response
        session.get.return_value.__exit__ = lambda *_: False
        self.assertEqual(body.publisher_html(session, original, "estar"), ("redirected_away_from_episode", None))
        self.assertEqual(session.get.call_count, 1)

    def test_unrecognized_query_is_never_forwarded(self):
        session = Mock()
        result = body.publisher_html(session, "https://kakuyomu.jp/works/1/episodes/2?unknown=3", "kakuyomu-episode")
        self.assertEqual(result, ("unverified_query", None))
        session.get.assert_not_called()

    def test_withheld_page_never_contacts_publisher(self):
        item = {"text": "synthetic sample", "url": "https://kakuyomu.jp/works/1/episodes/2"}
        surface = manifest.Entry.from_text(100, 0, len(item["text"]), item["text"])
        with patch.object(body, "original_record", return_value=(item, "verified_parquet")), \
                patch.object(body.ratings, "privacy_clear", return_value=False), \
                patch.object(body, "publisher_html", side_effect=AssertionError("Unexpected request")):
            result = body.check_panel({"kakuyomu-episode": [("a", 100, [surface])]})
        values = result["by_publisher"]["kakuyomu-episode"]
        self.assertEqual(values["whole_source_held_documents"], 1)
        self.assertNotIn("public_documents", values)


if __name__ == "__main__":
    unittest.main()

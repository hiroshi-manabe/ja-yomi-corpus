"""First-use review for provisional Sudachi B words, including prefetched groups."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from sudachipy import Dictionary

from build_yomi_pages import APP, FIRST_PROVISIONAL_B, build, refresh_provisional_b
from run_yomi_batch import load, publish
from yomi_api_cache import json_bytes
from yomi_b_candidates import b_key
from yomi_boundary_memory import refresh_boundary_defaults, remembered_layouts


WORD = "一価関数"
READING = "イッカカンスウ"
KEY = b_key(WORD, READING)


def build_bundle(path, numbers, *, surface=WORD, kana=READING, baseline=READING):
    span = [0, len(surface)]
    units = [dict(surface=surface, reading=kana, review=[], span=span, number=1)]
    rows = [dict(number=n, text=surface, status="draft", units=units, ruby=[dict(reading=kana, span=span)])
            for n in numbers]
    source = dict(rows=[dict(row, status="ready_for_reading") for row in rows])
    raw = [[*span, surface]]
    drafts = dict(rows=[dict(row, sudachi_baseline=dict(units=raw, sudachi_b=raw,
                                                     sudachi_meta=[dict(reading=baseline)])) for row in rows])
    numbering = [dict(number=n, sentences=[n]) for n in numbers]
    with (patch("build_yomi_pages.annotation_dictionary", return_value=Dictionary(dict="core")),
          patch("build_yomi_pages.b_decisions", return_value={})):
        build(dict(rows=rows), drafts, source, numbering, path)
    return [load(path / "documents" / f"{n}.json") for n in numbers]


class ProvisionalBPagesTests(unittest.TestCase):
    def test_only_first_matching_sudachi_reading_is_flagged_and_a_skip_releases_it(self):
        with TemporaryDirectory() as temp:
            first, second = build_bundle(Path(temp) / "docs", (2, 1))
            other, = build_bundle(Path(temp) / "other", (3,), baseline="イチカカンスウ")
        early, later, unrelated = (doc["sentences"][0]["units"][0] for doc in (first, second, other))
        self.assertNotIn("provisional_b", unrelated)
        self.assertIn(FIRST_PROVISIONAL_B, early["changes"])
        self.assertTrue(later["provisional_b"])
        self.assertNotIn("split_suggestions", later)
        option, = early["split_suggestions"]
        self.assertEqual(option["kind"], "provisional_b")
        self.assertFalse(option.get("required"))
        self.assertEqual([(part["surface"], part["reading"], part["ruby"]) for part in option["units"]],
                         [("一", "イッ", [[0, 1, "イッ"]]), ("価", "カ", [[0, 1, "カ"]]),
                          ("関数", "カンスウ", [[0, 2, "カンスウ"]])])
        self.assertFalse(refresh_provisional_b(first, set(), {}))
        first["sentences"][0]["status"] = "skip_human"
        seen = set()
        self.assertTrue(refresh_provisional_b(first, seen, {}))
        self.assertTrue(refresh_provisional_b(second, seen, {}))
        self.assertEqual(seen, {KEY})
        self.assertNotIn("split_suggestions", early)
        self.assertNotIn(FIRST_PROVISIONAL_B, early["changes"])
        self.assertEqual(later["split_suggestions"], [option])
        self.assertTrue(refresh_provisional_b(second, set(), {KEY: [[WORD, READING]]}))
        self.assertNotIn("provisional_b", later)
        self.assertNotIn("split_suggestions", later)

    def test_kana_only_form_is_reviewable_even_without_ruby_or_dictionary_choices(self):
        with patch("build_yomi_pages.provisional_b_parts", return_value=(("カナ", "カナ"), ("だけ", "ダケ"))):
            unit = dict(surface="カナだけ", reading="カナダケ", changes=[], target=False, provisional_b=True)
            doc = dict(state="bulk", sentences=[dict(status="boundary_review", units=[unit])])
            self.assertTrue(refresh_provisional_b(doc, set(), {}))
            option, = unit["split_suggestions"]
            self.assertEqual([p["reading"] for p in option["units"]], ["カナ", "ダケ"])
            self.assertFalse(any(p["target"] or p["ruby"] or p["choices"] for p in option["units"]))
            doc["state"] = "completed"
            self.assertTrue(refresh_provisional_b(doc, set(), {}))
            self.assertNotIn("split_suggestions", unit)

    def test_earlier_boundary_preference_does_not_hide_first_use(self):
        with TemporaryDirectory() as temp:
            doc, = build_bundle(Path(temp) / "docs", (1,))
        remembered = remembered_layouts({"1": dict(before=[(WORD, READING)], after=[("一価", "イッカ"), ("関数", "カンスウ")])})
        saved = deepcopy(doc)
        self.assertEqual(refresh_boundary_defaults(doc, remembered, None, None, None), [])
        self.assertEqual(doc, saved)

    def test_queued_bundle_rechecks_live_first_uses_and_recent_decisions(self):
        for decisions in ({}, {KEY: [["一価", "イッカ"], ["関数", "カンスウ"]]}):
            with self.subTest(decisions=decisions), TemporaryDirectory() as temp:
                root = Path(temp)
                repo = root / "repo"
                current = repo / "docs"
                build_bundle(current, (1,))
                (current / "review.js").write_text("// old reader")
                additions = root / "pending"
                queued, = build_bundle(additions, (2,))
                receipts = root / "receipts/2"
                receipts.mkdir(parents=True)
                for name, data in (("04-reading", dict(rows=[])), ("06-reading-review", dict(rows=[])),
                                   ("07-dictionary-candidates", dict(candidates={}))):
                    (receipts / f"{name}.json").write_bytes(json_bytes(data))
                with (patch("run_yomi_batch.git", return_value=""),
                      patch("run_yomi_batch.urlopen", side_effect=lambda *a, **kw: (current / "index.json").open("rb")),
                      patch("run_yomi_batch.b_decisions", return_value=decisions),
                      patch("run_yomi_batch.annotation_dictionary", return_value=Dictionary(dict="core"))):
                    publish(root, repo, [dict(number=2, display_number=2)], additions, preserve_annotations=True)
                self.assertEqual((current / "review.js").read_bytes(), (APP / "review.js").read_bytes())
                published = load(current / "documents/2.json")
                self.assertNotEqual(published["revision"], queued["revision"])
                self.assertEqual(published["revision"], load(current / "index.json")["documents"][1]["revision"])
                units = published["sentences"][0]["units"]
                self.assertFalse(any(u.get("split_suggestions") or FIRST_PROVISIONAL_B in u["changes"] for u in units))
                self.assertEqual([[u["surface"], u["reading"]] for u in units], decisions.get(KEY, [[WORD, READING]]))


if __name__ == "__main__":
    unittest.main()

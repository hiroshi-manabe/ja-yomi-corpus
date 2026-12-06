from copy import deepcopy
import unittest
from unittest.mock import Mock, patch

from yomi_dictionary_candidates import candidate_groups
from yomi_katakana_boundary import run, validate


class KatakanaBoundaryTest(unittest.TestCase):
    @patch("yomi_katakana_boundary.APIQueryCache")
    def test_source_exact_split_routes_only_unknown_parts_to_dictionary_review(self, _):
        def unit(start, surface):
            return dict(span=(start, start + len(surface)), surface=surface, reading=surface, method="visible_kana")

        reviewed = dict(rows=[dict(number=100, status="draft", text="デコキャラシール エコツーリズム アイスクリーム",
                                   units=[unit(0, "デコキャラシール"), unit(9, "エコツーリズム"),
                                          unit(17, "アイスクリーム")])])
        drafts = deepcopy(reviewed)
        dictionary = Mock()
        dictionary.lookup.side_effect = lambda surface: [object()] if surface in {"シール", "アイスクリーム"} else []

        def screen(cache, model, views, prompt, validate_reply):
            self.assertEqual(views, {
                "1": "⟦デコキャラシール⟧ エコツーリズム アイスクリーム",
                "2": "デコキャラシール ⟦エコツーリズム⟧ アイスクリーム",
            })
            split = ["デコキャラ", "シール"]
            validate_reply("1", split)
            with self.assertRaisesRegex(ValueError, "does not reproduce"):
                validate_reply("2", ["エコ", "ツーリスム"])
            return {"1": split, "2": ["エコ", "ツーリスム"]}, ["2"], []

        report = run(reviewed, dictionary=dictionary, screen=screen)
        self.assertEqual([r["status"] for r in report["decisions"]], ["split", "invalid"])
        units = reviewed["rows"][0]["units"]
        self.assertEqual([(u["surface"], u["span"]) for u in units],
                         [("デコキャラ", (0, 5)), ("シール", (5, 8)),
                          ("エコツーリズム", (9, 16)), ("アイスクリーム", (17, 24))])
        documents = dict(documents=[dict(sentences=[dict(number=100, start=0, end=24)])])
        groups = candidate_groups(drafts, reviewed, {"rows": []}, documents)
        self.assertEqual(list(groups), [("デコキャラ", "デコキャラ")])
        self.assertTrue(groups["デコキャラ", "デコキャラ"][0]["boundary_change"])

    def test_answer_validation_keeps_source_spelling_exact(self):
        for answer in ("KEEP", ["デコキャラ", "シール"]):
            validate("デコキャラシール", answer)
        for answer in ([5], ["デコキャラシール"], ["デコキャラ", "", "シール"], ["デコキャラ", "シル"]):
            with self.subTest(answer=answer), self.assertRaises(ValueError):
                validate("デコキャラシール", answer)

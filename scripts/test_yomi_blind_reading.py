import unittest

from yomi_blind_reading import run


class BlindReadingTest(unittest.TestCase):
    def test_exact_agreement(self):
        cases = [
            ("行った", "オコナッタ", "OKONAU"), ("通ったり", "カヨッタリ", "KAYOU"),
            ("表したい", "ヒョウシタイ", "HYOUSU"), ("入れない", "ハイレナイ", "HAIRE"),
            ("開いて", "ヒライテ", "HIRA"), ("辛かった", "ツラカッタ", "TSURA"),
            ("はいりました", "ハイリマシタ", "JOIN"), ("方", "カタ", "KATA"),
            ("何か", "ナニカ", "NANIKA"),
        ]
        for surface, reading, label in cases:
            def screen(cache, model, views, prompt, validate):
                self.assertEqual(views, {"1": f"前⟦{surface}⟧後"})
                validate("1", label)
                return {"1": label}, [], []
            unit = dict(surface=surface, reading=reading, span=[1, len(surface)+1], review=["other"])
            row = dict(text="前"+surface+"後", number=1, units=[unit])
            before = unit.copy()
            run([row], screen=screen)
            self.assertEqual(unit, dict(before, blind_confirmation=reading))

    def test_keep_points(self):
        for label in ("NANKA", "UNSURE", "NANIKA"):
            def screen(cache, model, views, prompt, validate):
                self.assertEqual(views, {"1": "⟦何か⟧"})
                return {"1": label}, [], []
            unit = dict(surface="何", reading="ナニ", start=0, end=1)
            row = dict(text="何か", number=1, units=[unit, dict(surface="か", start=1, end=2)])
            run([row], screen=screen)
            self.assertEqual("blind_confirmation" in unit, label == "NANIKA")

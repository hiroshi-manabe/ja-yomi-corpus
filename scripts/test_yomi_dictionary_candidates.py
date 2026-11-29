import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from yomi_dictionary_candidates import candidate_groups, completed_reading_groups, sudachi_pos


class DictionaryCandidateTests(unittest.TestCase):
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
            ]),
            dict(number=2, revision="draft", state="bulk", sentences=[
                sentence(4, "手続き", "テツズキ", "テツヅキ"),
            ]),
            dict(number=3, revision="skipped", state="completed", skipped=True, sentences=[
                sentence(5, "地名", "チメ", "チメイ"),
            ]),
        ]
        known = {"手続き": ("テツヅキ",), "社名": ("シャメイ",), "地名": ("チメイ",)}
        with TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "documents").mkdir()
            index = [{key: doc[key] for key in ("number", "revision", "state")} for doc in documents]
            (root / "index.json").write_text(json.dumps({"documents": index}))
            for doc in documents:
                (root / "documents" / f'{doc["number"]}.json').write_text(json.dumps(doc))
            groups, rows = completed_reading_groups(root, known.get)

        self.assertEqual(list(rows), [1, 2])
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

    def test_sudachi_pos_mapping(self):
        self.assertEqual(sudachi_pos(dict(pos="副詞", reading="ナントカ")),
                         ("副詞", "*", "*", "*", "*", "*"))
        self.assertEqual(sudachi_pos(dict(pos="間投詞", reading="アレッ")),
                         ("感動詞", "一般", "*", "*", "*", "*"))
        self.assertEqual(sudachi_pos(dict(pos="一段動詞", reading="ケラレル")),
                         ("動詞", "一般", "*", "*", "下一段-ラ行", "終止形-一般"))
        self.assertIsNone(sudachi_pos(dict(pos="一段動詞", reading="ケラル")))


if __name__ == "__main__":
    unittest.main()

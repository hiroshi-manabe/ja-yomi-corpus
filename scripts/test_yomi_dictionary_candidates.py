import unittest

from yomi_dictionary_candidates import candidate_groups, sudachi_pos


class DictionaryCandidateTests(unittest.TestCase):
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

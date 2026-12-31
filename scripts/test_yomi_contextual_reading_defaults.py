import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from yomi_contextual_reading_defaults import SUDACHI_READING_CHANGE, contextual_reading_defaults


def sentence(number=1, left="何", right="も", reading="ナカ", surface="中", **unit_fields):
    start = len(left)
    unit = dict(surface=surface, start=start, end=start + len(surface), reading=reading,
                target=True, changes=[SUDACHI_READING_CHANGE], review=[])
    unit.update(unit_fields)
    units = ([{"surface": left}] if left else []) + [unit] + ([{"surface": right}] if right else [])
    return dict(number=number, status="draft", units=units)


class ContextualReadingDefaultsTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.bundle = Path(temp.name)
        (self.bundle / "documents").mkdir()
        self.index = {"documents": []}

    def add(self, number, state, sentences, **fields):
        self.index["documents"].append(dict(number=number, state=state))
        path = self.bundle / "documents" / f"{number}.json"
        path.write_text(json.dumps(dict(sentences=sentences, **fields)))

    def results(self):
        return contextual_reading_defaults(self.bundle, self.index)

    def test_digit_only_readings_remain_local_even_with_matching_neighbors(self):
        rows = [sentence(left="サイボーグ", surface="009", reading="ゼロゼロナイン")]
        self.add(1, "completed", rows)
        self.add(2, "completed", rows)
        self.add(3, "bulk", rows)
        self.assertEqual(self.results(), {})

    def test_unanimity_counts_documents_and_uses_only_accepted_readings(self):
        self.add(1, "completed", [sentence(n) for n in range(6)])
        self.add(20, "bulk", [sentence(left="別", right="語")])
        self.add(21, "detail", [sentence()])
        self.add(22, "completed", [sentence()], skipped=True)
        self.add(23, "completed", [dict(sentence(), status="skip_human"),
                                   dict(sentence(), status="boundary_review"), sentence(review=["unresolved"])])
        self.assertEqual(self.results(), {})
        self.add(2, "completed", [sentence()])
        self.assertEqual(self.results(), {"20:1:1:2": "ナカ"})
        self.add(3, "completed", [sentence(), sentence(2, reading="チュウ")])
        self.assertEqual(self.results(), {})

    def test_one_neighbor_can_disambiguate_but_conflicting_neighbors_abstain(self):
        for i in range(2):
            self.add(i, "completed", [sentence(left="", right="の")])
            self.add(2 + i, "completed", [sentence(left="で", right="。", reading="チュウ")])
        self.add(20, "bulk", [sentence(1, left="", right="は"),  # sentence start supports ナカ
                              sentence(2, left="彼", right="。", reading="チュウ"),
                              sentence(3, left="", right="。"),  # left and right contradict
                              sentence(4, left="", right="は", reading="チュウ")])
        self.assertEqual(self.results(), {"20:1:0:1": "ナカ", "20:2:1:2": "チュウ"})

    def test_other_review_reasons_and_skipped_rows_are_preserved(self):
        for i in range(2):
            self.add(i, "completed", [sentence(), sentence(surface="方"), sentence(surface="行って"),
                                      sentence(surface="はいれば")])
        flags = dict(changes=[SUDACHI_READING_CHANGE, "First review of rendaku"])
        rows = [sentence(1), sentence(2, **flags), sentence(3, review=["unsure"]),
                sentence(4, web_evidence={"note": "source"}), sentence(5, surface="方"),
                sentence(6, surface="行って"), sentence(7, surface="はいれば"),
                dict(sentence(8), known_names=[{"span": [0, 2]}]), sentence(9), sentence(10),
                dict(sentence(11), status="skip_source"), sentence(12, changes=[]),
                sentence(13, dictionary_mismatch=["チュウ"]), sentence(14, split_suggestions=[{}]),
                sentence(15, context_reading="ナカ"), sentence(16, inflection_mismatch=["チュウ"])]
        self.add(20, "bulk", rows)
        self.index.update(first_reading_cues={"20:9:1": 1}, reading_omission_cues={"20:10:1:2": {}})
        self.assertEqual(self.results(), {"20:1:1:2": "ナカ"})

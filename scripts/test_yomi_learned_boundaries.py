import unittest
from unittest.mock import Mock, patch

import yomi_learned_boundaries as boundaries
from train_yomi_learned_boundaries import learn


def spans(*words):
    result = []
    start = 0
    for word in words:
        result.append((start, start + len(word), word))
        start += len(word)
    return result


def example(number, old, new):
    return number, 1, [(word, None) for word in old], [(word, None, 0) for word in new]


class LearnedBoundariesTest(unittest.TestCase):
    def test_review_history_cannot_restore_an_excluded_headword(self):
        votes = [example(n, ["私", "自身"], ["私自身"]) for n in range(10)]
        self.assertEqual(learn(votes)["joins"], [])
        # An older model can still contain the join.
        self.assertFalse(boundaries.allow_join("私自身", "^", "が"))

    def test_repeated_occurrences_are_not_independent_votes(self):
        repeated = [example(1, ["業", "者"], ["業者"])] * 5
        self.assertEqual(learn(repeated)["joins"], [])
        opposite = [example(n, ["業", "者"], ["業", "者"]) for n in range(2, 10)]
        self.assertEqual(learn(repeated + opposite)["joins"], [])
        # A strong initial trigram is useful even if the layout elsewhere differs.
        initial = [example(n, ["で", "も", "例"], ["でも", "例"]) for n in range(1, 5)]
        elsewhere = [example(n, ["誰", "で", "も", "例"], ["誰", "で", "も", "例"]) for n in range(5, 20)]
        self.assertEqual(learn(initial + elsewhere)["joins"], [("で", "も", "^", "")])

    def test_competing_unigram_overrides_a_possible_katakana_split(self):
        rows = [example(n, ["ヨガ", "レッスン"], ["ヨガ", "レッスン"]) for n in range(1, 5)]
        rows.append(example(5, ["ヨガレッスン"], ["ヨガレッスン"]))
        model = learn(rows)
        self.assertEqual(model["keep"], ["ヨガレッスン"])
        self.assertIsNone(boundaries.katakana_cut("メロディオン", {"メロディ", "オン"}))
        self.assertIsNone(boundaries.katakana_cut("アイウエオカ", {"アイ", "ウエオカ", "アイウ", "エオカ"}))
        self.assertIsNone(boundaries.katakana_cut("アイウエオカ", {"ア", "イウエオカ"}))

    def test_particle_guards_and_span_integrity(self):
        joins = {("なん", "て"): {("", "")}, ("ど", "も"): {("", "")}, ("で", "も"): {("^", ""), ("", "ね")}}
        with patch.object(boundaries, "rules", return_value=(joins, set(), set())):
            for layout in (("誰", "で", "も", "ね"), ("で", "も", "あります"), ("で", "も", "ない"),
                           ("なん", "て", "言う"), ("なん", "て", "いうか"), ("で", "は", "ない"),
                           ("と", "言え", "ど", "も")):
                self.assertEqual(boundaries.apply_learned_boundaries(spans(*layout), [], []), spans(*layout))
            units = spans("なん", "て", "話")
            self.assertEqual(boundaries.apply_learned_boundaries(units, [], []), spans("なんて", "話"))
            self.assertEqual(boundaries.apply_learned_boundaries(units, [], [(1, 3)]), units)

    def test_only_split_unknown_katakana_tokens(self):
        def token(word_id, oov=False):
            m = Mock()
            m.begin.return_value = 0
            m.end.return_value = 6
            m.is_oov.return_value = oov
            m.word_id.return_value = word_id
            return [m]

        parts = {"フル", "マラソン", "プロ", "ファイル"}
        with patch.object(boundaries, "rules", return_value=({}, parts, set())):
            source = spans("フルマラソン")
            self.assertEqual(boundaries.apply_learned_boundaries(source, token(0x0fffffff), []),
                             spans("フル", "マラソン"))
            self.assertEqual(boundaries.apply_learned_boundaries(source, token(-1, True), []),
                             spans("フル", "マラソン"))
            known = spans("プロファイル")
            self.assertEqual(boundaries.apply_learned_boundaries(known, token(42), []), known)
            # A later explicit join is protected when there is no matching raw span.
            self.assertEqual(boundaries.apply_learned_boundaries(source, [], []), source)
            self.assertEqual(boundaries.apply_learned_boundaries(source, token(0x0fffffff), [(0, 6)]), source)


if __name__ == "__main__":
    unittest.main()

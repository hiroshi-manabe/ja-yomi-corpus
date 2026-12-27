"""Human corrections to a checked numeral and counter should travel together."""

from copy import deepcopy
import unittest
from unittest.mock import patch

from build_yomi_pages import mark_first_kanji_counter_reviews
from yomi_rendaku_overrides import COUNTER_WITHDRAWN, record_overrides, refresh_overrides
from yomi_rendaku_review import (FIRST_KANJI_COUNTER_REVIEW, HUMAN_RENDAKU_CONFLICT,
                                 kanji_counter_override, kanji_counter_review_key)


def example(number="二十", left="ニジュウ", counter="キロ", right="キロ"):
    key = kanji_counter_review_key(number, counter, left, right)
    units = []
    start = 0
    for surface, reading in ((number, left), (counter, right)):
        target = surface != reading
        ruby = [[0, len(surface), reading]] if target else []
        units.append(dict(start=start, end=start + len(surface), surface=surface, reading=reading, target=target,
                          ruby=ruby, choices=[dict(reading=reading, ruby=ruby)] if target else [],
                          kanji_counter_review_key=key, changes=[FIRST_KANJI_COUNTER_REVIEW], review=[]))
        start += len(surface)
    return dict(number=3, status="draft", text=number + counter, units=units)


def record(state, before, after, action="reading", **fields):
    op = dict(doc=8, sentence=3, op=action, **fields)
    if action == "reading":
        op.setdefault("span", [0, before["units"][0]["end"]])
    return record_overrides(state, {(8, 3): before}, {8: dict(sentences=[after])}, [op], lambda _: ())


def refresh(state, row):
    with patch("yomi_rendaku_overrides.collect_dictionary_evidence", return_value={}):
        return refresh_overrides(dict(state="bulk", sentences=[row]), state["rendaku_overrides"], None, lambda _: ())


class CounterOverrideTests(unittest.TestCase):
    def test_first_review_groups_validated_endings_even_if_all_are_cache_hits(self):
        rows = [example(), example("三十", "サンジュウ"), example("四十", "ヨンジュッ"),
                example("三百", "サンビャッ"), example("六百", "ロッピャッ"), example("八百", "ハッピャク")]
        receipts = []
        for i, row in enumerate(rows):
            row["number"] = i + 1
            for u in row["units"]:
                u.pop("kanji_counter_review_key")
                u["changes"] = []
            receipts.append(dict(number=i + 1, text=row["text"], units=[
                dict(span=[u["start"], u["end"]], surface=u["surface"], reading=u["reading"],
                     rendaku=dict(source="compound_cache", counter=True, reading=u["reading"])) for u in row["units"]]))
        seen = {}
        doc = dict(number=8, state="bulk", sentences=rows)
        self.assertTrue(mark_first_kanji_counter_reviews(doc, seen, dict(rows=receipts)))
        self.assertEqual(len(seen), 4)
        for first, row in zip([True, False, True, True, False, True], rows, strict=True):
            expected = [FIRST_KANJI_COUNTER_REVIEW] if first else []
            self.assertEqual([u["changes"] for u in row["units"]], [expected, expected])
        self.assertFalse(mark_first_kanji_counter_reviews(doc, seen))

    def test_fraction_only_quiets_the_counter(self):
        row = example("三", "サン", "分", "ブン")
        row["text"] += "の二"
        doc = dict(number=8, state="bulk", sentences=[row])
        mark_first_kanji_counter_reviews(doc, {})
        self.assertEqual([u["changes"] for u in row["units"]], [[FIRST_KANJI_COUNTER_REVIEW], []])

    def test_number_only_edit_and_plain_katakana(self):
        state, original, edited = {}, example(), example()
        edited["units"][0].update(reading="ニジュッ", changes=["Human review"])
        self.assertTrue(record(state, original, edited))
        key, value = kanji_counter_override("十", "キロ", "ジュッ", "キロ")
        self.assertEqual(state["rendaku_overrides"], {key: {"8:3:0:4": value}})
        irregular = {}
        self.assertTrue(record(irregular, example(left="ニジュー"), example(left="ニジュッ")))
        self.assertEqual(irregular, state)
        self.assertEqual(edited["units"][0]["changes"], ["Human review"])

        later = example("三十", "サンジュウ")
        left, right = later["units"]
        left["changes"].append("Boundary correction")
        right["review"].append("other")
        self.assertTrue(refresh(state, later))
        self.assertEqual(left["reading"], "サンジュッ")
        self.assertEqual(left["ruby"], [[0, 2, "サンジュッ"]])
        self.assertEqual([v["reading"] for v in left["choices"]], ["サンジュッ", "サンジュウ"])
        self.assertEqual(left["changes"], ["Boundary correction"])
        self.assertEqual((right["reading"], right["ruby"], right["choices"]), ("キロ", [], []))
        self.assertEqual((right["review"], right["changes"]), (["other"], []))
        expected = kanji_counter_review_key("三十", "キロ", "サンジュッ", "キロ")
        self.assertTrue(all(u["kanji_counter_human"] and u["kanji_counter_review_key"] == expected
                            for u in later["units"]))
        self.assertFalse(refresh(state, later))

    def test_both_sides_of_a_hundred_are_reprojected_atomically(self):
        state = {}
        before = example("三百", "サンビャク", "本", "ホン")
        after = example("三百", "サンビャッ", "本", "ポン")
        for u in after["units"]:
            u.pop("kanji_counter_review_key")
        self.assertTrue(record(state, before, after, "replace_units"))
        self.assertEqual(len(state["rendaku_overrides"]), 1)
        later = example("六百", "ロッピャク", "本", "ホン")
        original = deepcopy(later)
        with patch("yomi_rendaku_overrides.project", side_effect=[("ok", [(0, 2, "ロッピャッ")]), ("none", ())]):
            self.assertFalse(refresh(state, later))
        self.assertEqual(later, original)
        self.assertTrue(refresh(state, later))
        self.assertEqual([u["ruby"] for u in later["units"]], [[[0, 2, "ロッピャッ"]], [[0, 1, "ポン"]]])

    def test_counter_only_edit_conflicts_and_withdrawal(self):
        state, before = {}, example("十", "ジュッ", "本", "ホン")
        after = example("十", "ジュッ", "本", "ポン")
        self.assertTrue(record(state, before, after, span=[1, 2]))
        later = example("二十", "ニジュッ", "本", "ホン")
        key, competing = kanji_counter_override("十", "本", "ジュウ", "ホン")
        state["rendaku_overrides"][key]["9:3:0:2"] = competing
        self.assertTrue(refresh(state, later))
        self.assertEqual([u["review"] for u in later["units"]], [[HUMAN_RENDAKU_CONFLICT]] * 2)
        self.assertEqual([u["reading"] for u in later["units"]], ["ニジュッ", "ホン"])
        self.assertTrue(record_overrides(state, {}, {}, [dict(op="skip", doc=9)], lambda _: ()))
        self.assertTrue(refresh(state, later))
        self.assertEqual([u["review"] for u in later["units"]], [[], []])
        self.assertEqual([u["reading"] for u in later["units"]], ["ニジュッ", "ポン"])

    def test_retract_pair_on_skip_revert_or_boundary_change(self):
        for action in ("skip", "exclude", "revert", "split_reading", "replace_units"):
            with self.subTest(action=action):
                state, after = {}, example(left="ニジュッ")
                self.assertTrue(record(state, example(), after))
                self.assertTrue(record(state, after, dict(after, units=[]), action))
                self.assertNotIn("rendaku_overrides", state)

    def test_first_review_does_not_return_until_the_override_is_revoked(self):
        state, row = {}, example("三十", "サンジュウ")
        doc = dict(number=11, state="bulk", sentences=[row])
        self.assertTrue(record(state, example(), example(left="ニジュッ")))
        self.assertTrue(refresh(state, row))
        seen = {}
        self.assertFalse(mark_first_kanji_counter_reviews(doc, seen))
        self.assertEqual(seen, {})
        self.assertTrue(all(not u["changes"] for u in row["units"]))
        self.assertTrue(refresh_overrides(doc, {}, None, lambda _: ()))
        self.assertTrue(all(u["changes"] == [COUNTER_WITHDRAWN] for u in row["units"]))
        self.assertFalse(refresh_overrides(doc, {}, None, lambda _: ()))
        self.assertTrue(refresh(state, row))
        self.assertTrue(all(not u["changes"] for u in row["units"]))

    def test_no_override_for_unverified_protected_or_context_dependent_pairs(self):
        for counter, reading in [("品", "ピン"), ("分", "フン")]:
            before = example(counter=counter, right=reading)
            self.assertFalse(record({}, before, example(left="ニジュッ", counter=counter, right=reading)))
        state = {}
        self.assertTrue(record(state, example(), example(left="ニジュッ")))
        for changes in [dict(kanji_counter_review_key=None), dict(kanji_counter_review_key="stale"),
                        dict(start=3), dict(web_evidence={"source": "known"})]:
            row = example()
            row["units"][1].update(changes)
            self.assertFalse(record({}, row, example(left="ニジュッ")))
            self.assertFalse(refresh(state, row))
        self.assertFalse(record({}, example(), example(left="サンジュッ")))
        for changes in [dict(changes=["Human review"]), dict(split_suggestions=[dict(required=True)])]:
            row = example()
            row["units"][0].update(changes)
            self.assertFalse(refresh(state, row))


if __name__ == "__main__":
    unittest.main()

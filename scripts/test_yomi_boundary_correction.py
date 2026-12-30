import unittest
from itertools import accumulate, pairwise
from unittest.mock import patch

from sudachipy import Config, Dictionary, SplitMode

from interword_space import proposed_word_join
from yomi_boundary_correction import (
    INSTRUCTION, TARGET_INSTRUCTION, apply_proposal, ask, ask_boundary, recheck_sources, run, validate_proposal,
)
from yomi_boundary_pilot import BOUNDARY_QUOTE_INSTRUCTION, boundary_view
from yomi_lexicon import annotation_dictionary
from yomi_reading_pilot import prepare_rows, run as run_reading
from yomi_segmentation import prepare_annotation
from yomi_test_fixtures import fixed_sudachi_dictionary, prepare_fixed_annotation


class BoundaryCorrectionTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.dictionary = annotation_dictionary()
        cls.tokenizer = cls.dictionary.create()

    def apply(self, original, before, after, faces=(), *, target=None):
        cuts = accumulate(map(len, original), initial=0)
        prepared = dict(text="".join(original), kaomoji_spans=faces,
                        units=[(start, end, word) for (start, end), word in zip(pairwise(cuts), original)])
        raw = self.tokenizer.tokenize(prepared["text"], SplitMode.B)
        return apply_proposal(prepared, dict(before=before, after=after), self.dictionary, raw, target=target)

    def test_quarantine_blocks_only_the_locked_occurrence(self):
        from yomi_boundary_correction import correction_batches
        loops = [dict(span=[0, 3])]
        normal, locked = dict(number=1), dict(number=2, loops=loops)
        self.assertEqual(list(correction_batches([locked, normal])), [[normal], [locked]])
        text = "水戸泉と水戸泉"
        units = [(0, 3, "水戸泉"), (3, 4, "と"), (4, 7, "水戸泉")]
        prepared = dict(text=text, units=units, kaomoji_spans=[])
        api = list(units)
        result, applied, blocked = apply_proposal(prepared, dict(before=["水戸泉"], after=["水戸", "泉"]),
                self.dictionary, self.tokenizer.tokenize(text, SplitMode.B), api_units=api, loops=loops)
        self.assertEqual(result, api)
        self.assertEqual(result[0], units[0])
        self.assertEqual(applied, [[4, 7]])
        self.assertEqual(blocked, [dict(span=[0, 3], reason="quarantined_boundary")])

    def test_parenthesized_markers_stay_whole_after_boundary_review(self):
        for marker in ("（苦笑）", "(株）"):
            prepared = prepare_fixed_annotation(marker)
            api = list(prepared["units"])
            proposal = dict(before=[marker], after=[marker[0], marker[1:-1], marker[-1]])
            result, applied, blocked = apply_proposal(prepared, proposal, self.dictionary,
                self.tokenizer.tokenize(marker, SplitMode.B), api_units=api)
            self.assertEqual(result, [(0, len(marker), marker)])
            self.assertFalse(applied)
            self.assertEqual(blocked, [dict(span=[0, len(marker)], reason="protected_structural_boundary")])

    def test_one_proposal_fixes_both_exact_matches(self):
        units, applied, blocked = self.apply(["内", "分泌", "と", "内", "分泌"], ["内", "分泌"], ["内分泌"])
        self.assertEqual([s for _, _, s in units], ["内分泌", "と", "内分泌"])
        self.assertEqual(applied, [[0, 3], [4, 7]])
        self.assertFalse(blocked)

    def test_distinct_edits_can_share_a_flagged_span(self):
        name = list("蝦怒川情雨")
        target = dict(spans=[[0, 5]])
        units, applied, blocked = self.apply(name + ["ちゃん", "巻"], name + ["ちゃん"],
                                            ["蝦怒川", "情雨", "ちゃん"], target=target)
        self.assertEqual([s for _, _, s in units], ["蝦怒川", "情雨", "ちゃん", "巻"])
        self.assertEqual(applied, [[0, 3], [3, 5]])
        self.assertFalse(blocked)
        units, applied, blocked = self.apply(name + ["ちゃん", "巻"], name + ["ちゃん"],
                                            ["蝦怒川", "情雨ちゃん"], target=target)
        self.assertEqual([s for _, _, s in units], name + ["ちゃん", "巻"])
        self.assertFalse(applied)
        self.assertEqual([item["reason"] for item in blocked], ["outside_flagged_span"])

    def test_exact_repetition_outside_the_quote_is_blocked(self):
        units, applied, blocked = self.apply(["内", "分泌", "と", "内", "分泌"],
                                            ["内", "分泌"], ["内分泌"], target=dict(spans=[[4, 7]]))
        self.assertEqual([s for _, _, s in units], ["内", "分泌", "と", "内分泌"])
        self.assertEqual(applied, [[4, 7]])
        self.assertEqual(blocked, [dict(span=[0, 3], reason="outside_flagged_span")])

    @patch("yomi_boundary_correction.ask")
    def test_partial_rescreen_preserves_the_valid_answers(self, query):
        query.return_value = {"1": "OK", "3": "OK"}, dict(cached=True, usage=None)
        calls = []
        labels, failed = ask_boundary(None, {"1": "一。", "2": "二。", "3": "三。"},
                                      BOUNDARY_QUOTE_INSTRUCTION, calls, "rescreen")
        self.assertEqual(labels, {"1": "OK", "3": "OK"})
        self.assertEqual(failed, {"2"})
        query.assert_called_once()

    def test_identical_redundant_edits_are_accepted_with_their_anchor(self):
        original = ["内", "分泌", "と", "内", "分泌"]
        units, applied, _ = self.apply(original, original, ["内分泌", "と", "内分泌"])
        self.assertEqual([s for _, _, s in units], ["内分泌", "と", "内分泌"])
        self.assertEqual(applied, [[0, 3], [4, 7]])
        with self.assertRaisesRegex(ValueError, "no_exact_match"):
            self.apply(original, ["内", "分泌", "を", "内", "分泌"], ["内分泌", "を", "内分泌"])
        with self.assertRaisesRegex(ValueError, "multiple_edits"):
            self.apply(["内", "分泌", "と", "正", "宗"], ["内", "分泌", "と", "正", "宗"],
                       ["内分泌", "と", "正宗"])

    def test_verified_compound_and_date_stay_intact(self):
        _, applied, blocked = self.apply(["露天", "風呂", "も", "ありました", "。"],
                                         ["露天", "風呂"], ["露天風呂"])
        self.assertFalse(applied)
        self.assertEqual(blocked[0]["reason"], "dictionary_supported_b_split")
        _, applied, blocked = self.apply(["1日", "に"], ["1日"], ["1", "日"])
        self.assertFalse(applied)
        self.assertEqual(blocked[0]["reason"], "protected_numeric_boundary")

    def test_dictionary_boundary_receipt_records_blocked_and_applied_joins(self):
        text = "露天風呂もありました。"
        raw = self.tokenizer.tokenize(text, SplitMode.B)
        prepared = prepare_annotation(text, lambda _: raw)
        proposal = {"1": dict(before=["露天", "風呂"], after=["露天風呂"])}
        for tokens, outcome, reason in ((raw, "blocked", "all_matches_blocked"), ([], "applied", None)):
            with self.subTest(outcome=outcome):
                state = dict(number=1, prepared=prepared, raw=tokens, target=None, seen=set())
                record, _, failure = validate_proposal(state, self.dictionary, proposal, ())
                self.assertEqual(failure, reason)
                evidence, = record["dictionary_overrides"]
                self.assertEqual(evidence, dict(span=[0, 4], surface="露天風呂", split=["露天", "風呂"],
                                                reading="ロテンブロ", removed_cuts=[2], outcome=outcome))

    def test_whitespace_and_kaomoji_cannot_be_joined_across(self):
        for middle, faces in [(" ", ()), ("(^_^)", ((1, 6),))]:
            with self.subTest(middle=middle):
                _, applied, blocked = self.apply(["前", middle, "後"], ["前", "後"], ["前後"], faces)
                self.assertFalse(applied)
                self.assertEqual(blocked[0]["reason"], "omitted_kaomoji_or_source_whitespace")

    def test_only_horizontal_spaces_inside_lexical_words_qualify(self):
        tokenize = lambda text: self.tokenizer.tokenize(text, SplitMode.B)
        self.assertTrue(proposed_word_join("シル　エット", "シルエット", tokenize))
        for before, after in (("山田 太郎", "山田太郎"), ("わか\nる", "わかる"), ("Web サイト", "Webサイト")):
            with self.subTest(before=before):
                self.assertFalse(proposed_word_join(before, after, tokenize))

    @patch("yomi_boundary_correction.APIQueryCache")
    @patch("yomi_boundary_correction.ask")
    def test_inside_word_spaces_are_compacted_only_for_boundary_rechecks(self, ask, _):
        text = "わか るように記録し、共有できるようにな っています。"
        tokenize = lambda text: self.tokenizer.tokenize(text, SplitMode.B)
        prepared = prepare_annotation(text, tokenize)
        screening = dict(rows=[dict(number=1, text=text, api_view=boundary_view(prepared)[0],
                                    answer={"boundary": "REVIEW: わか る", "grammar": "OK"})])
        ask.side_effect = [
            ({"1": dict(before=["わか", "る"], after=["わかる"])}, {}),
            ({"1": "REVIEW: な って"}, {}),
            ({"1": dict(before=["な", "って"], after=["なって"])}, {}),
            ({"1": "OK"}, {}),
        ]
        intake = dict(rows=[dict(number=1, text=text, skip=False)])
        repairs = run(screening, intake)
        row, = repairs["rows"]
        self.assertEqual(row["status"], "cleared")
        self.assertEqual(row["units"], prepared["units"])
        self.assertEqual([item["before"] for item in row["source_space_joins"]], ["わか る", "な って"])
        self.assertIn("わかる", ask.call_args_list[1].args[1]["1"])
        next_correction = ask.call_args_list[2].args[1]["1"]
        self.assertIn("わか る", next_correction["protected"])
        self.assertIn("わか", next_correction["units"])
        self.assertNotIn("わかる", next_correction["units"])
        self.assertIn("なって", ask.call_args_list[3].args[1]["1"])
        skipped, = prepare_rows(screening, repairs, intake, self.tokenizer)
        self.assertEqual(skipped["reason"]["kind"], "space_inside_word")
        self.assertEqual((skipped["status"], skipped["text"]), ("skip_source", text))
        draft, = prepare_rows(screening, repairs, intake, self.tokenizer, retain_source_skips=True)
        self.assertEqual(draft["status"], "draft")
        self.assertEqual("".join(unit["surface"] for unit in draft["units"]), text)

    def test_boundary_proposals_cannot_attach_an_ordinary_numeral(self):
        _, applied, blocked = self.apply(["1", "度"], ["1", "度"], ["1度"])
        self.assertFalse(applied)
        self.assertEqual(blocked[0]["reason"], "protected_numeric_boundary")
        _, applied, blocked = self.apply(["２", "万", "７１９１", "件"], ["万", "７１９１"], ["万７１９１"])
        self.assertFalse(applied)
        self.assertEqual(blocked[0]["reason"], "protected_numeric_boundary")

    def test_numeric_normalization_keeps_the_new_boundary_after_an_ordinary_counter(self):
        units, applied, blocked = self.apply(["1", "本入り", "です", "。"], ["1", "本入り"], ["1本", "入り"])
        self.assertEqual([surface for _, _, surface in units], ["1", "本", "入り", "です", "。"])
        self.assertEqual(applied, [[0, 4]])
        self.assertEqual(blocked, [dict(span=[0, 4], reason="protected_numeric_boundary")])

    @patch("yomi_boundary_correction.ask")
    def test_counter_exception_can_replace_a_mistaken_split_and_receive_a_reading(self, ask):
        for digit in ("1", "１"):
            with self.subTest(digit=digit):
                counter = digit + "つ"
                text = counter + counter + "よく見てください。"
                prepared = prepare_annotation(text, lambda s: self.tokenizer.tokenize(s, SplitMode.B))
                self.assertEqual([surface for _, _, surface in prepared["units"][:3]], [counter, digit, "つよく"])
                screening = dict(rows=[dict(number=1, text=text, api_view=boundary_view(prepared)[0],
                                            answer={"boundary": f"REVIEW: {digit} つよく", "grammar": "OK"})])
                ask.side_effect = [
                    ({"1": dict(before=[digit, "つよく"], after=[counter, "よく"])}, {}),
                    ({"1": "OK"}, {}),
                ]
                intake = dict(rows=[dict(number=1, text=text, skip=False)])
                repairs = run(screening, intake)
                repair, = repairs["rows"]
                self.assertEqual(repair["status"], "cleared")
                self.assertEqual([surface for _, _, surface in repair["units"][:3]], [counter, counter, "よく"])
                self.assertFalse(repair["rounds"][0]["blocked"])
                draft, = prepare_rows(screening, repairs, intake, self.tokenizer)
                self.assertEqual([unit["surface"] for unit in draft["units"][:3]], [counter, counter, "よく"])
                self.assertTrue(all("number" in unit for unit in draft["units"][:2]))

    @patch("yomi_boundary_correction.ask")
    def test_percentage_join_only_changes_the_recheck_view(self, ask):
        for numeral, sign in (("6.1", "%"), ("６．１", "％")):
            with self.subTest(numeral=numeral):
                text = numeral + sign + "増えた。"
                prepared = prepare_annotation(text, lambda s: self.tokenizer.tokenize(s, SplitMode.B))
                screening = dict(rows=[dict(number=1, text=text, api_view=boundary_view(prepared)[0],
                                            answer={"boundary": f"REVIEW: {numeral} {sign}", "grammar": "OK"})])
                ask.side_effect = [
                    ({"1": dict(before=[numeral, sign], after=[numeral + sign])}, {}),
                    ({"1": "OK"}, {}),
                ]
                repairs = run(screening)
                row, = repairs["rows"]
                self.assertEqual(row["status"], "cleared")
                self.assertEqual(row["units"], prepared["units"])
                self.assertEqual(row["rounds"][0]["rescreen_view"], numeral + sign + " 増えた 。")
                self.assertEqual(row["rounds"][0]["blocked"], [
                    dict(span=[0, len(numeral) + 1], reason="protected_numeric_boundary")])
                intake = dict(rows=[dict(number=1, text=text, skip=False)])
                draft, = prepare_rows(screening, repairs, intake, self.tokenizer)
                self.assertEqual([(unit["surface"], unit.get("number")) for unit in draft["units"][:2]],
                                 [(numeral, None), (sign, None)])

    def test_symbol_readings_survive_join_proposals(self):
        for prefix, pair in (([], ["㈱", "東京"]), ([], ["いただき", "〼"]),
                             (["4", "/", "3"], ["㊐", "も"]), ([], ["100", "㎞"])):
            with self.subTest(pair=pair):
                units, applied, blocked = self.apply(prefix + pair, pair, ["".join(pair)])
                self.assertEqual([s for _, _, s in units], prefix + pair)
                self.assertFalse(applied)
                self.assertTrue(blocked)

    def test_digit_list_join_only_changes_the_recheck_view(self):
        for left, right in (("34", "5"), ("３４", "５"), ("34", "５")):
            text = left + "、" + right + "歳。"
            raw = self.tokenizer.tokenize(text, SplitMode.B)
            prepared = prepare_annotation(text, lambda _: raw)
            for before in ([left, "、", right], [left, "、"], ["、", right]):
                with self.subTest(before=before):
                    view = list(prepared["units"])
                    proposal = dict(before=before, after=["".join(before)])
                    units, applied, blocked = apply_proposal(prepared, proposal, self.dictionary, raw, api_units=view)
                    self.assertEqual([part[2] for part in units], [left, "、", right, "歳", "。"])
                    self.assertIn("".join(before), [part[2] for part in view])
                    self.assertFalse(applied)
                    self.assertEqual([item["reason"] for item in blocked], ["protected_numeric_boundary"])

    def test_numeric_comma_does_not_block_an_adjacent_repair(self):
        before = ["34", "、", "5", "歳の"]
        units, applied, blocked = self.apply(before, before, ["34、5歳", "の"])
        self.assertEqual([part[2] for part in units], ["34", "、", "5", "歳", "の"])
        self.assertTrue(applied)
        self.assertEqual([item["reason"] for item in blocked], ["protected_numeric_boundary"])

    def test_normalizing_percent_boundaries_keeps_other_changes_in_the_proposal(self):
        before = ["6.1", "%", "の", "内", "分泌"]
        after = ["6.1%", "の", "内分泌"]
        units, applied, blocked = self.apply(before + ["。"], before, after, target=dict(spans=[[0, 8]]))
        self.assertEqual([unit[2] for unit in units], ["6.1", "%", "の", "内分泌", "。"])
        self.assertEqual(applied, [[5, 8]])
        self.assertEqual(blocked, [dict(span=[0, 4], reason="protected_numeric_boundary")])

    def test_a_percentage_sign_stays_separate_from_the_following_word(self):
        units, applied, blocked = self.apply(["6.1", "%", "増", "。"], ["%", "増"], ["%増"])
        self.assertEqual([unit[2] for unit in units], ["6.1", "%", "増", "。"])
        self.assertFalse(applied)
        self.assertEqual(blocked, [dict(span=[3, 5], reason="protected_numeric_boundary")])

    def test_boundary_proposals_cannot_split_an_ordinal(self):
        _, applied, blocked = self.apply(["21st", "シーズン"], ["21st"], ["2", "1st"])
        self.assertFalse(applied)
        self.assertEqual(blocked[0]["reason"], "protected_numeric_boundary")

    @patch("yomi_boundary_correction.ask")
    def test_policy_only_merge_keeps_stored_units_and_allows_a_later_edit(self, ask):
        text = "２本の内分泌の本。"
        prepared = prepare_annotation(text, lambda s: self.tokenizer.tokenize(s, SplitMode.B))
        screening = dict(rows=[dict(number=1, text=text, api_view=boundary_view(prepared)[0],
                                    answer={"boundary": "REVIEW: ２ 本", "grammar": "OK"})])
        ask.side_effect = [
            ({"1": dict(before=["２", "本"], after=["２本"])}, {}),
            ({"1": "REVIEW: 内 分泌"}, {}),
            ({"1": dict(before=["内", "分泌"], after=["内分泌"])}, {}),
            ({"1": "OK"}, {}),
        ]
        row, = run(screening)["rows"]
        self.assertEqual(row["status"], "cleared")
        self.assertEqual([unit[2] for unit in row["units"]], ["２", "本", "の", "内分泌", "の", "本", "。"])
        self.assertEqual(row["rounds"][0]["policy_overrides"][0]["reason"], "protected_numeric_boundary")
        self.assertEqual(ask.call_args_list[2].args[1]["1"]["units"][:3], ["２本", "の", "内"])

    @patch("yomi_reading_pilot.assign_prepared_rows", side_effect=lambda rows: rows)
    @patch("yomi_boundary_correction.recheck_sources", return_value=[])
    @patch("yomi_boundary_correction.ask")
    def test_policy_only_splits_loop_into_review_with_reading_targets(self, ask, _, _assign):
        for text, before, after, reason in (
            ("14日に行った。", "14日", ["14", "日"], "protected_numeric_boundary"),
            ("ひさしぶりー、元気ですか。", "ひさしぶりー", ["ひさしぶり", "ー"], "protected_structural_boundary"),
        ):
            with self.subTest(text=text):
                prepared = prepare_annotation(text, lambda s: self.tokenizer.tokenize(s, SplitMode.B))
                screening = dict(rows=[dict(number=1, text=text, api_view=boundary_view(prepared)[0],
                                            answer={"boundary": f"REVIEW: {before}", "grammar": "OK"})])
                ask.side_effect = [
                    ({"1": dict(before=[before], after=after)}, {}),
                    ({"1": "REVIEW: " + " ".join(after)}, {}),
                    ({"1": dict(before=after, after=[before])}, {}),
                    ({"1": "OK"}, {}),
                ]
                repairs = run(screening)
                row, = repairs["rows"]
                self.assertEqual((row["status"], row["reason"]), ("review", "segmentation_loop"))
                self.assertEqual(row["units"], prepared["units"])
                override, = row["rounds"][0]["policy_overrides"]
                self.assertEqual(override["reason"], reason)
                draft, = run_reading(screening, repairs, dict(rows=[dict(number=1, text=text, skip=False)]))
                self.assertEqual(draft["status"], "draft")
                self.assertEqual(draft["tentative_boundary"]["spans"], [[0, len(before)]])
                self.assertEqual(draft["units"][0]["surface"], before)
                self.assertTrue(any("number" in unit for unit in draft["units"]))

    def test_short_designation_boundaries_follow_the_meaning(self):
        for text, expected in (
            ("録音機のT3を試した。", ["T", "3"]),
            ("F1キーを押した。", ["F", "1"]),
            ("Ｆ１日本グランプリを見た。", ["Ｆ１"]),
        ):
            with self.subTest(text=text):
                raw = self.tokenizer.tokenize(text, SplitMode.B)
                prepared = prepare_annotation(text, lambda _: raw)
                self.assertEqual([s for _, _, s in prepared["units"] if s in expected], expected)
        _, applied, blocked = self.apply(["T", "3", "を"], ["T", "3"], ["T3"])
        self.assertFalse(applied)
        self.assertEqual(blocked[0]["reason"], "protected_numeric_boundary")
        _, applied, blocked = self.apply(["F1", "レース"], ["F1"], ["F", "1"])
        self.assertFalse(applied)
        self.assertEqual(blocked[0]["reason"], "protected_numeric_boundary")

    def test_hyphenated_designation_boundaries_are_protected(self):
        for before, after in (
            (["E", "-", "3"], ["E-3"]),
            (["20", "-", "SMA"], ["20-SMA"]),
            (["Wi-Fi"], ["Wi", "-", "Fi"]),
            (["non-no"], ["non", "-", "no"]),
            (["7-Eleven"], ["7", "-", "Eleven"]),
        ):
            with self.subTest(before=before):
                _, applied, blocked = self.apply([*before, "を"], before, after)
                self.assertFalse(applied)
                self.assertEqual(blocked[0]["reason"], "protected_numeric_boundary")

    def test_digit_letter_word_can_enter_the_dictionary_candidate_workflow(self):
        units, applied, blocked = self.apply(["4", "K", "映像"], ["4", "K"], ["4K"])
        self.assertEqual([surface for _, _, surface in units], ["4K", "映像"])
        self.assertTrue(applied)
        self.assertFalse(blocked)

    def test_boundary_proposals_preserve_grouped_kanji_digits(self):
        text = "二○二四年。"
        raw = self.tokenizer.tokenize(text, SplitMode.B)
        prepared = prepare_annotation(text, lambda _: raw)
        for proposal in ({"before": ["二○二四"], "after": ["二", "○", "二四"]},
                         {"before": ["二○二四", "年"], "after": ["二○二四年"]}):
            with self.subTest(proposal=proposal):
                units, applied, blocked = apply_proposal(prepared, proposal, self.dictionary, raw)
                self.assertEqual(units, prepared["units"])
                self.assertFalse(applied)
                self.assertEqual(blocked[0]["reason"], "protected_numeric_boundary")

    def test_place_boundaries_survive_recheck_with_or_without_sudachi_number_joining(self):
        unjoined = Dictionary(config=Config(pathRewritePlugin=[]), dict="core").create()
        for parts in (["二十"], ["二十", "一"], ["百", "二十", "三"],
                      ["二十", "三", "万", "三千", "五百", "六十", "七"]):
            numeral = "".join(parts)
            text = numeral + "円。"
            for tokenizer in (fixed_sudachi_dictionary().create(), unjoined):
                raw = tokenizer.tokenize(text, SplitMode.B)
                prepared = prepare_annotation(text, lambda _: raw)
                self.assertEqual([u[2] for u in prepared["units"]], parts + ["円", "。"])
                for before, after in ((parts, [numeral] if len(parts) > 1 else list(numeral)),
                                      ([parts[-1], "円"], [parts[-1] + "円"])):
                    with self.subTest(before=before, after=after):
                        api_units = list(prepared["units"])
                        units, applied, blocked = apply_proposal(
                            prepared, dict(before=before, after=after), self.dictionary, raw, api_units=api_units)
                        self.assertEqual(units, prepared["units"])
                        self.assertFalse(applied)
                        start = text.index("".join(before))
                        self.assertEqual(blocked, [
                            dict(span=[start, start + len("".join(before))], reason="protected_numeric_boundary")])
                        self.assertEqual([u[2] for u in api_units if start <= u[0]][:len(after)], after)

    @patch("yomi_boundary_correction.recheck_sources")
    @patch("yomi_boundary_correction.ask")
    def test_accepted_boundary_is_independent_of_confirmed_source_skip(self, ask, recheck):
        text = "子張が伸という帯に書き付けた。"
        tokenizer = fixed_sudachi_dictionary().create()
        prepared = prepare_fixed_annotation(text)
        evidence = dict(before="伸", after="紳", reason="帯を指す語の誤変換")
        screening = dict(rows=[dict(number=30286, text=text, api_view=boundary_view(prepared)[0],
                                    answer=dict(boundary="REVIEW: 子 張", grammar="REVIEW"),
                                    source_confirmation=evidence)])
        intake = dict(rows=[dict(number=30286, text=text, skip=False)])
        ask.side_effect = [
            ({"30286": dict(before=["子", "張"], after=["子張"])}, {}),
            ({"30286": "OK"}, {}),
        ]

        def confirm(rows, _cache):
            rows[0]["source_recheck"] = dict(status="skip", evidence=evidence)
            return []

        recheck.side_effect = confirm
        with patch("yomi_boundary_correction.annotation_dictionary", fixed_sudachi_dictionary):
            repairs = run(screening, intake, defer_skips=True)
        repair, = repairs["rows"]
        self.assertEqual(repair["status"], "cleared")
        self.assertEqual(repair["source_recheck"]["status"], "skip")
        skipped, = prepare_rows(screening, repairs, intake, tokenizer)
        self.assertEqual((skipped["status"], skipped["reason"]), ("skip_source", evidence))
        restored, = prepare_rows(screening, repairs, intake, tokenizer, retain_source_skips=True)
        self.assertEqual(restored["units"][0]["surface"], "子張")
        self.assertNotIn("tentative_boundary", restored)

    def test_overlapping_matches_are_rejected(self):
        with self.assertRaisesRegex(ValueError, "overlapping_matches"):
            self.apply(["あ", "あ", "あ"], ["あ", "あ"], ["ああ"])

    @patch("yomi_boundary_correction.recheck_sources")
    @patch("yomi_boundary_correction.ask")
    def test_boundary_ok_retains_independent_source_confirmation(self, ask, recheck):
        text = "千葉学園のインターシップ。"
        prepared = prepare_annotation(text, lambda s: self.tokenizer.tokenize(s, SplitMode.B))
        source_issue = dict(before="インターシップ", after="インターンシップ", reason="脱字の疑い")
        screening = dict(rows=[dict(number=1, text=text, api_view=boundary_view(prepared)[0],
                                    answer=dict(boundary="REVIEW: 千葉 学園", grammar="OK"),
                                    source_confirmation=source_issue)])
        ask.side_effect = [
            ({"1": dict(before=["千葉", "学園"], after=["千葉学園"])}, {}),
            ({"1": "OK"}, {}),
        ]

        def unconfirmed(rows, _cache):
            rows[0]["source_recheck"] = dict(status="unconfirmed")
            return []

        recheck.side_effect = unconfirmed
        row, = run(screening)["rows"]
        self.assertEqual(row["reason"], "source_confirmation_pending")
        self.assertEqual(row["source_confirmation"], source_issue)
        self.assertEqual(row["rounds"][-1]["rescreen"], "OK")

    @patch("yomi_boundary_correction.APIQueryCache")
    @patch("yomi_boundary_correction.ask")
    def test_review_continues_until_both_boundary_edits_clear(self, ask, _):
        text = "三日月が山に沈んだとき、熾天使が現れた。"
        prepared = prepare_fixed_annotation(text)
        screening = dict(grammar=True, rows=[
            dict(number=1, text=text, api_view=boundary_view(prepared)[0],
                 answer={"boundary": "REVIEW: 三 日 月", "grammar": "OK"}),
        ])
        ask.side_effect = [
            ({"1": {"before": ["三", "日", "月"], "after": ["三日月"]}}, {}),
            ({"1": "REVIEW: 熾天 使"}, {}),
            ({"1": {"before": ["熾天", "使"], "after": ["熾天使"]}}, {}),
            ({"1": "OK"}, {}),
        ]
        with patch("yomi_boundary_correction.annotation_dictionary", fixed_sudachi_dictionary):
            row, = run(screening)["rows"]
        self.assertEqual(row["status"], "cleared")
        self.assertEqual(len(row["rounds"]), 2)
        self.assertEqual(ask.call_count, 4)
        for call in ask.call_args_list[1::2]:
            self.assertEqual(call.args[2], BOUNDARY_QUOTE_INSTRUCTION)
        for call, target in zip(ask.call_args_list[::2], ("三 日 月", "熾天 使"), strict=True):
            self.assertEqual(call.args[1]["1"]["target"], target)
            self.assertEqual(call.args[2], TARGET_INSTRUCTION)
        self.assertIn("三日月", ask.call_args_list[2].args[1]["1"]["units"])
        self.assertIn("熾天使", ask.call_args_list[3].args[1]["1"].split())

    @patch("yomi_boundary_correction.APIQueryCache")
    @patch("yomi_boundary_correction.ask")
    @patch("yomi_boundary_correction.recheck_sources", return_value=[])
    def test_omitted_proposal_leaves_a_flagged_sentence_in_review(self, recheck, ask, _):
        text = "熾天使が現れた。"
        prepared = prepare_annotation(text, lambda s: self.tokenizer.tokenize(s, SplitMode.B))
        screening = dict(rows=[
            dict(number=1, text=text, api_view=boundary_view(prepared)[0], answer="REVIEW"),
        ])
        ask.return_value = ({}, {})
        row, = run(screening)["rows"]
        self.assertEqual((row["status"], row["reason"]), ("review", "no_proposal_after_flag"))
        self.assertEqual(row["units"], prepared["units"])
        ask.assert_called_once()

    @patch("yomi_boundary_correction.chat_query")
    def test_only_correction_allows_an_omitted_id(self, query):
        def reply(cache, body, parse, *, validation_retries):
            self.assertEqual(validation_retries, 0)
            response = {"choices": [
                {"finish_reason": "stop", "message": {"content": "{}"}},
            ], "usage": {}}
            return parse(response), False

        query.side_effect = reply
        answers, _ = ask(None, {"1": {}}, INSTRUCTION)
        self.assertEqual(answers, {})
        with self.assertRaisesRegex(ValueError, "Incomplete boundary screening response"):
            ask(None, {"1": "熾天 使"}, "Return a screening verdict.")

    @patch("yomi_boundary_correction.APIQueryCache")
    @patch("yomi_boundary_correction.ask")
    @patch("yomi_boundary_correction.recheck_sources", return_value=[])
    def test_loop_returns_the_last_applied_boundaries_for_review(self, recheck, ask, _):
        text = "三日月が山に沈んだ。"
        prepared = prepare_fixed_annotation(text)
        screening = dict(rows=[dict(number=1, text=text, api_view=boundary_view(prepared)[0], answer="要確認")])
        ask.side_effect = [
            ({"1": {"before": ["三", "日", "月"], "after": ["三日月"]}}, {}),
            ({"1": "REVIEW: 三日月"}, {}),
            ({"1": {"before": ["三日月"], "after": ["三", "日", "月"]}}, {}),
            ({"1": "OK"}, {}),
        ]
        with patch("yomi_boundary_correction.annotation_dictionary", fixed_sudachi_dictionary):
            row, = run(screening)["rows"]
        self.assertEqual((row["status"], row["reason"]), ("review", "segmentation_loop"))
        self.assertEqual(row["units"][0], (0, 3, "三日月"))
        self.assertNotIn("applied", row["rounds"][-1])
        self.assertEqual(ask.call_count, 4)
        self.assertNotIn("validation_retries", row["rounds"][-1])
        self.assertEqual(row["loops"], [dict(span=[0, 3], alternative=["三", "日", "月"])])
        self.assertTrue(ask.call_args.args[1]["1"].startswith("[三日月] "))
        self.assertIn("Ignore spans", ask.call_args.args[2])

    @patch("yomi_boundary_correction.annotation_dictionary", fixed_sudachi_dictionary)
    @patch("yomi_boundary_correction.recheck_sources", return_value=[])
    @patch("yomi_boundary_correction.ask")
    def test_loop_allows_an_independent_correction_or_second_loop(self, ask, _):
        from yomi_reading_pilot import tentative_boundary
        text = "水戸泉と蝦怒川。"
        prepared = prepare_fixed_annotation(text)
        screening = dict(rows=[dict(number=1, text=text, api_view=boundary_view(prepared)[0],
                                    answer="REVIEW: 水戸 泉")])
        for second_loop in (False, True):
            ask.reset_mock()
            replies = [
                {"before": ["水戸", "泉"], "after": ["水戸泉"]}, "REVIEW: 水戸泉",
                {"before": ["水戸泉"], "after": ["水戸", "泉"]}, "REVIEW: 蝦 怒 川",
                {"before": ["蝦", "怒", "川"], "after": ["蝦怒川"]},
            ]
            if second_loop:
                replies.extend(["REVIEW: 蝦怒川", {"before": ["蝦怒川"], "after": ["蝦", "怒", "川"]}])
            ask.side_effect = [({"1": answer}, {}) for answer in replies + ["OK"]]
            row, = run(screening)["rows"]
            self.assertEqual(ask.call_args_list[4].args[1]["1"]["units"][0], "[水戸泉]")
            tentative = tentative_boundary(text, row, None)
            self.assertEqual([word for _, _, word in tentative["units"]], ["水戸泉", "と", "蝦怒川", "。"])
            self.assertEqual(tentative["spans"], [[0, 3], [4, 7]] if second_loop else [[0, 3]])
            self.assertEqual(row["status"], "review")
            if second_loop:
                self.assertEqual(ask.call_args.args[1]["1"], "[水戸泉] と [蝦怒川] 。")

    @patch("yomi_boundary_correction.APIQueryCache")
    @patch("yomi_boundary_correction.ask")
    def test_retries_invalid_proposal_and_rescreen_for_one_sentence(self, ask, _):
        text = "蝦怒川情雨ちゃん巻です。"
        prepared = prepare_annotation(text, lambda s: self.tokenizer.tokenize(s, SplitMode.B))
        screening = dict(rows=[dict(number=n, text=text, api_view=boundary_view(prepared)[0],
                                    answer="REVIEW: 蝦 怒 川 情 雨") for n in (1, 2)])
        valid = dict(before=list("蝦怒川情雨"), after=["蝦怒川", "情雨"])
        outside = dict(before=list("蝦怒川情雨") + ["ちゃん"], after=["蝦怒川", "情雨ちゃん"])
        ask.side_effect = [
            ({"1": outside, "2": valid}, {}),
            ({"1": None}, {}),
            ({"1": valid}, {}),
            ({"1": "REVIEW: absent quote", "2": "OK"}, {}),
            ({"1": "OK"}, {}),
        ]
        first, second = run(screening)["rows"]
        self.assertEqual(first["status"], "cleared")
        self.assertEqual(second["status"], "cleared")
        self.assertEqual([r["reason"] for r in first["rounds"][0]["validation_retries"]],
                         ["all_matches_blocked", "invalid_proposal"])
        self.assertEqual(len(first["rounds"][0]["rescreen_validation_retries"]), 1)
        self.assertTrue(all(set(ask.call_args_list[i].args[1]) == {"1"} for i in (1, 2, 4)))
        self.assertNotIn("validation_retries", second["rounds"][0])

    @patch("yomi_boundary_correction.APIQueryCache")
    @patch("yomi_boundary_correction.recheck_sources", return_value=[])
    @patch("yomi_boundary_correction.chat_query")
    def test_malformed_responses_share_the_proposal_retry_budget(self, query, _recheck, _cache):
        text = "熾天使が現れた。"
        prepared = prepare_annotation(text, lambda s: self.tokenizer.tokenize(s, SplitMode.B))
        screening = dict(rows=[dict(number=1, text=text, api_view=boundary_view(prepared)[0], answer="REVIEW")])
        replies = iter([{}, {"choices": [{"finish_reason": "stop", "message": {"content": '{"1":null}'}}]},
                        {"choices": [{"finish_reason": "length", "message": {"content": "{}"}}]}])

        def reply(cache, body, parse, *, validation_retries):
            self.assertEqual(validation_retries, 0)
            return parse(next(replies)), False

        query.side_effect = reply
        row, = run(screening)["rows"]
        self.assertEqual(query.call_count, 3)
        self.assertEqual((row["status"], row["reason"]), ("review", "invalid_correction_response"))
        self.assertEqual([r["reason"] for r in row["rounds"][0]["validation_retries"]],
                         ["invalid_correction_response", "invalid_proposal"])

    @patch("yomi_boundary_correction.screen_boundary_with_retries")
    def test_source_recheck_skips_defects_and_preserves_unresolved_boundaries(self, query):
        examples = [("絶対に行きたいない(^_^)。", "no_proposal_after_flag"),
                    ("蝦怒川情雨ちゃん巻です。", "multiple_edits"),
                    ("盛りだくさんでした。", "all_matches_blocked")]
        rows = []
        for number, (text, reason) in enumerate(examples, 1):
            prepared = prepare_annotation(text, lambda s: self.tokenizer.tokenize(s, SplitMode.B))
            rows.append(dict(number=number, text=text, status="review", reason=reason,
                             units=prepared["units"], kaomoji_spans=prepared["kaomoji_spans"],
                             rounds=[dict(target=dict(spans=[[0, 5]]))]))
        rows[2]["rounds"][0]["blocked"] = [dict(span=[0, 6], reason="dictionary_supported_b_split")]
        query.return_value = ({"1": dict(before="行きたいない", after="行きたくない", reason="Malformed negation"),
                              "2": "OK"}, [], [{}])
        self.assertEqual(recheck_sources(rows, None), [{}])
        self.assertEqual(set(query.call_args.args[2]), {"1", "2"})
        self.assertIn("(^_^)", query.call_args.args[2]["1"]["sentence"])
        self.assertEqual(query.call_args.args[2]["2"]["sentence"], rows[1]["text"])
        self.assertNotIn("source_recheck", rows[2])
        source = [dict(number=r["number"], text=r["text"]) for r in rows]
        screened = [dict(r, answer={"grammar": "OK", "boundary": "REVIEW"}) for r in source]
        for item in screened:
            prepared = prepare_annotation(item["text"], lambda text: self.tokenizer.tokenize(text, SplitMode.B))
            item["api_view"] = boundary_view(prepared)[0]
        drafts = prepare_rows(dict(rows=screened), dict(rows=rows),
                              dict(rows=[dict(r, skip=False) for r in source]), self.tokenizer)
        self.assertEqual([r["status"] for r in drafts], ["skip_source", "boundary_review", "draft"])
        self.assertEqual(drafts[0]["text"], rows[0]["text"])
        self.assertEqual(drafts[1]["tentative_boundary"]["source_recheck"], "ok")
        self.assertEqual(drafts[1]["tentative_boundary"]["units"], rows[1]["units"])

    @patch("yomi_boundary_correction.APIQueryCache")
    @patch("yomi_boundary_correction.ask")
    def test_source_defects_are_routed_before_boundary_repairs(self, ask, _):
        receipt = {"rows": [{"number": 95, "answer": {"boundary": "要確認", "grammar": "要確認"}}]}
        result = run(receipt)
        self.assertEqual(result["source_review"], [95])
        self.assertEqual(result["rows"], [])
        ask.assert_not_called()

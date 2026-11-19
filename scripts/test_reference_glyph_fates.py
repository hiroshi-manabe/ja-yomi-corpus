import unittest

from types import SimpleNamespace

from reference_glyph_fates import HIT, classify, form, match_mask, replacement


class GlyphFatesTest(unittest.TestCase):
    def test_fates_respect_local_privacy_and_actual_capped_span(self):
        eligible = {1: (8, 12), 3: (19, 33)}
        capped = [(19, 33)]
        self.assertEqual([classify(i, 4, {0}, eligible, capped) for i in [None, 0, 1, 2, 3]],
                         ["outside_any_fragment", "local_privacy_masked", "eligible_omitted_by_cap",
                          "fragment_ineligible", "selected"])
        self.assertEqual(classify(0, 1, {0}, {}, []), "all_fragments_privacy_masked")

    def test_surface_evidence_attaches_to_exact_hit(self):
        s = "掴んだ。摑む。武鉉。鉉。土瓶の鉉。"
        self.assertEqual([form(s, m) for m in HIT.finditer(s)], [
            "specified_okurigana", "one_of_two_reference_given_name_spellings",
            "other", "specified_vessel_expression"])

    def test_column_mask_leaves_distinct_graphic_variant_outside(self):
        import pyarrow as pa
        self.assertEqual(match_mask(pa.array(["掴む", "摑む", "鉉", "", "摑鉉"])).to_pylist(),
                         [False, True, True, False, True])

    def test_substitution_distinguishes_original_span_from_new_overlapping_span(self):
        parts = [SimpleNamespace(start=0, end=3)]
        def evaluate(s):
            self.assertEqual(s, "掴んだ")
            return [SimpleNamespace(start=0, end=2)], {"guarded": {0}}
        result = replacement("摑んだ", parts, {}, evaluate)
        self.assertTrue(result["original_span_ineligible_to_ineligible"])
        self.assertTrue(result["changed_targets_in_any_eligible_fragment"])
        self.assertFalse(result["unchanged_all_fragment_boundaries"])
        self.assertFalse(result["unchanged_entire_precap_eligibility"])

from collections import Counter
import unittest

import production_lexical_thinning as study
from thinning_pilot import Profile


class ProductionThinningTest(unittest.TestCase):
    def test_two_denominators_width_and_overlapping_pairs(self):
        f = study.features("商品紹介。ｻｲﾄ・サイトと商品サイト。")
        self.assertEqual(f.counts[0], Counter({"商品": 2, "品紹": 1, "紹介": 1}))
        self.assertEqual(f.counts[1], Counter({"サイト": 3}))
        self.assertEqual(f.positions, (4, 3))

    def test_zero_after_last_site_and_forms_absent_from_reference(self):
        c = study.Center
        original = [c(0,"site-a",study.features("商品紹介サイト")), c(1,"site-b",study.features("商品サイズ"))]
        ref = (Profile(Counter({"商品":10}),10,Counter({"商品":6})),
               Profile(Counter({"サイト":10}),10,Counter({"サイト":5})))
        before, limits = study.arm_stats(original,ref)
        after, _ = study.arm_stats(original[1:],ref,limits)
        for key in ("kanji/original_sites_1/absent_from_reference/forms_with_any_site",
                    "katakana/original_sites_1/reference_5plus/forms_with_any_site"):
            self.assertGreater(before[key],0)
            self.assertEqual(after[key],0)
        self.assertEqual(after["kanji/original_sites_2/all/form_site_pairs"],1)
        self.assertEqual(after["kanji/original_sites_2/all/forms_still_at_original_site_count"],0)

    def test_split_by_shard_and_equal_realized_sentence_counts_per_group(self):
        ref = (Profile(Counter({"商品":10,"絵本":90}),100,Counter({"商品":10,"絵本":10})),
               Profile(Counter({"サイト":10,"テレビ":90}),100,Counter({"サイト":10,"テレビ":10})))
        groups = [[study.Center(n*20+j,str(j),study.features("商品サイト。")) for j in range(20)] for n in range(4)]
        chosen, controls, folds = study.draws(groups,ref)
        expected=Counter(c.row//20 for c in chosen)
        self.assertEqual(len(controls),20)
        self.assertTrue(all(Counter(c.row//20 for c in trial)==expected for trial in controls))
        self.assertTrue(all(f["training_centers"]==f["held_centers"]==40 for f in folds))
        groups[1][0]=groups[0][0]
        with self.assertRaisesRegex(ValueError,"leakage"):
            study.draws(groups,ref)


if __name__ == "__main__":
    unittest.main()

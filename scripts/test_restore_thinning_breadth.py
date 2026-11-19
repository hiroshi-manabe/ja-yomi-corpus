import unittest

import production_lexical_thinning as study
import restore_thinning_breadth as repair


class BreadthRepairTest(unittest.TestCase):
    def test_restores_largest_gain_and_breaks_ties_by_source_order(self):
        def example(site, *terms):
            c = study.Center(0, site, None)
            return c, tuple(("kanji", term) for term in terms)
        examples = [example("s", "a"), example("s", "a", "b"), example("s", "a", "c"),
                    example(None, "d"), example("s", "c")]
        centers, keys = zip(*examples)
        sites = repair.site_support(centers, keys, range(len(keys)))
        self.assertEqual(sites[("kanji", "d")], set())
        floors = {k: min(repair.SITE_FLOOR, len(s)) for k, s in sites.items()}
        self.assertEqual(repair.restore(centers, keys, set(), floors), {1, 2})
        self.assertEqual(repair.restore(centers, keys, {0}, floors), {0, 1, 2})

    def test_four_different_sites_suffice_and_controls_match_per_group(self):
        c = [study.Center(i, site, study.features("東京大学に日本語入力。")) for i, site in enumerate("aabcde")]
        terms = [tuple(repair.keys(x)) for x in c]
        original = repair.site_support(c, terms, range(len(c)))
        floors = {k: min(4, len(sites)) for k, sites in original.items()}
        chosen = repair.restore(c, terms, {1}, floors)
        self.assertEqual(chosen, {1, 2, 3, 4})
        stats = repair.support_metrics(original, repair.site_support(c, terms, chosen))
        self.assertEqual(stats["named/follow_up_spelling/日本語入力/sites"], 4)
        self.assertEqual(stats["cue/missing_site_slots"], 0)
        self.assertEqual(stats["kanji/features_below_floor"], 0)
        groups = [range(3), range(3, 6)]
        controls = list(repair.matched_draws(groups, chosen))
        self.assertEqual(len(controls), 20)
        self.assertEqual(controls, list(repair.matched_draws(groups, chosen)))
        for sample in controls:
            self.assertEqual([len(sample.intersection(g)) for g in groups], [2, 2])

    def test_category_tags_and_sites_count_once_per_source_occurrence(self):
        c = study.Center(0, "one", study.features("商品商品とサイト・サイト。"))
        distinct = list(repair.keys(c))
        self.assertEqual(len(distinct), len(set(distinct)))
        self.assertEqual(distinct.count(("kanji", "商品")), 1)
        self.assertEqual(distinct.count(("katakana", "サイト")), 1)
        self.assertIn(("cue", "topic_cue/commercial"), distinct)


if __name__ == "__main__":
    unittest.main()

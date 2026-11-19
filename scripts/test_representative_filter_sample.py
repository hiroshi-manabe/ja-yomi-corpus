import copy
import unittest

import historical_representative_filter_sample as sample
from passage_methods import source_fragments


class RepresentativeFilterSampleTest(unittest.TestCase):
    def setUp(self):
        # A page can contribute a retained and an omitted center to the mixed panel.
        self.state = (
            {"source_pages": 2},
            {"retained": [(10, 0), (11, 0)], "passage_quality": [(10, 1)]},
            {
                n: (list(source_fragments(source)), set())
                for n, source in [
                    (10, "青い紙を丸く切りました。切った紙を三つ重ねます。"),
                    (11, "棚には完成した作品が並びました。"),
                ]
            },
        )
        self.hosts = {10: "test.example", 11: "second.example"}

    def test_whole_source_is_withheld_for_single_privacy_referral(self):
        labels = {"retained": ["privacy", "usable"], "passage_quality": ["usable"]}
        portable, local = sample.outputs(self.state, self.hosts, labels)
        sample.verify(self.state, self.hosts, portable, local)
        self.assertEqual(portable["safe_display_count"], 1)
        self.assertEqual(portable["suppressed_drawn_centers"], 2)
        self.assertEqual(local["examples"][0]["source_host"], self.hosts[11])
        self.assertNotIn("source_host", portable["examples"][0])
        self.assertEqual(portable["panels"]["retained"], {"privacy": 1, "usable": 1})

    def test_safe_disagreement_is_preserved_and_both_views_are_verified(self):
        labels = {"retained": ["boundary", "usable"], "passage_quality": ["usable"]}
        portable, local = sample.outputs(self.state, self.hosts, labels)
        sample.verify(self.state, self.hosts, portable, local)
        self.assertTrue(
            any(x["decision"] == "rejected" and x["quality"] == "usable" for x in portable["examples"])
        )
        self.assertTrue(
            any(x["decision"] == "retained" and x["quality"] == "boundary" for x in portable["examples"])
        )
        for key in ("text", "quality", "next", "source_host"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                changed = copy.deepcopy(local)
                changed["examples"][0][key] = "changed"
                sample.verify(self.state, self.hosts, portable, changed)
        changed = copy.deepcopy(portable)
        changed["examples"][0]["decision"] = "different"
        with self.assertRaises(ValueError):
            sample.verify(self.state, self.hosts, changed, local)


if __name__ == "__main__":
    unittest.main()

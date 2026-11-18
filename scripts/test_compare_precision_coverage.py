import unittest

from compare_precision_coverage import Counts, Page, marker_comparison, observe


class MatchedControlTest(unittest.TestCase):
    def test_controls_preserve_volumes_and_share_a_stable_draw(self):
        pages = [Page("a", [{"p"}], []), Page("a", [{"p"}], [0]),
                 Page("b", [{"p"}, {"p"}], [1]), Page("c", [set(), {"p"}], [0, 1])]
        def draw():
            before, after = Counts(), Counts()
            controls = [Counts() for _ in range(16)]
            observe(pages, before, after, controls, 2, 11)
            return before, after, controls

        before, after, controls = draw()
        self.assertEqual((6, 4), (before.sentences, before.documents))
        self.assertEqual((4, 3), (after.sentences, after.documents))
        self.assertTrue(all((arm.sentences, arm.documents) == (4, 3) for arm in controls))
        self.assertEqual([5, 3], before.support("p"))
        self.assertEqual([3, 3], after.support("p"))
        first = marker_comparison("p", before, after, controls)
        self.assertEqual(first, marker_comparison("p", *draw()))
        self.assertEqual([0, 0], marker_comparison("absent", *draw())["control_max"])


if __name__ == "__main__":
    unittest.main()

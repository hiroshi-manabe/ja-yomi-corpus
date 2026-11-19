from collections import Counter
from contextlib import ExitStack
from itertools import product
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import body_length
import fluency_gate
from passage_methods import source_fragments
import quality_models
import quality_passages
import quality_policy
import semantic_spam_study


def dialogue(center):
    return "先生が笑って答えました。\n「" + center + "」\n僕も笑って答えました。"


def cheap_selector():
    return quality_policy.QualitySelector(SimpleNamespace(matches=lambda *args: False),
                                          SimpleNamespace(flags=lambda *args: False))


class QualityOnlyTest(unittest.TestCase):
    def test_topics_identity_address_and_support_do_not_screen_selection(self):
        selector = cheap_selector()
        for phrase in ("今日は気持ちがいいですよね。", "私は不妊治療を受けています。", "父が逮捕されたんですよね。",
                       "私は昨日、病院を退院したんですよね。", "私は昨日から架空市青空町一丁目に住んでいるんですよね。"):
            text = dialogue(phrase)
            with self.subTest(phrase=phrase):
                entries = selector.candidates({"text": text}, 30)
                self.assertEqual([e.recover(text) for e in entries], ["「" + phrase + "」"])
        sensitive_neighbor = "私は不妊治療を受けています。\n「そうですよね。」\n僕も笑って答えました。"
        self.assertEqual([e.recover(sensitive_neighbor) for e in selector.candidates({"text":sensitive_neighbor},1)],
                         ["「そうですよね。」"])

    def test_no_historical_privacy_callbacks_in_ordinary_selection(self):
        targets = ["privacy_screen.private_spans", "privacy_context.withheld_fragment_indices",
                   "body_selection.private_spans", "body_coherence.withheld_fragment_indices",
                   "body_recovery.withheld_fragment_indices", "source_qualification.qualifies_source",
                   "refine_selection.final_source_hold", "precision_policy.PrecisionPolicy.privacy_hold",
                   "fluency_gate.withheld_fragment_indices", "semantic_spam_study.withheld_fragment_indices"]
        with ExitStack() as stack:
            for path in targets:
                stack.enter_context(patch(path, side_effect=AssertionError(path)))
            selector = cheap_selector()
            text = dialogue("私は不妊治療を受けています。")
            centers = selector.candidates({"text": text, "url": "https://["}, 0)
            self.assertEqual(len(centers), 1)
            parts = list(source_fragments(text))
            self.assertIn(1, [i for i, _ in quality_models.fluency_lines(parts)])
            self.assertTrue(any("不妊治療" in s for s in quality_models.campaign_windows(parts)))

    def test_cap_uses_raw_all_topic_candidates_before_the_draw(self):
        centers = ("そうですよね。", "私は不妊治療を受けています。", "父が逮捕されたんですよね。",
                   "私もそう思うんですよね。", "これは春の本ですよね。")
        left = ("先生が笑って答えました。", "校長が静かに尋ねました。", "息を吸ってそう答えました。",
                "窓の向こうから声が届きました。", "友人がこちらで頷きました。")
        right = ("僕も笑って答えました。", "一同が静かに聞いていました。", "祖母がゆっくり返事をしました。",
                 "部屋の奥で小さな声が聞こえました。", "少年はすぐに口を開きました。")
        paragraphs = [a + "\n「" + s + "」\n" + b for a,s,b in zip(left, centers, right, strict=True)]
        text = "\n\n".join(paragraphs)
        page = quality_passages.Document(text)
        initial = sorted((page.parts[i].start, page.parts[i].end) for i in page.candidates())
        self.assertEqual(len(initial), 5)
        selector = cheap_selector()
        results = set()
        for row in range(12):
            counts = Counter()
            entries = selector.candidates({"text": text}, row, counts=counts)
            expected = quality_policy.collect_selection._cap_spans(row, initial, 3, quality_policy.collect_selection.SAMPLE_SEED)
            self.assertEqual([(e.start,e.end) for e in entries], expected)
            self.assertEqual(counts["document_cap"], 2)
            results.update(e.recover(text) for e in entries)
        self.assertEqual(len(results), 5)

    def test_quality_windows_and_prose_match_legacy_on_all_visible_controls(self):
        phrases = ["今日は図書館に新しい本が届きました。","公園を散歩すると、小さな木の実を見つけました。",
                   "「そうですよね。」","操作を続けるにはボタンを押してください。"]
        for chosen in product(range(4), repeat=3):
            text = "\n".join([phrases[0], *(phrases[i] for i in chosen), phrases[1]])
            page = quality_passages.Document(text)
            previous_parts, masks = body_length.evaluate_document(text)
            self.assertEqual(page.parts, previous_parts)
            self.assertEqual(page.candidates(), masks["guarded"])
            self.assertEqual(quality_models.fluency_lines(page.parts), fluency_gate.passages(text))
            self.assertEqual(quality_models.campaign_windows(page.parts), [w[2] for w in semantic_spam_study.windows(text)])

    def test_nav_still_drops_and_registered_independent_layout_rules_still_apply(self):
        from directory_boilerplate import listing_shape
        from line_wrap_candidate import flags
        self.assertFalse(cheap_selector().candidates({"text":"TOP\n人気のコメント(10)\nNEXT"}, 3))
        self.assertTrue(listing_shape("電話番号\n住所\n発注先業者データベースで相見積もり"))
        self.assertFalse(listing_shape("電話番号\n住所"))
        self.assertTrue(flags("次の水曜日の担当は", "\n", "受付で来客を案内する予定です。"))


if __name__ == "__main__":
    unittest.main()

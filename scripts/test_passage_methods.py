import unittest

import fineweb_pilot as pilot
from passage_methods import evaluate_document


class MethodTests(unittest.TestCase):
    def test_offsets_are_original_unicode_codepoints_and_indexes_do_not_shift(self):
        src = "　始めます。\r\n 𠮟ったのです。\n始めます。\n欄\n始めます。"
        fragments, masks = evaluate_document(src)
        self.assertEqual([f.text for f in fragments], [s for s, _, _ in pilot.flagged_candidates(src)])
        for f in fragments:
            self.assertEqual(src[f.start:f.end], f.text)
        self.assertEqual(len({f.start for f in fragments}), len(fragments))
        self.assertEqual(masks["consecutive"], {0, 1, 2})

    def test_eligible_middle_between_periods_with_distinct_coverage(self):
        src = "今日は設定を変更しました。\nS3ロックを試しました\n処理が速くなりました。"
        _, masks = evaluate_document(src)
        self.assertEqual(masks["strict"], {0, 2})
        self.assertEqual(masks["consecutive"], set())
        for name in ("sandwich", "local_ratio", "hybrid"):
            self.assertEqual(masks[name], {0, 1, 2})

    def test_dialogue_and_plain_informal_lines(self):
        _, q = evaluate_document("「本当に行くの？」「一緒に行こう！」「そうしよう！」")
        self.assertEqual(q["hybrid"], {0, 1, 2})
        self.assertFalse(q["local_ratio"])
        _, lines = evaluate_document("昨日はゲームをしました\n今日は説明書を読みました")
        self.assertEqual(lines["hybrid"], {0, 1})
        self.assertFalse(lines["consecutive"])

    def test_blank_lines_headings_and_confirmed_templates_break_passages(self):
        for middle in ("\r\n　\r\n", "\n項目名\n", "\n-\n", "中断...\n"):
            with self.subTest(middle=middle):
                self.assertFalse(evaluate_document("昨日は晴れていました。" + middle + "今日は曇っています。")[1]["hybrid"])
        src = "旅行で京都市を訪れました。京都市のガイドを読みました。"
        self.assertEqual(evaluate_document(src)[1]["hybrid"], {0, 1})
        _, masks = evaluate_document(src, is_template=lambda s: s == "京都市のガイドを読みました。")
        self.assertFalse(masks["hybrid"])
        self.assertEqual(masks["strict"], {0})

    def test_embedded_title_auxiliaries_and_layout_are_not_standalone_prose(self):
        for middle in ("「公開中!!」という見出しでした。", "かもしれ\nない。", "しております。", "【PR】 ご覧ください。"):
            text = "図を描きました。" + middle + "晴れています。"
            f, masks = evaluate_document(text)
            self.assertFalse(masks["hybrid"], ([x.text for x in f], masks["hybrid"]))

    def test_withheld_span_is_a_boundary_and_templates_never_see_it(self):
        src = "昨日は晴れました。機微な個人情報があります。今日は雨でした。"
        f, _ = evaluate_document(src)
        seen = []
        _, masks = evaluate_document(src, withheld_spans={(f[1].start, f[1].end)},
                                     is_template=lambda text: seen.append(text) or False)
        self.assertNotIn(f[1].text, seen)
        self.assertEqual(masks["strict"], {0, 2})
        self.assertFalse(masks["hybrid"])

    def test_emphatic_fragments_and_stacked_nouns(self):
        samples = ("ここは別世界か！？というような風景が広がっています。", "この製品は無香料なので！",
                   "【出荷日について】 入金を確認した後発送します。",
                   "商品の使用例は次の通りです、会場、公園、模型、住宅、玄関、広場、学校、店舗、事務所、展示可能です。")
        for sample in samples:
            _, masks = evaluate_document("今日は暖かいです。" + sample + "もう一度見ました。")
            self.assertFalse(masks["hybrid"], sample)

    def test_separate_bounded_variant_rejects_physical_continuations_and_fused_title(self):
        for middle in ("ロビーの講演会にて\n開発方法を紹介しています。",
                       "拍手の絶えない\n楽しい講演会でした",
                       "社内教育の専門家集団100年もの間、現場で講演してきました。"):
            src = "今日は講演会に来ました。よい話が聞けそうです。\n" + middle + "\n明日も来ます。説明を聞きます。"
            f, masks = evaluate_document(src)
            self.assertGreater(len(masks["hybrid"]), len(masks["bounded"]), middle)
            self.assertEqual({f[i].text for i in masks["bounded"]},
                             {"今日は講演会に来ました。", "よい話が聞けそうです。", "明日も来ます。", "説明を聞きます。"})
        physical = "専門家の声を聞きました。学校で100年にわたり、研究が続いています。"
        _, masks = evaluate_document(physical)
        self.assertEqual(masks["hybrid"], masks["bounded"])

    def test_missing_stops_at_section_edge_are_not_bridged(self):
        src = "初めは前を向きます。少し早く走ります。\n\n明日から学校へ行きます"
        self.assertEqual(evaluate_document(src)[1]["hybrid"], {0, 1})


if __name__ == "__main__":
    unittest.main()

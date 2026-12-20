import unittest

import body_selection as policy


class BodyTest(unittest.TestCase):
    def test_requires_valid_both_facing_boundaries(self):
        text = "散歩の前には斜面を見ておきます。今日は市内の公園を散歩しました。大きな木の葉が風で揺れていました。川に小さな桜の花が落ちていました。家に帰ってから写真を整理しました。"
        parts, m = policy.evaluate_document(text)
        self.assertEqual(m["body"], {1, 2, 3})
        self.assertEqual(m["body_strict"], {2})
        for f in parts:
            self.assertEqual(text[f.start:f.end], f.text)

    def test_informal_lines_and_quoted_turns(self):
        text = "駅まで歩いてきたよ\n電車はもう着いてるかな\n今から切符を買うんだ\n帰りは少し遅くなるよ\nあとで家に戻るつもりだよ"
        parts, m = policy.evaluate_document(text)
        self.assertIn(2, m["body_strict_conversation"])
        quote = "「そろそろ電車が来るよ」「私は先に帰るつもりだよ」「それなら駅まで一緒に歩こう」"
        # Quotation marks alone do not create source sentence splits. Preserve source units.
        self.assertEqual(len(policy.evaluate_document(quote)[0]), 1)
        quoted_lines = quote.replace("」「", "」\n「")
        self.assertIn(1, policy.evaluate_document(quoted_lines)[1]["body_conversation"])

    def test_clean_technical_lines_and_exclusions(self):
        text = "先にUSBケーブルを接続します\n次にドライバを更新します\n最後に端末を再起動します"
        self.assertEqual(policy.evaluate_document(text)[1]["body"], {1})
        for middle in ["最新の記事をシェアしてください。", "設定方法 今回は解説します。", "【申し込み方法】お送りいたします。",
                       "まとめ｜商品をご紹介します。", "この文章は途中なので", "ABC!ドームまで車で移動しました。"]:
            example = "昨日は買い物を楽しみました。" + middle + "翌日は母と公園を散歩しました。"
            self.assertFalse(policy.evaluate_document(example)[1]["body"], middle)

    def test_yahoo_exclamation_keeps_body_sentence_intact(self):
        sentences = ["昨日は買い物を楽しみました。", "Yahoo!ドームに移動しました。", "翌日は母と公園を散歩しました。"]
        parts, masks = policy.evaluate_document("".join(sentences))
        self.assertEqual([part.text for part in parts], sentences)
        self.assertEqual(masks["body"], {1})

    def test_withheld_gap_and_quotative_break(self):
        text = "私は山の景色を楽しみました。駅前の商店に立ち寄りました。新しい靴で公園を歩きました。"
        parts, _ = policy.evaluate_document(text)
        self.assertFalse(policy.evaluate_document(text, withheld_spans={(parts[1].start, parts[1].end)})[1]["body"])
        text = "私は山の景色を楽しみました。「午後は川を見に行こう。」と先生が話しました。窓から山を見ていました。"
        self.assertFalse(policy.evaluate_document(text)[1]["body"])


if __name__ == "__main__":
    unittest.main()

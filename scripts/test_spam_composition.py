import unittest

from spam_composition import composition_findings
from spam_specialists import blocking_spans, page_findings
from word_salad_filter import normalize


class CompositionTests(unittest.TestCase):
    def test_referral_template_and_firsthand_account(self):
        pitch = "\n".join([
            "練習教材についての評判と感想、試す前に購入者の声を調べました。",
            "怪しいという噂もあります。", "本当なのか気になります。",
            "苦情もあるんだって。", "すごい教材らしいですね。",
            "口コミにはいろいろ書いてあります。",
            "まだ迷っていますが、知らないうちに評判が広がっているみたい。",
            "これだけの評価なら、私も一度試してみたいです。",
        ])
        rule = "staged-product-endorsement-without-firsthand-use"
        self.assertIn(rule, set(composition_findings(pitch)))
        firsthand = pitch + "\n実際に教材を購入しました。解答が二通りある第五問を教室で試しました。"
        self.assertNotIn(rule, set(composition_findings(firsthand)))

    def test_corrupted_price_record_full_page(self):
        raw = "商品番号：KLM-24\n販売価格：￥12300\n到着し、作業をしま。す。便利で。した。ようやくでき。たので、こ。れはお勧めです。"
        rule = "catalogue-with-multiple-interrupted-word-boundaries"
        for url in ("https://one.example/shop/glass", "https://two.example/"):
            self.assertEqual(blocking_spans(page_findings(raw, url), len(raw))[rule], [(0, len(raw))])
        regular = raw.replace("しま。す", "します").replace("で。した", "でした").replace("こ。れは", "これは")
        self.assertNotIn(rule, set(composition_findings(normalize(regular))))

    def test_price_card_interrupting_damaged_prose(self):
        lead = "本日は全員で進みましょう。" * 42 + "確認しま。した。書類を並。べ替えます。"
        card = "\n商品番号:ABC-234\n価格:1000\n"
        tail = "部屋にい,る人を担当者とし。て作業を始めた。"
        rule = "catalogue-with-multiple-interrupted-word-boundaries"
        self.assertIn(rule, set(composition_findings(lead + card + tail)))
        self.assertNotIn(rule, set(composition_findings(lead + card + "今日は晴れです。")))

    def test_repeated_card_requires_independent_damage(self):
        card = "商品番号:ABC-234\n価格:1000\n"
        broken = "その人の。仲間が生ZX-991まれた町に向かった。理由,があって言っZX-991た。\n"
        self.assertIn("catalogue-with-multiple-interrupted-word-boundaries",
                      set(composition_findings(card + broken + card + broken)))
        plain = "ご注文番号 ZX-991 はお支払い時に入力してください。\n"
        self.assertNotIn("catalogue-with-multiple-interrupted-word-boundaries",
                         set(composition_findings(card + plain + card + plain)))

    def test_repeated_foreign_keywords_must_interrupt_japanese_words(self):
        rule = "foreign-service-keywords-inserted-within-japanese-words"
        keywords = "通水管、通馬桶。通水管、通馬桶。通水管、通馬桶。"
        broken = "雨で道が滑り、すべら通水管ないよう気をつけま通馬桶した。"
        self.assertIn(rule, set(composition_findings(keywords + broken)))
        self.assertNotIn(rule, set(composition_findings(keywords + "現地広告に表示されていた言葉です。")))

    def test_multiple_definitions_require_damage(self):
        text = "\n".join([
            "カイロプラクティックとは、手技療法の一つと呼ばれています。",
            "カイロプラクティックの名称についてはギリシャ語の歴史を参照してください。",
            "世界保健機関が公表した資料を読み、用語の定義を比較して考えることにしました。" * 6,
        ])
        rule = "repeated-clinical-definitions-with-template-damage"
        self.assertNotIn(rule, set(composition_findings(text)))
        self.assertIn(rule, set(composition_findings(text + "\nab82")))

    def test_video_thread_needs_both_generated_frame_and_replies(self):
        raw = "動画が届いた\n楽しそうだ\nまず見よう\n感想はあとで\nThis is description\n北海道の観察記録です。\n"
        replies = ">>19 また見たい\n>>19 雪だね\n>>19 なるほど\n"
        credit = "Powered by Auto Youtube Summarize"
        rule = "video-description-enclosed-by-manufactured-same-target-replies"
        self.assertIn(rule, set(composition_findings(raw + replies + credit)))
        self.assertNotIn(rule, set(composition_findings(raw + credit)))
        self.assertNotIn(rule, set(composition_findings(raw + replies)))


if __name__ == "__main__":
    unittest.main()

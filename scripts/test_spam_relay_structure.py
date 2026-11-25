import unittest

from spam_relay_structure import relay_pattern
from spam_specialists import EXTRACTION_ONLY, page_findings


class RelayStructureTest(unittest.TestCase):
    def test_outbound_relay_detail_and_labeled_category(self):
        text = "\n".join([
            "毎日のゲームアンテナ", "フォローする", "ホーム", "新しいボスを倒した人いる!?攻略まとめ",
            "2019/04/23", "まとめ", "このサイトの記事を見る", "【速報】来月のイベント日程が判明!",
            "対戦でこのキャラが選ばれるのはなぜ?", "検証した結果、意外な差が分かった",
        ])
        for path in ("/archives/4", "/post/start-of-season/"):
            self.assertEqual(relay_pattern(text, path), "outbound-article-relay-with-headlines-in-place-of-the-story")
        self.assertIsNone(relay_pattern(text, "/category/game/"))
        self.assertIsNone(relay_pattern(text.replace("フォローする", "記事一覧"), "/posts/81"))
        article = text.replace("このサイトの記事を見る", "本文\n" + "実測したところ最低でも四回の操作が必要でした。" * 5
                               + "\nこのサイトの記事を見る")
        self.assertIsNone(relay_pattern(article, "/posts/81"))

    def test_attachment_must_be_all_teasers(self):
        text = "\n".join([
            "先月家族で出かけた海岸で見つけたものはとても興味深く...冬の服をしまう前のお手入れ",
            "しまっておいたコートに付いていた油汚れを落とすために...再建した橋がついに開通",
            "地元の住民の方々が開通直前の橋に集まっていたので...いちごの季節の新作",
            "この時期にだけ手に入るいちごをふんだんに使った...",
            "Copyright © Sample",
        ])
        self.assertEqual(relay_pattern(text, "/story/attachment/large-image"),
                         "attachment-body-made-of-clipped-excerpts-glued-to-next-headlines")
        flags = page_findings(text, "https://example.test/story/attachment/large-image")
        self.assertIn("attachment-body-made-of-clipped-excerpts-glued-to-next-headlines", flags)
        self.assertFalse(flags.keys() - EXTRACTION_ONLY)
        self.assertIsNone(relay_pattern(text, "/category/diary"))
        prose = "\n".join(["本日の記録", "市場で選んだ果物について記録します。", "柑橘類には旬があります。",
                          "今季初めての収穫を祝う会に出かけました。", text])
        self.assertIsNone(relay_pattern(prose, "/archives/235/image-3"))

    def test_social_source_metadata_preserves_attributed_posts(self):
        pairs = []
        for i, name in enumerate(("赤", "青", "黄", "桃", "水色", "若草")):
            pairs += [name, f"試作電気自動車を実際に運転した方の感想その{i}"]
        text = "\n".join(pairs)
        self.assertEqual(relay_pattern(text, "/tweet/83"),
                         "single-status-route-with-a-keyword-selected-post-collection")
        self.assertIsNone(relay_pattern(text + "\n2022/04/01 公開", "/tweet/83"))
        self.assertIsNone(relay_pattern(text + "\n出典 https://sample.example/", "/t83"))
        self.assertIsNone(relay_pattern(text, "/tag/試作電気自動車"))

    def test_legitimate_feed_and_live_discussion(self):
        title = "今年の注目作品について教えてください!"
        lines = [title, "図書部だより"] + [f"候補{i}『春の遠足』はどうだった?" for i in range(15)]
        text = "\n".join(lines)
        self.assertIsNotNone(relay_pattern(text, "/feed/73"))
        self.assertIsNotNone(relay_pattern(text, "/rss/item/weekly-issue"))
        self.assertIsNone(relay_pattern(text.replace(title, "読者の質問一覧"), "/feed/73"))
        self.assertIsNone(relay_pattern(text, "/feed/books"))
        self.assertIsNone(relay_pattern("\n".join([*lines, "投稿者: 図書委員"]), "/feed/73"))
        dated_list = lines[:2] + [entry for i, line in enumerate(lines[2:], 1)
                                  for entry in (f"03月{i:02d}日 09:00", line)]
        self.assertIsNone(relay_pattern("\n".join(dated_list), "/feed/73"))

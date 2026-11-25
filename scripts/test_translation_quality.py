import unittest

from spam_audit_patterns import AuditPatterns
from translation_quality import TranslationScreen, overlays


class TranslationQualityTests(unittest.TestCase):
    def test_corroborated_collocations_keep_original_offsets(self):
        text = ("貨物サービスの仕組みを説明します。"
                "システムには税関やセキュリティ要件、品質最適化を解消する機能があります。"
                "提供元の製品とサービスは独自のブランドが含まれています。"
                "現在も日々の運用を支えています。")
        marked = overlays(text)["corroborated_translation_collocations"]
        self.assertEqual([text[start:end] for start, end in marked], [
            "システムには税関やセキュリティ要件、品質最適化を解消する機能があります。",
            "提供元の製品とサービスは独自のブランドが含まれています。",
        ])

    def test_general_article_about_automatic_translation_is_untouched(self):
        text = "この記事では自動翻訳を試す方法を説明しています。"
        self.assertEqual(overlays(text), {})

    def test_notice_identifies_current_page(self):
        text = "このページは日本語に自動翻訳されています。\n操作の手順はこちらです。"
        self.assertEqual(overlays(text), {"explicit_automatic_translation_notice": [(0, len(text))]})

    def test_editorial_translation_notice_identifies_target_article(self):
        text = "この記事は海外の科学誌に掲載された報告を日本語に翻訳したものです。\n新しい発見を紹介します。"
        self.assertEqual(overlays(text), {"explicit_translated_article_notice": [(0, len(text))]})

    def test_verified_witness_excludes_only_translated_material(self):
        witness = "海外記事からの引用"
        text = f"筆者による解説。\n{witness}。\n筆者の感想。"
        scope = {"host": "example.net", "path": "/article", "witness": witness}
        screen = TranslationScreen({"revision": "v1", "scopes": [scope]}, "v1")
        spans = screen.overlays(text, "https://www.example.net/article")["verified_translated_passage"]
        self.assertEqual([text[start:end] for start, end in spans], [witness])
        self.assertEqual(screen.overlays(text, "https://www.example.net/article/other"), {})
        self.assertEqual(screen.overlays(text, "https://other.example.net/article"), {})

    def test_store_navigation_preserves_product_description(self):
        navigation = "アプリでサクサク記事が読めます\nアプリで店舗の取扱いが確認できます"
        text = f"商品は日本製です。\n{navigation}"
        spans = AuditPatterns().overlays(text, "https://example.net")["repeated_store_app_navigation"]
        self.assertEqual([text[start:end] for start, end in spans], [navigation])

    def test_overseas_interview_preserves_reporter_prose(self):
        answer = "「彼はこの役を引き受けることにしました。」"
        text = f"独自取材で話を聞きました。\n──なぜこの役を演じようと思ったのですか？\n{answer}\n作品は来週公開されます。"
        url = "https://www.tvguide.or.jp/feature/kaidra-2303-interview/"
        spans = overlays(text, url)["published_translation_of_interview_answers"]
        self.assertEqual([text[start:end] for start, end in spans], [answer])
        self.assertEqual(overlays(text, url.replace("kaidra-", "")), {})


if __name__ == "__main__":
    unittest.main()

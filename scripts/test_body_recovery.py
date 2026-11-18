import unittest

import body_length
import body_recovery
import selection_manifest


class RecoveryTest(unittest.TestCase):
    def test_natural_lines_and_technical_prose_survive_outside_long_runs(self):
        for route, text in [
            ("recovery_informal", "まだ仕事が終わってません。\n今日も楽しかったよ\n明日も一緒に行こうよ。"),
            ("recovery_dialogue", "先生が笑って答えました。\n「そうですよね。」\n僕も笑って答えました。"),
            ("recovery_technical", "ケーブルは問題ありません。\nUSB端子を接続します\n端末の認識状況を確認しました。"),
        ]:
            parts, masks = body_recovery.evaluate_document(text)
            self.assertIn(1,masks[route])
            self.assertIn(1,masks["final"])
            self.assertEqual(text[parts[1].start:parts[1].end],parts[1].text)

    def test_new_original_source_edge_guards(self):
        for text in (
            "先生は笑って声をかけました。\n「今日は気持ちがいいですね！」\nと興奮する弟に返事をした。",
            "新しいサービスをご利用いただけます。\n◇ご相談だけでも大歓迎です！\n他の商品もございます。",
            "今日は時間を空けてきたのに\nもう終わってしまったよ\n本当に残念だよ。",
        ):
            parts, masks = body_length.evaluate_document(text)
            self.assertNotIn(1,masks["guarded"])
            self.assertNotIn(1,masks["length35"])

    def test_length_uses_all_fragments_and_reviewed_retrieval_verifies_content(self):
        text = ("一\n"*36 +
                "先生が笑って答えました。\n「そうですよね。」\n僕も笑って答えました。")
        parts, masks = body_length.evaluate_document(text)
        self.assertGreater(len(parts),35)
        self.assertFalse(masks["length35"])
        chosen = next(i for i in masks["guarded"] if parts[i].text=="「そうですよね。」")
        p = parts[chosen]
        rc = {"start":p.start,"end":p.end,"verdict":"usable","digest":selection_manifest.text_digest(p.text).hex()}
        self.assertEqual(body_length.validated_supplements(parts,masks["guarded"],[rc]),{chosen})
        for invalid in [{**rc,"verdict":"uncertain"},{**rc,"digest":"00"},{**rc,"start":0}]:
            with self.assertRaises(ValueError):
                body_length.validated_supplements(parts,masks["guarded"],[invalid])


if __name__=="__main__":
    unittest.main()

import json
import unittest
from unittest.mock import Mock, patch

from yomi_batch_requests import BatchPending
from yomi_name_search_filter import low_context, screen


class NameSearchFilterTest(unittest.TestCase):
    def test_context(self):
        entry = dict(lines=["1"], clue="")
        for name, text, reason in [
                ("A子", "A子さんが来た。", "masked"), ("山田", "山田さん（仮名）です。", "masked"),
                ("黒田", "黒田さん、こんにちは。", "reply"), ("黒田", "黒田さん。", None),
                ("黒田", "こんにちは、黒田です。", "introduction")]:
            self.assertEqual(low_context(name, entry, {"1": text}), reason)
        self.assertIsNone(low_context("黒田", entry, {"1": "黒田です。", "2": "大学の代表です。"}))

    def check_screen(self, replies, readings=("クロダ",)):
        dictionary = Mock()
        dictionary.return_value.lookup.return_value = [Mock(reading_form=lambda k=k: k) for k in readings]
        entry = dict(lines=["1"], clue="", decision="SEARCH", readings=[""])
        answers = iter(replies)

        def respond(cache, body, parse):
            reply = next(answers)
            choice = dict(finish_reason="stop", message=dict(content=json.dumps({"1": reply})))
            return parse(dict(choices=[choice])), False

        with patch("yomi_name_search_filter.chat_query", side_effect=respond) as query:
            screen([("黒田", entry)], {"1": "昨日は黒田と話した。"}, None, "gpt-6.2-sol", dictionary, [])
            self.assertEqual(query.call_count, len(replies))
        self.assertEqual(entry["readings"], [""])
        return entry["decision"]

    def test_only_unanimous_low_value_skips(self):
        joint = [1, "クロダ", 3]
        role = ["B", 1]
        self.assertEqual(self.check_screen([joint, role, [0, "手がかりなし"]]), "SKIP_SEARCH")
        self.assertEqual(self.check_screen([], ("クロダ", "クロタ")), "SEARCH")
        for replies in ([[1, "クロタ", 3]], [[2, "クロダ", 3]], [[1, "クロダ", 2]],
                        [joint, ["E", 2]], [joint, role, [2, "名簿"]], [joint, ["B", False]]):
            self.assertEqual(self.check_screen(replies), "SEARCH")

    def test_batch_suspension_propagates(self):
        with patch("yomi_name_search_filter.chat_query", side_effect=BatchPending):
            dictionary = Mock()
            dictionary.return_value.lookup.return_value = [Mock(reading_form=lambda: "クロダ")]
            with self.assertRaises(BatchPending):
                screen([("黒田", dict(lines=["1"], clue=""))], {"1": "黒田と話した。"}, None, "gpt-6.2-sol", dictionary, [])

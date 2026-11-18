import json
import unittest
from collections import Counter

import rare_terminal_vowels as study


class TerminalVowelTest(unittest.TestCase):
    def test_literal_and_registered_ending(self):
        self.assertEqual(study.forms("「来たぞぉ！」（笑）"), ("ぉ", True))
        self.assertEqual(study.forms("長ぃ。"), ("ぃ", False))
        self.assertEqual(study.forms("そうですぅｗ。"), ("ぅ", True))
        self.assertEqual(study.forms("えぇ。"), (None, False))
        self.assertEqual(study.forms("「ぞぉ」と言った。"), (None, False))

    def test_evidence_matches_counts_and_records_each_site_once(self):
        saved = json.loads(study.OUT.read_bytes())
        record = json.loads(study.REPORT.read_bytes())
        self.assertEqual(record["evidence_sha256"], study.spelling.pre.fingerprint(saved))
        entries = saved["entries"]
        self.assertEqual(len(entries), len({entry["source_site_sha256"] for entry in entries}))
        by_glyph = Counter(entry["terminal_glyph"] for entry in entries)
        self.assertEqual(by_glyph, {g: record["judgments"][g]["accepted"] for g in study.GLYPHS})


if __name__ == "__main__":
    unittest.main()

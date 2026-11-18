import hashlib
import unittest
from types import SimpleNamespace
from unittest.mock import patch

import register_audit as audit


class RegisterAuditTests(unittest.TestCase):
    def test_matched_volume_per_shard_and_inclusive_length_cutoff(self):
        docs = {}
        for row, length in enumerate((35, 36, 50, 51, 80, 81)):
            parts = [
                SimpleNamespace(text="私は本を読んだ。", start=i * 10, end=i * 10 + 8) for i in range(length)
            ]
            docs[row] = audit.Doc(
                parts, set(range(length)), {"v3": [0, 1]}, f"site{row}.jp", f"site{row}.jp", row % 2, ""
            )
        audit.add_length_arms(docs)
        for limit in audit.LENGTHS:
            name = f"v3_max{limit}"
            for shard in (0, 1):
                subset = [d for d in docs.values() if d.shard == shard]
                self.assertEqual(
                    sum(len(d.methods[name]) for d in subset),
                    sum(len(d.methods["matched_" + name]) for d in subset),
                )
            for d in docs.values():
                self.assertEqual(bool(d.methods[name]), len(d.parts) <= limit)
                self.assertLessEqual(set(d.methods["matched_" + name]), set(d.methods["v3"]))
        control = audit.randomized_length_controls(docs, repeats=4)
        self.assertEqual(control, audit.randomized_length_controls(docs, repeats=4))
        self.assertEqual(control["by_length"][80]["kanji_supported_types_missing"], [0, 0, 0])

    def test_reading_relevant_writing_patterns_and_grouped_hostname(self):
        one = audit.FORMS["one_person"]
        self.assertTrue(one.search("１人ともう1人。"))
        self.assertFalse(one.search("11人と２１人。"))
        api = audit.FORMS["computer_api"]
        self.assertTrue(api.search("このAPIを使います。"))
        self.assertFalse(api.search("HelloAPI2です。"))
        self.assertEqual(audit.name_of_site("a.b.example.co.jp"), "example.co.jp")

    def test_independent_witness_replay_verifies_original_text_and_site(self):
        text = "本日は晴れでした。"
        record = (51, {"url": "https://docs.example.jp/article", "text": text})
        entry = {
            "row": 51,
            "start": 0,
            "end": len(text),
            "digest": hashlib.blake2b(text.encode(), digest_size=16).hexdigest(),
            "source_site": "example.jp",
        }
        with patch.object(audit.source, "selected_rows", return_value=[record]):
            self.assertEqual(audit.verify_witnesses([entry]), 1)
            for changes in ({"digest": "0" * 32}, {"source_site": "other.jp"}, {"end": 2}):
                with self.assertRaises(ValueError):
                    audit.verify_witnesses([{**entry, **changes}])
            with patch("privacy_context.withheld_fragment_indices", return_value={0}):
                with self.assertRaises(ValueError):
                    audit.verify_witnesses([entry])

    def test_review_binds_entire_document_outside_selected_span(self):
        first = "雲が流れていく。"
        text = first + "空が青く見える。"
        witness = dict(row=1, start=0, end=len(first), digest=audit.text_digest(first).hex(),
                       whole_source_review="accepted", whole_source_purpose="Weather description",
                       whole_source_sha256=hashlib.sha256(text.encode()).hexdigest(),
                       source_site_sha256=hashlib.sha256(b"example.jp").hexdigest(), automatic_source_qualified=True)
        for full in (text, text + "明日は雨だ。"):
            record = (1, {"text": full, "url": "https://example.jp/item"})
            with patch.object(audit.source, "selected_rows", return_value=[record]):
                if full == text:
                    self.assertEqual(audit.verify_witnesses([witness], whole_source=True), 1)
                else:
                    with self.assertRaisesRegex(ValueError, "Whole-source"):
                        audit.verify_witnesses([witness], whole_source=True)


if __name__ == "__main__":
    unittest.main()

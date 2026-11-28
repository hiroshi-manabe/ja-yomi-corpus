import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from apply_yomi_review_issue import apply
from build_yomi_pages import build


class PagesExclusionTests(unittest.TestCase):
    def test_public_bundle_and_issue_importer_keep_only_opaque_markers(self):
        rows = [
            dict(number=1, status="skip_alphabet", text="公開する原文。"),
            dict(number=2, status="excluded"),
            dict(number=3, status="excluded"),
            dict(number=4, status="privacy_review"),
        ]
        evidence = dict(rows=rows)
        sources = dict(rows=[dict(number=1, status="ready_for_reading", text=rows[0]["text"]),
                             dict(number=2, text="非公開の確認用文字列")])
        numbering = [dict(number=1, sentences=[1, 2]), dict(number=2, sentences=[3]),
                     dict(number=3, sentences=[4])]
        with TemporaryDirectory() as temporary:
            output = Path(temporary) / "pages"
            self.assertEqual(build(evidence, evidence, sources, numbering, output),
                             dict(documents=2, sentences=1))
            load = lambda file: json.loads((output / file).read_bytes())
            doc = load("documents/1.json")
            hidden = load("documents/2.json")
            self.assertEqual(doc["sentences"], [rows[0], dict(number=2, status="excluded")])
            self.assertEqual(hidden["state"], "excluded")
            self.assertEqual(hidden["sentences"], [])
            self.assertFalse((output / "documents/3.json").exists())
            self.assertNotIn("非公開の確認用文字列", str(doc))

            def issue(doc_number, revision, **op):
                return dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()),
                            revisions={str(doc_number): revision}, operations=[dict(doc=doc_number, **op)])

            with self.assertRaisesRegex(ValueError, "cannot be edited"):
                apply(output, issue(2, hidden["revision"], op="unskip"), {}, {})
            with self.assertRaisesRegex(ValueError, "does not belong"):
                apply(output, issue(1, doc["revision"], op="unskip", sentence=2), {}, {})
            index, changed = apply(output, issue(1, doc["revision"], op="exclude", sentence=1), {}, {})
            self.assertEqual(changed[1]["state"], "excluded")
            self.assertEqual(changed[1]["sentences"], [])
            self.assertEqual(index["documents"][0]["count"], 0)


if __name__ == "__main__":
    unittest.main()

import json
from pathlib import Path
from shutil import copy2
from tempfile import TemporaryDirectory
import unittest
from uuid import uuid4

from apply_yomi_review_issue import apply, store_registrations
from yomi_dictionary_registration import proposal_key
from yomi_lexicon import REVIEWED, annotation_dictionary


class DictionaryRegistrationTest(unittest.TestCase):
    def test_only_enabled_unchanged_proposals_enter_sudachi(self):
        allow = ("試験ぬめ石", "シケンヌメイシ")
        deny = ("試験すべり石", "シケンスベリイシ")
        change = ("試験こおり石", "シケンコオリイシ")
        pos = ["名詞", "普通名詞", "一般", "*", "*", "*"]
        catalog, rows = {}, []
        for number, (surface, reading) in enumerate((allow, deny, deny, change), 1):
            badge = dict(kind="proposed", surface=surface, lemma=surface, reading=reading, span=[0, len(surface)])
            catalog[proposal_key(badge)] = pos
            unit = dict(surface=surface, reading=reading, start=0, end=len(surface), target=True,
                        choices=[dict(reading="ベツヨミ", ruby=[])])
            if number == 4:
                unit["web_evidence"] = dict(reading=reading, note_ja="元の読みの根拠", sources=[])
            rows.append(dict(number=number, status="draft", text=surface, units=[unit], dictionary=[badge]))
        disabled = proposal_key(rows[1]["dictionary"][0])
        with TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / "documents").mkdir()
            lexicon = root / "reviewed.json"
            copy2(REVIEWED, lexicon)
            (root / "index.json").write_text(json.dumps(dict(documents=[dict(number=1, display_number=2, revision="r")],
                                                           dictionary_proposals=catalog)))
            (root / "documents/1.json").write_text(json.dumps(dict(
                number=1, state="bulk", revision="r", sentences=rows)))
            issue = dict(format="ja-yomi-review-issue-v1", submission=str(uuid4()), revisions={"1": "r"},
                         operations=[dict(op="reading", doc=1, sentence=4, span=[0, len(change[0])],
                                          prior=change[1], reading="ベツヨミ"), dict(op="approve_bulk", doc=1)],
                         dictionary_review={"disabled": [disabled]})
            state = {}
            index, docs = apply(root, issue, {}, state, lexicon=lexicon)
            self.assertEqual(index["documents"][0]["display_number"], 2)
            self.assertEqual(docs[1]["sentences"][0]["dictionary"][0]["kind"], "registered")
            self.assertTrue(all("dictionary" not in row for row in docs[1]["sentences"][1:]))
            self.assertNotIn("web_evidence", docs[1]["sentences"][3]["units"][0])
            additions = state["submissions"][issue["submission"]]["dictionary_entries"]
            self.assertEqual([(row["surface"], row["reading"]) for row in additions], [allow])
            store_registrations(lexicon, additions, root / "compiled")
            dictionary = annotation_dictionary(source=lexicon, directory=root / "compiled")
            for surface, reading in (allow, deny, change):
                self.assertEqual(any(m.dictionary_id() > 0 and m.reading_form() == reading
                                     for m in dictionary.lookup(surface)), (surface, reading) == allow)
            self.assertIsNone(apply(root, issue, {}, state, lexicon=lexicon))


if __name__ == "__main__":
    unittest.main()

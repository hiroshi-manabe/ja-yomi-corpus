import sqlite3
import tempfile
import unicodedata
import unittest
from pathlib import Path

from locality_templates import _gazetteer, _place_spans
from template_index import (
    TemplateIndex, _normalize, _signature_spans, may_contain_place, partition_for,
    place_candidate_mask, template_signature,
)


class TemplateIndexTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)
        self.path = self.dir / "local.sqlite"
        self.index = TemplateIndex(self.path, corpus_id="pinned:test")
        self.addCleanup(self.index.close)

    @staticmethod
    def heading(place):
        return f"この春、{place}で楽しめるイベントをご紹介します。"

    def test_requires_an_actual_substitution_anywhere_in_the_corpus(self):
        a = self.heading("東京都あきる野市")
        alias = self.heading("あきる野市")
        b = self.heading("羽村市")
        self.index.ingest([("A/1:1", a), ("B/7:2", a), ("C/8:3", alias)])
        self.assertFalse(self.index.is_template(a))
        self.index.ingest([("C/8:4", b)])
        self.assertTrue(self.index.is_template(a))
        self.assertTrue(self.index.is_template(alias))
        proof = self.index.witness_coordinates(template_signature(b))
        self.assertIn("C/8:4", proof)
        self.assertEqual(len(set(proof)), 2)
        self.assertFalse(self.index.is_template(b.replace("春", "冬")))
        self.assertFalse(self.index.is_template("取材班は羽村市を訪れて話を聞きました。"))

    def test_ambiguous_place_is_not_proof(self):
        a = self.heading("東京都府中市")
        b = self.heading("広島県府中市")
        self.index.ingest([("1:4", a), ("2:4", self.heading("府中市"))])
        self.assertFalse(self.index.is_template(a))
        self.index.ingest([("3:4", b)])
        self.assertEqual(set(self.index.witness_coordinates(template_signature(a))), {"1:4", "3:4"})
        self.index.ingest([("4:0", "大阪の旬の食材を探す。"), ("8:0", "大阪府の旬の食材を探す。")])
        self.assertFalse(self.index.is_template("大阪市の旬の食材を探す。"))

    def test_more_precise_locality_is_not_a_place_swap(self):
        for i, place in enumerate(("相模原市", "神奈川県相模原市南区", "神奈川県")):
            self.index.ingest([(str(i), "出身地：" + place)])
        self.assertFalse(self.index.is_template("出身地：神奈川県相模原市"))
        self.index.ingest([("3", "出身地：神奈川県相模原市緑区")])
        self.assertTrue(self.index.is_template("出身地：神奈川県相模原市南区"))
        self.index.ingest([("4", self.heading("福岡市")), ("5", self.heading("久留米市"))])
        self.assertTrue(self.index.is_template(self.heading("久留米市")))

    def test_wanted_shapes_and_text_prefilter(self):
        other = self.dir / "wanted.sqlite"
        a, b = self.heading("長野市"), self.heading("函館市")
        for text in (a, b, self.heading("札幌"), self.heading("ﾆｾｺ町")):
            self.assertTrue(may_contain_place(text))
        self.assertFalse(may_contain_place("今日はよく晴れた。"))
        with TemplateIndex(other, corpus_id="pinned:test") as wanted:
            wanted.ingest([("w:4", a)])
            self.index.ingest([("1", a), ("2", b), ("3", "富山市の学校に伺いました。")], wanted=wanted)
        self.assertEqual(self.index.stats(), {"confirmed_families": 1, "pending_families": 0})
        self.index.merge_from(self.path)
        self.assertTrue(self.index.is_template(a))

    def test_every_gazetteer_label_and_canonical_variant_reaches_signature(self):
        full, bare, _ = _gazetteer()
        for name in sorted(full | bare):
            for spelling in {name, unicodedata.normalize("NFD", name)}:
                sentence = self.heading(spelling)
                self.assertTrue(may_contain_place(sentence), name)
                normalized = _normalize(sentence)
                self.assertEqual(_signature_spans(normalized), list(_place_spans(normalized)), name)
                self.assertIsNotNone(template_signature(sentence), name)

    def test_optional_arrow_filter_includes_normalization_variants(self):
        try:
            import pyarrow as pa
        except ImportError:
            self.skipTest("Arrow is an optional acceleration")
        full, bare, _ = _gazetteer()
        docs = [self.heading(unicodedata.normalize("NFD", s)) for s in sorted(full | bare)]
        docs += [self.heading("ﾆｾｺ町"), "This string contains only ASCII.", None]
        mask = place_candidate_mask(pa.chunked_array([docs[:500], docs[500:]])).to_pylist()
        self.assertTrue(all(mask[:-2]))
        self.assertEqual(mask[-2:], [False, False])

    def test_normalization_only_folds_width_and_equivalent_whitespace(self):
        a = "資料Ａは　札幌市中央区で配布中！"
        b = "資料Aは  福岡市中央区で配布中!"
        self.index.ingest([("1", a), ("2", b)])
        self.assertTrue(self.index.is_template(a))
        self.assertFalse(self.index.is_template(a.replace("Ａ", "ａ")))
        self.assertFalse(self.index.is_template(a.replace("！", "？")))
        self.assertNotEqual(template_signature(a.replace("Ａ", "①"))[0],
                            template_signature(b.replace("A", "1"))[0])
        self.assertIsNone(template_signature("大阪府、京都府。"))
        self.assertIsNone(template_signature("東京です。"))
        self.assertIsNone(template_signature("一般のニュースを扱います。"))

    def test_multiple_slots_and_replay_of_same_coordinate(self):
        a = "青森県から秋田県へと移動しました。"
        b = "青森県から岩手県へと移動しました。"
        self.index.ingest([("10:3", a), ("10:3", a), ("10:3", b)])
        self.assertFalse(self.index.is_template(a))
        self.index.ingest([("10:4", a)])
        self.assertEqual(self.index.stats(), {"confirmed_families": 1, "pending_families": 0})
        self.assertEqual(set(self.index.witness_coordinates(template_signature(a))), {"10:3", "10:4"})

    def test_failed_batch_rolls_back_and_metadata_is_checked(self):
        a = self.heading("沖縄県")
        b = self.heading("岩手県")
        with self.assertRaises(ValueError):
            self.index.ingest([("7:1", a), ("", b)])
        self.assertEqual(self.index.stats()["pending_families"], 0)
        self.index.ingest([("2:3", a)])
        with self.assertRaises(ValueError):
            TemplateIndex(self.path, corpus_id="other")
        with TemplateIndex(self.path, corpus_id="pinned:test", read_only=True) as rd:
            self.assertEqual(rd.stats()["pending_families"], 1)
            with self.assertRaises(sqlite3.OperationalError):
                rd.ingest([("3:5", b)])

    def test_source_shard_merge_and_partitioning(self):
        a = self.heading("函館市")
        b = self.heading("鹿児島市")
        other = self.dir / "shard.sqlite"
        with TemplateIndex(other, corpus_id="pinned:test") as shard:
            shard.ingest([("14:9", b), ("15:1", "福島県で工程を確認します。"),
                          ("16:3", "大分県で工程を確認します。")])
        self.index.ingest([("11:3", a)])
        self.index.merge_from(other)
        self.index.merge_from(other)
        self.assertEqual(self.index.stats(), {"confirmed_families": 2, "pending_families": 0})
        with TemplateIndex(self.path, corpus_id="pinned:test", read_only=True) as fresh:
            self.assertEqual(set(fresh.witness_coordinates(template_signature(a))), {"11:3", "14:9"})
        for n in (1, 3, 256, 601):
            self.assertEqual(partition_for(template_signature(a), n), partition_for(template_signature(b), n))
        self.assertNotIn(a.encode(), self.path.read_bytes())
        self.assertNotIn(b.encode(), self.path.read_bytes())

    def test_pending_support_is_bounded_with_identical_reposts(self):
        a = self.heading("函館市")
        self.index.ingest((str(i), a) for i in range(100))
        self.assertEqual(self.index.db.execute("SELECT count(*) FROM pending").fetchone()[0], 2)
        self.assertFalse(self.index.is_template(a))
        self.index.ingest([("0", self.heading("稚内市"))])
        self.assertTrue(self.index.is_template(a))


if __name__ == "__main__":
    unittest.main()

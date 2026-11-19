import unittest
import gzip
import json
from contextlib import nullcontext
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import verify_reference_glyph_contexts as check


class ReferenceGlyphContextTest(unittest.TestCase):
    def test_categories_use_one_selected_center_and_specific_occurrence(self):
        original = "武鉉と鉉【つる】と鉉を鉄瓶の説明で挙げる。"
        self.assertEqual(list(check.occurrences(original)), [
            ("鉉","reference_given_name_spelling"), ("鉉","explicit_handle_expression"),
            ("鉉","same_center_vessel_cue")])
        self.assertEqual(list(check.occurrences("摑み摑む。摑と掴と世鉉。")), [
            ("摑","specified_okurigana"), ("摑","specified_okurigana"), ("摑","unclassified"),
            ("鉉","reference_given_name_spelling")])
        totals = check.Totals()
        totals.page(["鍋。","鉉。"],"https://example.org/")
        self.assertEqual(totals.value(("鉉","unclassified"))["occurrences"],1)

    def test_same_page_multiple_categories_and_shared_or_capped_sites(self):
        web, external = check.Totals(), check.Totals()
        web.page(["世鉉。世鉉。", "鉉（つる）。"], "https://a.example.org/")
        external.page(["鉉【つる】。"],"https://a.example.org/z")
        web.merge(external)
        self.assertEqual(web.value("鉉"), {"occurrences":4,"documents":2,"sites_capped_at_four":1})
        self.assertEqual(web.value(("鉉","reference_given_name_spelling"))["documents"],1)
        for site in ("example.net","example.com","example.jp"):
            web.page(["世鉉。"],"https://"+site)
        self.assertEqual(web.value("鉉")["sites_capped_at_four"],4)
        check.compare_checkpoint(web, {"counts":{"kanji/鉉":7},"support":{"kanji/鉉":5},
                                       "sites":{"kanji/鉉":None}})
        with self.assertRaises(ValueError):
            check.compare_checkpoint(web, {"counts":{"kanji/鉉":7},"support":{"kanji/鉉":5},
                                          "sites":{"kanji/鉉":[]}})

    def test_zero_pruning_never_opens_source_and_rejects_inconsistent_support(self):
        summary = {"number":0,"sentences":5,"logical_sha256":"f"*64}
        stats = {"shard":0,"sentences":5,"documents":3,"counts":{},"support":{},"sites":{}}
        with patch.object(check.coverage,"read_checkpoint",return_value=stats), patch.object(check,"scan") as scan:
            _, result = check.web(Path("."),Path("."),"old","policy",[summary])
            scan.assert_not_called()
            self.assertEqual(result["verified_zero_shards_skipped"],1)
            stats["support"]["kanji/摑"] = 1
            with self.assertRaises(ValueError):
                check.web(Path("."),Path("."),"old","policy",[summary])

    def test_real_reference_plan_and_stored_policy_are_bound(self):
        self.assertEqual(check.current_plan(check.POLICY),
                         "5ea2afbe408f226553be1746476b62c3ddfff8721cee5c3ccb052921768fed9f")

    def test_external_recovery_checks_work_identity_volume_and_digest(self):
        data = {"example":1}
        rows = [{"origin":"book","work_id":"w","start":0,"end":7,
                 "source_url":"https://example.org/x","surface":"鉉【つる】。"}]
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            (directory/"external-selection.json").write_text(json.dumps(data))
            with patch.object(check.external_selection,"resolve",return_value=rows):
                settings = {"external_selection_sha256":check.digest(data)}
                inventory = {"external_sentences":1,"external_sources":1}
                counts, report = check.external(directory,settings,inventory)
                self.assertEqual(counts.value(("鉉","explicit_handle_expression")),
                                 {"occurrences":1,"documents":1,"sites_capped_at_four":1})
                self.assertEqual(report["works"],1)
                with self.assertRaises(ValueError):
                    check.external(directory,settings,{"external_sentences":1,"external_sources":2})
                with self.assertRaises(ValueError):
                    check.external(directory,{"external_selection_sha256":"0"*64},inventory)

    def test_complete_report_with_real_manifest_cache_and_separately_resolved_companion(self):
        shard = check.source.Shard(0, 0, "fake.parquet", 1, 1, 1, 1, "0"*64)
        group = check.source.Group(0, 0, 1)
        text = "武鉉。"
        record = {"text":text, "url":"https://example.org/web"}
        source_reader = SimpleNamespace(groups=[group], rows=lambda *args,**kwargs: [(0,record)])
        external = {"origin":"book", "work_id":"w", "start":0,"end":6,"source_url":"https://example.org/work",
                    "surface":"鉉【つる】。"}
        ev = {"fixture":"one work"}
        settings = {"source":check.source.REVISION, "method":"limit_identical_surfaces",
                    "external_selection_sha256":check.digest(ev)}
        with TemporaryDirectory() as folder, patch.object(check.source,"shards",return_value=[shard]), \
                patch.object(check,"ProjectedShardReader",return_value=nullcontext(source_reader)), \
                patch.object(check.external_selection,"verify",return_value={"sources":1,"sentences":1}), \
                patch.object(check.external_selection,"resolve",return_value=[external]):
            root = Path(folder)
            policy = check.manifest.initialize(root,settings)
            (root/"external-selection.json").write_bytes(check.manifest.canonical(ev))
            with check.manifest.ShardManifest(root,shard,policy) as db:
                entry = check.manifest.Entry.from_text(0,0,len(text),text)
                db.write_group(group,[entry],visited_rows=1)
                logical = db.summary()["logical_sha256"]
            plan = check.current_plan(policy)
            (root/plan).mkdir()
            stats = {"shard":0,"logical_sha256":logical,"documents":1,"sentences":1,
                     "counts":{"kanji/鉉":1},"support":{"kanji/鉉":1},
                     "sites":{"kanji/鉉":[check.coverage.site_hash(record["url"])]}}
            blob = {"plan_sha256":plan,"statistics":stats,"statistics_sha256":check.digest(stats)}
            (root/plan/"000.json.gz").write_bytes(gzip.compress(check.manifest.canonical(blob)))
            one = {"occurrences":1,"documents":1,"sites_capped_at_four":1}
            two = {**one,"occurrences":2,"documents":2}
            web_gaps = {"kanji/摑":check.ZERO,"kanji/鉉":one}
            full_gaps = {**web_gaps, "kanji/鉉":two}
            report = {"source":check.source.REVISION,"policy":policy,"reference":check.REFERENCE,
                      "scope":"complete_selection","shard_numbers":[0],"ordered_logical_hashes_sha256":check.digest([logical]),
                      "sentences_replayed":1,"contributing_documents":1,"reference_forms_in_fewer_than_four_sites":web_gaps,
                      "assembled_coverage":{
                          "external":{"selection_sha256":check.digest(ev),"sentences_replayed":1,"contributing_works":1},
                          "combined":{"sentences_replayed":2,"contributing_documents":2,"reference_forms_in_fewer_than_four_sites":full_gaps},
                          "external_form_and_probe_contributions":{"kanji/鉉":{"fineweb2":one,"external":one,"combined":two}}}}
            path = root/"report.json"
            path.write_bytes(check.manifest.canonical(report))
            result = check.final(root,root,path)
            self.assertEqual(result["combined"]["鉉"]["any"],two)
            self.assertEqual(result["web"]["glyphs"]["鉉"]["contexts"]["reference_given_name_spelling"],one)
            self.assertEqual(result["external"]["glyphs"]["鉉"]["contexts"]["explicit_handle_expression"],one)
            report["assembled_coverage"]["external_form_and_probe_contributions"]["kanji/鉉"]["external"] = check.ZERO
            path.write_bytes(check.manifest.canonical(report))
            with self.assertRaisesRegex(ValueError,"Published external contribution"):
                check.final(root,root,path)

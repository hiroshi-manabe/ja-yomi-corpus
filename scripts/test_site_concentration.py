import tempfile
import unittest
from contextlib import nullcontext
from pathlib import Path
from unittest.mock import patch

import site_concentration as study


class SiteConcentrationTest(unittest.TestCase):
    def test_same_sites_and_rows_compared_despite_changed_ranks_or_extra_groups(self):
        source, manifest = study.source, study.manifest
        shard = source.Shard(0, 0, "test.parquet", 100, 5, 2, 8, "0" * 64)
        group = source.Group(0, 0, 4)
        urls = ["https://news.example.co.jp/item", "https://shop.example.co.jp/item",
                "https://other.com", "missing-host"]
        class Reader:
            groups = [group, source.Group(1, 4, 1)]
            def rows(self, i, columns):
                assert i == 0 and columns == ("url",)
                return enumerate({"url": url} for url in urls)
        with tempfile.TemporaryDirectory() as tmp:
            paths = []
            for name, multiplicity in [("earlier", [1, 1, 0, 1]), ("later", [0, 0, 2, 1])]:
                path = Path(tmp) / name
                settings = {"source": source.REVISION, "frame_recipe": {"seed": 1, "stride": 2}}
                if name == "later":
                    settings["supplemental_groups"] = {"0": [1]}
                policy = manifest.initialize(path, settings)
                entries = [manifest.Entry.from_text(row, pos, pos + 1, "あい")
                           for row, count in enumerate(multiplicity) for pos in range(count)]
                with manifest.ShardManifest(path, shard, policy) as db:
                    db.write_group(group, entries, visited_rows=4)
                paths.append((name, path))
            def group_number(shard, frame):
                self.assertEqual(frame, {"frame_recipe": {"seed": 1, "stride": 2}})
                return 0
            with (patch.object(source, "shards", return_value=[shard]),
                  patch.object(source, "open_shard", return_value=nullcontext(Reader())),
                  patch.object(study.matched, "group_number", side_effect=group_number)):
                result = study.assess(paths, workers=1, host_detail=["example.co.jp"])
            self.assertEqual(result["source_documents"], {"total":4, "unknown_site":1, "distinct_sites":2,
                                                         "largest_site":2, "largest_ten_sites":3})
            self.assertEqual(result["requested_hostname_detail"]["example.co.jp"]["source_documents"],
                             {"total": 2, "distinct_hostnames": 2, "largest_hostname": 1})
            self.assertEqual(result["requested_hostname_detail"]["example.co.jp"]["stages"]["later"]["documents"],
                             {"total": 0, "distinct_hostnames": 0, "largest_hostname": 0})
            later = result["stages"]["later"]
            self.assertEqual((later["documents"]["total"], later["sentences"]["total"]), (2, 3))
            self.assertEqual(result["ten_largest_selected_sites"],
                             [{"source_documents":1, "stages":{"earlier":{"documents":0,"sentences":0},
                                                              "later":{"documents":1,"sentences":2}}}])

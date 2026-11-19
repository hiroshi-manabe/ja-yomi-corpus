"""Exercise publication and atomic restoration with a local object transport."""

import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import archive_checkpoint
import archive_release as release
import collect_selection
import external_selection
import selection_manifest as manifest
import source_snapshot as source


class ReleaseTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.base, self.refined, self.final = [self.root / name for name in ('base', 'refined', 'final')]
        self.remote = self.root / 'remote'
        self.calls = []
        self.shards = [source.Shard(i, 2*i, f'{i}.parquet', 99, 2, 1, 8, f'{i:064x}') for i in range(2)]
        for p in (patch.object(source, 'shards', return_value=self.shards),
                  patch.object(archive_checkpoint.subprocess, 'run', side_effect=self.transport)):
            p.start()
            self.addCleanup(p.stop)
        self.frame = collect_selection._sampling_plan(100, 1)
        self.base_policy, initial = self.selection(self.base, {'frame_recipe': self.frame}, 2)
        self.refined_policy, intermediate = self.selection(self.refined, {
            'method': 'refine_guarded', 'frame_recipe': self.frame, 'base_policy': self.base_policy}, 1)
        self.metadata(self.refined, 'base-policy.json', release._read(self.base / 'policy.json'))
        for a, b in zip(initial['shards'], intermediate['shards'], strict=True):
            self.metadata(self.refined, f"provenance/{b['number']:03d}.json", {'base': a, 'refined': b})
        self.metadata(self.refined, 'refinement.json', {
            'state': 'candidate', 'policy_sha256': self.refined_policy, 'base_policy': self.base_policy,
            'base_inventory_sha256': release._id(initial), 'inventory_sha256': release._id(intermediate),
            'base_sentences': 4, 'sentences': 2, 'shards': 2})
        self.policy, _ = self.selection(self.final, {
            'method': 'limit_identical_surfaces', 'base_policy': self.refined_policy,
            'base_inventory_sha256': release._id(intermediate), 'requires_quality_review': True,
            'frame_recipe': self.frame}, 1)
        self.metadata(self.final, 'base-policy.json', release._read(self.refined / 'policy.json'))
        self.metadata(self.final, 'assembly.json', {'policy_sha256': self.policy, 'sentences': 2, 'base_selections': 2})
        self.review = {'decision':'accept', 'policy_sha256':self.policy,
                       'retained_review':'quality', 'rejected_review':'loss', 'coverage_review':'register audit'}
        self.frozen = manifest.freeze(self.final, self.policy, review=self.review)

    def selection(self, directory, recipe, count, *, companion=None):
        policy = manifest.initialize(directory, recipe)
        if companion is not None:
            self.metadata(directory, 'external-selection.json', companion)
        for s in self.shards:
            with manifest.ShardManifest(directory, s, policy) as m:
                entries = [manifest.Entry.from_text(s.first_row+i, 0, 3, '雪だ。') for i in range(count)]
                m.write_group(source.Group(0, s.first_row, 2), entries, visited_rows=2)
        return policy, manifest._inventory(directory, policy, False)

    @staticmethod
    def metadata(directory, name, value):
        path = directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(manifest.canonical(value) + b'\n')

    def transport(self, args, check):
        self.assertTrue(check)
        self.assertEqual(args[:3], ['fake', 'r2', 'object'])
        verb, key = args[3:5]
        self.calls.append((verb, key))
        path = self.remote / key
        local = Path(args[6])
        if verb == 'put':
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(local, path)
        else:
            self.assertEqual(verb, 'get')
            shutil.copyfile(path, local)

    def publish(self):
        return release.publish(self.final, [self.base, self.refined], wrangler='fake')

    def test_round_trip_after_losing_local_data_and_no_ancestor_locators(self):
        receipt = self.publish()
        first_puts = [key for verb, key in self.calls if verb == 'put']
        self.assertEqual(sum(key.endswith('.sqlite') for key in first_puts), 2)
        self.assertTrue(all(self.policy in k for k in first_puts if k.endswith('.sqlite')))
        self.assertTrue(first_puts[-1].endswith('/release.json'))
        self.calls.clear()
        self.assertEqual(self.publish(), receipt)
        self.assertFalse(any(k.endswith('.sqlite') for v, k in self.calls if v == 'put'))
        for directory in (self.base, self.refined, self.final):
            shutil.rmtree(directory)
        restored = self.root / 'restored'
        self.assertEqual(release.restore(receipt['key'], restored, wrangler='fake')['sentences'], 2)
        self.assertEqual(manifest.verify(restored, self.policy), self.frozen)
        self.assertEqual(release._read(restored / 'bases' / self.refined_policy / 'base-policy.json'),
                         release._read(restored / 'bases' / self.base_policy / 'policy.json'))
        self.assertTrue((restored / 'bases' / self.refined_policy / 'provenance' / '001.json').is_file())
        self.assertFalse(list((restored / 'bases').rglob('*.sqlite')))
        with self.assertRaises(FileExistsError):
            release.restore(receipt['key'], restored, wrangler='fake')

    def test_aozora_companion_round_trip_and_binding(self):
        self.check_companion(external_selection.DEFAULT, 1)

    def test_precision_lineage_requires_its_own_receipts_and_restores_all_three_sources(self):
        precision = self.root / 'precision'
        polished = manifest._inventory(self.refined, self.refined_policy, False)
        precision_policy, selected = self.selection(precision, {
            'method':'precision_refinement', 'frame_recipe':self.frame, 'base_policy':self.refined_policy}, 1)
        self.metadata(precision, 'base-policy.json', release._read(self.refined / 'policy.json'))
        for a, b in zip(polished['shards'], selected['shards'], strict=True):
            self.metadata(precision, f"provenance/{b['number']:03d}.json", {'base':a, 'refined':b})
        completion = {'state':'candidate', 'policy_sha256':precision_policy, 'base_policy':self.refined_policy,
                      'base_inventory_sha256':release._id(polished), 'inventory_sha256':release._id(selected),
                      'base_sentences':polished['sentences'], 'sentences':selected['sentences'], 'shards':2}
        package = release._read(external_selection.DEFAULT.with_name('external-selection-v3.json'))
        final = self.root / 'approved'
        policy, inventory = self.selection(final, {
            'method':'limit_identical_surfaces', 'frame_recipe':self.frame, 'base_policy':precision_policy,
            'base_inventory_sha256':release._id(selected), 'requires_quality_review':True,
            'requires_inventory_review':True, 'external_selection_sha256':release._id(package)}, 1, companion=package)
        self.metadata(final, 'base-policy.json', release._read(precision / 'policy.json'))
        self.metadata(final, 'assembly.json', {'policy_sha256':policy, 'sentences':2, 'base_selections':2})
        frozen = manifest.freeze(final, policy, review={**self.review, 'policy_sha256':policy,
                                                       'inventory_sha256':release._id(inventory)})
        ancestors = [precision, self.refined, self.base]
        with self.assertRaisesRegex(ValueError, 'Missing refinement completion receipt'):
            release.publish(final, ancestors, wrangler='fake')
        self.assertFalse(self.calls)
        self.metadata(precision, 'refinement.json', completion)
        receipt = release.publish(final, ancestors, wrangler='fake')
        for directory in [final, *ancestors]:
            shutil.rmtree(directory)
        dest = self.root / 'recovered'
        restored = release.restore(receipt['key'], dest, wrangler='fake')
        self.assertEqual(restored['total_sentences'], 5)
        self.assertEqual(manifest.verify(dest, policy), frozen)
        self.assertEqual(release._read(dest / 'external-selection.json'), package)
        self.assertEqual(release._read(dest / 'bases' / precision_policy / 'refinement.json'), completion)
        self.assertEqual(set(p.name for p in (dest / 'bases').iterdir()),
                         {precision_policy, self.refined_policy, self.base_policy})
        self.assertFalse(list((dest / 'bases').rglob('*.sqlite')))

    def test_combined_companion_round_trip_and_binding(self):
        self.check_companion(external_selection.DEFAULT.with_name('external-selection-v2.json'), 2)

    def test_public_attribution_survives_four_work_release_round_trip(self):
        path = external_selection.DEFAULT.with_name('external-selection-v4.json')
        self.check_companion(path, 4)
        attribution = release._read(path)['hoshizora_cc_by']['attribution']
        self.assertEqual(attribution['source_url'], 'https://slib.net/22323')
        self.assertEqual(attribution['license_url'], 'https://creativecommons.org/licenses/by/4.0/')
        self.assertTrue(attribution['changes'])

    def test_merged_essay_companion_round_trip_and_binding(self):
        two = release._read(external_selection.DEFAULT.with_name('external-selection-v2.json'))
        essay = release._read(external_selection.DEFAULT.with_name('aozora-sixfold-supplement.json'))
        self.metadata(self.root, 'combined.json', external_selection.merge_aozora(two, essay))
        self.check_companion(self.root / 'combined.json', 3)

    def check_companion(self, manifest_file, expected):
        package = release._read(manifest_file)
        directory = self.root / 'external'
        recipe = {'frame_recipe': self.frame, 'requires_quality_review': True,
                  'external_selection_sha256': release._id(package)}
        policy, _ = self.selection(directory, recipe, 1, companion=package)
        frozen = manifest.freeze(directory, policy, review={**self.review, 'policy_sha256': policy})
        receipt = release.publish(directory, wrangler='fake')
        shutil.rmtree(directory)
        dest = self.root / 'recovered'
        result = release.restore(receipt['key'], dest, wrangler='fake')
        self.assertEqual(result['external_sources'], expected)
        self.assertEqual(result['external_sentences'], expected)
        self.assertEqual(result['total_sentences'], 2 + expected)
        self.assertEqual(release._read(dest / 'external-selection.json'), package)
        self.assertEqual(manifest.verify(dest, policy), frozen)
        self.calls.clear()
        self.metadata(dest, 'external-selection.json', {**package, 'works': []})
        with self.assertRaisesRegex(ValueError, 'External selection'):
            release.publish(dest, wrangler='fake')
        self.metadata(self.final, 'external-selection.json', package)
        with self.assertRaisesRegex(ValueError, 'External selection'):
            self.publish()
        with self.assertRaisesRegex(ValueError, 'ancestor'):
            release._metadata_name('external-selection.json', final=False)
        self.assertFalse(self.calls)

    def test_bad_local_lineage_and_incomplete_final_never_upload(self):
        with self.assertRaisesRegex(ValueError, 'Missing'):
            release.publish(self.final, [self.refined], wrangler='fake')
        path = self.refined / 'provenance' / '000.json'
        original = path.read_bytes()
        path.write_text('{}')
        with self.assertRaisesRegex(ValueError, 'Per-shard'):
            self.publish()
        path.write_bytes(original)
        (self.final / 'freeze.json').unlink()
        with self.assertRaisesRegex(ValueError, 'frozen'):
            self.publish()
        self.assertFalse(self.calls)

    def test_archive_binds_boundary_totals_to_the_accepted_policy(self):
        receipt = release._read(self.final / 'assembly.json')
        self.metadata(self.final, 'assembly.json', {**receipt, 'line_wrap_excluded': 1})
        with self.assertRaisesRegex(ValueError, 'line-wrap'):
            self.publish()
        self.assertFalse(self.calls)

    def locality_proof(self, original):
        import locality_mask

        shards = [{
            "number": i, "logical_sha256": row["logical_sha256"], "scanned_occurrences": 1,
            "localized_introduction": 1 - i, "repeated_later_promotion": 0,
            "matched_occurrences": 1 - i, "entries_sha256": "c" * 64 if not i else locality_mask.digest([])
        } for i, row in enumerate(original["shards"])]
        return {
            "format": locality_mask.FORMAT, "source": source.REVISION, "policy": self.refined_policy,
            "shards": 2, "inventory_sha256": release._id(original), "registry_sha256": locality_mask.REGISTRY_SHA,
            "postal_zip_sha256": locality_mask.ZIP_SHA, "surface_index_sha256": locality_mask.INDEX_SHA,
            "implementation_sha256": locality_mask.software(), "scanned": 2, "scanned_groups": 2,
            "shortlist_documents": 1, "shortlist_occurrences": 1, "matched_occurrences": 1,
            "verified": {"public_shortlist_documents": 1, "localized_introduction": 1, "repeated_later_promotion": 0},
            "shard_receipt_root": release._id([r["logical_sha256"] for r in shards]),
            "entries_sha256": release._id([r["entries_sha256"] for r in shards]),
            "shard_summaries": shards, "includes_reserved_groups": True,
        }

    def test_corroborated_locality_totals_survive_restore_and_reject_false_net_omissions(self):
        import locality_mask
        original = manifest._inventory(self.refined, self.refined_policy, False)
        proof = self.locality_proof(original)
        final = self.root / "campaign-final"
        settings = {"method": "limit_identical_surfaces", "source": source.REVISION, "frame_recipe": self.frame,
                    "base_policy": self.refined_policy, "base_inventory_sha256": release._id(original),
                    "pre_cap_locality": proof, "pre_cap_locality_overlap_by_shard": [0, 0], "requires_quality_review": True}
        policy = manifest.initialize(final, settings)
        for shard in self.shards:
            group = source.Group(0, shard.first_row, 2)
            kept = [manifest.Entry.from_text(shard.first_row, 0, 3, "雪だ。")] if shard.number else []
            with manifest.ShardManifest(final, shard, policy) as saved:
                saved.write_group(group, kept, visited_rows=2)
        assembly = {"policy_sha256": policy, "sentences": 1, "base_selections": 2, "complete_shards": 2,
                    "supplemental_entries": 0, "copies_omitted": 0, "eligible_with_supplements": 1,
                    "locality_gross_excluded": 1, "locality_boundary_overlap": 0, "locality_excluded": 1,
                    "q5_after_pre_cap_filters": 1, "pre_cap_locality_sha256": release._id(proof)}
        self.metadata(final, "assembly.json", assembly)
        self.metadata(final, "base-policy.json", release._read(self.refined / "policy.json"))
        manifest.freeze(final, policy, review={**self.review, "policy_sha256": policy})
        with patch.object(locality_mask, "PRECISION", self.refined_policy):
            published = release.publish(final, [self.refined, self.base], wrangler="fake")
            restored = self.root / "campaign-restored"
            receipt = release.restore(published["key"], restored, wrangler="fake")
            self.assertEqual(receipt["sentences"], 1)
            self.assertEqual(release._read(restored / "assembly.json"), assembly)
            self.assertFalse(list(restored.rglob("shard-000.json")))
            original_read = release._read
            def inconsistent_metadata(path):
                data = original_read(path)
                if path.name == "metadata.json" and "assembly.json" in data:
                    data["assembly.json"]["locality_excluded"] = 0
                return data
            invalid = self.root / "campaign-corrupt"
            with patch.object(release, "_read", side_effect=inconsistent_metadata):
                with self.assertRaisesRegex(ValueError, "assembly counts"):
                    release.restore(published["key"], invalid, wrangler="fake")
            self.assertFalse(invalid.exists())
            self.metadata(final, "assembly.json", dict(assembly, locality_excluded=0))
            self.calls.clear()
            with self.assertRaisesRegex(ValueError, "assembly counts"):
                release.publish(final, [self.refined, self.base], wrangler="fake")
            self.assertFalse(self.calls)

    def test_exact_reviewed_omissions_travel_with_release_and_reconcile_to_final_inventory(self):
        import hashlib
        import assemble_selection
        omit = manifest.Entry.from_text(0, 0, 3, '雪だ。')
        evidence = {'format': 'ja-yomi-reviewed-occurrence-omissions-v1', 'source_revision': source.REVISION,
                    'precision_policy_sha256': self.refined_policy, 'review_frame_sha256': 'e'*64,
                    'entries': [{'surface_blake2b128': omit.digest.hex(), 'reason': 'malformed',
                                 'sentence_id_sha256': hashlib.sha256(omit.sentence_id.encode()).hexdigest()}]}
        path = self.root/'reviewed.json'
        path.write_bytes(manifest.canonical(evidence))
        final = self.root/'omission-final'
        with patch.object(assemble_selection, 'REVIEWED_PRECISION_SHA256', self.refined_policy):
            stats = assemble_selection.assemble(self.refined, final, limit=3, reviewed_omissions=path)
            policy = stats['policy_sha256']
            inventory = manifest._inventory(final, policy, False)
            self.assertEqual([s['sentences'] for s in inventory['shards']], [0, 1])
            manifest.freeze(final, policy, review={**self.review, 'policy_sha256':policy,
                                                   'inventory_sha256':release._id(inventory)})
            receipt = release.publish(final, [self.refined, self.base], wrangler='fake')
            recovered = self.root/'omission-restored'
            release.restore(receipt['key'], recovered, wrangler='fake')
            self.assertEqual(release._read(recovered/'policy.json')['reviewed_omissions'], evidence)
            self.assertEqual(release._read(recovered/'assembly.json')['reviewed_omissions_sha256'], release._id(evidence))
            self.metadata(final, 'assembly.json', dict(stats, reviewed_occurrences_excluded=0))
            self.calls.clear()
            with self.assertRaisesRegex(ValueError, 'assembly counts'):
                release.publish(final, [self.refined, self.base], wrangler='fake')
            self.assertFalse(self.calls)

    def test_four_work_two_filter_review_survives_workspace_loss(self):
        import copy
        from collections import Counter
        from contextlib import nullcontext
        import coverage_final
        from types import SimpleNamespace
        import audit_final_selection as audit
        import line_wrap_mask
        import locality_mask
        import review_evidence

        base = manifest._inventory(self.refined, self.refined_policy, False)
        locality = self.locality_proof(base)
        profile = line_wrap_mask.profile()
        boundary = {'format': line_wrap_mask.FORMAT, 'source': source.REVISION, 'policy_sha256': self.refined_policy,
                    'inventory_sha256': release._id(base), 'rule_sha256': profile['rule_sha256'], 'profile': profile,
                    'profile_sha256': release._id(profile), 'upstream': 2, 'excluded': 1, 'remaining': 1, 'groups': 2,
                    'shards': [{'shard': n, 'groups': 1, 'upstream': 1, 'excluded': 1-n, 'remaining': n,
                                'root_sha256': 'b'*64, 'shard_sha256': r['logical_sha256']}
                               for n,r in enumerate(base['shards'])]}
        companion = release._read(external_selection.DEFAULT.with_name('external-selection-v4.json'))
        literary = release._read(external_selection.DEFAULT.with_name('external-context-review.json'))
        directory = self.root/'both-filters'
        settings = {'method':'limit_identical_surfaces', 'source':source.REVISION, 'frame_recipe':self.frame,
                    'base_policy':self.refined_policy, 'base_inventory_sha256':release._id(base),
                    'pre_cap_line_wrap':boundary, 'pre_cap_locality':locality, 'pre_cap_locality_overlap_by_shard':[1,0],
                    'requires_quality_review':True, 'requires_inventory_review':True,
                    'external_selection_sha256':release._id(companion)}
        policy = manifest.initialize(directory, settings)
        self.metadata(directory, 'external-selection.json', companion)
        for shard in self.shards:
            data = [manifest.Entry.from_text(2,0,3,'雪だ。')] if shard.number else []
            with manifest.ShardManifest(directory,shard,policy) as db:
                db.write_group(source.Group(0,shard.first_row,2),data,visited_rows=2)
        inventory = manifest._inventory(directory,policy,False)
        self.metadata(directory, 'base-policy.json', release._read(self.refined/'policy.json'))
        assembly = {'policy_sha256':policy, 'sentences':1, 'complete_shards':2, 'base_selections':2,
                    'supplemental_entries':0, 'copies_omitted':0, 'eligible_with_supplements':1,
                    'line_wrap_excluded':1, 'q5_after_line_wrap':1, 'pre_cap_line_wrap_sha256':release._id(boundary),
                    'locality_gross_excluded':1, 'locality_boundary_overlap':1, 'locality_excluded':0,
                    'q5_after_pre_cap_filters':1, 'pre_cap_locality_sha256':release._id(locality)}
        self.metadata(directory,'assembly.json',assembly)

        decisions = {**self.review, 'policy_sha256':policy, 'inventory_sha256':release._id(inventory),
                     'reviewers':[{'kind':'test fixture', 'role':'assigned synthetic labels'}]}
        chosen = {'retained':[(2,0)], 'quality_excluded':[(3,0)], 'line_wrap_excluded':[(0,0)], 'locality_excluded':[],
                  'document_cap_omitted':[], 'downstream_quality_excluded':[], 'identical_surface_omitted':[]}
        meta = {'scope':'actual_complete_manifest', 'total_fineweb2_retained':1, 'policy_sha256':policy,
                'global_retained_draw':{'total_occurrences':1, 'eligible_after_prior_review':1,
                                        'excluded_by_prior_review':0, 'drawn':1, 'draw_seed':100},
                'inventory_sha256':release._id(inventory), 'audit_rule_hashes':{'fixture':'b'*64},
                'external_stratum':audit.external_population(directory,settings,inventory),
                'global_line_wrap_draw':{'proof_sha256':release._id(boundary)},
                'global_locality_draw':{'proof_sha256':release._id(locality)}}
        contexts = {r:([SimpleNamespace(text='雪だ。', start=0, end=3)], {0} if r==3 else set()) for r in (0,2,3)}
        state = (meta,chosen,contexts)
        labels = {k:[] for k in chosen}
        labels.update(retained=['usable'], quality_excluded=['privacy'], line_wrap_excluded=['boundary'])
        registers = {k:[None]*len(v) for k,v in labels.items()}
        registers['retained'] = ['U']
        context = audit.report(state,labels,registers=registers)
        audit.verify_report(state,context)
        def web_source(shard, **kwargs):
            group = source.Group(0,shard.first_row,2)
            def rows(number,columns):
                return [(r,{'text':'雪だ。','url':'https://example.test/weather'}) for r in range(group.first_row,group.first_row+2)]
            return nullcontext(SimpleNamespace(groups=[group],rows=rows))
        # Isolate network access to the publisher's four source files. The publication
        # and restore still validate the complete reviewed v4 companion offline.
        external_counts = (Counter(),Counter(),{}, {'selection_sha256':release._id(companion),
                           'sentences_replayed':4,'contributing_works':4,'publisher_sites':['aozora.gr.jp','slib.net']})
        with patch.object(source,'open_shard',side_effect=web_source), patch.object(coverage_final,'external_counts',return_value=external_counts):
            coverage = coverage_final.assess(directory,{'frequent':{'kanji/雪':[1,1]}},workers=1)
        reports = dict(zip(review_evidence.FILES,(context,coverage,literary),strict=True))
        with self.assertRaisesRegex(ValueError,'explicit decision'):
            review_evidence.pack(directory,{**decisions, 'decision':'hold'},reports)
        bad = copy.deepcopy(reports)
        bad['context-review.json']['global_retained_draw']['eligible_after_prior_review'] = 0
        with self.assertRaisesRegex(ValueError,'Fresh retained population'):
            review_evidence.pack(directory,decisions,bad)
        bad = copy.deepcopy(reports)
        bad['context-review.json']['panels']['quality_excluded']['receipts'] = [{'verdict':'privacy'}]
        with self.assertRaisesRegex(ValueError,'privacy panel'):
            review_evidence.pack(directory,decisions,bad)
        bad = copy.deepcopy(reports)
        bad['coverage.json']['ordered_logical_hashes_sha256'] = '0'*64
        with self.assertRaisesRegex(ValueError,'Coverage report'):
            review_evidence.pack(directory,decisions,bad)
        paths = self.root/'reports'
        paths.mkdir()
        self.metadata(paths,'decision.json',decisions)
        for name, report in reports.items():
            self.metadata(paths,name,report)
        args = ['review_evidence.py','pack',str(directory),str(paths/'decision.json'),str(paths/'accepted.json'),
                '--context-review',str(paths/'context-review.json'),'--coverage',str(paths/'coverage.json'),
                '--external-review',str(paths/'external-context-review.json')]
        with patch('sys.argv',args):
            review_evidence.main()
        frozen = manifest.freeze(directory,policy,review=release._read(paths/'accepted.json'))
        with patch.object(locality_mask,'PRECISION',self.refined_policy), patch.object(line_wrap_mask,'Q5',self.refined_policy):
            receipt = release.publish(directory,[self.refined,self.base],wrangler='fake')
            for folder in (directory,self.refined,self.base,paths):
                shutil.rmtree(folder)
            restored = self.root/'recovered-evidence'
            self.assertEqual(release.restore(receipt['key'],restored,wrangler='fake')['total_sentences'],5)
        self.assertEqual(manifest.verify(restored,policy),frozen)
        export = self.root/'extracted'
        with patch('sys.argv',['review_evidence.py','extract',str(restored),str(export)]):
            review_evidence.main()
        self.assertEqual({p.name:release._read(p) for p in export.iterdir()},reports)
        audit.verify_report(state,release._read(export/'context-review.json'))
        self.assertEqual(release._read(restored/'quality-review.json')['reviewers'],decisions['reviewers'])
        self.assertNotIn('雪だ。', (restored/'quality-review.json').read_text())

    def test_corrupt_object_and_wrong_index_digest_never_expose_partial_restore(self):
        receipt = self.publish()
        shard = next(self.remote.rglob('*.sqlite'))
        shard.write_bytes(b'corrupted object')
        self.calls.clear()
        with self.assertRaisesRegex(IOError, 'read-back'):
            self.publish()
        self.assertFalse(any(k.endswith('/release.json') for v, k in self.calls if v == 'put'))
        destination = self.root / 'restored'
        with self.assertRaisesRegex(IOError, 'read-back'):
            release.restore(receipt['key'], destination, wrangler='fake')
        self.assertFalse(destination.exists())
        (self.remote / receipt['bucket'] / receipt['key']).write_text('{}')
        with self.assertRaisesRegex(IOError, 'read-back'):
            release.restore(receipt['key'], destination, wrangler='fake')
        self.assertFalse(destination.exists())

    def test_public_license_links_are_limited_to_verified_external_metadata(self):
        credit = {'edition': [{'url': 'https://example.test/work', 'license': 'https://example.test/license'}]}
        with self.assertRaisesRegex(ValueError, 'source content'):
            release._validate_metadata(credit)
        with self.assertRaisesRegex(ValueError, 'URL'):
            release._validate_metadata({'note': ['https://example.test/source']})
        release._validate_metadata(credit, verified_external=True)
        with self.assertRaisesRegex(ValueError, 'source content'):
            release._validate_metadata({'edition': [{'raw_text': 'body'}]}, verified_external=True)

    def test_metadata_allowlist_blocks_source_or_path_injection(self):
        (self.final / 'notes.json').write_text('{"text": "UNRELEASED"}')
        body = release._read(self.final / 'assembly.json')
        self.metadata(self.final, 'assembly.json', {**body, 'url': 'http://example.test/'})
        with self.assertRaisesRegex(ValueError, 'source content'):
            self.publish()
        self.assertFalse(self.calls)
        self.metadata(self.final, 'assembly.json', body)
        receipt = self.publish()
        index_path = self.remote / receipt['bucket'] / receipt['key']
        index = release._read(index_path)
        orig = index['components'][self.policy]
        pack = release._read(self.remote / orig['bucket'] / orig['key'])
        self.assertNotIn('notes.json', pack)
        pack['../outside'] = {}
        local = self.root / 'metadata.json'
        self.metadata(self.root, local.name, pack)
        index['components'][self.policy] = archive_checkpoint.archive(local, prefix=f'release-metadata/{self.policy}', wrangler='fake')
        self.metadata(self.root, 'release.json', index)
        compromised = archive_checkpoint.archive(self.root / 'release.json', prefix=f'releases/{self.policy}', wrangler='fake')
        dest = self.root / 'restored'
        with self.assertRaisesRegex(ValueError, 'metadata path'):
            release.restore(compromised['key'], dest, wrangler='fake')
        self.assertFalse(dest.exists())
        self.assertFalse((self.root / 'outside').exists())


if __name__ == '__main__':
    unittest.main()

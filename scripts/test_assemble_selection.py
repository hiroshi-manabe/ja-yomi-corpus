import hashlib
import json
import tempfile
import unittest
from contextlib import contextmanager, nullcontext
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import assemble_selection as assemble
import collect_selection as collect
import selection_manifest as manifest
import source_snapshot as source


class TestAssembly(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.base = self.root/'base'
        self.dest = self.root/'assembled'
        self.catalog = [source.Shard(i, i*4, f'{i}.parquet', 128, 4, 2, 10, str(i)*64) for i in range(2)]
        self.docs = {}
        self.extra = []
        self.text = '今日は晴れました。'
        self.rare = '望遠鏡で土星の環を見ました。'
        recipe = {'frame_recipe':collect._sampling_plan(11,2)}
        self.policy = manifest.initialize(self.base,recipe)
        for s in self.catalog:
            keep, = collect.frame_groups(s,11,2)
            with manifest.ShardManifest(self.base,s,self.policy) as m:
                for i in range(2):
                    group = source.Group(i,s.first_row+i*2,2)
                    for r in range(group.first_row,group.first_row+2):
                        self.docs[r] = self.text * 2 + self.rare
                    entries = [manifest.Entry.from_text(row,start,start+len(self.text),self.docs[row])
                               for row in range(group.first_row,group.first_row+2) for start in (0,len(self.text))]
                    if i == keep:
                        m.write_group(group,entries,visited_rows=2)
                    else:
                        m.mark_outside_frame([group])
                        r = group.first_row
                        k = len(self.text)*2
                        self.extra.append(manifest.Entry.from_text(r,k,len(self.docs[r]),self.docs[r]))
        for stub in (patch.object(source,'shards',return_value=self.catalog),patch.object(source,'open_shard',side_effect=self.reader)):
            stub.start()
            self.addCleanup(stub.stop)

    @contextmanager
    def reader(self, shard, **kwargs):
        groups = [source.Group(i,shard.first_row+i*2,2) for i in range(2)]
        def rows(n,columns=('text',)):
            g = groups[n]
            for r in range(g.first_row,g.first_row+2):
                yield r,{'text':self.docs[r], 'url':'https://example.org/story'}
        yield SimpleNamespace(groups=groups,group_for_row=lambda r:groups[(r-shard.first_row)//2],rows=rows)

    def approved(self, extra):
        path = self.root/'approved.json'
        path.write_text(json.dumps({'revision':source.REVISION,'entries':[
            {'row':e.row,'start':e.start,'end':e.end,'digest':e.digest.hex(),'reason':'astronomy'} for e in extra]}))
        return path

    def mask_api(self, removed):
        # The reader contract is independent of the source and random cap fixture.
        # Keep ordinals *local* to the upstream group, including zero-length groups.
        entries = {}
        receipts = []
        for shard in self.catalog:
            with manifest.ShardManifest(self.base, shard, self.policy, readonly=True) as original:
                blocks = list(original.blocks())
            upstream = excluded = 0
            for group, block, _ in blocks:
                hits = {i for i, e in enumerate(block) if e in removed}
                entries[shard.number, group.number] = block, hits
                upstream += len(block)
                excluded += len(hits)
            with manifest.ShardManifest(self.base, shard, self.policy, readonly=True) as original:
                logical = original.summary()['logical_sha256']
            receipts.append({'shard': shard.number, 'shard_sha256': logical, 'groups': len(blocks), 'upstream': upstream,
                             'excluded': excluded, 'remaining': upstream-excluded, 'root_sha256': '7'*64})
        inventory = manifest._inventory(self.base, self.policy, False)
        decision = {'rule_sha256': 'b'*64}
        proof = {'format': 'ja-yomi-line-wrap-mask/v1', 'rule_sha256': decision['rule_sha256'], 'profile': decision,
                 'profile_sha256': hashlib.sha256(manifest.canonical(decision)).hexdigest(),
                 'groups': inventory['groups'], 'source': source.REVISION, 'policy_sha256': self.policy,
                 'inventory_sha256': hashlib.sha256(manifest.canonical(inventory)).hexdigest(),
                 'shards': receipts, 'upstream': inventory['sentences'], 'excluded': len(removed),
                 'remaining': inventory['sentences'] - len(removed)}
        checks = []

        def open_shard(directory, base, shard, policy):
            self.assertEqual((directory, base, policy), (self.root/'mask', self.base, self.policy))
            def for_group(group, block):
                expected, indices = entries[shard.number, group.number]
                self.assertEqual(block, expected)
                checks.append((shard.number, group.number))
                return [e for i, e in enumerate(block) if i not in indices]
            return nullcontext(SimpleNamespace(for_group=for_group, receipt=dict(receipts[shard.number])))
        return SimpleNamespace(verify=Mock(return_value=proof), open_shard=open_shard, flags=Mock(return_value=False),
                               Q5=self.policy, FORMAT=proof['format'], profile=lambda: decision), checks

    def selected(self, directory, policy):
        result = []
        for shard in self.catalog:
            with manifest.ShardManifest(directory, shard, policy, readonly=True) as handle:
                result.extend(e for _, entries, _ in handle.blocks() for e in entries)
        return result

    def locality_ledger(self, excluded):
        """Construct actual ledger files for this synthetic finite Q5 inventory."""
        import locality_mask as lm
        private = self.root/'locality'
        private.mkdir()
        inventory = manifest._inventory(self.base, self.policy, False)
        summaries = []
        for shard, q5 in zip(self.catalog, inventory['shards'], strict=True):
            rows = []
            with manifest.ShardManifest(self.base, shard, self.policy, readonly=True) as original:
                for group, entries, _ in original.blocks():
                    for e in entries:
                        if e in excluded:
                            rows.append([shard.number, group.number, e.row, e.start, e.end, e.digest.hex(),
                                         'a'*64, 'b'*64, lm.KINDS[0]])
            (private/f'{shard.number:03d}.json').write_bytes(manifest.canonical(rows))
            summaries.append({'number': shard.number, 'logical_sha256': q5['logical_sha256'],
                              'scanned_occurrences': q5['sentences'], 'matched_occurrences': len(rows),
                              lm.KINDS[0]: len(rows), lm.KINDS[1]: 0, 'entries_sha256': lm.digest(rows)})
        proof = {'format': lm.FORMAT, 'source': source.REVISION, 'policy': self.policy,
                 'inventory_sha256': lm.digest(inventory), 'shards': len(summaries), 'shard_summaries': summaries,
                 'registry_sha256': lm.REGISTRY_SHA, 'postal_zip_sha256': lm.ZIP_SHA,
                 'surface_index_sha256': lm.INDEX_SHA, 'implementation_sha256': lm.software(),
                 'scanned': inventory['sentences'], 'scanned_groups': inventory['assessed_groups'],
                 'shortlist_documents': len({e.row for e in excluded}), 'shortlist_occurrences': len(excluded),
                 'verified': {'public_shortlist_documents': len({e.row for e in excluded}),
                              lm.KINDS[0]:len(excluded), lm.KINDS[1]:0},
                 'matched_occurrences': len(excluded), 'includes_reserved_groups': True,
                 'shard_receipt_root': lm.digest([s['logical_sha256'] for s in summaries]),
                 'entries_sha256': lm.digest([s['entries_sha256'] for s in summaries])}
        (private/'proof.json').write_bytes(manifest.canonical(proof))
        (self.base/'refinement.json').write_bytes(manifest.canonical(
            {'inventory_sha256': lm.digest(inventory), 'policy_sha256': self.policy}))
        return private, inventory

    def test_original_q5_ordinal_intersection_precedes_supplements_and_repetition_cap(self):
        import copy
        import locality_mask as lm
        legacy = assemble.assemble(self.base, self.dest, limit=2)
        first, second = self.selected(self.dest, legacy['policy_sha256'])
        third = next(e for e in self.selected(self.base, self.policy) if e not in {first, second})
        hits = {first, second, third}
        directory, inventory = self.locality_ledger(hits)
        boundary, _ = self.mask_api({first})
        extra = self.approved(self.extra[:1])
        with patch.dict('sys.modules', line_wrap_mask=boundary), patch.object(lm, 'PRECISION', self.policy):
            for mode in ('both', 'locality'):
                options = {'line_wrap_mask': self.root/'mask'} if mode == 'both' else {}
                target = self.root/mode
                result = assemble.assemble(self.base,target,limit=2,supplements=extra,locality_mask=directory,**options)
                recipe = json.loads((target/'policy.json').read_bytes())
                # Exact policies of these two fixtures from the archived f74a103 assembler.
                previous = {'both': 'bcb80359dbb8e10db491ccbbded490410ed19bba0ce6fc11c3ba14195334c04f',
                            'locality': 'bcd177f135bc8626ee704115e45a1b75c7cbb9610d08c24b779f12e706751ba0'}
                self.assertEqual(result['policy_sha256'], previous[mode])
                expected_overlap = int(mode == 'both')
                self.assertEqual(result['locality_gross_excluded'], 3)
                self.assertEqual(result['locality_boundary_overlap'], expected_overlap)
                self.assertEqual(result['locality_excluded'], 3-expected_overlap)
                self.assertEqual(result['q5_after_pre_cap_filters'], 5)
                self.assertEqual((result['eligible_with_supplements'], result['copies_omitted'], result['sentences']), (6,3,3))
                final = self.selected(target, result['policy_sha256'])
                self.assertTrue(hits.isdisjoint(final))
                self.assertIn(self.extra[0], final)
                self.assertEqual(len({e.row for e in final if e.digest == first.digest}), 2)
                final_inventory = manifest._inventory(target, result['policy_sha256'], False)
                assemble.verify_pre_cap_binding(recipe, inventory, final_inventory=final_inventory, assembly=result)
                wrong = copy.deepcopy(recipe)
                wrong['pre_cap_locality_overlap_by_shard'][0] = 99
                with self.assertRaisesRegex(ValueError, 'Impossible overlap'):
                    assemble.verify_pre_cap_binding(wrong, inventory)
                for k in ('locality_gross_excluded','locality_boundary_overlap','locality_excluded','q5_after_pre_cap_filters'):
                    with self.subTest(incorrect=k), self.assertRaisesRegex(ValueError, 'assembly counts'):
                        assemble.verify_pre_cap_binding(recipe, inventory, assembly={**result, k:result[k]+1})
            with self.assertRaisesRegex(ValueError, 'disagrees with a pre-cap'):
                assemble.assemble(self.base,self.root/'conflict',limit=2,locality_mask=directory,supplements=self.approved([second]))
            path = next(p for p in directory.glob('[0-9]*.json') if json.loads(p.read_bytes()))
            payload = json.loads(path.read_bytes())
            payload[0][3] += 1
            path.write_bytes(manifest.canonical(payload))
            with self.assertRaisesRegex(ValueError, 'Invalid locality'):
                assemble.assemble(self.base,self.root/'broken',limit=2,locality_mask=directory)
            self.assertFalse((self.root/'broken'/'policy.json').exists())

    def omission_evidence(self, *entries):
        return {'format': 'ja-yomi-reviewed-occurrence-omissions-v1', 'source_revision': source.REVISION,
                'precision_policy_sha256': self.policy, 'review_frame_sha256': 'e'*64,
                'entries': [{'surface_blake2b128': e.digest.hex(),
                             'sentence_id_sha256': hashlib.sha256(e.sentence_id.encode()).hexdigest(),
                             'reason': 'malformed'} for e in entries]}

    def test_reviewed_occurrences_remove_only_exact_ids_after_both_masks(self):
        import locality_mask as lm
        original = self.selected(self.base, self.policy)
        wrapped, locality, target = original[:3]
        boundary, _ = self.mask_api({wrapped})
        ledger, inventory = self.locality_ledger({wrapped, locality})
        path = self.root/'reviewed.json'
        evidence = self.omission_evidence(target)
        path.write_bytes(manifest.canonical(evidence))
        options = dict(limit=20, line_wrap_mask=self.root/'mask', locality_mask=ledger,
                       supplements=self.approved(self.extra[:1]))
        with (patch.dict('sys.modules', line_wrap_mask=boundary), patch.object(lm, 'PRECISION', self.policy),
              patch.object(assemble, 'REVIEWED_PRECISION_SHA256', self.policy)):
            control = assemble.assemble(self.base, self.dest, **options)
            trial = self.root/'reviewed'
            result = assemble.assemble(self.base, trial, reviewed_omissions=path, **options)
            old = self.selected(self.dest, control['policy_sha256'])
            self.assertIn(target, old)
            self.assertEqual(self.selected(trial, result['policy_sha256']), [e for e in old if e != target])
            self.assertGreater(sum(e.digest == target.digest for e in old), 1)
            self.assertEqual((result['line_wrap_excluded'], result['locality_excluded'], result['q5_after_pre_cap_filters'],
                              result['reviewed_occurrences_excluded'], result['q5_after_reviewed_omissions'],
                              result['eligible_with_supplements'], result['sentences']), (1, 1, 6, 1, 5, 6, 6))
            recipe = json.loads((trial/'policy.json').read_bytes())
            self.assertEqual(recipe['reviewed_omissions'], evidence)
            self.assertEqual(recipe['reviewed_omissions_by_shard'], [1, 0])
            self.assertEqual(recipe['reviewed_omissions_sha256'], assemble._fingerprint(evidence))
            final = manifest._inventory(trial, result['policy_sha256'], False)
            assemble.verify_pre_cap_binding(recipe, inventory, final_inventory=final, assembly=result)
            for key in ('reviewed_occurrences_excluded', 'q5_after_reviewed_omissions', 'eligible_with_supplements',
                        'q5_after_pre_cap_filters'):
                with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'assembly counts'):
                    assemble.verify_pre_cap_binding(recipe, inventory, final_inventory=final,
                                                    assembly={**result, key:result[key]+1})
            for wrong in ([0, 0], [False, 1], [1], [2, 0]):
                with self.subTest(counts=wrong), self.assertRaisesRegex(ValueError, 'shard counts'):
                    assemble.verify_pre_cap_binding({**recipe, 'reviewed_omissions_by_shard':wrong}, inventory)
            for excluded in (wrapped, locality):
                path.write_bytes(manifest.canonical(self.omission_evidence(excluded)))
                with self.assertRaisesRegex(ValueError, 'already excluded'):
                    assemble.assemble(self.base, self.root/'already-filtered', reviewed_omissions=path, **options)
            path.write_bytes(manifest.canonical(evidence))
            with self.assertRaisesRegex(ValueError, 'disagrees with a pre-cap exclusion'):
                assemble.assemble(self.base, self.root/'collision', reviewed_omissions=path,
                                  **{**options, 'supplements':self.approved([target])})

    def test_reviewed_occurrence_evidence_rejects_missing_duplicate_or_different_ancestry(self):
        entry = self.selected(self.base, self.policy)[0]
        evidence = self.omission_evidence(entry)
        path = self.root/'reviewed.json'
        with patch.object(assemble, 'REVIEWED_PRECISION_SHA256', self.policy):
            for edit in ({'source_revision':'0'*40}, {'precision_policy_sha256':'0'*64}, {'review_frame_sha256':'x'},
                         {'entries':evidence['entries']*2}, {'entries':[]},
                         {'entries':[{**evidence['entries'][0], 'reason':'spam'}]}):
                with self.subTest(edit=edit), self.assertRaises(ValueError):
                    assemble._reviewed_targets({**evidence, **edit}, self.policy)
            for key, missing in [('sentence_id_sha256','1'*64), ('surface_blake2b128','0'*32)]:
                path.write_bytes(manifest.canonical({**evidence, 'entries':[{**evidence['entries'][0], key:missing}]}))
                with self.subTest(key=key), self.assertRaisesRegex(ValueError, 'missing from Q5'):
                    assemble.assemble(self.base, self.dest, limit=2, reviewed_omissions=path)
                self.assertFalse((self.dest/'policy.json').exists())

    def test_reviewed_copy_does_not_use_a_cap_slot_or_displace_surviving_selected_contexts(self):
        baseline = assemble.assemble(self.base, self.dest, limit=2)
        omit, preserve = self.selected(self.dest, baseline['policy_sha256'])
        path = self.root/'reviewed.json'
        path.write_bytes(manifest.canonical(self.omission_evidence(omit)))
        with patch.object(assemble, 'REVIEWED_PRECISION_SHA256', self.policy):
            dest = self.root/'reviewed-cap'
            result = assemble.assemble(self.base, dest, limit=2, reviewed_omissions=path)
        selected = self.selected(dest, result['policy_sha256'])
        self.assertIn(preserve, selected)
        self.assertNotIn(omit, selected)
        self.assertEqual(len(selected), 2)
        self.assertEqual(result['copies_omitted']+1, baseline['copies_omitted'])

    def test_extra_on_template_page_retains_unmatched_question_but_rejects_registered_surface(self):
        import tutoring_reuse as reuse
        e = self.extra[0]
        intro = '甲町に着いた。甲町から甲町へ歩いた。甲町を回った。甲町を通った。甲町を出た。'
        page = (intro + '\n|地名||甲町|\n|ユウビンバンゴウ||000-1111|\n|住所など||見本県甲町|'
                '\n説明を読む\n先生と話す。授業はいくらですか？')
        self.docs[e.row] = page
        rules = {'hostname_sha256': reuse.signature('example.org'),
                 'intro_normalized_sha256': reuse.signature(intro.replace('甲町','{PLACE}')),
                 'heading_sha256': reuse.signature('説明を読む'),
                 'later_confirmed': {reuse.signature('先生と話す。'): {}}}
        approved = '授業はいくらですか？'
        center = manifest.Entry.from_text(e.row,page.index(approved),page.index(approved)+len(approved),page)
        located, _ = assemble._resolve_supplements(self.approved([center]),self.base,self.policy,locality_rules=rules)
        self.assertEqual([center], next(iter(located.values())))
        bad = '先生と話す。'
        disallowed = manifest.Entry.from_text(e.row,page.index(bad),page.index(bad)+len(bad),page)
        with self.assertRaisesRegex(ValueError, 'matched a verified locality'):
            assemble._resolve_supplements(self.approved([disallowed]),self.base,self.policy,locality_rules=rules)

    def test_real_source_rule_mask_and_offline_release_validation_on_an_isolated_q5_fixture(self):
        import copy
        import line_wrap_mask as masks

        base, private = self.root/'local-q5', self.root/'private'
        settings = {'method': 'precision_refinement', 'source': source.REVISION, 'base_policy': 'a'*64,
                    'rules_sha256': masks.precision_policy.rule_hashes(), 'frame_recipe': collect._sampling_plan(11, 2)}
        policy = manifest.initialize(base, settings)
        (base/'provenance').mkdir()
        for shard in self.catalog:
            group_id, = collect.frame_groups(shard, 11, 2)
            with manifest.ShardManifest(base, shard, policy) as saved, self.reader(shard) as reader:
                for group in reader.groups:
                    if group.number != group_id:
                        saved.mark_outside_frame([group])
                        continue
                    entries = []
                    for idx in range(group.rows):
                        row = group.first_row + idx
                        prefix = 'この地域は\n' if idx == 0 else 'こんにちは\n'
                        self.docs[row] = prefix + self.text
                        entries.append(manifest.Entry.from_text(row, len(prefix), len(self.docs[row]), self.docs[row]))
                    saved.write_group(group, entries, visited_rows=group.rows)
                summary = saved.summary(frame={group_id})
            evidence = {'base': {'number': shard.number}, 'refined': summary}
            (base/'provenance'/f'{shard.number:03d}.json').write_bytes(manifest.canonical(evidence))
        inventory = manifest._inventory(base, policy, False)
        completion = {'shards': len(self.catalog), 'sentences': inventory['sentences'], 'policy_sha256': policy,
                      'base_policy': settings['base_policy'], 'inventory_sha256': masks.fingerprint(inventory)}
        (base/'refinement.json').write_bytes(manifest.canonical(completion))
        with patch.object(masks, 'Q5', policy), patch.object(masks, 'TextShardReader', side_effect=self.reader):
            for shard in self.catalog:
                masks.build_shard(private, base, shard, policy)
            result = assemble.assemble(base, self.dest, limit=1, line_wrap_mask=private)
            self.assertEqual((result['line_wrap_excluded'], result['q5_after_line_wrap'], result['sentences']), (2, 2, 1))
            final_policy = json.loads((self.dest/'policy.json').read_bytes())
            final_inventory = manifest._inventory(self.dest, result['policy_sha256'], False)
            final_entry, = self.selected(self.dest, result['policy_sha256'])
            self.assertTrue(self.docs[final_entry.row].startswith('こんにちは'))
            assemble.verify_line_wrap_binding(final_policy, inventory, final_inventory=final_inventory, assembly=result)
            for field in ('line_wrap_excluded', 'eligible_with_supplements', 'copies_omitted',
                          'supplemental_entries', 'base_selections'):
                altered = {**result, field: result[field] + 1}
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, 'assembly counts'):
                    assemble.verify_line_wrap_binding(final_policy, inventory, final_inventory=final_inventory, assembly=altered)
            changed = copy.deepcopy(final_policy)
            changed['pre_cap_line_wrap']['shards'].reverse()
            with self.assertRaisesRegex(ValueError, 'order'):
                assemble.verify_line_wrap_binding(changed, inventory)
            changed = copy.deepcopy(final_policy)
            changed['pre_cap_line_wrap']['shards'][0]['ordinals'] = [0]
            with self.assertRaisesRegex(ValueError, 'verified shard'):
                assemble.verify_line_wrap_binding(changed, inventory)
            path = private/'shard-000.json'
            corrupted = json.loads(path.read_bytes())
            for block in corrupted['data']['groups']:
                if block[3]:
                    block[3] = [1]
            path.write_bytes(manifest.canonical(corrupted) + b'\n')
            with self.assertRaisesRegex(ValueError, 'checksum'):
                assemble.assemble(base, self.root/'corrupt', limit=1, line_wrap_mask=private)
            self.assertFalse((self.root/'corrupt'/'policy.json').exists())

    def test_without_mask_original_recipe_and_legacy_occurrences_are_reproducible(self):
        bare = assemble.assemble(self.base, self.dest, limit=2)
        self.assertEqual(bare['policy_sha256'], '5df5e038e6013d2fb59df43408412e5f68f2f4ec6478b74aeb275b82bdda95a3')
        self.assertNotIn('line_wrap_excluded', bare)
        supplemented = assemble.assemble(self.base, self.root/'second', limit=2, supplements=self.approved(self.extra[:1]))
        self.assertEqual(supplemented['policy_sha256'], 'ccde3425ee73d5808d9556fa5f8c7c05e53a9f357e7decb28f45455c24677243')

    def test_veto_precedes_cap_and_preserves_other_documents_with_the_same_surface(self):
        original = assemble.assemble(self.base, self.dest, limit=2)
        old_winners = self.selected(self.dest, original['policy_sha256'])
        api, checks = self.mask_api(set(old_winners))
        self.assertEqual(len({e.digest for e in old_winners}), 1)
        destination = self.root/'after'
        kwargs = dict(limit=2, line_wrap_mask=self.root/'mask', supplements=self.approved(self.extra[:1]))
        with patch.dict('sys.modules', line_wrap_mask=api):
            result = assemble.assemble(self.base, destination, **kwargs)
            expected = [(s.number, i) for s in self.catalog for i in range(s.groups)]
            self.assertEqual(checks, expected * 2)
            self.assertEqual(result, assemble.assemble(self.base, destination, **kwargs))
            self.assertEqual(checks, expected * 4)
        self.assertEqual((result['line_wrap_excluded'], result['q5_after_line_wrap'],
                          result['eligible_with_supplements'], result['copies_omitted'], result['sentences']), (2,6,7,4,3))
        self.assertEqual(result['policy_sha256'], 'f75593636040f1654e4769368f583631705624312030a8cf4a523625bfc448f0')
        self.assertEqual(assemble._fingerprint(result), '2e9d62f393076b9f3b395b6a859e8bc1df56e8116347dbfd3e2e476869d1c89d')
        selected = self.selected(destination, result['policy_sha256'])
        self.assertIn(self.extra[0], selected)
        self.assertTrue(set(old_winners).isdisjoint(selected))
        replacements = [e for e in selected if e.digest == old_winners[0].digest]
        self.assertEqual(len({e.row for e in replacements}), 2)
        recipe = json.loads((destination/'policy.json').read_bytes())
        bound = recipe['pre_cap_line_wrap']
        self.assertEqual(bound, api.verify.return_value)
        self.assertEqual(hashlib.sha256(manifest.canonical(bound)).hexdigest(), result['pre_cap_line_wrap_sha256'])

    def test_corrupt_mask_ancestry_or_count_fails_before_output(self):
        api, _ = self.mask_api(set())
        api.verify.return_value['inventory_sha256'] = '0'*64
        with patch.dict('sys.modules', line_wrap_mask=api), self.assertRaisesRegex(ValueError, 'ancestry'):
            assemble.assemble(self.base, self.dest, limit=2, line_wrap_mask=self.root/'mask')
        self.assertFalse(self.dest.exists())
        api, _ = self.mask_api(set())
        api.verify.return_value['shards'][0]['remaining'] -= 1
        with patch.dict('sys.modules', line_wrap_mask=api), self.assertRaisesRegex(ValueError, 'verified shard'):
            assemble.assemble(self.base, self.dest, limit=2, line_wrap_mask=self.root/'mask')
        self.assertFalse((self.dest/'policy.json').exists())

    def test_same_count_shard_replaced_between_passes_cannot_complete_and_can_retry(self):
        api, _ = self.mask_api(set())
        original_open = api.open_shard
        opens = []

        @contextmanager
        def replaced(directory, base, shard, policy):
            opens.append(shard.number)
            with original_open(directory, base, shard, policy) as handle:
                if len(opens) > len(self.catalog):
                    handle.receipt['root_sha256'] = 'f'*64
                yield handle
        api.open_shard = replaced
        with patch.dict('sys.modules', line_wrap_mask=api), self.assertRaisesRegex(ValueError, 'after aggregate'):
            assemble.assemble(self.base, self.dest, limit=2, line_wrap_mask=self.root/'mask')
        self.assertFalse((self.dest/'assembly.json').exists())
        api.open_shard = original_open
        with patch.dict('sys.modules', line_wrap_mask=api):
            result = assemble.assemble(self.base, self.dest, limit=2, line_wrap_mask=self.root/'mask')
        self.assertEqual(result['sentences'], 2)
        self.assertEqual(result['line_wrap_excluded'], 0)

    def test_vetoed_coordinate_cannot_be_reintroduced_as_protected_supplement(self):
        shared = self.selected(self.base, self.policy)[0]
        api, _ = self.mask_api({shared})
        with patch.dict('sys.modules', line_wrap_mask=api), self.assertRaisesRegex(ValueError, 'disagrees with'):
            assemble.assemble(self.base, self.dest, limit=2, line_wrap_mask=self.root/'mask', supplements=self.approved([shared]))
        api.flags.assert_called_once()
        self.assertFalse((self.dest/'policy.json').exists())

    def test_supplement_checks_physical_previous_fragment_even_outside_q5_frame(self):
        e = self.extra[0]
        doc = '山のあたりは\n春が近づいてきました。'
        self.docs[e.row] = doc
        center = manifest.Entry.from_text(e.row, doc.index('春'), len(doc), doc)
        def true_gap(parts, hidden, index, source_text):
            self.assertEqual(index, 1)
            self.assertFalse(hidden)
            self.assertEqual(parts[index - 1].text, '山のあたりは')
            self.assertEqual(source_text[parts[index - 1].end:parts[index].start], '\n')
            return True
        api, _ = self.mask_api(set())
        api.flags.side_effect = true_gap
        with patch.dict('sys.modules', line_wrap_mask=api), self.assertRaisesRegex(ValueError, 'pre-cap line-wrap'):
            assemble.assemble(self.base, self.dest, limit=2, line_wrap_mask=self.root/'mask', supplements=self.approved([center]))
        api.flags.assert_called_once()
        self.assertFalse(self.dest.exists())

    def test_distinct_contexts_and_extra_group_survive_freeze_replay_and_retry(self):
        path = self.approved(self.extra[:1])
        result = assemble.assemble(self.base,self.dest,limit=2,supplements=path)
        self.assertEqual((result['base_selections'], result['copies_omitted'], result['sentences']),(8,6,3))
        self.assertEqual(result['assessed_rows'],6)
        outputs = []
        for s in self.catalog:
            with manifest.ShardManifest(self.dest,s,result['policy_sha256'],readonly=True) as m:
                outputs.extend(e for _,entries,_ in m.blocks() for e in entries)
        self.assertIn(self.extra[0],outputs)
        self.assertEqual(len({e.row for e in outputs}),3)
        self.assertEqual(result,assemble.assemble(self.base,self.dest,limit=2,supplements=path))
        with self.assertRaisesRegex(ValueError,'policy.json'):
            assemble.assemble(self.base,self.dest,limit=1,supplements=path)
        policy = result['policy_sha256']
        accepted = {k:'checked' for k in ('retained_review','rejected_review','coverage_review')}
        review = {**accepted,'decision':'accept','policy_sha256':policy}
        with self.assertRaisesRegex(ValueError,'different occurrence inventory'):
            manifest.freeze(self.dest,policy,review={**review, 'inventory_sha256':'0'*64})
        self.assertFalse((self.dest/'quality-review.json').exists())
        digest = hashlib.sha256(manifest.canonical(manifest._inventory(self.dest,policy,False))).hexdigest()
        frozen = manifest.freeze(self.dest,policy,review={**review,'inventory_sha256':digest})
        self.assertEqual(frozen,manifest.verify(self.dest,policy,replay=True,workers=2))
        (self.dest/'supplements.json').write_text('{}')
        with self.assertRaisesRegex(ValueError,'Supplement evidence'):
            manifest.verify(self.dest,policy)

    def test_merge_independent_supplements_order_independently(self):
        first = self.root/"first.json"
        first.write_bytes(self.approved(self.extra[:1]).read_bytes())
        second = self.approved(self.extra[1:])
        combined = assemble.load_supplements([first,second])
        self.assertEqual(combined, assemble.load_supplements([second,first]))
        self.assertEqual(len(combined["entries"]), 2)
        self.assertEqual(len(combined["input_sha256"]), 2)
        conflicting = json.loads(first.read_bytes())
        conflicting["entries"][0]["digest"] = 'a' * 32
        second.write_text(json.dumps(conflicting))
        with self.assertRaisesRegex(ValueError, 'Conflicting evidence'):
            assemble.load_supplements([first,second])

    def test_qualified_supplement_requires_complete_page_and_publisher_receipt(self):
        import privacy_context
        import source_qualification
        e = self.extra[0]
        path = self.approved([e])
        evidence = json.loads(path.read_bytes())
        digest = lambda module: hashlib.sha256(Path(module.__file__).read_bytes()).hexdigest()
        evidence['whole_source_review_rules'] = {
            'qualification_sha256': digest(source_qualification), 'privacy_sha256': digest(privacy_context)}
        item, = evidence['entries']
        item.update(whole_source_review='accepted', automatic_source_qualified=True,
                    whole_source_sha256=hashlib.sha256(self.docs[e.row].encode()).hexdigest(),
                    source_site_sha256=hashlib.sha256(b'example.org').hexdigest(),
                    whole_source_purpose='Astronomy essay.')
        settings = {'source_qualification_sha256':digest(source_qualification),
                    'privacy_context_sha256':digest(privacy_context)}
        (self.base/'policy.json').write_text(json.dumps(settings))
        path.write_text(json.dumps(evidence))
        with patch.object(source_qualification, 'qualifies_source', return_value=True):
            located, _ = assemble._resolve_supplements(path, self.base, self.policy)
            self.assertEqual([e], next(iter(located.values())))
            (self.base/'policy.json').write_text(json.dumps({**settings,'method':'precision_refinement'}))
            with patch('precision_policy.load',return_value=SimpleNamespace(choose=lambda record,entries:[])):
                with self.assertRaisesRegex(ValueError, 'precision check'):
                    assemble._resolve_supplements(path, self.base, self.policy)
            (self.base/'policy.json').write_text(json.dumps(settings))
            item['source_site_sha256'] = 'a' * 64
            path.write_text(json.dumps(evidence))
            with self.assertRaisesRegex(ValueError, 'whole-source review'):
                assemble._resolve_supplements(path, self.base, self.policy)
            with patch.object(privacy_context, 'withheld_fragment_indices', return_value={0}):
                with self.assertRaisesRegex(ValueError, 'withheld material'):
                    assemble._resolve_supplements(path, self.base, self.policy)

    def test_external_source_is_included_in_frozen_total_and_verified_on_replay(self):
        from unittest.mock import Mock
        path = self.root/'external.json'
        path.write_text('{"example":"one reviewed sentence"}')
        verify_external = Mock(return_value={'sources':1, 'sentences':1})
        with patch.dict('sys.modules', external_selection=SimpleNamespace(verify=verify_external)):
            assembled = assemble.assemble(self.base,self.dest,limit=2,external=path)
            self.assertEqual((assembled['sentences'], assembled['external_sentences'], assembled['total_sentences']),
                             (2, 1, 3))
            self.assertTrue(verify_external.call_args_list[0].kwargs['replay'])
            policy = assembled['policy_sha256']
            inventory = manifest._inventory(self.dest,policy,False)
            review = {'policy_sha256':policy,'inventory_sha256':hashlib.sha256(manifest.canonical(inventory)).hexdigest(),
                      'decision':'accept', 'retained_review':'checked', 'rejected_review':'checked',
                      'coverage_review':'all supplemental literary sources reviewed'}
            frozen = manifest.freeze(self.dest,policy,review=review)
            self.assertEqual(frozen,manifest.verify(self.dest,policy,replay=True))
            self.assertTrue(verify_external.call_args.kwargs['replay'])
            (self.dest/'external-selection.json').write_text('{}')
            with self.assertRaisesRegex(ValueError,'External selection'):
                manifest.verify(self.dest,policy)

    def test_real_v4_credit_survives_assembly_and_external_inventory(self):
        import external_selection as external
        path = external.DEFAULT.with_name('external-selection-v4.json')
        with patch.object(external, '_replay'), patch.object(external.hoshizora_selection, 'resolve'), \
                patch.object(external.hoshizora_cc_by, 'resolve') as resolve_cc_by:
            result = assemble.assemble(self.base, self.dest, limit=2, external=path)
        resolve_cc_by.assert_called_once()
        companion = json.loads((self.dest / 'external-selection.json').read_bytes())
        self.assertEqual(companion, json.loads(path.read_bytes()))
        with self.subTest('source credit in distributable companion'):
            self.assertIn('読み', companion['hoshizora_cc_by']['attribution']['changes'])
        self.assertEqual((result['external_sources'], result['external_sentences'], result['total_sentences']),
                         (4, 4, result['sentences'] + 4))
        self.assertEqual(json.loads((self.dest / 'policy.json').read_bytes())['external_selection_sha256'],
                         external.V4_COMPANION_SHA256)

    def test_wrong_source_digest_refused_before_persisting(self):
        e = self.extra[0]
        wrong = manifest.Entry(e.row,e.start,e.end,b'X'*16)
        with self.assertRaisesRegex(ValueError,'Source text differs'):
            assemble.assemble(self.base,self.dest,limit=2,supplements=self.approved([wrong]))
        self.assertFalse(self.dest.exists())

    def test_preserves_protected_copy_and_is_independent_of_iteration_order(self):
        coordinates = [(1,0,1),(1,5,6),(1,10,11),(2,0,1),(3,0,1)]
        keep = {(1,10,11)}
        a = assemble._select_contexts(coordinates,keep,3,27)
        self.assertEqual(a,assemble._select_contexts(list(reversed(coordinates)),keep,3,27))
        self.assertTrue(keep <= a)
        self.assertEqual({1,2,3},{r for r,_,_ in a})


if __name__=='__main__':
    unittest.main()

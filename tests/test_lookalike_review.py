"""Synthetic, offline comparisons of two differently branded storefronts."""
import copy
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import test_submission_review as submission

sys.path.insert(0, str(submission.SCRIPTS))
import lookalike_review as pairs


class LookalikeReview(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.case, self.approval = submission.fixture(self.root)
        self.case.update(schema_version='1.3', official_domains=['origin.example'])
        self.case['targets'][0]['normalized_domain'] = 'suspected.example'
        self.put('left', b'first page', 'https://origin.example/catalog')
        self.put('right', b'second page', 'https://suspected.example/item')
        self.put('art-a', b'original illustration', 'https://origin.example/a.png')
        self.put('art-b', b'original illustration', 'https://cdn.example/renamed.png')
        self.put('plain-a', b'The AX-7 turns fog into ribbons along the bank.', 'transcript', 'left')
        self.put('plain-b', b'The BY-4 turns fog into ribbons along the bank.', 'transcript', 'right')
        self.put('other', b'license under review', 'license')
        self.row = json.loads((submission.SCRIPTS.parent/'assets/lookalike-observation.json').read_text(encoding='utf-8'))
        self.row.update(id='o1', target_id='target-1', observed_at='2026-11-13T02:00:00Z',
                        timezone='UTC', method='same viewport', fact='Matching illustration',
                        limits='Attribution requires review', evidence_ids=['left','right','art-a','art-b'],
                        counter_evidence_ids=['other'])
        self.pair = self.row['lookalike']
        self.pair.update(kind='asset', reference_location='masthead', target_location='footer',
                         differences='Different names', alternative_source='Check illustrator contract',
                         source_status='reviewed')
        self.case['observations'] = [self.row]

    def put(self, key, data, source, parent=None):
        (self.root/key).write_bytes(data)
        self.case['evidence'].append(dict(id=key, target_id='target-1', original_path=key,
                                         source_url_or_document=source, derived_from_id=parent,
                                         method='synthetic', acquired_at='2026-11-13T01:00:00Z',
                                         sha256=hashlib.sha256(data).hexdigest()))

    def run_review(self):
        return pairs.review(self.case, self.root)

    def snapshot(self):
        return submission.m.snapshot(self.case, 'a1', self.root)

    def test_same_bytes_different_names_no_automatic_submission(self):
        old = copy.deepcopy(self.case)
        result = self.run_review()
        self.assertFalse(result['errors'])
        self.assertFalse(result['authorizes_submission'])
        self.assertEqual(result['items'][0]['comparison'], 'same_bytes')
        self.assertEqual(result['items'][0]['next_step'], 'review_copyright')
        self.assertEqual(self.case, old)
        self.assertTrue(self.snapshot()['complete'])
        self.assertEqual(self.snapshot()['attachment_count'], 1)

    def test_changed_art_is_not_automatically_cleared(self):
        data = b'cropped illustration'
        (self.root/'art-b').write_bytes(data)
        self.case['evidence'][4]['sha256'] = hashlib.sha256(data).hexdigest()
        item = self.run_review()['items'][0]
        self.assertEqual(item['comparison'], 'different_bytes')
        self.assertEqual(item['next_step'], 'compare_manually')

    def test_matching_files_with_unresolved_source_require_source_review(self):
        self.pair['source_status'] = 'unresolved'
        item = self.run_review()['items'][0]
        self.assertEqual((item['comparison'], item['next_step']), ('same_bytes','check_source'))
        self.pair['source_status'] = 'authorized'
        self.assertEqual(self.run_review()['items'][0]['next_step'], 'context_only')

    def test_both_review_paths_reject_empty_invalid_or_oversized_excerpts(self):
        self.row['evidence_ids'][2:] = ['plain-a','plain-b']
        self.pair['kind'] = 'copy'
        for invalid in (b'', b'\xff\xfa', b' \r\n ', b'Z' * 16385, b'line\x00two'):
            with self.subTest(size=len(invalid)):
                (self.root/'plain-b').write_bytes(invalid)
                self.case['evidence'][6]['sha256'] = hashlib.sha256(invalid).hexdigest()
                self.assertTrue(self.run_review()['errors'])
                self.assertIsNone(self.snapshot()['sha256'])

    def test_official_store_or_changed_scope_cannot_be_reported_as_other_brand(self):
        self.case['official_domains'].append('suspected.example')
        self.assertTrue(self.run_review()['errors'])
        self.assertFalse(self.snapshot()['complete'])
        self.case['official_domains'] = ['elsewhere.example']
        self.assertTrue(self.run_review()['errors'])
        self.assertFalse(self.snapshot()['complete'])

    def test_wrong_page_on_another_target_is_isolated_from_current_action(self):
        initial = self.snapshot()
        self.assertTrue(initial['complete'])
        self.case['targets'].append({'id':'target-2','supplied_url':'https://other.example/item'})
        self.case['observations'].append(dict(self.row, id='o2', target_id='target-2'))
        result = self.run_review()
        self.assertEqual([x['observation_id'] for x in result['items']], ['o1'])
        self.assertEqual([x['observation_id'] for x in result['errors']], ['o2'])
        self.assertEqual(self.snapshot(), initial)

    def test_label_change_and_full_passage_alone(self):
        self.row['evidence_ids'][2:] = ['plain-a','plain-b']
        self.pair.update(kind='copy', substitutions=[['AX-7','BY-4']])
        item = self.run_review()['items'][0]
        self.assertEqual(item['comparison'], 'declared_replacements_only')
        self.assertNotIn('ribbons', json.dumps(item))
        self.assertTrue(self.snapshot()['complete'])

    def test_alias_matching_does_not_remove_parts_of_words_or_grammar_changes(self):
        for left, right, aliases, expected in [
                ('ART', 'SUN', [['ART','SUN']], 'labels_only'),
                ('CART before dawn', 'CSUN before dawn', [['ART','SUN']], 'different_text'),
                ('ART before dawn', 'SUN after dawn', [['ART','SUN']], 'different_text'),
                ('Wind in hills', 'Wind  in hills', [], 'spacing_only'),
                ('Same line', 'Same line', [], 'same_text'),
                ('ART winds through fog', 'SUN winds through fog', [], 'different_text'),
                ('RED A.2 drives on.', 'SKY C+3 drives on.', [['RED','SKY'],['A.2','C+3']],
                 'declared_replacements_only')]:
            with self.subTest(left=left, right=right):
                self.assertEqual(pairs.compare_text(left, right, aliases), expected)

    def test_ambiguous_substitutions_refused(self):
        for aliases in ([['X','Z'],['Y','Z']], [['X','Y'],['X','Z']], [['X','Y'],['Y','Z']],
                        [['X','X']], [['','Y']], [['X',False]], [['X']], 'X', None):
            with self.subTest(aliases=aliases), self.assertRaises(ValueError):
                pairs.compare_text('X hello', 'Y hello', aliases)

    def test_mixed_layers_and_weak_shared_features_stay_separate(self):
        rows = self.case['observations']
        for kind, state in [('layout','common'), ('product','unresolved'), ('naming','common'),
                            ('asset','authorized'), ('naming','reviewed'), ('layout','reviewed'),
                            ('product','reviewed')]:
            row = copy.deepcopy(self.row)
            row['id'] = 'obs-' + str(len(rows))
            row['lookalike'].update(kind=kind, source_status=state)
            if kind != 'asset':
                row['evidence_ids'] = row['evidence_ids'][:2]
            rows.append(row)
        result = self.run_review()
        self.assertFalse(result['errors'])
        self.assertEqual([x['next_step'] for x in result['items']],
                         ['review_copyright','context_only','check_source','context_only',
                          'context_only','review_mark_and_confusion','review_distinctive_features',
                          'review_design_scope'])
        self.assertNotIn('suspected_counterfeit', json.dumps(result))

    def test_wrong_role_page_host_scope_or_identity_blocks_both_checks(self):
        for position, change in [(1, {'source_url_or_document':'https://origin.example.fake/a'}),
                                 (2, {'source_url_or_document':'https://suspected.example/other'}),
                                 (2, {'source_url_or_document':'https://origin.example/catalog'}),
                                 (2, {'target_id':'other'}), (3, {'case_id':'wrong'}),
                                 (4, {'brand_id':'wrong'}), (1, {'derived_from_id':'e1'}),
                                 (4, {'derived_from_id':'art-a'}), (7, {'derived_from_id':'other'})]:
            with self.subTest(change=change):
                row = self.case['evidence'][position]
                old = dict(row)
                row.update(change)
                self.assertTrue(self.run_review()['errors'])
                self.assertFalse(self.snapshot()['complete'])
                row.clear()
                row.update(old)

    def test_transcript_must_have_the_correct_page_parent(self):
        self.row['evidence_ids'][2:] = ['plain-b','plain-a']
        self.pair['kind'] = 'copy'
        self.assertTrue(self.run_review()['errors'])
        self.assertFalse(self.snapshot()['complete'])

    def test_repeated_missing_and_incomplete_pair_rejected(self):
        for keys in ([], ['left'], ['left','right'], ['left','right','art-a','art-a'],
                     ['left','right','missing','art-b'], ['right','left','art-a','art-b']):
            with self.subTest(keys=keys):
                self.row['evidence_ids'] = keys
                self.assertTrue(self.run_review()['errors'])
                self.assertIsNone(self.snapshot()['sha256'])

    def test_do_not_accept_one_local_file_as_two_captures(self):
        self.case['evidence'][4]['original_path'] = 'art-a'
        self.assertTrue(self.run_review()['errors'])
        self.assertFalse(self.snapshot()['complete'])

    def test_invalid_extension_does_not_poison_other_rows_or_bypass_approval(self):
        good = copy.deepcopy(self.row)
        good['id'] = 'other-observation'
        self.case['observations'].append(good)
        for invalid in (None, False, {}, dict(self.pair, kind='unknown'),
                        dict(self.pair, raw_evidence_ids=['hidden']), dict(self.pair, version='2.0')):
            self.row['lookalike'] = invalid
            result = self.run_review()
            self.assertTrue(result['errors'])
            self.assertEqual([x['observation_id'] for x in result['items']], ['other-observation'])
            self.assertFalse(self.snapshot()['complete'])

    def test_renamed_files_missing_counterproof_and_changed_observation_invalidate_approval(self):
        baseline = self.snapshot()['sha256']
        self.assertIsNotNone(baseline)
        self.pair['differences'] = 'Distinctive footer and layout order'
        self.assertNotEqual(baseline, self.snapshot()['sha256'])
        for name in ('left','right','art-a','art-b','other'):
            with self.subTest(name=name):
                path = self.root/name
                old = path.read_bytes()
                path.write_bytes(b'changed after capture')
                self.assertTrue(self.run_review()['errors'])
                self.assertIsNone(self.snapshot()['sha256'])
                path.write_bytes(old)

    def test_duplicate_ids_and_orphan_materials_block(self):
        self.row['material_ids'] = ['lost']
        self.assertTrue(self.run_review()['errors'])
        self.assertFalse(self.snapshot()['complete'])
        self.row['material_ids'] = []
        self.case['evidence'].append(dict(self.case['evidence'][4]))
        self.assertTrue(self.run_review()['errors'])
        with self.assertRaisesRegex(ValueError, 'evidence: repair record IDs'):
            self.snapshot()
        self.assertEqual(submission.m.review(self.case, 'a1', self.approval, self.root,
                                             submission.NOW)['state'], 'needs_review')

    def test_legacy_case_snapshot_unchanged_and_no_inferred_pairs(self):
        self.case['observations'] = []
        self.case['targets'][0].pop('normalized_domain')
        self.assertEqual(self.approval['snapshot_sha256'], self.snapshot()['sha256'])
        self.assertEqual(self.run_review()['items'], [])

    def test_cli_read_only_nonzero_for_bad_row_without_printing_evidence(self):
        path = self.root/'case file.json'
        for valid in (True, False):
            if not valid:
                self.row['evidence_ids'].pop()
            path.write_text(json.dumps(self.case), encoding='utf-8')
            before = {p.name:p.read_bytes() for p in self.root.iterdir()}
            result = subprocess.run([sys.executable, '-B', str(submission.SCRIPTS/'lookalike_review.py'),
                                     '--case', str(path), '--source-root', str(self.root)],
                                    cwd=self.root, capture_output=True, timeout=30)
            self.assertEqual(result.returncode == 0, valid, result.stderr)
            report = json.loads(result.stdout)
            self.assertFalse(report['authorizes_submission'])
            self.assertEqual(bool(report['items']), valid)
            self.assertNotIn(b'original illustration', result.stdout)
            self.assertEqual(before, {p.name:p.read_bytes() for p in self.root.iterdir()})

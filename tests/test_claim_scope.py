"""One action, one supported basis, one reviewed jurisdiction. Synthetic data only."""
import copy
from pathlib import Path
import tempfile
import unittest

import test_submission_review as base
import test_v181_residual_regressions as linked


def scope(case, track='copyright', basis='dmca', market='US'):
    action = case['actions'][0]
    case['markets'] = [market]
    case['jurisdiction_research'] = [{
        'jurisdiction':market, 'status':'verified', 'supported_routes':[basis],
        'checked_at':'2026-11-13T01:00:00Z', 'official_sources':['https://authority.example/rule']}]
    action['claim_scope'] = {'track':track, 'basis_type':basis, 'jurisdiction':market}
    action['legal_or_policy_basis'] = basis
    if 'right_ids' not in action:
        action['right_ids'] = [case['rights'][0]['id']]
    for right in case['rights']:
        right['territory'] = market
    return action


class ClaimScopeContracts(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.case = linked.rights_case(self.root)
        self.action = self.case['actions'][0]
        self.action['right_ids'] = ['r2']

    def assert_blocked(self):
        original = copy.deepcopy(self.case)
        report = linked.c.check(self.case, 'a1', linked.NOW)
        self.assertEqual(report['state'], 'needs_review')
        self.assertFalse(report['authorizes_submission'])
        result = linked.s.snapshot(self.case, 'a1', self.root)
        self.assertFalse(result['complete'])
        self.assertIsNone(result['sha256'])
        self.assertEqual(self.case, original)

    def test_trademark_or_other_unmapped_right_cannot_hide_in_copyright_scope(self):
        for kind in ('trademark', 'trade_dress', 'patent', 'design', 'unknown', None):
            with self.subTest(kind=kind):
                self.case['rights'][0]['type'] = kind
                self.action['right_ids'] = ['r1', 'r2']
                self.assert_blocked()
                self.action.pop('right_ids')
                self.assert_blocked()

    def test_copyright_action_conflicts_block_both_independent_entrypoints(self):
        for field, value in [('route','trademark_form'), ('route','unknown'),
                             ('legal_or_policy_basis','DMCA and trademark infringement'),
                             ('legal_or_policy_basis','商标侵权与专利侵权'),
                             ('legal_or_policy_basis','UDRP'),
                             ('requested_remedy','delete_origin_content')]:
            with self.subTest(field=field, value=value):
                original = self.action[field]
                self.action[field] = value
                self.assert_blocked()
                self.action[field] = original

    def test_single_copyright_action_excludes_other_tracks_and_keeps_counterevidence(self):
        scope(self.case)
        self.case['rights'][0]['type'] = 'trademark'
        (self.root/'m1.bin').unlink()
        self.case['allegations'] = [{'id':'claim', 'target_id':'t1', 'counter_evidence_ids':['e1']}]
        report = linked.c.check(self.case, 'a1', linked.NOW)
        self.assertEqual(report['state'], 'checklist_ready_for_review')
        approved = linked.submission_approval(self.case, self.root)
        self.assertEqual(linked.s.review(self.case, 'a1', approved, self.root, linked.NOW)['state'],
                         'approval_matches_snapshot')
        self.case['allegations'][0]['counter_evidence_ids'] = ['missing']
        self.assertFalse(linked.s.snapshot(self.case, 'a1', self.root)['complete'])

    def test_unsupported_or_mixed_structured_claims_fail_closed(self):
        scope(self.case)
        original = self.action['claim_scope']
        for mutation in ({'track':'trademark'}, {'basis_type':'udrp'}, {'track':['copyright','patent']},
                         {'basis_type':'unlisted'}, {'jurisdiction':'CA'}, {'hidden_basis':'trademark'}):
            with self.subTest(mutation=mutation):
                self.action['claim_scope'] = {**original, **mutation}
                self.assert_blocked()
        self.action['claim_scope'] = original
        self.action.pop('right_ids')
        self.assert_blocked()

    def test_unknown_market_territory_or_research_never_becomes_verified(self):
        scope(self.case)
        for record, key, value in [
            (self.case, 'markets', ['GLOBAL']), (self.case, 'markets', []),
            (self.case['rights'][1], 'territory', 'CA'),
            (self.case['rights'][1], 'territory', 'unverified'),
            (self.case['jurisdiction_research'][0], 'status', 'unverified'),
            (self.case['jurisdiction_research'][0], 'official_sources', []),
            (self.case['jurisdiction_research'][0], 'supported_routes', ['trademark']),
            (self.case['jurisdiction_research'][0], 'checked_at', '2999-01-01T00:00:00Z')]:
            with self.subTest(key=key, value=value):
                original = record[key]
                record[key] = value
                self.assert_blocked()
                record[key] = original
        scope(self.case, market='CA')
        self.assert_blocked()

    def test_broad_unverified_legacy_records_are_never_treated_as_covered(self):
        self.case.update(markets=['GLOBAL'], jurisdiction_research=[{'status':'unverified'}])
        self.case['rights'][1]['territory'] = 'unverified'
        self.assert_blocked()

    def test_source_or_scope_change_invalidates_previous_approval(self):
        scope(self.case)
        approved = linked.submission_approval(self.case, self.root)
        fresh = linked.s.review(self.case, 'a1', approved, self.root, linked.NOW)
        self.assertEqual(fresh['state'], 'approval_matches_snapshot')
        self.assertEqual(fresh['snapshot']['snapshot_version'], '1.3')
        self.assertFalse(fresh['authorizes_submission'])
        self.case['jurisdiction_research'][0]['official_sources'] = ['https://authority.example/revised']
        self.assertEqual(linked.s.review(self.case, 'a1', approved, self.root, linked.NOW)['state'], 'needs_review')
        self.case['jurisdiction_research'][0]['evidence_ids'] = ['unavailable']
        self.assert_blocked()

    def test_distinct_supported_tracks_work_with_no_hardcoded_industry_or_market(self):
        for track, basis, kind in [('copyright','copyright','copyright'), ('trade_dress','trade_dress','trade_dress'),
                                   ('trademark','trademark','trademark'), ('counterfeit','counterfeit','trademark'),
                                   ('design','design','design'), ('patent','patent','patent'),
                                   ('domain_dispute','udrp','trademark'), ('domain_dispute','urs','trademark'),
                                   ('customs','customs','trademark')]:
            with self.subTest(track=track):
                case, _ = base.fixture(self.root)
                action = scope(case, track, basis, 'CA')
                action['route'] = basis + '_form'
                action['requested_remedy'] = {'udrp':'transfer_domain','urs':'suspend_domain',
                                              'customs':'detain_goods'}.get(basis, 'review_report')
                case['rights'][0]['type'] = kind
                self.assertTrue(base.m.snapshot(case, 'a1', self.root)['complete'])
                action['legal_or_policy_basis'] = 'DMCA'
                self.assertFalse(base.m.snapshot(case, 'a1', self.root)['complete'])

    def test_material_review_checks_service_role_even_when_both_request_fields_agree(self):
        scope(self.case)
        self.action['requested_remedy'] = 'hosted_removal_review'
        self.action['channel_review']['requested_action'] = 'hosted_removal_review'
        self.assert_blocked()
        self.action['channel_review']['service_role'] = 'hosting'
        self.assert_blocked()

    def test_domain_and_border_remedies_cannot_be_borrowed(self):
        for track, basis, kind, remedy in (
                ('copyright', 'dmca', 'copyright', 'transfer_domain'),
                ('trademark', 'trademark', 'trademark', 'detain_goods'),
                ('domain_dispute', 'udrp', 'trademark', 'suspend_domain'),
                ('domain_dispute', 'urs', 'trademark', 'transfer_domain'),
                ('domain_dispute', 'udrp', 'trademark', 'damages')):
            with self.subTest(basis=basis, remedy=remedy):
                case, _ = base.fixture(self.root)
                action = scope(case, track, basis)
                action.update(route='portal', requested_remedy=remedy)
                case['rights'][0]['type'] = kind
                self.assertFalse(base.m.snapshot(case, 'a1', self.root)['complete'])

    def test_policy_report_uses_evidence_without_borrowing_ip_rights(self):
        case, _ = base.fixture(self.root)
        action = scope(case, 'policy', 'fraud', 'GB')
        action.update(route='fraud_form', right_ids=[])
        self.assertTrue(base.m.snapshot(case,'a1',self.root)['complete'])
        action['right_ids'] = ['right-1']
        self.assertFalse(base.m.snapshot(case, 'a1', self.root)['complete'])
        action['right_ids'] = []
        action['legal_or_policy_basis'] = 'copyright'
        self.assertFalse(base.m.snapshot(case, 'a1', self.root)['complete'])

    def test_legacy_match_is_identified_without_creating_a_scope_or_approval(self):
        case, approval = base.fixture(self.root)
        report = base.m.review(case, 'a1', approval, self.root, base.NOW)
        self.assertEqual(report['state'], 'approval_matches_snapshot')
        self.assertEqual(report['snapshot']['scope_check'], 'legacy_review_required')
        self.assertFalse(report['authorizes_submission'])
        self.assertNotIn('claim_scope', case['actions'][0])

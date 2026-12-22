"""A deadline, saved authorization or timer can never initiate delivery."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import test_followup_queue as queue
import test_v184_host_adapter as host
import test_case_dashboard as dashboard


class MonitoringBoundaries(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()

    def test_monitor_separates_all_external_work_without_losing_coverage(self):
        for kind in ('initial_notice', 'remind', 'resubmit', 'send_supplement',
                     'send_escalation', 'send_correction'):
            with self.subTest(kind=kind):
                case = queue.record()
                case['follow_up']['authorizations'] = {'send': 'previously recorded'}
                case['followup_tasks'] = [queue.outbound(kind=kind), queue.task('read')]
                if kind == 'send_correction':
                    case['actions'].append(dict(case['actions'][0], id='correction',
                                                status='authorized', corrects_action_id='notice-1'))
                    case['followup_tasks'][0]['action_id'] = 'correction'
                case['deadlines'] = [queue.urgent_deadline()]
                before = copy.deepcopy(case)
                report = queue.module.build_queue(case, queue.NOW, monitor_only=True)
                self.assertEqual(report['errors'] + report['coverage_gaps'], [])
                self.assertEqual([t['id'] for t in report['due_tasks']], ['read'])
                self.assertEqual([t['kind'] for t in report['manual_review_tasks']], [kind])
                self.assertFalse(report['manual_review_tasks'][0]['external_action_candidate'])
                self.assertFalse(report['authorizes_submission'])
                self.assertFalse(report['automatic_dispatch'])
                self.assertEqual(report['deadline_alerts'][0]['id'], 'urgent')
                self.assertEqual(case, before)

    def test_dashboard_shows_manual_work_separately(self):
        case = queue.record()
        case['followup_tasks'] = [queue.outbound()]
        view = dashboard.m.project(case, queue.NOW)
        self.assertEqual(view['queue_counts']['manual_review_tasks'], 1)
        self.assertEqual(view['queues']['due_tasks'], [])
        self.assertIn('task-1', dashboard.m.render([view]))

    def test_preview_and_deferred_items_do_not_grant_authority(self):
        case = queue.record()
        case['followup_tasks'] = [queue.outbound()]
        report = queue.module.build_queue(case, queue.NOW)
        self.assertTrue(report['due_tasks'][0]['manual_review_required'])
        self.assertFalse(report['authorizes_submission'])
        case['followup_tasks'][0]['not_before'] = '2026-11-14T01:00:00Z'
        report = queue.module.build_queue(case, queue.NOW, monitor_only=True)
        self.assertEqual(report['manual_review_tasks'] + report['due_tasks'], [])
        self.assertFalse(report['deferred_tasks'][0]['external_action_candidate'])

    def test_pending_attempt_and_disabled_case_never_become_manual_candidates(self):
        case = queue.record()
        case['followup_tasks'] = [queue.outbound()]
        case['outbound_attempts'] = [queue.attempt(case['followup_tasks'][0])]
        report = queue.module.build_queue(case, queue.NOW, monitor_only=True)
        self.assertTrue(report['held_tasks'])
        self.assertEqual(report['manual_review_tasks'] + report['due_tasks'], [])
        case['outbound_attempts'] = []
        case['follow_up']['enabled'] = False
        report = queue.module.build_queue(case, queue.NOW, monitor_only=True)
        self.assertEqual(report['state'], 'not_enabled')
        self.assertEqual(report['manual_review_tasks'] + report['due_tasks'], [])

    def test_monitor_cli_returns_read_only_review_even_with_no_site_packages(self):
        case = queue.record()
        case['followup_tasks'] = [queue.outbound()]
        path = self.root/'case.json'
        path.write_text(json.dumps(case), encoding='utf-8')
        cmd = [sys.executable, '-I', '-S', '-B', str(queue.SCRIPT), '--monitor-only',
               '--case', str(path), '--now', queue.NOW_TEXT]
        report = json.loads(subprocess.check_output(cmd, cwd=self.root, timeout=30))
        self.assertFalse(report['automatic_dispatch'])
        self.assertFalse(report['authorizes_submission'])
        self.assertEqual(report['cases'][0]['due_tasks'], [])
        self.assertEqual(report['cases'][0]['manual_review_tasks'][0]['id'], 'task-1')
        self.assertEqual(json.loads(path.read_bytes()), case)

    def test_scheduled_or_trial_run_cannot_create_attempt_or_promote_prepared(self):
        for kind in ('scheduled', 'manual_trial'):
            for state in ('prepared', 'in_flight', 'sent', 'outcome_unknown', 'confirmed_not_sent'):
                with self.subTest(kind=kind, state=state):
                    case, request = host.fixture(self.root)
                    if kind == 'manual_trial':
                        request['run'].update(kind=kind, scheduler_id=None)
                    attempt = {'id':'new', 'action_id':'a1', 'status':state, 'dedupe_key':'k'}
                    request['records'] = {'outbound_attempts':[attempt]}
                    with self.assertRaises(ValueError):
                        host.m.prepare(case, request, self.root, host.NOW)
                    if state == 'in_flight':
                        case['outbound_attempts'] = [dict(attempt, status='prepared')]
                        with self.assertRaises(ValueError):
                            host.m.prepare(case, request, self.root, host.NOW)

    def test_controlled_monitor_rejection_preserves_ledger_cursor_and_revision(self):
        case, request = host.fixture(self.root)
        path = self.root/'case.json'
        path.write_text(json.dumps(case), encoding='utf-8')
        original = path.read_bytes()
        for records in ({'actions':[{'id':'a1','status':'authorized'}]},
                        {'followup_tasks':[{'id':'draft','kind':'remind','status':'in_progress'}]},
                        {'outbound_attempts':[{'id':'new','action_id':'a1','status':'prepared'}]}):
            request['records'] = records
            (self.root/'request.json').write_text(json.dumps(request), encoding='utf-8')
            with self.assertRaises(ValueError):
                host.m.commit(self.root, 'case.json', 'request.json', host.NOW)
            self.assertEqual(path.read_bytes(), original)

    def test_monitor_can_plan_drafts_and_reconcile_existing_receipts(self):
        case, request = host.fixture(self.root)
        existing = {'id':'past','action_id':'a1','dedupe_key':'k','status':'outcome_unknown'}
        case['outbound_attempts'] = [existing]
        resolved = dict(existing, status='confirmed_not_sent', reconciliation={
            'conclusion':'confirmed_not_sent','checked_at':'2026-11-16T03:00:00Z',
            'checked_by':'operator','execution_terminated':True,'evidence_ids':['receipt-evidence']})
        request['records'] = {'followup_tasks':[queue.outbound(action_id='a1')],
                              'outbound_attempts':[resolved]}
        saved = host.m.prepare(case, request, self.root, host.NOW)
        self.assertEqual(saved['outbound_attempts'], [resolved])
        self.assertEqual(saved['followup_tasks'][0]['status'], 'planned')
        self.assertEqual(saved['revision'], 1)

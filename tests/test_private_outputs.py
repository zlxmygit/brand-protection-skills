"""No real case inputs. Only disposable, isolated directories are used."""
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import test_v184_host_adapter as host
import test_case_dashboard as dashboard
import test_capture_web as capture
import capture_web as storage
import evidence_export as export
import rdap_lookup as rdap
import consumer_materials as consumer


class PrivateOutputs(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.repo = self.root/'other'
        self.out = self.repo/'nested'
        self.out.mkdir(parents=True)

    def test_git_directory_worktree_file_and_bare_repo_block_all_output(self):
        for marker in ('directory', 'worktree', 'bare'):
            root = self.root/marker
            output = root/'elsewhere'
            output.mkdir(parents=True)
            if marker == 'directory':
                (root/'.git').mkdir()
            elif marker == 'worktree':
                (root/'.git').write_text('gitdir: synthetic')
            else:
                (root/'objects').mkdir()
                (root/'refs').mkdir()
                (root/'HEAD').write_text('ref: refs/heads/main')
            for write in (lambda: dashboard.m.save_dashboard([], output),
                          lambda: rdap.archive_response(output, b'synthetic'),
                          lambda: storage.write_private(output/'file', b'synthetic'),
                          lambda: export.export({}, {}, self.root, output)):
                with self.subTest(marker=marker), self.assertRaisesRegex(ValueError, 'repository'):
                    write()
            self.assertEqual(list(output.iterdir()), [])

    def test_installed_copy_refuses_incomplete_source_or_another_skill(self):
        (self.repo/'skills/brand-protection').mkdir(parents=True)
        (self.repo/'skills/brand-protection/SKILL.md').write_text('Synthetic')
        (self.repo/'README.md').write_text('Synthetic')
        with patch.object(storage, '__file__', str(self.root/'elsewhere/scripts/capture_web.py')):
            with self.assertRaises(ValueError):
                storage.write_private(self.out/'file', b'synthetic')
        separate = self.root/'standalone'
        separate.mkdir()
        (separate/'SKILL.md').write_text('Synthetic')
        with self.assertRaises(ValueError):
            storage.write_private(separate/'file', b'synthetic')
        self.assertFalse((separate/'file').exists())
        self.assertEqual(list(self.out.iterdir()), [])

    def test_early_rejection_precedes_collection_or_draft_persistence(self):
        (self.repo/'.git').mkdir()
        with patch.object(capture.m, 'collect') as collect, self.assertRaises(ValueError):
            capture.m.capture('https://shop.example/', 'item', self.out, ['shop.example'], allow_network=True)
        collect.assert_not_called()
        with patch.object(consumer, 'prepare', return_value={'drafts':{'draft.txt':'synthetic'}}):
            with self.assertRaisesRegex(ValueError, 'repository'):
                consumer.generate({}, self.out)
        self.assertEqual(list(self.out.iterdir()), [])

    def test_nested_repository_case_rejected_before_lock_and_replace(self):
        case, request = host.fixture(self.root)
        path = self.out/'case.json'
        path.write_text(json.dumps(case), encoding='utf-8')
        before = path.read_bytes()
        (self.root/'request.json').write_text(json.dumps(request), encoding='utf-8')
        (self.repo/'.git').write_text('gitdir: synthetic')
        with self.assertRaisesRegex(ValueError, 'repository'):
            host.m.commit(self.root, path, 'request.json', host.NOW)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual(list(self.out.iterdir()), [path])

    @unittest.skipIf(os.name == 'nt', 'Symlink privileges vary across Windows hosts')
    def test_parent_swap_during_collection_never_creates_a_repo_bundle(self):
        repo = self.root/'checkout'
        (repo/'.git').mkdir(parents=True)
        def move(*args, **kwargs):
            self.out.rename(self.root/'detached')
            self.out.symlink_to(repo, target_is_directory=True)
            return {'observed_at':'2026-11-13T01:00:00Z','method':'test','limitations':[]}, b'synthetic'
        with patch.object(capture.m, 'collect', side_effect=move), self.assertRaises((OSError, ValueError)):
            capture.m.capture('https://shop.example/', 'item', self.out, ['shop.example'], allow_network=True)
        self.assertEqual(list(repo.iterdir()), [repo/'.git'])

    def test_recheck_repository_marker_between_collection_and_storage(self):
        def change(*args, **kwargs):
            (self.repo/'.git').mkdir()
            return {'observed_at':'2026-11-13T01:00:00Z','method':'test','limitations':[]}, b'synthetic'
        with patch.object(capture.m, 'collect', side_effect=change), self.assertRaises(ValueError):
            capture.m.capture('https://shop.example/', 'item', self.out, ['shop.example'], allow_network=True)
        self.assertEqual(list(self.out.iterdir()), [])

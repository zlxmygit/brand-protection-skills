"""Generic distribution checks. Only synthetic mutations and local Git fixtures."""
import hashlib
import json
from pathlib import Path
import unittest

import test_v184_release as release
import public_source as check


class PublicReleaseBoundaries(unittest.TestCase):
    def test_lazy_dependencies_and_dynamic_imports_are_rejected(self):
        for source in ('if False:\n import optional_vendor', 'from optional_vendor import thing',
                       'import smtplib', 'import urllib.request', '__import__("vendor")',
                       'import subprocess', 'from os import system', 'import socket',
                       'import os\nos.system("tool")'):
            with self.subTest(source=source), self.assertRaises(ValueError):
                check.review_python('followup_queue', source, set())

    def test_network_adapters_cannot_gain_a_sender_or_external_program(self):
        for source in ('connection.request("POST", path)', 'connection.request(method, path)',
                       'connection.request("GET", path, body=payload)', 'import smtplib',
                       'import subprocess\nsubprocess.run(["external-tool"])',
                       'import subprocess\nsubprocess.Popen(["external-tool"])'):
            with self.subTest(source=source), self.assertRaises(ValueError):
                check.review_python('capture_web', source, set())

    def test_all_installed_modules_use_reviewed_imports(self):
        scripts = {path.stem:path.read_bytes() for path in release.SCRIPTS.glob('*.py')}
        for name, data in scripts.items():
            check.review_python(name, data, set(scripts))
        self.assertIn('claim_scope', scripts)

    def test_disallowed_paths_private_shapes_and_binary_inputs_are_rejected(self):
        for path in ('cases/item.json', 'docs/evidence/photo.png', '.env',
                     'skills/brand-protection/assets/customer.pdf', 'tests/receipt.json',
                     'tools/secrets/notice.txt', 'docs/releases/case.md'):
            with self.subTest(path=path), self.assertRaises(ValueError):
                check.review_text(path, b'example')
        for data in (b'\0', b'ghp_' + b'x'*40, b'{"case_id":"synthetic"}',
                     b'{"brand":"synthetic"}', b'{"official_domains":["shop.example"]}',
                     b'{"legal_name_original":"Synthetic Company"}',
                     b'contact' + b'@' + b'target.' + b'tld', b'/Users' + b'/sample/private'):
            with self.subTest(length=len(data)), self.assertRaises(ValueError):
                check.review_text('README.md', data)

    def test_index_reads_exact_staged_content_and_rejects_force_added_case_files(self):
        repo = release.CommittedReleaseInputs('test_untracked_input_cannot_silently_enter_a_release')
        repo.setUp()
        self.addCleanup(repo.doCleanups)
        path = repo.root/'README.md'
        path.write_bytes(b'{"case_id":"synthetic"}')
        repo.git('add','README.md')
        path.write_bytes(b'clean')
        with self.assertRaises(ValueError):
            check.review_tree(check.committed_files(repo.root))
        repo.git('add','README.md')
        self.assertTrue(check.review_tree(check.committed_files(repo.root))['runtime_modules'])
        private = repo.root/'cases'
        private.mkdir()
        (private/'record.json').write_bytes(b'{}')
        repo.git('add','-f','cases/record.json')
        with self.assertRaises(ValueError):
            check.committed_files(repo.root)

    def test_recomputed_template_digests_cannot_enable_sending_or_store_a_case(self):
        root = release.SCRIPTS.parent
        files = {'brand-protection/'+p.relative_to(root).as_posix():p.read_bytes()
                 for p in (root/'assets').rglob('*') if p.is_file()}
        for asset, mutate in (
            ('lookalike-observation.json', lambda value:value['lookalike'].update(reference_location='sample')),
            ('host-adapter-contract.json', lambda value:value['private'].update(root='sample')),
            ('host-adapter-contract.json', lambda value:value.update(enabled=True)),
            ('follow-up-policy.json', lambda value:value.update(automatic_dispatch=True)),
            ('follow-up-policy.json', lambda value:value.update(send_permissions='old approval')),
            ('follow-up-policy.json', lambda value:value.update(automatic_resubmit_on_silence=True)),
            ('intake-form.md', None),
        ):
            key = 'brand-protection/assets/' + asset
            if mutate is not None:
                value = json.loads(files[key])
                mutate(value)
                data = json.dumps(value).encode()
            else:
                data = files[key].replace('品牌名称：'.encode(), '品牌名称：sample'.encode())
            changed = {**files, key:data}
            baseline = {name.removeprefix('brand-protection/'):hashlib.sha256(content).hexdigest()
                        for name,content in changed.items()}
            with self.subTest(asset=asset), self.assertRaises(ValueError):
                release.builder.blank_templates(changed, baseline)

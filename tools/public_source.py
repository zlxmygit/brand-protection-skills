"""Offline review of the public tree and the shipped Python import surface."""
import argparse
import ast
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
PREFIX = 'skills/brand-protection/'
# Explicitly reviewed imports also cover Python 3.9 and platform-only imports.
STANDARD = set('''argparse base64 collections contextlib copy datetime fcntl hashlib html io
ipaddress json math msvcrt os pathlib re shutil stat string sys time unicodedata urllib.parse
uuid zipfile'''.split())
SCOPED = {'capture_web': {'http.client', 'socket', 'ssl', 'subprocess'},
          'rdap_lookup': {'http.client', 'ssl'}}
WORKER = ast.dump(ast.parse(
    "[sys.executable, '-I', '-S', '-B', str(Path(__file__).resolve()), '--collect-worker']",
    mode='eval').body)
SENSITIVE = re.compile(
    r'gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----'
    r'|(?:/Users/|/home/|[A-Z]:\\Users\\)(?!name[/\\])[\w.-]+[/\\]'
    r'|(?:access_token|api_key|password|client_secret)\s*[=:]\s*["\x27]?[a-z0-9_-]{16,}'
    r'|["\x27](?:case_id|brand_id|private_case_directory|ticket_id|signature_authority)["\x27]\s*:\s*["\x27][^"\x27{}\s]+["\x27]'
    r'|["\x27](?:brand|legal_name_original|receipt_path|official_domains)["\x27]\s*:\s*\[?\s*["\x27][^"\x27{}\r\n]+["\x27]',
    re.IGNORECASE)
PUBLIC_PATH = re.compile(
    r'(?:\.gitattributes|\.gitignore|LICENSE|(?:AGENTS|CHANGELOG|CODE_OF_CONDUCT|CONTRIBUTING|README|SECURITY|SUPPORT)\.md'
    r'|\.agents/skills/zh-tech-writing/(?:LICENSE|SKILL\.md|UPSTREAM\.md|references/(?:manual-structure|typography)\.md)'
    r'|\.github/(?:ISSUE_TEMPLATE/[a-z_]+\.yml|PULL_REQUEST_TEMPLATE\.md|workflows/(?:tests|release)\.yml)'
    r'|docs/(?:installation|releases/v[0-9]+\.[0-9]+\.[0-9]+)\.md'
    r'|release/(?:version|skill-files|template-sha256)\.json'
    r'|tests/(?:test_[a-z0-9_]+|extended_v18_probes)\.py|tools/[a-z0-9_]+\.py'
    r'|skills/brand-protection/(?:LICENSE|SKILL\.md|agents/openai\.yaml|references/[a-z0-9-]+\.md'
    r'|assets/(?:channels/)?[a-z0-9-]+\.(?:md|json)|scripts/[a-z_]+\.py))')


def review_python(name, data, local):
    """Detect unreviewed imports, command launchers and HTTP methods, including lazy branches."""
    allowed = STANDARD | local | SCOPED.get(name, set())
    for node in ast.walk(ast.parse(data)):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            modules = [item.name for item in node.names] if isinstance(node, ast.Import) else [node.module]
            if getattr(node, 'level', 0) or any(module not in allowed for module in modules):
                raise ValueError('Unreviewed runtime dependency')
            if isinstance(node, ast.ImportFrom) and node.module in {'subprocess', 'os', 'socket', 'http.client'}:
                raise ValueError('Review runtime side effects through explicit module imports')
            if any(item.name in {'os','subprocess','socket','http.client'} and item.asname for item in node.names):
                raise ValueError('Do not alias system or network modules')
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            if node.value.id == 'os' and node.attr.startswith(('system','spawn','exec','popen','startfile','posix_spawn')):
                raise ValueError('External commands are not allowed')
            if node.value.id == 'subprocess' and node.attr not in {'run', 'TimeoutExpired'}:
                raise ValueError('Unreviewed subprocess operation')
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name) and node.func.id in {'__import__', 'eval', 'exec', 'compile'}:
            raise ValueError('Dynamic dependencies are not allowed')
        if not isinstance(node.func, ast.Attribute):
            continue
        if node.func.attr == 'request':
            if (name not in SCOPED or len(node.args) != 2 or not isinstance(node.args[0], ast.Constant)
                    or node.args[0].value != 'GET' or any(k.arg != 'headers' for k in node.keywords)):
                raise ValueError('Only reviewed public GET probes are allowed')
        if node.func.attr == 'run' and isinstance(node.func.value, ast.Name) and node.func.value.id == 'subprocess':
            if (name != 'capture_web' or len(node.args) != 1 or ast.dump(node.args[0]) != WORKER
                    or any(k.arg not in {'input','capture_output','timeout','check'} for k in node.keywords)):
                raise ValueError('Only the isolated local collection worker may run')


def review_text(path, data):
    if not PUBLIC_PATH.fullmatch(path):
        raise ValueError('Unreviewed public path or private artifact')
    if b'\0' in data or len(data) > 2 * 1024 * 1024:
        raise ValueError('Binary or oversized public input')
    value = data.decode('utf-8')
    for local, domain in re.findall(r'([\w.+-]+)@([a-z0-9-]+(?:\.[a-z0-9-]+)+)', value.casefold()):
        if (domain in {'example.com','example.org','example.net'} or domain.endswith(('.example','.invalid','.test'))
                or (path.startswith('tests/') and local in {'example.com','example.org','example.net'})):
            continue
        raise ValueError('Possible personal contact address in public input')
    # Synthetic test records and documented schemas contain example IDs. Never
    # exempt them from credential or workstation path checks.
    for match in SENSITIVE.finditer(value):
        if match[0][0] in ('"', "'") and path.startswith('tests/'):
            continue
        if '/references/' in path and re.fullmatch(r'"case_id":\s*"synthetic-[a-z-]+"', match[0]):
            continue
        raise ValueError('Possible private record, credential or local path in public input')


def git(root, *args, payload=None):
    return subprocess.check_output(['git', *args], cwd=root, input=payload, timeout=30)


def committed_files(root, commit=None):
    """Inspect exact index/commit bytes, even when the working copy has changed."""
    if commit is None:
        records = git(root, 'ls-files', '--stage', '-z')
    elif re.fullmatch('[0-9a-f]{40}', commit):
        records = git(root, 'ls-tree', '-rz', commit)
    else:
        raise ValueError('Expected a fixed commit')
    names, objects = [], []
    for record in records.split(b'\0'):
        if not record:
            continue
        meta, raw = record.split(b'\t', 1)
        mode, middle, last = meta.split()
        name = raw.decode('utf-8')
        if (mode != b'100644' or (last != b'0' if commit is None else middle != b'blob')
                or not PUBLIC_PATH.fullmatch(name)):
            raise ValueError('Unreviewed public path, mode or merge conflict')
        names.append(name)
        objects.append(middle if commit is None else last)
    payload = b''.join(key + b'\n' for key in objects)
    sizes = git(root, 'cat-file', '--batch-check=%(objectsize)', payload=payload).splitlines()
    if (len(sizes) != len(names) or any(int(size) > 2 * 1024 * 1024 for size in sizes)
            or sum(map(int, sizes)) > 16 * 1024 * 1024):
        raise ValueError('Oversized public source')
    raw = git(root, 'cat-file', '--batch', payload=payload)
    offset, files = 0, {}
    for name, key, size in zip(names, objects, sizes):
        header = key + b' blob ' + size + b'\n'
        if not raw.startswith(header, offset):
            raise ValueError('Unexpected public blob header')
        offset += len(header)
        files[name] = raw[offset:offset+int(size)]
        offset += int(size) + 1
    if offset != len(raw):
        raise ValueError('Unexpected public blob length')
    return files


def review_tree(files):
    listed = json.loads(files['release/skill-files.json'])
    package = {path[len(PREFIX):]:data for path, data in files.items() if path.startswith(PREFIX)}
    if set(listed) != set(package) or len(listed) != len(package):
        raise ValueError('Public Skill differs from reviewed file list')
    modules = {Path(path).stem for path in package if path.startswith('scripts/')}
    if modules & (STANDARD | {'http', 'socket', 'ssl', 'subprocess', 'urllib'}):
        raise ValueError('A local module shadows a reviewed standard library')
    for path, data in files.items():
        review_text(path, data)
        if path.startswith(PREFIX + 'scripts/'):
            review_python(Path(path).stem, data, modules)
    return {'public_files':len(files), 'runtime_modules':len(modules)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--staged', action='store_true', help='inspect the Git index instead of working files')
    args = parser.parse_args()
    sys.path.insert(0, str(ROOT/'tools'))
    from build_release import blank_templates
    if args.staged:
        files = committed_files(ROOT)
    else:
        paths = git(ROOT, 'ls-files', '-z', '--cached', '--others', '--exclude-standard').split(b'\0')
        files = {}
        for raw in filter(None, paths):
            name = raw.decode('utf-8')
            path = ROOT/name
            if (not PUBLIC_PATH.fullmatch(name) or path.resolve() != path
                    or not path.is_file() or path.stat().st_size > 2 * 1024 * 1024):
                raise ValueError('Unreviewed public path or private artifact')
            files[name] = path.read_bytes()
    report = review_tree(files)
    report['blank_templates'] = blank_templates(
        {path.removeprefix('skills/'):data for path, data in files.items() if path.startswith(PREFIX)},
        json.loads(files['release/template-sha256.json']))
    print(json.dumps(report))


if __name__ == '__main__':
    try:
        main()
    except (KeyError, ValueError, OSError, SyntaxError, subprocess.SubprocessError):
        sys.exit('Public source check failed. Review paths, private data, templates and runtime dependencies locally.')

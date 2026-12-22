#!/usr/bin/env python3
"""Review paired storefront observations offline. No findings of liability or authority."""
import argparse
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from capture_web import private_root, validate_url
from evidence_export import digest, read_evidence, TOTAL_LIMIT
from investigation import choice, domain_ascii, ids, index_rows, read_json, text, timestamp
from record_integrity import (check_identity, evidence_closure, record_targets, references,
                              validate_case_budget, MAX_DEPENDENCIES)

STEPS = {'layout': 'review_distinctive_features', 'asset': 'review_copyright',
         'copy': 'review_copyright', 'product': 'review_design_scope',
         'naming': 'review_mark_and_confusion'}
FIELDS = {'version', 'kind', 'reference_location', 'target_location', 'differences',
          'alternative_source', 'source_status', 'substitutions'}
MAX_TEXT = 16384


def replacements(pairs):
    """Literal, non-cascading, case-sensitive labels only, never user regexes."""
    if not isinstance(pairs, list) or len(pairs) > 16:
        raise ValueError('Expected up to 16 label pairs')
    mapping = {}
    for pair in pairs:
        if not isinstance(pair, list) or len(pair) != 2:
            raise ValueError('Each substitution needs two labels')
        left, right = (text(label, 'label', 80) for label in pair)
        if any(label != ' '.join(label.split()) or not any(c.isalnum() for c in label)
               for label in pair):
            raise ValueError('Use distinct labels with single internal spaces')
        if left in mapping or right in mapping.values():
            raise ValueError('Use a one-to-one label mapping')
        mapping[left] = right
    if set(mapping).intersection(mapping.values()):
        raise ValueError('Ambiguous or cascading label substitution')
    return mapping


def compare_text(left, right, pairs):
    mapping = replacements(pairs)
    for value in (left, right):
        if not isinstance(value, str) or len(value) > MAX_TEXT:
            raise ValueError('Expected bounded UTF-8 excerpts')
        text(value.replace('\r',' ').replace('\n',' ').replace('\t',' '), 'excerpt', MAX_TEXT)
    if left == right:
        return 'same_text'
    left, right = (' '.join(value.split()) for value in (left, right))
    if left == right:
        return 'spacing_only'
    if not mapping:
        return 'different_text'
    alternatives = '|'.join(re.escape(k) for k in sorted(mapping, key=len, reverse=True))
    pattern = re.compile(r'(?<!\w)(?:' + alternatives + r')(?!\w)')
    if pattern.sub(lambda match: mapping[match.group()], left) != right:
        return 'different_text'
    if not any(c.isalpha() for c in pattern.sub('', left)):
        return 'labels_only'
    return 'declared_replacements_only'


def validate_pair(case, row, targets, evidence, materials):
    """Shared by the offline reviewer and the scoped submission dependency check."""
    pair = row['lookalike']
    if not isinstance(pair, dict) or set(pair) != FIELDS or pair['version'] != '1.0':
        raise ValueError('Invalid lookalike observation fields or version')
    for field in ('case_id','brand_id'):
        text(case.get(field), field, 200)
    for field in ('timezone','method','fact','limits'):
        text(row.get(field), field)
    timestamp(row.get('observed_at'), 'observed_at')
    for field in ('reference_location','target_location','differences','alternative_source'):
        text(pair[field], field)
    kind = choice(pair['kind'], STEPS, 'kind')
    choice(pair['source_status'], {'unresolved','authorized','common','reviewed'}, 'source_status')
    if replacements(pair['substitutions']) and kind != 'copy':
        raise ValueError('Only copy excerpts accept substitutions')
    target_id = text(row.get('target_id'), 'target_id', 200)
    scope = {target_id}
    check_identity(case, row, 'observation', scope)
    if target_id not in targets:
        raise ValueError('Unknown comparison target')
    target = targets[target_id]
    check_identity(case, target, 'target', scope)
    keys = references(row, 'evidence_ids')
    expected = 4 if kind in ('asset','copy') else 2
    if len(keys) != expected:
        raise ValueError('Expected two page originals and, for asset/copy, two additional files')
    selected = evidence_closure(case, evidence, keys + references(row, 'counter_evidence_ids'), scope)
    for key in references(row, 'material_ids'):
        if key not in materials:
            raise ValueError('Missing comparison material')
        check_identity(case, materials[key], 'material', scope)
    records = [evidence[k] for k in keys]
    for i, entry in enumerate(records):
        text(entry.get('method'), 'evidence method')
        timestamp(entry.get('acquired_at'), 'acquired_at')
        text(entry.get('original_path'), 'original_path', 4096)
        text(entry.get('source_url_or_document'), 'source_url_or_document', 8192)
        digest(entry.get('sha256'))
        if i % 2 and record_targets(entry) != scope:
            raise ValueError('Explicit target evidence required')
        parent = keys[i-2] if i >= 2 and kind == 'copy' else None
        if entry.get('derived_from_id') != parent:
            raise ValueError('Expected independent originals or excerpts tied to the corresponding page')
    official = {domain_ascii(host) for host in ids(case.get('official_domains'), 'official_domains', False)}
    validate_url(records[0]['source_url_or_document'], official)
    target_url = records[1]['source_url_or_document']
    target_host = domain_ascii(urlsplit(target_url).hostname)
    validate_url(target_url, {target_host})
    if (target_host in official or target_url not in (target.get('supplied_url'), target.get('final_url'))
            or target.get('normalized_domain', target_host) != target_host):
        raise ValueError('Target page must match this non-official target URL and host')
    if kind == 'asset':
        for asset in records[2:]:
            url = asset['source_url_or_document']
            validate_url(url, {domain_ascii(urlsplit(url).hostname)})
    return selected


def independent_files(row, evidence, root):
    """Call only after verifying the paths, types and hashes under the private root."""
    paths = [root / evidence[k]['original_path'] for k in row['evidence_ids']]
    if any(p.samefile(q) for i, p in enumerate(paths) for q in paths[:i]):
        raise ValueError('Each side needs an independently recorded file')


def result_for(row, files):
    pair = row['lookalike']
    kind = pair['kind']
    result = 'visual_review_required'
    if kind in ('asset','copy'):
        left, right = (files[k] for k in row['evidence_ids'][2:])
        if kind == 'asset':
            result = 'same_bytes' if left == right else 'different_bytes'
        else:
            if max(len(left), len(right)) > 4 * MAX_TEXT + 3:
                raise ValueError('Excerpt exceeds text budget')
            result = compare_text(left.decode('utf-8-sig'), right.decode('utf-8-sig'), pair['substitutions'])
    status = pair['source_status']
    if status in ('common','authorized') or result == 'labels_only':
        step = 'context_only'
    elif status == 'unresolved':
        step = 'check_source'
    elif result in ('different_bytes','different_text'):
        step = 'compare_manually'
    else:
        step = STEPS[kind]
    return {'observation_id':row['id'], 'target_id':row['target_id'], 'kind':kind,
            'comparison':result, 'next_step':step}


def review(case, source_root):
    if not isinstance(case, dict):
        raise ValueError('Case must be an object')
    validate_case_budget(case)
    root = private_root(source_root)
    report = {'items':[], 'errors':[], 'authorizes_submission':False}
    errors = report['errors']
    targets, observations, evidence, materials = (
        index_rows(case, section, errors) for section in ('targets','observations','evidence','materials'))
    files, total = {}, 0
    for row in observations.values():
        if 'lookalike' not in row:
            continue
        try:
            selected = validate_pair(case, row, targets, evidence, materials)
            for key in selected:
                if key in files:
                    continue
                if len(files) >= MAX_DEPENDENCIES or total >= TOTAL_LIMIT:
                    raise ValueError('Comparison evidence exceeds review budget')
                entry = evidence[key]
                data = read_evidence(root, entry.get('original_path'), entry.get('sha256'))
                total += len(data)
                if not data or total > TOTAL_LIMIT:
                    raise ValueError('Empty evidence or review byte budget exceeded')
                files[key] = data
            independent_files(row, evidence, root)
            report['items'].append(result_for(row, files))
        except (OSError, UnicodeError):
            errors.append({'observation_id':row['id'], 'error':'Unreadable evidence or invalid UTF-8 excerpt'})
        except ValueError as exc:
            errors.append({'observation_id':row['id'], 'error':str(exc)})
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case', required=True, type=Path)
    parser.add_argument('--source-root', required=True, type=Path)
    args = parser.parse_args()
    try:
        output = review(read_json(args.case), args.source_root)
    except (OSError, ValueError, RecursionError, OverflowError):
        output = {'items':[], 'errors':[{'error':'Invalid case or private evidence root'}],
                  'authorizes_submission':False}
    print(json.dumps(output, ensure_ascii=True, allow_nan=False))
    return 1 if output['errors'] else 0


if __name__ == '__main__':
    raise SystemExit(main())

"""Check one recorded claim at a time. No legal inference or submission authority."""
from datetime import datetime, timezone
from pathlib import Path
import re
import unicodedata
from urllib.parse import urlsplit

from investigation import read_json, text, timestamp
from record_integrity import (MAX_RECORDS, check_identity, evidence_closure, identifier,
                              references, review_right_scope)

# The identifiers describe a review workflow, not eligibility in any jurisdiction.
# One action may rely on several records of a single compatible rights type.
IP = {'copyright', 'trademark', 'trade_dress', 'design', 'design_patent', 'patent'}
RULES = {
    'copyright': ('copyright', {'copyright'}),
    'dmca': ('copyright', {'copyright'}),
    'trademark': ('trademark', {'trademark'}),
    'counterfeit': ('counterfeit', {'trademark'}),
    'trade_dress': ('trade_dress', {'trade_dress'}),
    'design': ('design', {'design', 'design_patent'}),
    'patent': ('patent', {'patent'}),
    'udrp': ('domain_dispute', {'trademark'}),
    'urs': ('domain_dispute', {'trademark'}),
    'customs': ('customs', IP),
    **{kind: ('policy', set()) for kind in
       ('platform_policy', 'impersonation', 'fraud', 'phishing', 'product_safety', 'dns_abuse')},
}
NEUTRAL_ROUTES = {'email', 'form', 'portal', 'ticket', 'web_form'}
UNKNOWN = {'unknown', 'unverified', 'worldwide', 'global', 'all', 'pending', '*',
           '待核', '待核验', '全球', '未知', '北美', '欧洲', 'north america', 'europe'}
PROFILE = 'cloudflare-copyright-v1'
CHANNEL_FILE = Path(__file__).resolve().parents[1] / 'assets/channels/cloudflare-copyright.json'
DOMAIN_REMEDIES = {'udrp': {'transfer_domain', 'cancel_domain'}, 'urs': {'suspend_domain'}}


def check_remedy(action, basis, channel, provider):
    """Prefer the channel's own role rules. Never infer a change of procedure."""
    remedy = action.get('requested_remedy')
    if 'requested_remedy' in action:
        remedy = text(remedy, 'requested_remedy')
        code = re.sub(r'[\s-]+', '_', remedy.strip().casefold())
        if basis in DOMAIN_REMEDIES and code not in DOMAIN_REMEDIES[basis]:
            raise ValueError('Select a remedy supported by the specific domain procedure')
        if basis != 'udrp' and (code in {'transfer_domain', 'cancel_domain', 'domain_transfer',
                                         'domain_cancellation', '移转域名', '转移域名', '注销域名'}):
            raise ValueError('Domain transfer or cancellation needs a separate procedure')
        if code in {'detain_goods', 'customs_recordation', '海关扣留', '海关备案'} and basis != 'customs':
            raise ValueError('Customs measures require a separate action')
        if code in {'suspend_domain', 'domain_suspension', '暂停域名'} and basis not in {'urs', 'dns_abuse'}:
            raise ValueError('Domain suspension is outside this claim')
    if channel.get('profile_id') != PROFILE:
        return
    # A historical partial record can be fingerprinted without certifying its readiness.
    if 'service_role' not in channel and 'claim_scope' not in action:
        return
    role = identifier(channel.get('service_role'), 'service_role')
    allowed = read_json(CHANNEL_FILE)['roles'].get(role, {}).get('requests', [])
    request = channel.get('requested_action')
    if (provider.get('role') != role or request not in allowed
            or ('requested_remedy' in action and remedy != request)):
        raise ValueError('Requested remedy must agree with the channel action and actual service role')


def check_basis_label(value, basis, types):
    """Catch explicit contradictory labels in prose, never infer a missing basis."""
    raw = unicodedata.normalize('NFKC', text(value, 'legal_or_policy_basis')).casefold()
    words = re.sub(r'[_-]+', ' ', raw)
    signals = {kind for kind in RULES if re.search(
        r'(?<![a-z0-9])' + kind.replace('_', ' ') + r'(?![a-z0-9])', words)}
    for kind, pattern in (
            ('dmca', r'17\s*u\.?s\.?c\.?\s*(?:§|section)?\s*512\b'),
            ('copyright', r'版权|著作权'), ('trademark', r'商标|\btrade marks?\b'),
            ('trade_dress', r'商业外观|商品装潢'), ('counterfeit', r'假冒|假货|\bcounterfeiting\b'),
            ('design', r'外观设计'), ('patent', r'专利'), ('customs', r'海关'),
            ('fraud', r'诈骗|欺诈'), ('phishing', r'钓鱼')):
        if re.search(pattern, words):
            signals.add(kind)
    allowed = {basis}
    if basis == 'dmca':
        allowed.add('copyright')
    if basis in {'counterfeit', 'udrp', 'urs'}:
        allowed.add('trademark')
    if basis == 'customs':
        allowed.update(types)
    if 'design_patent' in types:
        allowed.update({'design', 'patent'})
    if signals - allowed:
        raise ValueError('Conflicting legal or policy labels; separate the actions and review the text')


def concrete(value):
    value = identifier(value, 'jurisdiction')
    if value.strip() != value or value.casefold() in UNKNOWN:
        raise ValueError('A specific reviewed jurisdiction is required')
    return value


def jurisdiction_record(case, action, basis, evidence, now):
    market = concrete(action['claim_scope']['jurisdiction'])
    if market not in references(case, 'markets') or (basis == 'dmca' and market != 'US'):
        raise ValueError('Basis and selected jurisdiction require separate review')
    records = case.get('jurisdiction_research')
    if not isinstance(records, list) or len(records) > MAX_RECORDS:
        raise ValueError('Record the applicable official rule for the selected jurisdiction')
    rows = [row for row in records if isinstance(row, dict) and row.get('jurisdiction') == market]
    if len(rows) != 1:
        raise ValueError('Expected one jurisdiction research record for this action')
    row = rows[0]
    targets = set(references(action, 'target_ids'))
    check_identity(case, row, 'jurisdiction research', targets)
    if row.get('status') != 'verified' or basis not in references(row, 'supported_routes'):
        raise ValueError('This basis lacks a recorded jurisdiction review')
    checked = timestamp(row.get('checked_at'), 'jurisdiction_research.checked_at')
    if checked > (now if now is not None else datetime.now(timezone.utc)):
        raise ValueError('Future-dated jurisdiction review')
    sources = row.get('official_sources')
    if not isinstance(sources, list) or not 1 <= len(sources) <= 100:
        raise ValueError('Record official sources for this jurisdiction')
    for source in sources:
        url = urlsplit(text(source, 'official source', 2048))
        if (url.scheme != 'https' or not url.hostname or url.username is not None or url.password is not None
                or '\\' in source or any(ch.isspace() for ch in source)):
            raise ValueError('Record credential-free official HTTPS references')
    for field in ('evidence_ids', 'basis_evidence_ids', 'counter_evidence_ids'):
        evidence_closure(case, evidence, references(row, field), targets)
    return row


def review_scope(case, action, rights, evidence, provider, now=None):
    """Shared by the provider checklist and the independent material resolver."""
    channel = action.get('channel_review', {})
    if not isinstance(channel, dict):
        raise ValueError('Expected a channel review object')
    profile = channel.get('profile_id')
    if 'profile_id' in channel and profile != PROFILE:
        raise ValueError('Unsupported channel profile; review the applicable channel separately')
    route = action.get('route')
    if route is None and 'route' not in action and profile == PROFILE:
        route = 'copyright_form'  # legacy checklist-only input, never an approval
    route = identifier(route, 'route').casefold().replace('-', '_')
    route_kind = route.removesuffix('_form')
    structured = 'claim_scope' in action
    if structured:
        scope = action['claim_scope']
        if not isinstance(scope, dict) or set(scope) != {'track', 'basis_type', 'jurisdiction'}:
            raise ValueError('Record a single track, basis_type and jurisdiction')
        basis = identifier(scope['basis_type'], 'basis_type')
        if basis not in RULES or scope['track'] != RULES[basis][0]:
            raise ValueError('Unknown or inconsistent claim track and basis')
        if 'right_ids' not in action:
            raise ValueError('An explicit action rights scope is required')
    else:
        # Legacy compatibility covers the existing copyright workflow only.
        # A generic route or new filing needs an explicit, separately reviewed basis.
        if route_kind != 'copyright' or case.get('jurisdiction_research', []) != []:
            raise ValueError('Separate the action and record its claim_scope')
        for market in references(case, 'markets'):
            concrete(market)
        basis = 'copyright'
    track, allowed_types = RULES[basis]
    if route not in NEUTRAL_ROUTES and route_kind not in {track, basis}:
        raise ValueError('Route and claim basis differ')
    if profile == PROFILE or 'work_mappings' in channel:
        if track != 'copyright':
            raise ValueError('Copyright profile and work mappings require a copyright action')
    check_remedy(action, basis, channel, provider)
    selected = review_right_scope(case, action, rights, allow_empty=track == 'policy')
    types = {identifier(rights[key].get('type'), 'right.type') for key in selected}
    if (types and (len(types) != 1 or not types <= allowed_types)) or (not types and allowed_types):
        raise ValueError('Separate the selected rights by type and complaint basis')
    if structured or 'legal_or_policy_basis' in action:
        check_basis_label(action.get('legal_or_policy_basis'), basis, types)
    research = jurisdiction_record(case, action, basis, evidence, now) if structured else None
    for key in selected:
        right = rights[key]
        if structured or 'territory' in right:
            area = right.get('territory')
            territories = [concrete(area)] if isinstance(area, str) else references(right, 'territory')
            if not territories or (structured and research['jurisdiction'] not in territories):
                raise ValueError('Selected right lacks recorded coverage in this jurisdiction')
            for territory in territories:
                concrete(territory)
            if not structured and case.get('markets') and not set(territories).intersection(case['markets']):
                raise ValueError('Legacy right territory conflicts with recorded markets')
    return selected, research

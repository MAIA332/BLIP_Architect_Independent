"""Read-only BLIP Builder reference analysis; no script or network execution.

Every report is intentionally content-free: client messages, HTTP bodies,
credentials, source code and contact identifiers are never returned.
"""
from __future__ import annotations
import hashlib
import json
import re
from collections import Counter
from typing import Any

from .builder import AnalysisError, validate_builder

MAX_REFERENCE_BYTES = 8_000_000
MAX_REFERENCE_STATES = 2000
MAX_ISSUES = 250
_VARIABLE = re.compile(r'^\{\{\s*[a-zA-Z_][a-zA-Z0-9_.@-]*\s*\}\}$')
_AUTH = re.compile(r'(?i)^(?:key|bearer|basic)\s+[A-Za-z0-9_+/=.-]{8,}$')
_INLINE_SECRET = re.compile(r'(?i)(?:authorization|x-api-key|api[-_]?key|access[-_]?token|secret|password)')
_UUID = re.compile(r'^[0-9a-f]{8}-[0-9a-f-]{20,}$', re.I)


def _is_variable(value: Any) -> bool:
    return isinstance(value, str) and _VARIABLE.fullmatch(value) is not None


def _add(issues: list[dict], code: str, state: str, severity: str) -> None:
    if len(issues) < MAX_ISSUES:
        # state IDs are structural identifiers, not arbitrary user text.
        safe = state if state in ('global-actions',) or _UUID.fullmatch(state) else state[:90]
        issues.append({'code': code, 'state': safe, 'severity': severity})


def _scan_action(action: dict, state_id: str, issues: list[dict], counts: Counter) -> None:
    kind = action.get('type', 'unknown')
    counts[kind if isinstance(kind, str) and len(kind) < 90 else 'unknown'] += 1
    settings = action.get('settings')
    if not isinstance(settings, dict):
        return
    if kind in ('ExecuteScript', 'ExecuteScriptV2'):
        source = settings.get('source', '')
        if not isinstance(source, str) or not re.search(r'function\s+run\s*\(', source):
            _add(issues, 'SCRIPT_ENTRYPOINT_UNVERIFIED', state_id, 'warning')
        # A known runtime bug: a stray identifier is still syntactically valid JS.
        if isinstance(source, str) and re.search(r'\)\s*\{\s*a\s*\n\s*[A-Za-z_$]', source):
            _add(issues, 'SCRIPT_SUSPICIOUS_STRAY_TOKEN', state_id, 'warning')
        if isinstance(source, str) and len(source) > 10_000:
            _add(issues, 'LARGE_SCRIPT_REQUIRES_SEPARATE_REVIEW', state_id, 'warning')
        if isinstance(source, str) and re.search(r'!\s*[\w.]+\s*&&\s*!\s*\w+\.\w+\.', source):
            _add(issues, 'SCRIPT_NULL_GUARD_AND_RISK', state_id, 'warning')
        if isinstance(source, str) and re.search(r'\b(?:startHour|endHour)\s*\*\s*60\s*\+\s*(?:startMin|endMin)\b', source):
            _add(issues, 'SCRIPT_TIME_STRING_COERCION_RISK', state_id, 'warning')
    if kind == 'TrackEvent':
        action_name=settings.get('action','')
        if isinstance(action_name,str) and re.search(r'\{\{\s*(?:contact\.identity|contact\.phoneNumber|contact\.name|phone|cleanedContact)',action_name,re.I):
            _add(issues, 'EVENT_TRACKING_PII_REVIEW', state_id, 'review')
    if kind == 'ProcessHttp':
        headers = settings.get('headers', {})
        if isinstance(headers, dict):
            for k, v in headers.items():
                if isinstance(k, str) and _INLINE_SECRET.search(k) and isinstance(v, str) and not ('{{' in v and '}}' in v):
                    _add(issues, 'INLINE_HTTP_CREDENTIAL', state_id, 'critical')
                    break
        method = settings.get('method', '')
        # BLIP commands transport is POST; its inner method=get is read-only.
        command_method = None
        uri = settings.get('uri','')
        body = settings.get('body', '')
        if isinstance(uri,str) and '.http.msging.net/commands' in uri and isinstance(body,str):
            try:
                obj=json.loads(body)
                if isinstance(obj,dict):command_method=obj.get('method')
            except (json.JSONDecodeError,ValueError):pass
        mutating = (method in ('POST', 'PUT', 'PATCH', 'DELETE') and command_method != 'get')
        if mutating:
            _add(issues, 'HTTP_MUTATION_NEEDS_EXPLICIT_APPROVAL', state_id, 'review')
    if kind in ('ForwardToDesk', 'ForwardToAgent', 'Redirect'):
        _add(issues, 'HANDOFF_REQUIRES_TENANT_CONFIGURATION', state_id, 'review')


def analyze_builder_reference(document: dict) -> dict:
    """Analyze full Builder exports with dynamic routes, global actions, and Desk.

    This is NOT a certification of Builder importability or executable behavior.
    A return value of valid=True means only that static references and shapes pass.
    """
    if not isinstance(document, dict):
        raise AnalysisError('BLIP_REFERENCE_NOT_OBJECT')
    raw = json.dumps(document, ensure_ascii=False, separators=(',', ':'))
    if len(raw.encode('utf-8')) > MAX_REFERENCE_BYTES:
        raise AnalysisError('BLIP_REFERENCE_SIZE_LIMIT')
    flow = document.get('flow', document)
    if not isinstance(flow, dict) or not flow or len(flow) > MAX_REFERENCE_STATES:
        raise AnalysisError('BLIP_REFERENCE_FLOW_INVALID')
    stats = Counter(); conditions = Counter(); content_types = Counter(); issues = []
    dynamic = 0; scripts = 0
    for state_id, state in flow.items():
        if not isinstance(state_id, str) or not isinstance(state, dict):
            raise AnalysisError('BLIP_REFERENCE_STATE_INVALID')
        for phase in ('$enteringCustomActions', '$leavingCustomActions', '$localCustomActions'):
            for a in state.get(phase, []) or []:
                if isinstance(a, dict):
                    _scan_action(a, state_id, issues, stats)
                    scripts += a.get('type') in ('ExecuteScript', 'ExecuteScriptV2')
        for item in state.get('$contentActions', []) or []:
            if isinstance(item, dict):
                a = item.get('action')
                if isinstance(a, dict):
                    _scan_action(a, state_id, issues, stats)
                    s = a.get('settings', {})
                    if isinstance(s, dict) and isinstance(s.get('type'), str):
                        content_types[s['type'][:100]] += 1
                elif isinstance(item.get('input'), dict):stats['UserInput'] += 1
        for out in state.get('$conditionOutputs', []) or []:
            if not isinstance(out, dict):continue
            target = out.get('stateId')
            if _is_variable(target):dynamic += 1
            for c in out.get('conditions', []) or []:
                if isinstance(c, dict):conditions[str(c.get('comparison', 'unknown'))[:80]] += 1
        fallback = state.get('$defaultOutput')
        if isinstance(fallback, dict) and _is_variable(fallback.get('stateId')):
            dynamic += 1
    globals_ = document.get('globalActions')
    global_total = 0
    if isinstance(globals_, dict):
        for phase in ('$enteringCustomActions', '$leavingCustomActions'):
            for a in globals_.get(phase, []) or []:
                if isinstance(a, dict):
                    _scan_action(a, 'global-actions', issues, stats)
                    global_total += 1
                    scripts += a.get('type') in ('ExecuteScript', 'ExecuteScriptV2')
    validation = validate_builder(document, max_states=MAX_REFERENCE_STATES)
    for err in validation.get('errors', []):
        _add(issues, str(err).split(':',1)[0], '', 'error')
    summary = Counter(x['severity'] for x in issues)
    return {
        'format': 'blip_builder_reference', 'schema_version': '1.1',
        'source_sha256': hashlib.sha256(raw.encode('utf-8')).hexdigest(),
        'states': len(flow), 'root': validation['root'], 'root_count_valid': 'ROOT_COUNT_NOT_ONE' not in validation['errors'],
        'static_valid': validation['valid'], 'static_error_count': len(validation['errors']),
        'dynamic_routes': dynamic, 'global_actions': global_total, 'scripts_reviewed_as_data': scripts,
        'action_types': dict(sorted(stats.items())), 'conditions': dict(sorted(conditions.items())),
        'content_types': dict(sorted(content_types.items())),
        'findings': issues, 'finding_totals': dict(summary),
        'limitations': [
            'No ExecuteScript/ExecuteScriptV2 JavaScript is executed or certified',
            'Dynamic destinations require runtime variables and cannot be statically resolved',
            'No ProcessHttp, ProcessCommand, Redirect, or Desk operations are executed',
            'Static validity does not establish acceptance by BLIP Builder or behavior in its tenant',
            'Raw content and credentials are not included in this report',
        ],
    }

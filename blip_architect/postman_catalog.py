"""Safe, deterministic inventory from a Postman collection, without secrets.

No request is sent and no raw HTTP headers, payloads or connection IDs are emitted.
"""
from __future__ import annotations
import hashlib
import json
import re
from collections import Counter

from .builder import AnalysisError

MAX_POSTMAN_BYTES = 8_000_000
MAX_OPERATIONS = 3000
_SENSITIVE = re.compile(r'(?i)(authorization|x-api-key|access[-_]?token|secret|password|private[-_]?key)')
_KEY = re.compile(r'(?i)^(key|bearer|basic)\s+[A-Za-z0-9_+=./-]{8,}$')
_UUID = re.compile(r'(?i)[0-9a-f]{8}-[0-9a-f-]{20,}')
_NUMERIC = re.compile(r'(?<!\w)\d{8,}(?!\w)')


def _safe_uri(uri):
    if not isinstance(uri, str) or not uri.startswith('/'):
        return None
    uri = uri.split('?',1)[0].split('#',1)[0]
    uri = _UUID.sub('{id}', uri)
    uri = _NUMERIC.sub('{id}', uri)
    # Refuse non-standard characters or unexpected path lengths; no queries or tenants.
    if len(uri) > 160 or re.search(r'[^A-Za-z0-9_\-./{}%]',uri):
        return None
    return uri


def _inline_credential(headers):
    if not isinstance(headers, list):return 0
    return sum(bool(isinstance(h,dict) and _SENSITIVE.search(str(h.get('key','')))
                    and isinstance(h.get('value'),str)
                    and h['value'].strip() and not h['value'].strip().startswith('{{'))
               for h in headers)


def catalog_postman(collection:dict)->dict:
    if not isinstance(collection, dict) or not isinstance(collection.get('item'), list):
        raise AnalysisError('POSTMAN_COLLECTION_INVALID')
    raw=json.dumps(collection,ensure_ascii=False,separators=(',',':'))
    if len(raw.encode('utf-8'))>MAX_POSTMAN_BYTES:
        raise AnalysisError('POSTMAN_COLLECTION_TOO_LARGE')
    inventory=[];groups=Counter();methods=Counter();effects=Counter();inline=0
    def walk(items,parents=(),depth=0):
        nonlocal inline
        if depth>12:raise AnalysisError('POSTMAN_GROUP_DEPTH_EXCEEDED')
        for item in items:
            if not isinstance(item,dict):raise AnalysisError('POSTMAN_ITEM_INVALID')
            group=item.get('name','unnamed')
            if isinstance(item.get('item'),list):walk(item['item'],parents+(group,),depth+1)
            req=item.get('request')
            if not isinstance(req,dict):continue
            if len(inventory)>=MAX_OPERATIONS:raise AnalysisError('POSTMAN_OPERATION_LIMIT')
            inline+=_inline_credential(req.get('header'))
            action=req.get('method','unknown')
            methods[str(action)[:12]]+=1
            body=req.get('body',{})
            command=None
            if isinstance(body,dict) and isinstance(body.get('raw'),str):
                try:
                    obj=json.loads(body['raw'])
                    if isinstance(obj,dict):command=obj
                except (json.JSONDecodeError,ValueError):pass
            cmdmethod=command.get('method') if command else None
            uri=_safe_uri(command.get('uri')) if command else None
            effect='read' if str(cmdmethod).lower()=='get' else 'write_review_required' if str(cmdmethod).lower() in ('set','delete','merge','post') else 'unknown_review_required'
            effects[effect]+=1
            cat='/'.join(str(x)[:60] for x in parents)
            groups[cat or 'root']+=1
            inventory.append({'index':len(inventory),'category':cat or 'root',
                'operation':str(group)[:90], 'transport_method':str(action)[:12],
                'command_method':str(cmdmethod)[:12] if cmdmethod else None,
                'command_path':uri, 'effect':effect, 'has_parseable_command':bool(command)})
    walk(collection['item'])
    # Only count inline credential references; never return their value or host.
    return {'format':'postman_catalog_safe','schema_version':'1.1',
            'source_sha256':hashlib.sha256(raw.encode('utf-8')).hexdigest(),
            'operations':len(inventory),'transport_methods':dict(methods),
            'groups':dict(sorted(groups.items())), 'effects':dict(effects),
            'inline_credential_fields':inline,
            'credential_action':'Rotate and revoke exposed values if still active; replace with per-client secret references' if inline else 'No literal auth header found in request headers',
            'requests':inventory,
            'limitations':['Commands are inventory only, never invoked','No bodies, headers, credential values, personal data, or tenant URLs are emitted',
                           'Review command permissions, variables, and current API docs before using each operation']}

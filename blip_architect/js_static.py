"""Optional, local JavaScript syntax checking, NEVER JavaScript execution.

node --check - parses stdin without running the script.  Not a BLIP ES5
compatibility certificate.  The adapter HTTP service never calls this module.
"""
from __future__ import annotations
import json
import shutil
import subprocess
from collections import Counter

from .builder import AnalysisError


def audit_js_syntax(document: dict, *, max_scripts: int = 400) -> dict:
    if shutil.which('node') is None:
        raise AnalysisError('BLIP_JS_NODE_NOT_AVAILABLE')
    flow=document.get('flow',document) if isinstance(document,dict) else None
    if not isinstance(flow,dict):raise AnalysisError('BLIP_JS_FLOW_INVALID')
    total=0;invalid=[];skipped=0
    entries=list(flow.items())
    global_actions=document.get('globalActions') if isinstance(document,dict) else None
    if isinstance(global_actions,dict):entries.append(('global-actions',global_actions))
    for state_id,state in entries:
        if not isinstance(state,dict):continue
        for field in ('$enteringCustomActions','$leavingCustomActions','$localCustomActions'):
            for index,action in enumerate(state.get(field,[]) or []):
                if not isinstance(action,dict) or action.get('type') not in ('ExecuteScript','ExecuteScriptV2'):continue
                total+=1
                if total>max_scripts:raise AnalysisError('BLIP_JS_SCRIPT_LIMIT')
                source=(action.get('settings') or {}).get('source')
                if not isinstance(source,str) or len(source)>100000:
                    skipped+=1;continue
                try:
                    result=subprocess.run(['node','--check','-'],input=source,encoding='utf-8',
                        stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=3,check=False)
                except subprocess.TimeoutExpired:
                    skipped+=1;continue
                if result.returncode:
                    invalid.append({'state':str(state_id)[:90],'phase':field,'action_index':index,'code':'JS_SYNTAX_CHECK_FAILED'})
    return {'checked':total-skipped,'invalid_count':len(invalid),'skipped_count':skipped,
      'failures':invalid, 'execution':'NEVER','source_returned':False,
      'warning':'Node syntax check only. BLIP ExecuteScript supports an ES5 subset and quotas; tenant testing remains mandatory.'}

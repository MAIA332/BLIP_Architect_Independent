"""Compile bounded lexical data only. Never run/copy an imported script."""
import re
import unicodedata
from .quality import actions
from .graph import digest

def plain(s):
    return ''.join(c for c in unicodedata.normalize('NFD',s.lower()) if not unicodedata.combining(c)).strip()

def vocabulary(human,examples):
    """Only a unique, bounded greeting expression covering the design examples."""
    choices=set()
    for state in human.values():
        for action in actions(state):
            if action.get("type")!="ExecuteScript":continue
            src=action.get('settings',{}).get('source','')
            if not isinstance(src,str) or len(src)>64000:continue
            for m in re.finditer(r'(?i)\b(?:smalltalk|greeting|saudacao)(?:regex)?\s*=\s*/\\b\(([^/\r\n]{3,480})\)\\b/i\s*;',src):
                expr=m[1]
                # Parse a finite grammar. Expand optional literal groups, avoid
                # interpolating user-provided regex into generated JS.
                if not re.fullmatch(r'[a-z ()?|+\[\]\\*]+',expr):continue
                terms=set()
                for term in re.split(r'\|(?![^()]*\))',expr):
                    term=term.replace(r'\s*',' ').replace('+','')
                    opt=re.search(r'\(([a-z ]+)\)\?',term)
                    if opt:
                        terms.add(term.replace(opt[0],''))
                        term=term.replace(opt[0],opt[1])
                    if re.fullmatch('[a-z ]{2,40}',term):terms.add(term)
                if terms and all(plain(t) in terms for t in examples):
                    choices.add(tuple(sorted(terms)))
    return list(next(iter(choices))) if len(choices)==1 else []

def external_settings(doc,proof):
    """Only generated deployment slots of HTTP actions may be deferred."""
    from .quality import variables
    deferred={}
    for sid,state in doc['flow'].items():
        for a in actions(state):
            if a.get('type')!='ProcessHttp':continue
            cfg=a.get('settings',{})
            for var in variables([cfg.get('uri'),cfg.get('headers')]):
                if re.fullmatch(r'resource\.(?:auth[a-f0-9]{10}\d+|(?:endpoint|origin)[a-f0-9]{10})',var):
                    deferred.setdefault(sid,[]).append(var)
    proof['deployment_inputs']={k:sorted(set(v)) for k,v in deferred.items()}

def triage(audits, proofs):
    """Identify the first failing execution points, keeping the entire audit."""
    result={}
    for audit, proof in zip(audits, proofs):
        for t in audit['journeys']:
            if t['reason'] in ('terminal','abandoned','handoff'):continue
            node=proof['origin'].get(t['last'],audit['entry'])
            key=(node,t['reason'])
            if key not in result:
                reasons=list(dict.fromkeys(e['reason'] for e in audit['issues']
                    if e['node']==node and not e['reason'].startswith('Execução interrompida')))
                result[key]=dict(node=node,error=t['reason'],occurrences=0,
                    evidence=reasons[:3],path=t['nodes'][-5:])
            result[key]['occurrences']+=1
    return sorted(result.values(),key=lambda x:(-x['occurrences'],x['node']))

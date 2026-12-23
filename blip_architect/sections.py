"""Independent, bounded conformance tests for closed lanes in large diagrams."""
from collections import defaultdict
import hashlib
import json
import re

from .builder import AnalysisError
from .figma_generate import generate_from_figma

TITLE = re.compile(r'(?i)^(?:t[ií]tulo|title|start|in[ií]cio)\b')
END = re.compile(r'(?i)^(?:fim(?: de fluxo)?|end(?: of flow)?|terminal)$')
MESSAGE = re.compile(r'(?i)^(?:message|mensagem|send message|texto)\b')


def classify(node):
    name=node.get('name','').strip()
    if TITLE.match(name):
        return 'heading'
    if END.fullmatch(name) and not node.get('characters'):
        return 'end'
    if MESSAGE.match(name) and node.get('characters','').strip():
        return 'message'
    if re.match(r'(?i)^(?:cabeçalho|header)\b',name):
        return 'header'
    return 'other'


def lanes(group, found, arrows):
    """Require total coverage of the local container, with no competing endpoints."""
    children=found[group].get('children',[])
    if len(children)>256:
        return []
    boxes={n['id']:n['box'] for n in children if n['id'] not in arrows
           and classify(n)!='header' and n.get('box')}
    if len(boxes)+len(arrows)+sum(classify(n)=='header' for n in children)!=len(children):
        return []
    roles={k:classify(found[k]) for k in boxes}
    if 'other' in roles.values() or 'end' not in roles.values():
        return []
    links={}
    incoming={}
    def link(a,b,via):
        if not a or not b or a==b or a in links or b in incoming:
            return False
        links[a]=(b,via)
        incoming[b]=a
        return True
    for via,r in arrows.items():
        pts=found[via].get('vectorEnds',[])
        if len(pts)!=2 or 'head' not in r:
            return []
        src,dst=pts[1-r['head']],pts[r['head']]
        if src[3]>-.95 or dst[3]<.95 or dst[1]<=src[1]:
            return []
        def contact(p,up):
            matches=[]
            for k,(x,y,w,h) in boxes.items():
                gap=p[1]-y-h if up else y-p[1]
                if x<=p[0]<=x+w and (-28 if roles[k]=='heading' else -12)<=gap<=(min(64,h*0.4) if roles[k]=='heading' else 24):
                    matches.append(k)
            return matches[0] if len(matches)==1 else None
        if not link(contact(src,True),contact(dst,False),via):
            return []
    # Permit tightly stacked, aligned message bubbles with no intervening edge.
    for k,(x,y,w,h) in boxes.items():
        if k in links or roles[k]!='message':
            continue
        near=[j for j,(u,v,b,_) in boxes.items() if j!=k and roles[j]=='message'
              and abs(u-x)<=4 and abs(w-b)<=8 and 0<=v-y-h<=18]
        if len(near)!=1 or not link(k,near[0],'stack'):
            return []
    result=[]
    seen=set()
    for start in sorted(k for k in boxes if roles[k]=='heading'):
        if start in incoming:
            return []
        path=[start]
        evidence=[]
        while path[-1] in links:
            nxt,via=links[path[-1]]
            if nxt in path or nxt in seen or len(path)>58:
                return []
            path.append(nxt)
            evidence.append(via)
        if len(path)<3 or roles[path[-1]]!='end' or any(roles[x]!='message' for x in path[1:-1]):
            return []
        seen.update(path)
        result.append(dict(section=group,entry=start,end=path[-1],messages=path[1:-1],via=evidence))
    return result if seen==set(boxes) else []


def compile_lane(doc, route):
    from .design_pipeline import slug
    from .portable import validate_layout
    from .journeys import journey
    ids=route['messages']
    expected=[slug(k) for k in ids]
    states=[]
    for i,key in enumerate(ids):
        state=dict(id=expected[i],figma_node_id=key,text_node_ids=[key],input=False)
        if i+1<len(ids):
            state['fallback']=expected[i+1]
        else:
            state['terminal']=True
        states.append(state)
    mapping=dict(bots=[dict(id='main',role='main',start=expected[0],states=states)])
    flow=generate_from_figma(doc,mapping)['generated']['flows']['main']
    output={'flow':flow}
    validation=validate_layout(output)
    simulation=journey(output,dict(expected_path=expected,expected_reason='terminal',inputs=[]))
    if not validation['ok'] or not simulation['ok']:
        raise AnalysisError('SECTION_CONFORMANCE_FAILED')
    return output,dict(route,states=len(flow),validated=True,trace=simulation['trace'],
        reason=simulation['reason'],sha256=hashlib.sha256(json.dumps(output,sort_keys=True,
        separators=(',',':'),ensure_ascii=False).encode()).hexdigest())


def examine(doc,found,parents,spatial,execute):
    by_group=defaultdict(dict)
    for r in spatial:
        by_group[parents[r['via']]][r['via']]=r
    routes=[]
    for group,arrows in by_group.items():
        if not group or not all(r['status'] in ('inferred','review','segment') for r in arrows.values()):
            continue
        if any(parents.get(e.get(k))==group for e in doc['graph']['edges'] for k in ('source','target')):
            continue
        for lane in lanes(group,found,arrows):
            record=dict(lane,parent=parents[group])
            if execute and len(routes)<64:
                try:
                    _,record=compile_lane(doc,record)
                except AnalysisError as exc:
                    record.update(error=str(exc)[:100])
            routes.append(record)
    return routes


def scope_snapshot(doc, uid):
    """Restrict diagnostics to one subtree. Never turn a subset into a full delivery."""
    from .design_pipeline import nodes
    found,parents,*_=nodes(doc['document'])
    if not isinstance(uid,str) or uid not in found or not found[uid].get('children'):
        raise AnalysisError('DESIGN_SCOPE_INVALID')
    selected=set()
    for key in found:
        if key==uid or parents[key] in selected:
            selected.add(key)
    graph={'edges':[], 'ambiguous':[]}
    for bucket in graph:
        for e in doc['graph'][bucket]:
            if any(e.get(k) in selected for k in ('source','target','via')):
                graph[bucket].append(e)
    return dict(doc,document=dict(id='scope-root',type='DOCUMENT',children=[found[uid]]),
                graph=graph,parts=[p for p in doc.get('parts',[]) if p.get('id') in selected])

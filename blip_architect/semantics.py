"""Evidence-based diagram topology for offline review. No tenant-specific vocabulary."""
import re
import unicodedata
from collections import defaultdict,Counter
from .builder import AnalysisError


def norm(s):
    clean=unicodedata.normalize('NFKD',' '.join(s.casefold().split())).encode('ascii','ignore').decode()
    return ' '.join(re.findall('[a-z0-9]+',re.sub(r'^\s*\d+(?:\.\d+)+\s*','',clean)))


def role(n):
    name=norm(n.get('name',''))
    text=norm(n.get('characters',''))
    if n.get('vectorEnds') or re.match(r'^(setas?|arrows?|connector)\b',name): return 'wire'
    if name in ('varal','bus','branch bar'): return 'bus'
    if name.startswith(('inicio','start','conector inicio')) and text in ('inicio','start'): return 'start'
    if name in ('fim de fluxo','end of flow','terminal','fim','end'): return 'end'
    if name.startswith(('titulo','subtitulo','title','heading')): return 'anchor'
    if name.startswith(('redirect','redirecionar','retorno')): return 'redirect'
    if name.startswith(('decisao','tomada de decisao','decision')): return 'decision'
    if name.startswith(('transbordo','handoff','queue')): return 'desk'
    if name.startswith(('tag chamada api','http request','api call')): return 'api'
    if name.startswith(('agente ia','cascata de ia','uso de ia','ai agent')): return 'agent'
    if name.startswith(('abertura de ticket','encerra ticket','timer','coleta','menu','template')):
        return 'action'
    if name.startswith(('message','mensagem','master message','send message','input')):
        return 'message' if n.get('characters','').strip() else 'input'
    return 'reference'


def model(found,parents,graph):
    roles={k:role(n) for k,n in found.items()}
    groups=defaultdict(list)
    for k,parent in parents.items():
        if parent:groups[parent].append(k)
    def text(k):
        return found[k].get('characters','').strip()
    def label(k):
        return norm(text(k))
    def box(k):
        return found[k].get('box')
    def center(k):
        x,y,w,h=box(k)
        return x+w/2,y+h/2
    def names(k):
        return found[k].get('textRuns',[])
    def ports(k):
        return sorted([(v['axis'],v['text'].strip()) for v in names(k)
             if norm(v['name']) in ('positiva','negativa','positive','negative','option','opcao')],key=lambda v:v[0])
    arcs=defaultdict(list)
    uncertain={}
    bindings={}
    aliases={}
    refs={}
    anchors=defaultdict(list)

    starts=[]
    for k in found:
        parent=parents.get(k)
        if parent and (roles[parent]=='documentation' or norm(found[parent].get('name','')).startswith(('guia de navegacao','navigation guide'))):
            roles[k]='documentation'
    for parent,keys in groups.items():
        if any(norm(found[k].get('name','')).startswith('guia de navegacao') for k in keys) or norm(found[parent].get('name','')).startswith(('guia de navegacao','navigation guide')):
            for k in keys:roles[k]='documentation'
        if any(norm(found[k].get('name','')).startswith(('api descritivo','api description')) for k in keys):
            for k in keys:roles[k]='documentation'
        for k in keys:
            if roles[k] in ('anchor','agent','action') and label(k):
                anchors[label(k)].append(k)
            if roles[k]=='start': starts.append(k)
    def add(src,dst,why,condition=None):
        if src==dst or not dst:return
        if not any(a['to']==dst and a.get('case')==condition for a in arcs[src]):
            arcs[src].append({'to':dst,'basis':why,**({'case':condition} if condition else {})})
    for e in graph['edges']:
        if e.get('source') in found and e.get('target') in found:
            add(e['source'],e['target'],e['via'],e.get('label') or None)
    budget=5000000
    for parent,keys in groups.items():
        candidates=[k for k in keys if roles[k] not in ('reference','documentation') and box(k)]
        budget-=len(candidates)**2*4
        if budget<0:raise AnalysisError('SEMANTIC_SEARCH_LIMIT')
        if not candidates:continue
        if not any(roles[k] in ('message','decision','start','api','desk','agent','end') for k in candidates):
            continue
        # Merge contiguous horizontal distribution bars only when they share a row.
        bars=sorted((k for k in candidates if roles[k]=='bus'),key=lambda k:box(k)[0])
        for b in bars:
            x,y,w,h=box(b)
            left=[j for j in bars if 0<x-box(j)[0] and abs(box(j)[1]-y)<=4
                  and abs(box(j)[0]+box(j)[2]-x)<=14]
            if len(left)==1:
                aliases[b]=aliases.get(left[0],left[0])
        candidates=[k for k in candidates if k not in aliases]
        def below(k,x,y,reach=145,slack=30):
            ranked=[]
            for j in candidates:
                if j==k:continue
                a,b,w,h=box(j)
                if roles[j]=='bus':
                    w=max([w]+[box(i)[0]+box(i)[2]-a for i in bars if aliases.get(i)==j])
                gap=b-y
                if gap < -min(27,h*.35) or gap>reach or b+h/2<=center(k)[1]:continue
                side=max(0,a-x,x-a-w)
                if side>slack:continue
                penalty=min(42,abs(center(j)[0]-x)*.15) if roles[j] not in ('bus','decision','wire') else 0
                ranked.append((abs(gap)+side*2+penalty,j))
            ranked.sort()
            if not ranked or (len(ranked)>1 and ranked[1][0]-ranked[0][0]<8):
                return None
            return ranked[0][1]
        for k in candidates:
            kind=roles[k]
            x,y,w,h=box(k)
            cx,cy=center(k)
            if kind=='desk':
                queue=re.sub(r'(?i)^\s*(fila|queue)\b[\s:-]*','',text(k)).strip()
                if queue:bindings[k]={'queue':queue}
                else:uncertain[k]='QUEUE_UNNAMED'
                continue
            if kind=='api':
                spec=re.search(r'\b(GET|POST|PATCH|PUT|DELETE|HEAD)\s+(/[^\s?#]+)',text(k))
                if spec:bindings[k]=dict(method=spec[1],path=spec[2])
                else:uncertain[k]='API_UNDEFINED'
            if kind=='redirect':
                target=re.sub(r'^(?:ir para fluxo|voltar para fluxo|redirecionar para|go to|return to) ','',label(k))
                matches=anchors.get(target,[])
                if not matches and len(target.split())>=3:
                    def words(t):
                        return [w for w in t.split() if w not in {'de','do','da','of','the'}]
                    matches=[j for alias,ids in anchors.items() if words(target)==words(alias) for j in ids]
                if not matches:
                    matches=[j for alias,ids in anchors.items() if target==norm(found[parents[ids[0]]].get('name',''))+' '+alias for j in ids]
                if not matches and len(target.split())>=2:
                    # A section prefix may qualify a heading, but never select by proximity alone.
                    matches=[j for alias,ids in anchors.items() if len(alias.split())>=2 and target.endswith(' '+alias) for j in ids]
                if not matches and len(target.split())>=2:
                    matches=[j for alias,ids in anchors.items() for j in ids
                             if target==alias or target.startswith(norm(found[parents[j]].get('name',''))+' ')
                             and alias.startswith(target[len(norm(found[parents[j]].get('name','')))+1:])]
                if len(matches)==1:
                    add(k,matches[0],'named_redirect')
                elif re.search(r'\b(voltar|return)\b',label(k)) and re.search(r'\b(anterior|previous|estava)\b',target):
                    bindings[k]={'return':'previous'}
                else:uncertain[k]='REDIRECT_TARGET_REQUIRED'
                continue
            if kind=='end' or arcs.get(k):continue
            if kind=='decision':
                opts=ports(k)
                if not opts or any(not v for _,v in opts) or len({v for _,v in opts})!=len(opts):
                    uncertain[k]='DECISION_PORTS_REQUIRED'
                    continue
                for axis,value in opts:
                    j=below(k,x+w*(axis if .3<axis<.7 else float(axis>=.7)),y+h,360,42)
                    if j:add(k,j,'decision_port',value)
                # Separate branches can converge on distinct physical tails of one connector.
                joined={}
                for edge in arcs[k]:
                    dst=edge['to']
                    if sum(a['to']==dst for a in arcs[k])<2:continue
                    axis=next(ax for ax,value in opts if value==edge['case'])
                    tails=[p for p in found[dst].get('vectorEnds',[]) if p[4]=='NONE' and
                           abs(p[0]-(x+w*(axis if .3<axis<.7 else float(axis>=.7))))<=42]
                    if len(tails)==1:
                        joined[dst,tuple(tails[0][:2])]=edge
                        edge['basis']='converging_port'
                if len(arcs[k])!=len(opts) or len(joined)+sum(
                        sum(t['to']==e['to'] for t in arcs[k])==1 for e in arcs[k])!=len(opts):
                    uncertain[k]='DECISION_TARGET_REQUIRED'
                continue
            if kind=='bus':
                w=max([w]+[box(i)[0]+box(i)[2]-x for i in bars if aliases.get(i)==k])
                stickers=[]
                for other in keys:
                    if not box(other) or roles[other]!='reference':continue
                    u,v=center(other)
                    if (x-50<=u<=x+w+50 and 0<=box(other)[1]-y<=65 and
                        re.fullmatch(r'[1-5]\d{2}\s+[A-Za-z0-9_-]+',text(other))):
                        stickers.append(other)
                if len(stickers)>=2:
                    for other in stickers:
                        j=below(k,center(other)[0],box(other)[1]+box(other)[3],240,46)
                        if j:add(k,j,'status_label',text(other))
                    if len(arcs[k])!=len(stickers):uncertain[k]='STATUS_TARGET_REQUIRED'
                    continue
                for j in candidates:
                    if roles[j] not in ('message','input','anchor','redirect','wire','decision','agent','action','end','desk'):continue
                    u,v=center(j)
                    if x-34<=u<=x+w+34 and y+h-10<=box(j)[1]<=y+h+95 and below(k,u,y+h,95,12)==j:
                        add(k,j,'bus_port',text(j) if roles[j] in ('message','anchor','desk') and text(j) and len(text(j))<=120 else None)
                for edge in arcs[k]:
                    if roles[edge['to']]=='input':
                        fields={norm(t['name']) for t in names(edge['to'])}
                        if 'duration' in fields:edge['case']='[timed media]'
                        if 'fex file title' in fields:edge['case']='[document]'
                    if not edge.get('case') and roles[edge['to']]=='input' and sum(roles[z['to']]=='input' for z in arcs[k])==1:
                        edge['case']='[free text]'
                if len(arcs[k])<2 or any(not e.get('case') for e in arcs[k]):uncertain[k]='BUS_CONDITION_REQUIRED'
                continue
            if kind=='wire':
                pts=found[k].get('vectorEnds',[])
                from .spatial import HEADS
                heads=[p for p in pts if p[4] in HEADS]
                if len(heads)==1:
                    joins=[j for j in candidates if j!=k and roles[j]=='wire' and any(
                        p[4]=='NONE' and (p[0]-heads[0][0])**2+(p[1]-heads[0][1])**2<=14**2
                        for p in found[j].get('vectorEnds',[]))]
                    if len(joins)==1:
                        add(k,joins[0],'joined_endpoints')
                        continue
                if len(heads)==1 and abs(heads[0][2])>.94:
                    for pt in pts:
                        sign=1 if pt is heads[0] else -1
                        hits=[]
                        for j in candidates:
                            if j==k:continue
                            l,t,a,b=box(j)
                            if t-6<=pt[1]<=t+b+6 and -7<=(l-pt[0] if sign*heads[0][2]>0 else pt[0]-l-a)<=60:
                                hits.append(j)
                        if len(hits)==1:
                            if sign==1:add(k,hits[0],'horizontal_head')
                            elif not arcs.get(hits[0]):add(hits[0],k,'horizontal_tail')
                    if not arcs.get(k):uncertain[k]='DIRECTION_REVIEW'
                    continue
                if len(heads)!=1 or heads[0][3]<.94:
                    uncertain[k]='DIRECTION_REVIEW'
                    continue
                cx,y=heads[0][:2]
                h=0
            j=below(k,cx,y+h,235 if kind in ('wire','message') else 145)
            if not j and kind in ('wire','anchor'):
                # Cross commentary only when a single column continues behind it.
                through=[i for i in candidates if i!=k and 145<box(i)[1]-y-h<=550 and
                         box(i)[0]<=cx<=box(i)[0]+box(i)[2] and roles[i] in ('message','decision','agent')]
                if len(through)==1 and any(box(i) and roles[i]=='reference' and y+h<=box(i)[1]<box(through[0])[1]
                         and box(i)[0]<=cx<=box(i)[0]+box(i)[2] for i in keys):
                    add(k,through[0],'across_note')
                    continue
            if not j and kind in ('agent','message','anchor'):
                aligned=[i for i in candidates if i!=k and 145<box(i)[1]-y-h<=450 and
                         abs(cx-center(i)[0])<=24 and roles[i] in ('wire','redirect','decision','end')]
                if aligned:
                    j=min(aligned,key=lambda i:box(i)[1])
                    add(k,j,'long_alignment')
                    continue
            if j:add(k,j,'arrow_head' if kind=='wire' else 'aligned_successor')
            else:uncertain.setdefault(k,'SUCCESSOR_REQUIRED')
    # A short reference can inherit a single qualified destination inside the same scope.
    qualified=defaultdict(set)
    for k,row in arcs.items():
        if roles[k]=='redirect' and len(row)==1 and row[0]['basis']=='named_redirect':
            tokens=label(k).split()
            for count in range(4,min(len(tokens),17)):
                qualified[parents[k],' '.join(tokens[:count])].add(row[0]['to'])
    for k in list(uncertain):
        if uncertain[k]=='REDIRECT_TARGET_REQUIRED' and len(label(k).split())>=5:
            targets=qualified.get((parents[k],label(k)),set())
            if len(targets)==1:
                add(k,next(iter(targets)),'qualified_reference')
                del uncertain[k]
                continue
        if uncertain[k]=='SUCCESSOR_REQUIRED' and arcs.get(k):
            del uncertain[k]
            continue
        if roles[k]=='message' and label(k):
            same={e['to'] for j,row in arcs.items() if roles[j]=='message' and parents[j]==parents[k]
                  and label(j)==label(k) and len(row)==1 for e in row}
            if len(same)==1 and k not in same:
                refs[k]=next(iter(same))
    incoming=defaultdict(list)
    for src,row in arcs.items():
        for link in row:incoming[link['to']].append(src)
    for k,problem in list(uncertain.items()):
        if problem!='REDIRECT_TARGET_REQUIRED':continue
        # Error feedback followed by a return to the same validated collection field.
        # Do not cross a join or an integration boundary.
        trail=[]
        pos=k
        for _ in range(8):
            if len(incoming[pos])!=1:break
            pos=incoming[pos][0]
            if pos in trail or roles[pos] not in ('message','wire','input','decision'):break
            trail.append(pos)
            if len(trail)>1 and roles[pos]=='message':break
        if [roles[j] for j in trail if roles[j]!='wire']!=['message','decision','decision','input','message']:
            continue
        error=label(trail[0])
        checks=' '.join(label(j) for j in trail if roles[j]=='decision')
        if not re.search(r'\b(tentativa|tentativas|erro|retry|attempt)\b',checks) or not re.search(r'\b(formato|format)\b',checks):
            continue
        if not re.search(r'\b(novamente|tente|exemplo|again|retry)\b',error):continue
        if label(k):
            request=re.fullmatch(r'(?:voltar para fluxo coleta|return to input) (.+)',label(k))
            if not request or request[1] not in error.split():continue
        elif not any(norm(t['name'])=='ir para' for t in names(k)):continue
        add(k,trail[-1],'validation_retry')
        del uncertain[k]
    used={arc['to'] for row in arcs.values() for arc in row}
    for k,v in roles.items():
        if v=='wire' and k not in used:
            duplicates=[j for j in used if roles[j]=='wire' and parents[j]==parents[k] and arcs.get(k)
                        and arcs.get(j)==arcs[k] and abs(center(k)[0]-center(j)[0])<=4
                        and abs(box(k)[1]+box(k)[3]-box(j)[1]-box(j)[3])<=4]
            if len(duplicates)==1:aliases[k]=duplicates[0]
            else:uncertain.setdefault(k,'WIRE_ORIGIN_REQUIRED')
    notes=[k for k,v in roles.items() if v=='reference' and norm(found[k].get('name','')).startswith(
        ('prompt','alteracao','relatorio','comportamento','descricao','regra de negocio','texto variavel','tag observacao','observacao','note','comment'))]
    notes.extend(k for k,v in roles.items() if v=='reference' and k not in notes and
        any(norm(t.get('name','')) in ('observacao','note') for t in names(k)))
    return dict(notes=notes,suggestions=refs,aliases=aliases,roles=roles,arcs=dict(arcs),bindings=bindings,starts=starts,pending=uncertain)


def analyze(found,parents,graph,decisions=None):
    """Apply explicit, source-bound adjudications only to an offline simulation."""
    m=model(found,parents,graph)
    roles,arcs,pending=m['roles'],m['arcs'],m['pending']
    if decisions is not None and not isinstance(decisions,dict):raise AnalysisError('SEMANTIC_DECISIONS_INVALID')
    for k,links in (decisions or {}).items():
        if k not in roles or roles[k] in ('reference','documentation','end') or not isinstance(links,list) or not 1<=len(links)<=30:
            raise AnalysisError('SEMANTIC_DECISION_INVALID')
        changes=[]
        for link in links:
            if not isinstance(link,dict) or k==link.get('to') or not isinstance(link.get('to'),str) or roles.get(link['to'],'reference') in ('reference','documentation'):
                raise AnalysisError('SEMANTIC_TARGET_INVALID')
            case=link.get('case','')
            if not isinstance(case,str) or len(case)>240 or (len(links)>1 and not case.strip()):
                raise AnalysisError('SEMANTIC_CASE_INVALID')
            changes.append(dict(to=link['to'],case=case,basis='operator'))
        if len({x['case'] for x in changes})!=len(changes):
            raise AnalysisError('SEMANTIC_DUPLICATE_CASE')
        arcs[k]=changes
        pending.pop(k,None)
    # Recheck wire origins after replacing any reviewed branches.
    if decisions:
        targets={e['to'] for row in arcs.values() for e in row}
        for k,v in roles.items():
            if v!='wire' or k in m['aliases']:continue
            if k not in targets:pending.setdefault(k,'WIRE_ORIGIN_REQUIRED')
            elif pending.get(k)=='WIRE_ORIGIN_REQUIRED':pending.pop(k)
    if not m['starts']:pending['root']='ENTRY_REQUIRED'
    for k,links in arcs.items():
        if len(links)>1 and (len(set(e.get('case') for e in links))!=len(links) or any(not e.get('case') for e in links)):
            pending.setdefault(k,'BRANCH_LABEL_REQUIRED')
    return m


def exercise(found,m):
    """Build a non-deployable test graph with explicit context fixtures, no external actions."""
    from .builder import compile_solution
    from .design_pipeline import slug
    from .portable import validate_layout
    from .journeys import journey
    from collections import deque
    results=[]
    roles,arcs=m['roles'],m['arcs']
    if len(m['starts'])>12:raise AnalysisError('SEMANTIC_ENTRY_LIMIT')
    total=0
    for root in m['starts']:
        paths={root:[]}
        todo=deque([root])
        while todo:
            k=todo.popleft()
            for e in arcs.get(k,[]):
                if e['to'] not in paths:
                    total+=1
                    if total>1500 or len(paths[k])>=200:raise AnalysisError('SEMANTIC_GRAPH_LIMIT')
                    paths[e['to']]=paths[k]+[(k,e)]
                    todo.append(e['to'])
        states=[]
        exits={}
        def variable(k):
            return 'fixture'+slug(k)[2:]
        for k in paths:
            links=arcs.get(k,[])
            title=roles[k]+' '+k
            state=dict(id=slug(k),title=title,input=False,messages=[],transitions=[],actions=m.get('actions',{}).get(k,[]))
            if roles[k]=='message':
                body=[s['text'] for s in found[k].get('textRuns',[]) if s['explicit'] and
                      norm(s['name']) not in ('time','horario') and 'button' not in norm(s['name'])]
                state['messages']=body or [found[k]['characters']]
            if not links:
                state['terminal']=True
                binding=m.get('bindings',{}).get(k,{})
                if k not in m['pending']:
                    if roles[k]=='end':
                        exits[slug(k)]='end'
                    elif roles[k]=='desk' and binding.get('queue'):
                        exits[slug(k)]='handoff'
                        state['actions']=[dict(type='MergeContact',settings=dict(extras={'Team':binding['queue']})),dict(type='ForwardToAgent',settings={})]
                    elif roles[k]=='redirect' and binding.get('return')=='previous':
                        exits[slug(k)]='return_context'
                if roles[k]!='end':state['title']='QA CHECKPOINT '+title
            elif len(links)==1 and not links[0].get('case'):
                state['fallback']=slug(links[0]['to'])
            else:
                for index,e in enumerate(links):
                    # Unlabeled branches are never assigned customer inputs or predicates.
                    literal=e.get('case') or ''
                    if not literal or '{{' in literal or len(literal)>240 or sum(v.get('case')==literal for v in links)>1:
                        literal='QA_SLOT_'+str(index)
                    state['transitions'].append(dict(to=slug(e['to']),conditions=[
                        dict(source='context',variable=variable(k),comparison='equals',values=[literal])]))
            states.append(state)
        if len(states)<2:continue
        bot=dict(id='review',role='main',start=slug(root),states=states)
        output=dict(flow=compile_solution(dict(schema_version='1.0',bots=[bot]))['flows']['review'])
        by_id={st['id']:st for st in states}
        def case_for(steps,start,stop=None):
            ctx={}
            for k,e in steps:
                row=by_id[slug(k)]['transitions']
                if row:ctx[variable(k)]=row[arcs[k].index(e)]['conditions'][0]['values'][0]
            expected=[slug(start)]+[slug(e['to']) for k,e in steps]
            mocks={}
            for sid in expected:
                for i,a in enumerate(by_id[sid].get('actions',[])):
                    if a['type']=='ProcessHttp':mocks[f'{sid}:enter:{i}']=dict(status=200,body={})
                    elif a['type']=='ExecuteScript':mocks[f'{sid}:enter:{i}']=dict(value='success' if a['settings']['outputVariable'].startswith('outcome') else '{}')
            return dict(start=slug(start),expected_path=expected,context=ctx,mocks=mocks,
                expected_reason='checkpoint' if stop else 'terminal',stop_at=slug(stop) if stop else None)
        tests=[]
        for k,steps in paths.items():
            if roles[k]=='end' and not arcs.get(k) and len(steps)<60:
                tests.append(dict(kind='entry_to_end',case=case_for(steps,root),
                                  pending=[src for src,_ in steps if src in m['pending']]))
            for e in arcs.get(k,[]):
                tests.append(dict(kind='edge',case=case_for([(k,e)],k,e['to'])))
        for sid,kind in exits.items():
            case=dict(start=sid,expected_path=[sid],expected_reason='terminal')
            if kind=='handoff':case['expected_reason']='handoff_pending'
            if kind=='return_context':
                # The return destination belongs to the caller. Exercise both
                # conditions in the QA harness without emitting a production edge.
                for stack in ([],[slug(root)]):
                    dest=stack[-1] if stack else None
                    if dest and dest not in output['flow']:raise AnalysisError('RETURN_TARGET_INVALID')
                    tests.append(dict(kind='resume_session' if dest else 'missing_session',case=dict(case,session_return=dest,expected_reason='return_to_caller' if dest else 'context_required')))
                continue
            tests.append(dict(kind='exit_'+kind,case=case))
        if len(tests)>2000:raise AnalysisError('SEMANTIC_TEST_LIMIT')
        for test in tests:
            response=journey(output,test['case'])
            test['passed']=response['ok']
            if not response['ok']:raise AnalysisError('SEMANTIC_JOURNEY_FAILED')
        validation=validate_layout(output,tested_exits=exits)
        validation['tested_exits']=exits
        if not validation['ok']:raise AnalysisError('SEMANTIC_VALIDATION_FAILED')
        results.append(dict(root=root,document=output,validation=validation,tests=tests))
    return results


def reconcile(m,issues):
    """Classify each geometric alert, preserving original evidence and all open questions."""
    rows=[]
    incoming=defaultdict(list)
    for src,links in m['arcs'].items():
        for e in links:incoming[e['to']].append(src)
    for item in issues:
        k,reason=item['node'],item['reason']
        kind=m['roles'].get(k)
        links=m['arcs'].get(k,[])
        status='review'
        basis=m['pending'].get(k,'UNRESOLVED')
        if kind=='api' and (reason.startswith('API_') or reason=='BIND_HTTPS_RESOURCE'):
            basis='VERIFY_API_BINDING'
        elif reason=='START_REQUIRED' and m['starts']:
            status,basis='inferred','separate_entries'
        elif kind=='documentation':
            status,basis='context','documentation'
        elif kind=='reference' and k in m.get('notes',[]):
            status,basis='context','annotation'
        elif k not in m['pending']:
            if reason=='DESK_TEAM_REQUIRED' and kind in ('message','agent'):
                if len(links)==1 and 'queue' in m['bindings'].get(links[0]['to'],{}):
                    status,basis='inferred','downstream_queue'
                else:
                    status,basis='review','CHECK_HANDOFF_INTENT'
            elif reason=='API_MISSING_OR_AMBIGUOUS' and kind=='api':
                basis='VERIFY_API_BINDING'
            elif kind=='desk':
                basis='VERIFY_QUEUE_BINDING'
            elif reason=='CONDITION_REQUIRED':
                src=incoming[k]
                if len(src)==1 and len(links)==1 and src[0] not in m['pending']:
                    status,basis='inferred','labeled_branch' if len(m['arcs'][src[0]])>1 else 'single_successor'
            elif k in m['aliases']:
                status,basis='inferred','shared_connector'
            elif links and reason in ('TERMINAL_OR_EXIT_REQUIRED','AMBIGUOUS_DIRECTION'):
                status,basis='inferred',links[0]['basis']
            elif m['bindings'].get(k,{}).get('return'):
                basis='VERIFY_RETURN_CONTEXT'
        rows.append(dict(item,role=kind,status=status,basis=basis))
    return rows


def diagnose(sub,args,subset):
    from .design_pipeline import nodes
    found,parents,*_=nodes(sub['document'])
    m=analyze(found,parents,sub['graph'],args.get('semantic_links'))
    trials=exercise(found,m) if args['pipeline']=='build' else []
    audit=reconcile(m,subset['artifact_map']['issues'])
    summary=dict(unresolved=[dict(node=k,reason=v) for k,v in list(m['pending'].items())[:30]],entries=m['starts'],pending=dict(Counter(m['pending'].values())),
        review=dict(Counter(t['status'] for t in audit)),bindings=dict(Counter(
            next(iter(b)) for b in m['bindings'].values())),qa=[])
    for trial in trials:
        v=trial['validation']
        summary['qa'].append(dict(root=trial['root'],states=v['state_count'],warnings=v['warning_count'],
             sha256=v['audit']['source_sha256'],passed=dict(Counter(t['kind'] for t in trial['tests'] if t['passed']))))
    summary['review_reasons']=dict(Counter(row['basis'] for row in audit if row['status']=='review'))
    summary['diagnostic_only']=True
    summary['delivery_ready']=False
    subset['artifact_map'].update(semantic=m,reconciliation=audit)
    subset['ready_to_compile']=False
    subset['next']='Confira semantic.pending, reconciliation e os vínculos externos. Use semantic_links somente para testes no recorte. A simulação usa contexto artificial.'
    return dict(semantic=summary,**subset)

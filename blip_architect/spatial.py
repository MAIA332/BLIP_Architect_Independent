"""Resolve open paths in the local design coordinate system. Do not infer business rules."""
import math
import re
from collections import defaultdict, Counter

HEADS={"ARROW_LINES","ARROW_EQUILATERAL","TRIANGLE_FILLED","TRIANGLE"}
DECOR=re.compile(r"(?i)^(?:observaç|observac|nota\b|t[ií]tulo|subt[ií]tulo|cabeçalho|legenda|header|title\b|note\b|annotation|varal\b)")
MESSAGE=re.compile(r"(?i)^(message|mensagem|texto|text|send message)\b")


def valid(v):
    return type(v) in (float,int) and math.isfinite(v) and abs(v)<1e8


def endpoint(point,boxes):
    x,y,dx,dy,_=point
    if max(abs(dx),abs(dy))<.94:
        return None,"OBLIQUE"
    ranked=[]
    for key,a,b,w,h in boxes:
        if abs(dx)>abs(dy):
            gap=a-x if dx>0 else x-a-w
            side=max(0,b-y,y-b-h)
            center=abs(y-b-h/2)/h
        else:
            gap=b-y if dy>0 else y-b-h
            side=max(0,a-x,x-a-w)
            center=abs(x-a-w/2)/w
        if gap < -18 or gap>100 or side>22:
            continue
        score=abs(gap)+side*2+center*10
        ranked.append((score,key))
    ranked.sort()
    if not ranked or ranked[0][0]>86:
        return None,"NO_CONTACT"
    score,key=ranked[0]
    candidate=dict(node=key,distance=round(score,2))
    if len(ranked)>1 and ranked[1][0]-score<10:
        candidate["alternative"]=ranked[1][1]
        return candidate,"TIE"
    return candidate,None


def resolve(graph,found,parents,mapped,args):
    visual={e["via"] for e in graph["ambiguous"] if e["kind"]=="geometry"}
    if not visual:
        return graph,[]
    boxes=defaultdict(list)
    for key,n in found.items():
        b=n.get("box")
        if (key in visual or not isinstance(b,list) or len(b)!=4 or not all(map(valid,b))
                or min(b[2:])<=0 or n.get("type") not in
                ("INSTANCE","FRAME","GROUP","COMPONENT","SHAPE_WITH_TEXT")):
            continue
        boxes[parents[key]].append((key,*b))
    # Connect adjacent line segments only through reciprocal, opposing endpoints.
    buckets=defaultdict(list)
    tips={}
    for key in sorted(visual):
        if key not in found or key in args.get("ignore",{}) or key in args.get("links",{}) or key in args.get("edges",{}):
            continue
        pts=found[key].get("vectorEnds")
        if not isinstance(pts,list) or len(pts)!=2 or not all(
                isinstance(p,list) and len(p)==5 and all(map(valid,p[:4])) and
                isinstance(p[4],str) and abs(math.hypot(*p[2:4])-1)<.01 for p in pts):
            continue
        if sum(p[4] in HEADS for p in pts)!=1:
            continue
        for j,p in enumerate(pts):
            tips[key,j]=p
            buckets[parents[key],int(p[0]//32),int(p[1]//32)].append((key,j))
    join={}
    for idx,p in tips.items():
        x,y,dx,dy,cap=p
        possible=[]
        for a in (-1,0,1):
            for b in (-1,0,1):
                cells=buckets.get((parents[idx[0]],int(x//32)+a,int(y//32)+b),[])
                if len(cells)>64:
                    possible.extend([None,None])
                    continue
                for other in cells:
                    u,v,du,dv,c=tips[other]
                    if (idx[0]!=other[0] and (cap in HEADS)!=(c in HEADS)
                            and dx*du+dy*dv<-.95 and -3<=(u-x)*dx+(v-y)*dy<=26
                            and abs((u-x)*dy-(v-y)*dx)<=5):
                        possible.append(other)
        if len(possible)==1:
            join[idx]=possible[0]
    edges=list(graph["edges"])
    pending=[]
    reports=[]
    used={(e["source"],e["target"]) for e in edges}
    remaining=6_000_000
    traces=[]
    for e in graph["ambiguous"]:
        via=e["via"]
        if via not in visual or via not in found:
            pending.append(e)
            continue
        report=dict(via=via,status="review")
        reports.append(report)
        n=found[via]
        points=n.get("vectorEnds") or []
        def skip(reason):
            report.update(reason=reason)
            pending.append(e)
        if via in args.get("ignore",{}):
            report.update(status="ignored")
            continue
        if via in args.get("links",{}):
            report.update(status="manual")
            continue
        fix=args.get("edges",{}).get(via,{})
        if fix.get("source") and fix.get("target"):
            report.update(status="manual")
            pending.append(e)
            continue
        if (not isinstance(points,list) or not 2<=len(points)<=8 or any(
                not isinstance(p,list) or len(p)!=5 or not all(map(valid,p[:4]))
                or not isinstance(p[4],str) or abs(math.hypot(p[2],p[3])-1)>.01 for p in points)):
            skip("NO_VECTOR")
            continue
        heads=[i for i,p in enumerate(points) if p[4] in HEADS]
        if len(heads)!=1:
            skip("DIRECTION_UNCERTAIN")
            continue
        local=boxes[parents[via]]
        remaining-=len(local)*len(points)
        if remaining<0:
            skip("SEARCH_LIMIT")
            continue
        contacts=[endpoint(p,local) for p in points]
        for j,contact in enumerate(contacts):
            dest=join.get((via,j))
            if dest and join.get(dest)==(via,j) and contact[1]=="NO_CONTACT":
                contacts[j]=(dict(node=dest[0],segment=True),None)
        report.update(head=heads[0],contacts=[x for x,_ in contacts])
        reason=next((why for _,why in contacts if why),None)
        if reason:
            skip(reason)
            continue
        ids=[x["node"] for x,_ in contacts]
        target=ids.pop(heads[0])
        report.update(sources=ids,target=target)
        if len(set(ids+[target]))!=len(points) or any((i,target) in used for i in ids):
            skip("SELF_OR_DUPLICATE")
            continue
        traces.append((e,report))
    # Bridge annotations or connector segments only if topology proves a
    # single entrance and exit. Never emit annotations as chatbot messages.
    incoming=defaultdict(list)
    outgoing=defaultdict(list)
    trace_by_id={r["via"]:r for _,r in traces}
    for e,r in traces:
        for i in r["sources"]:
            outgoing[i].append(r)
            incoming[r["target"]].append(r)
    def bridge(i):
        return i not in args.get("overrides",{}) and DECOR.search(found[i].get("name",""))
    def ends(i,forward):
        path=[]
        while i in visual or bridge(i):
            if i in path or len(path)>=10:
                return None,path
            path.append(i)
            if i in visual:
                step=trace_by_id.get(i)
                if not step:
                    return None,path
            else:
                if len(incoming[i])!=1 or len(outgoing[i])!=1:
                    return None,path
                step=(outgoing if forward else incoming)[i][0]
            if len(step["sources"])!=1:
                return None,path
            i=step["target"] if forward else step["sources"][0]
        return i,path
    for e,r in traces:
        via=r["via"]
        target,trail=ends(r["target"],True)
        ids=[ends(i,False)[0] for i in r["sources"]]
        if not target or not all(ids) or any(i not in mapped for i in ids+[target]):
            r["reason"]="UNRESOLVED_CARD"
        elif len(ids)>1 and args.get("edges",{}).get(via):
            r["reason"]="BRANCH_OVERRIDE_REQUIRED"
        elif target in ids or len(ids)!=len(set(ids)):
            r["reason"]="SELF_OR_DUPLICATE"
        elif any((i,target) in used for i in ids):
            if trail or ids!=r["sources"]:
                r.update(status="segment",endpoints=[ids,target])
                continue
            r["reason"]="SELF_OR_DUPLICATE"
        else:
            r.update(status="inferred",endpoints=[ids,target])
            for i in ids:
                used.add((i,target))
                edges.append(dict(kind="spatial",source=i,target=target,via=via,label=e.get("label","")))
            continue
        pending.append(e)
    out=Counter(e.get("source") for e in edges)
    for e in edges:
        if e.get("kind")!="spatial":
            continue
        key=e["source"]
        n=found[key]
        attrs=args.get("overrides",{}).get(key,{})
        # Never fabricate menu values, conditions, API outputs or fallback rules.
        if (out[key]==1 and len(outgoing[key])==1 and not e.get("label") and attrs.get("input") is not True and
                MESSAGE.search(n.get("name","")) and not re.search(
                    r"(?i)[?？]|\b(menu|escolha|digite|selecione|responda|input)\b|(?:^|\n)\s*\d+[.)-]",
                    n.get("characters",""))):
            e["sequential"]=True
    return dict(edges=edges,ambiguous=pending),reports

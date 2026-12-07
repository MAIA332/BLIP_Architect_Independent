"""Read-only, deterministic Figma file to semantic screen evidence.

This is NOT pixel-to-JSON generation or an automatic inference of business
rules. The caller must review menus, transitions, bindings and design intent.
"""
from __future__ import annotations
import hashlib
import json
from typing import Any

class FigmaAnalysisError(ValueError):
    pass

VISUAL={'FRAME','COMPONENT','COMPONENT_SET','INSTANCE','SECTION'}
MAX_NODES=4000
MAX_SCREENS=150

def interpret_file(document:dict)->dict:
    if not isinstance(document,dict) or not isinstance(document.get('document'),dict):
        raise FigmaAnalysisError('FIGMA_DOCUMENT_INVALID')
    roots=document['document'].get('children',[])
    if not isinstance(roots,list) or len(roots)>100:
        raise FigmaAnalysisError('FIGMA_PAGES_INVALID')
    pages=[];visited=0;screens=[]
    def text_of(node:dict)->str:
        if node.get('type')!='TEXT':return ''
        return str(node.get('characters') or '')[:400]
    def explore(node:dict,depth:int,parent:str,labels:list,components:list,reactions:list):
        nonlocal visited
        visited+=1
        if visited>MAX_NODES:raise FigmaAnalysisError('FIGMA_NODE_BUDGET_EXCEEDED')
        if depth>16:return
        if not isinstance(node,dict):raise FigmaAnalysisError('FIGMA_NODE_INVALID')
        text=text_of(node)
        if text and len(labels)<70:labels.append({'node_id':str(node.get('id','')),'text':text})
        typ=node.get('type')
        if typ in VISUAL and len(components)<100:
            components.append({'id':str(node.get('id','')),'name':str(node.get('name',''))[:200],
              'type':typ})
        for reaction in (node.get('reactions') or [])[:16]:
            if not isinstance(reaction,dict):continue
            action=reaction.get('action') or {}
            if isinstance(action,dict) and len(reactions)<100:
                reactions.append({'node_id':str(node.get('id','')),
                    'trigger':str((reaction.get('trigger') or {}).get('type',''))[:40],
                    'action_type':str(action.get('type',''))[:40],
                    'destination_id':str(action.get('destinationId',''))[:100]})
        for child in (node.get('children') or [])[:1000]:
            explore(child,depth+1,parent,labels,components,reactions)
    for page in roots:
        if not isinstance(page,dict):raise FigmaAnalysisError('FIGMA_PAGE_INVALID')
        pages.append({'name':str(page.get('name',''))[:100],'id':str(page.get('id',''))})
        for frame in (page.get('children') or [])[:1000]:
            if not isinstance(frame,dict):continue
            if frame.get('type') not in VISUAL:continue
            labels=[];components=[];reactions=[]
            explore(frame,0,str(page.get('id','')),labels,components,reactions)
            screens.append({'id':str(frame.get('id','')),'page':str(page.get('name',''))[:100],
                 'name':str(frame.get('name',''))[:200],'type':frame.get('type'),
                 'labels':labels,'components':components,'reactions':reactions})
            if len(screens)>MAX_SCREENS:raise FigmaAnalysisError('FIGMA_SCREEN_BUDGET_EXCEEDED')
    if not screens:raise FigmaAnalysisError('FIGMA_NO_VISUAL_FRAMES_FOUND')
    fingerprint=hashlib.sha256(json.dumps(document,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
    return {'source':'figma_rest_file','sha256':fingerprint,'pages':pages,'screens':screens,
      'total_nodes':visited,'manual_review_required':True,
      'unresolved': ['Mapear telas aos estados de cada bot BLIP',
        'Confirmar intenções de menus e transições com regras de negócio',
        'Vincular endpoints e segredos por cliente',
        'Validar ações/filas/atendimento humano no Builder de destino']}

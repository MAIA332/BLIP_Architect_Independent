"""Evidence-bound Figma node -> BLIP compilation. Never invent navigation.
Requires an explicit designer-provided node mapping and state topology.
"""
from __future__ import annotations
from typing import Any
from .builder import compile_solution,AnalysisError

def collect_nodes(file:dict)->dict:
    root=file.get('document',{})
    if not isinstance(root,dict):raise AnalysisError('FIGMA_FILE_DOCUMENT_REQUIRED')
    result={};stack=[root]
    while stack:
        node=stack.pop()
        if not isinstance(node,dict):continue
        key=node.get('id')
        if isinstance(key,str) and len(key)<150:
            result[key]=node
        children=node.get('children',[])
        if isinstance(children,list):stack.extend(children)
        if len(result)>18000:raise AnalysisError('FIGMA_NODE_LIMIT')
    return result

def generate_from_figma(file:dict,mapping:dict)->dict:
    if not isinstance(mapping,dict):raise AnalysisError('FIGMA_MAPPING_REQUIRED')
    nodes=collect_nodes(file)
    bots=mapping.get('bots',[])
    if not isinstance(bots,list) or not bots:raise AnalysisError('FIGMA_BOT_MAPPING_REQUIRED')
    spec={'schema_version':'1.0','bots':[],'routes':mapping.get('routes',[]),
          'manual_setup':['Conferir cada frame e reação com o Figma; validar canais e Desk no BLIP antes de publicar']}
    coverage=[]
    for bot in bots:
        states=[]
        for item in bot.get('states',[]):
            node_id=item.get('figma_node_id');node=nodes.get(node_id)
            if node is None:raise AnalysisError('FIGMA_MAPPED_NODE_NOT_FOUND')
            labels=[]
            to_scan=[node]
            while to_scan:
                child=to_scan.pop()
                if child.get('type')=='TEXT' and isinstance(child.get('characters'),str):
                    labels.append(child['characters'][:4000])
                to_scan.extend(x for x in child.get('children',[]) if isinstance(x,dict))
            if not labels:raise AnalysisError('FIGMA_MAPPED_FRAME_NO_TEXT_REVIEW_REQUIRED')
            coverage.append({'figma_node_id':node_id,'state_id':item['id'],'text_nodes':len(labels)})
            states.append({'id':item['id'],'title':node.get('name',item['id']),
                          'messages':labels[:12],'terminal':item.get('terminal',False),
                          'transitions':item.get('transitions',[]),
                          **({'fallback':item['fallback']} if item.get('fallback') else {})})
        spec['bots'].append({'id':bot['id'],'role':bot['role'],'start':bot['start'],'states':states})
    compiled=compile_solution(spec)
    return {'ok':True,'generated':compiled,'mapping_evidence':coverage,
            'figma_node_count':len(nodes),'publication_ready':False,
            'unverified':['visual_parity','interactive_behaviors','channel_rendering','desk_routing','tenant_e2e'],
            'notes':'Lossless fidelity is possible only for Builder roundtrips; Figma requires explicit interaction mapping.'}

"""Postman -> BLIP Builder ProcessHttp action blueprint.
No secrets, samples, contact identities or credentials are carried into output.
The original request schema remains in the tenant artifact, not the new action.
"""
from __future__ import annotations
import json
import re
from .postman_catalog import catalog_postman
from .builder import AnalysisError

_SAFE_PATH=re.compile(r'^/[A-Za-z0-9_/.{}$?&=%-]{1,600}$')
_SAFE_TO=re.compile(r'^postmaster@[a-z]+\.msging\.net$')


def postman_to_action(collection:dict,request_index:int)->dict:
    inventory=catalog_postman(collection)
    if type(request_index) is not int or request_index<0 or request_index>=inventory['operations']:
        raise AnalysisError('POSTMAN_BLUEPRINT_INDEX_INVALID')
    i=0;found=None
    def walk(items):
        nonlocal i,found
        for item in items:
            if isinstance(item.get('item'),list):walk(item['item'])
            if isinstance(item.get('request'),dict):
                if i==request_index:found=item['request']
                i+=1
    walk(collection['item'])
    if found is None:raise AnalysisError('POSTMAN_BLUEPRINT_REQUEST_NOT_FOUND')
    try:command=json.loads(found.get('body',{}).get('raw',''))
    except json.JSONDecodeError:raise AnalysisError('POSTMAN_BLUEPRINT_BODY_NOT_COMMAND')
    method=str(command.get('method','')).lower();uri=command.get('uri','');to=command.get('to','postmaster@msging.net')
    if method not in ('get','set','delete') or not isinstance(uri,str) or not _SAFE_PATH.fullmatch(uri) or '..' in uri:
        raise AnalysisError('POSTMAN_BLUEPRINT_COMMAND_UNSUPPORTED')
    if not _SAFE_TO.fullmatch(to):raise AnalysisError('POSTMAN_BLUEPRINT_RECIPIENT_FORBIDDEN')
    envelope={'id':'{{random.guid}}','to':to,'method':method,'uri':uri}
    if method in ('set','delete'):
        if method=='set':
            envelope['type']=str(command.get('type','application/json'))[:110]
            envelope['resource']='{{resource.pluginRequestBody}}'
    # Credentials always referenced via resource/config, never copied.
    action={'type':'ProcessHttp','settings':{
      'method':'POST','uri':'https://{{config.contractid}}.http.msging.net/commands',
      'headers':{'Authorization':'{{resource.botKey}}','Content-Type':'application/json'},
      'body':json.dumps(envelope,ensure_ascii=False),
      'responseStatusVariable':'pluginResponseStatus',
      'responseBodyVariable':'pluginResponseBody'}}
    return {'ok':True,'builder_action':action,'source_index':request_index,
       'logical_effect':'read' if method=='get' else 'external_write_requires_approval',
       'must_review':['BLIP bot configuration variables','Connection permissions','API contract','Response mapping',
                      'Secrets injected at runtime','Resource payload','Fallback and retry transitions'],
       'source_sha256':inventory['source_sha256'], 'publication_ready':False,
       'execute_requests':False}

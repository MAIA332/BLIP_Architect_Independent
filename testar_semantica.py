"""Local repeatable FIG snapshot to Builder conformance test. No external requests."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
from fastapi.testclient import TestClient
from blip_architect.server import app
from blip_architect.semantics import exercise
from blip_architect.design_pipeline import nodes
from blip_architect.sections import scope_snapshot


def run(snapshot, scope, folder):
    key=secrets.token_hex(24)
    previous=os.environ.get("BLIP_ADAPTER_KEY")
    os.environ["BLIP_ADAPTER_KEY"]=key
    try:
        with TestClient(app) as client:
            def invoke(operation,doc,args):
                response=client.post('/v1/portable/execute',headers={'Authorization':'Bearer '+key},
                    json=dict(operation=operation,document=doc,args=args))
                response.raise_for_status()
                return response.json()
            plan=invoke('figma/generate',snapshot,dict(pipeline='plan',scope_id=scope))
            build=invoke('figma/generate',snapshot,dict(pipeline='build',scope_id=scope))
            if build.get('delivery_ready') or build.get('documents') or not build.get('diagnostic_only'):
                raise RuntimeError('UNSAFE_RESULT')
            data=build['artifact_map']
            m=data['semantic']
            if plan['artifact_map']['semantic']!=m:
                raise RuntimeError('PLAN_CHANGED')
            found=nodes(scope_snapshot(snapshot,scope)['document'])[0]
            trials=exercise(found,m)
            if not trials or len(trials)!=len(m['starts']):
                raise RuntimeError('ENTRY_INCOMPLETE')
            folder.mkdir(parents=True,exist_ok=False)
            def save(name,value):
                (folder/name).write_text(json.dumps(value,indent=2,ensure_ascii=False),encoding='utf8')
            save('mapa.json',data)
            save('resumo.json',build['semantic'])
            for i,trial in enumerate(trials,1):
                doc=trial['document']
                validation=invoke('flow/validate',doc,{})
                if not validation['ok'] or validation['audit']['source_sha256']!=build['semantic']['qa'][i-1]['sha256']:
                    raise RuntimeError('INVALID_DOCUMENT')
                for t in trial['tests']:
                    if t['kind']=='entry_to_end':
                        result=invoke('flow/simulate',doc,t['case'])
                        if not result['ok'] or not result['simulated'] or result['effects_executed']:
                            raise RuntimeError('INVALID_JOURNEY')
                        t['replay']=result
                save(f'QA-{i}.json',trial.pop('document'))
                save(f'testes-{i}.json',trial)
            print(build['semantic'])
    finally:
        if previous is None:os.environ.pop('BLIP_ADAPTER_KEY',None)
        else:os.environ['BLIP_ADAPTER_KEY']=previous


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('snapshot',type=Path)
    parser.add_argument('scope')
    parser.add_argument('folder',type=Path)
    args=parser.parse_args()
    run(json.loads(args.snapshot.read_bytes()),args.scope,args.folder)

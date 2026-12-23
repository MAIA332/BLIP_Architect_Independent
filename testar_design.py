"""Local repeatable FIG snapshot to Builder conformance test. No external requests."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
from fastapi.testclient import TestClient
from blip_architect.server import app
from blip_architect.sections import compile_lane


def exercise(snapshot, folder):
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
            plan=invoke('figma/generate',snapshot,dict(pipeline='plan'))
            build=invoke('figma/generate',snapshot,dict(pipeline='build'))
            if build.get('blockers') and (build.get('documents') or build.get('delivery_ready')):
                raise RuntimeError('UNSAFE_GLOBAL_DELIVERY')
            report=dict(pages=build['pages'],metrics=build['metrics'],blockers=build['blockers'],
                        delivery_ready=build.get('delivery_ready',False),full_error=build.get('error'),cases=[])
            if plan['blockers']!=build['blockers']:
                raise RuntimeError('NONDETERMINISTIC_PLAN')
            folder.mkdir(parents=True,exist_ok=False)
            for i,case in enumerate(build['artifact_map']['independent_tests']):
                if not case.get('validated'):
                    raise RuntimeError('SECTION_INCOMPLETE')
                doc,proof=compile_lane(snapshot,case)
                validation=invoke('flow/validate',doc,{})
                simulation=invoke('flow/simulate',doc,dict(expected_path=case['trace'],inputs=[],expected_reason='terminal'))
                raw=json.dumps(doc,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode()
                if not (validation['ok'] and simulation['ok'] and simulation['simulated']
                        and not simulation['effects_executed'] and hashlib.sha256(raw).hexdigest()==case['sha256']):
                    raise RuntimeError('SECTION_REPLAY_FAILED')
                name=f"section-{i+1:02d}.json"
                (folder/name).write_bytes(raw)
                report['cases'].append(dict(case,file=name,validation=validation,simulation=simulation))
            (folder/'report.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf8')
            return report
    finally:
        if previous is None:
            os.environ.pop('BLIP_ADAPTER_KEY',None)
        else:
            os.environ['BLIP_ADAPTER_KEY']=previous


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('snapshot',type=Path)
    parser.add_argument('folder',type=Path)
    args=parser.parse_args()
    result=exercise(json.loads(args.snapshot.read_bytes()),args.folder)
    print(json.dumps(dict(tested=len(result['cases']),delivery_ready=result['delivery_ready'],
                          blockers=result['blockers'])))

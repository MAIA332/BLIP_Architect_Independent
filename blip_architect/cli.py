"""No-network deterministic CLI for BLIP solution packages."""
import argparse
import json
from pathlib import Path
from .builder import create_package, validate_builder, simulate, import_builder
from .reference import analyze_builder_reference
from .postman_catalog import catalog_postman
from .js_static import audit_js_syntax

def main():
    parser=argparse.ArgumentParser(prog='blip-architect')
    parser.add_argument('command',choices=['compile','validate','inspect','simulate','analyze-reference','catalog-postman','check-js-syntax'])
    parser.add_argument('input',help='JSON spec or Builder flow')
    parser.add_argument('--output',help='output ZIP for compile')
    parser.add_argument('--inputs',help='JSON list of user inputs for simulate',default='[]')
    args=parser.parse_args();document=json.loads(Path(args.input).read_text(encoding='utf-8'))
    if args.command=='compile':
        if not args.output:parser.error('--output required for compile')
        data=create_package(document);Path(args.output).write_bytes(data)
        print(json.dumps({'file':args.output,'bytes':len(data)}))
    else:
        result={'validate':validate_builder,'inspect':import_builder,
                'simulate':lambda d:simulate(d,json.loads(args.inputs)),
                'analyze-reference':analyze_builder_reference,
                'catalog-postman':catalog_postman,
                'check-js-syntax':audit_js_syntax}[args.command](document)
        rendered=json.dumps(result,ensure_ascii=False,indent=2)
        if args.output:Path(args.output).write_text(rendered+"\n",encoding="utf-8")
        else:print(rendered)
if __name__=='__main__':main()

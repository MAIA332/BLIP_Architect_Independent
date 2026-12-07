"""No-network deterministic CLI for BLIP solution packages."""
import argparse
import json
from pathlib import Path
from .builder import create_package, validate_builder, simulate, import_builder

def main():
    parser=argparse.ArgumentParser(prog='blip-architect')
    parser.add_argument('command',choices=['compile','validate','inspect','simulate'])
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
                'simulate':lambda d:simulate(d,json.loads(args.inputs))}[args.command](document)
        print(json.dumps(result,ensure_ascii=False,indent=2))
if __name__=='__main__':main()

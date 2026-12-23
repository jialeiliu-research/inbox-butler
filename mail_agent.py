"""Unified authentication and reviewed Gmail workflow CLI."""
import argparse
import json
import sys
from pathlib import Path
import auth_helper
from gmail_agent.backend import FixtureBackend, MCPBackend
from gmail_agent.pipeline import prepare, execute, evaluate, save
from gmail_agent.model import ModelClassifier

def main():
    if hasattr(sys.stdout,'reconfigure'): sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    auth = sub.add_parser('auth')
    auth.add_argument('arguments',nargs=argparse.REMAINDER)
    inspect = sub.add_parser('inspect-mcp',help='Read MCP tool definitions without reading mail')
    inspect.add_argument('--mcp-config',required=True)
    for name in ('prepare','execute','demo','evaluate'):
        p = sub.add_parser(name)
        p.add_argument('--fixture',default='examples/mailbox.json')
        p.add_argument('--run',default='.runs/demo')
        if name in ('prepare','execute'): p.add_argument('--mcp-config')
        if name in ('prepare','demo'):
            p.add_argument('--scope',choices=['low-value','all-inbox'],default='low-value')
            source = p.add_mutually_exclusive_group()
            source.add_argument('--ai-response',help='Strict source-grounded model response JSON')
            source.add_argument('--model-config',help='OpenAI-compatible endpoint configuration JSON')
        if name == 'execute': p.add_argument('--approve',required=True)
    args = parser.parse_args()
    if args.command == 'inspect-mcp':
        backend = MCPBackend(json.loads(Path(args.mcp_config).read_text(encoding='utf-8')),inspect_only=True)
        print(json.dumps(backend.inspect(),ensure_ascii=False,indent=2))
        return
    if args.command == 'auth':
        sys.argv = ['auth_helper.py'] + args.arguments
        return auth_helper.main()
    run = Path(args.run)
    if args.command == 'demo':
        run.mkdir(parents=True,exist_ok=True)
        save(run/'mailbox.json',json.loads(Path(args.fixture).read_text(encoding='utf-8')))
        backend = FixtureBackend(run/'mailbox.json')
    elif getattr(args,'mcp_config',None):
        backend = MCPBackend(json.loads(Path(args.mcp_config).read_text(encoding='utf-8')))
    else: backend = FixtureBackend(args.fixture)
    if args.command in ('prepare','demo'):
        ai = json.loads(Path(args.ai_response).read_text(encoding='utf-8')) if args.ai_response else None
        classifier = ModelClassifier(json.loads(Path(args.model_config).read_text(encoding='utf-8'))) if args.model_config else None
        result = prepare(backend,run,args.scope,ai,classifier)
        if args.command == 'demo':
            execution = execute(backend,run,result['approvalDigest'])
            analysis = json.loads((run/'analysis.json').read_text(encoding='utf-8'))
            classification = json.loads((run/'classification.json').read_text(encoding='utf-8'))
            report = evaluate(json.loads(Path(args.fixture).read_text(encoding='utf-8')),analysis,classification['mode'])
            report['classification'] = classification
            report['execution'] = execution
            save(run/'evaluation.json',report)
            result = report
    elif args.command == 'execute': result = execute(backend,run,args.approve)
    else:
        classification = json.loads((run/'classification.json').read_text(encoding='utf-8')) if (run/'classification.json').exists() else {'mode':'unknown'}
        result = evaluate(backend.data,json.loads((run/'analysis.json').read_text(encoding='utf-8')),classification['mode'])
        save(run/'evaluation.json',result)
    print(json.dumps(result,ensure_ascii=False,indent=2))

if __name__ == '__main__': main()

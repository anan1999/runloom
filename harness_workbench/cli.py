"""One CLI shared by native harnesses. No provider change on Codex continuation."""
import argparse
import json
from pathlib import Path
from .core import Workbench
from . import integrations


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--root',default='.')
    sub=parser.add_subparsers(dest='command',required=True)
    p=sub.add_parser('bootstrap');p.add_argument('--agentctl',required=True);p.add_argument('--skillctl',required=True)
    sub.add_parser('install-skills')
    p=sub.add_parser('demo-init');p.add_argument('--models-file',required=True)
    p=sub.add_parser('profile-init');p.add_argument('profile');p.add_argument('--models-file',required=True)
    sub.add_parser('agents')
    p=sub.add_parser('plan');p.add_argument('--task-file',required=True);p.add_argument('--models-file',required=True)
    p.add_argument('--modules',type=int,default=1);p.add_argument('--files',type=int);p.add_argument('--dependencies',type=int,default=0)
    p=sub.add_parser('create');p.add_argument('--request-id',required=True);p.add_argument('--spec',required=True)
    p=sub.add_parser('status');p.add_argument('task')
    p=sub.add_parser('claim');p.add_argument('task');p.add_argument('--harness',required=True)
    for name in ['context','check','checkpoint']:
        p=sub.add_parser(name);p.add_argument('task');p.add_argument('--token',required=True)
    p=sub.add_parser('write');p.add_argument('task');p.add_argument('--token',required=True);p.add_argument('--path',required=True);p.add_argument('--file',required=True);p.add_argument('--expected')
    p=sub.add_parser('events');p.add_argument('task')
    p=sub.add_parser('export');p.add_argument('task');p.add_argument('--output',required=True)
    p=sub.add_parser('restore');p.add_argument('--file',required=True)
    p=sub.add_parser('mcp');p.add_argument('task');p.add_argument('--token',required=True)
    p=sub.add_parser('run-goose');p.add_argument('task');p.add_argument('--config',required=True);p.add_argument('--all-stages',action='store_true')
    args=parser.parse_args();w=Workbench(args.root);cmd=args.command
    if cmd=='bootstrap':result=integrations.bootstrap(w.root,args.agentctl,args.skillctl)
    elif cmd=='install-skills':result=integrations.install_skills(w.root)
    elif cmd in ('demo-init','profile-init'):
        result=integrations.prepare_profile(w,'software' if cmd=='demo-init' else args.profile,args.models_file)
    elif cmd=='agents':result=json.loads((w.root/'agents.json').read_text())
    elif cmd=='plan':
        listing=integrations.skillctl(w.root,'list')
        skills=w.root/'.hwb/planning-skills.json';skills.write_text(json.dumps(listing))
        argv=['plan',Path(args.task_file).read_text(),'--models',str(Path(args.models_file).resolve()),
              '--skills',str(skills),'--modules',str(args.modules),'--dependencies',str(args.dependencies),'--slots','1','--strict']
        if args.files is not None:argv+=['--files',str(args.files)]
        result=integrations.agentctl(w.root,*argv)
        registry=json.loads((w.root/'agents.json').read_text())['roles']
        result['registered_agents']={a['role']:registry.get(a['role']) for a in result['agents']}
    elif cmd=='create':result={'task_id':w.create(args.request_id,json.loads(Path(args.spec).read_text()))}
    elif cmd=='status':result=w.status(args.task)
    elif cmd=='claim':result={'task_id':args.task,'token':w.claim(args.task,args.harness)}
    elif cmd=='context':result=w.context(args.task,args.token)
    elif cmd=='write':result=w.write(args.task,args.token,args.path,Path(args.file).read_text(),args.expected)
    elif cmd=='check':result=w.check(args.task,args.token)
    elif cmd=='checkpoint':result=w.checkpoint(args.task,args.token)
    elif cmd=='events':result=w.events(args.task)
    elif cmd=='export':
        result=w.export(args.task);Path(args.output).write_text(json.dumps(result,indent=2)+'\n');result={'sha256':result['sha256']}
    elif cmd=='restore':result={'task_id':w.restore(json.loads(Path(args.file).read_text()))}
    elif cmd=='mcp':
        from .mcp import serve
        serve(w.root,args.task,args.token);return
    else:
        from .goose import run
        config=json.loads(Path(args.config).read_text())
        outcomes=[run(w,args.task,config)]
        while args.all_stages and w.status(args.task)['state']=='ready':
            if w.status(args.task)['remaining_requests']<=0:break
            outcomes.append(run(w,args.task,config))
        result=outcomes if args.all_stages else outcomes[0]
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if cmd=='check' and not result['passed']:raise SystemExit(1)

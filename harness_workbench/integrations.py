"""Invoke pinned upstream CLIs; never use a user's global agentctl/skillctl state."""
import json
from pathlib import Path
import subprocess
import sys

from .core import digest


def command(argv, timeout=30):
    result = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
    if result.returncode:
        raise ValueError('Dependency command failed: '+(result.stderr or result.stdout)[-2000:])
    return json.loads(result.stdout)


def host(root):
    return json.loads((Path(root)/'.hwb/host.json').read_text())


def dependency(root, name):
    path=Path(host(root)[name])
    expected=json.loads((Path(root)/'deps.lock.json').read_text())[name]['commit']
    actual=subprocess.check_output(['git','-C',str(path),'rev-parse','HEAD'],text=True).strip()
    dirty=subprocess.check_output(['git','-C',str(path),'status','--porcelain'],text=True).strip()
    if actual!=expected or dirty:raise ValueError('Dependency revision/drift mismatch: '+name)
    return path


def agentctl(root, *args):
    root=Path(root)
    return command([sys.executable,'-B',str(dependency(root,'agentctl')/'agentctl.py'),
                    '--home',str(root/'.hwb/agentctl'),'--json',*args])


def skillctl(root, *args):
    root=Path(root)
    return command([sys.executable,'-B',str(dependency(root,'skillctl')/'skill_manage.py'),
                    '--config',str(root/'.hwb/skillctl.json'),*args,'--target','Workbench'])


def bootstrap(root, agent_path, skill_path):
    root=Path(root).resolve();private=root/'.hwb';private.mkdir(exist_ok=True,mode=0o700)
    configuration={'agentctl':str(Path(agent_path).resolve()),'skillctl':str(Path(skill_path).resolve())}
    for name,entry in [('agentctl','agentctl.py'),('skillctl','skill_manage.py')]:
        if not (Path(configuration[name])/entry).is_file():raise ValueError('Missing '+entry)
    settings=private/'host.json'
    if settings.exists() and json.loads(settings.read_text())!=configuration:
        raise ValueError('Preserve existing host configuration')
    settings.write_text(json.dumps(configuration,indent=2)+'\n')
    manager={'schema_version':1,'repo':configuration['skillctl'],'source':str(root),
             'state':str(private/'skillctl-state'),'targets':{'Workbench':str(root/'.agents/skills')}}
    config=private/'skillctl.json'
    if config.exists() and json.loads(config.read_text())!=manager:raise ValueError('Existing skill target differs')
    config.write_text(json.dumps(manager,indent=2)+'\n')
    return {'agentctl':agentctl(root,'doctor'),'skill_target':'Workbench','skill_installation':'preview required'}


def install_skills(root):
    locked=Path(root)/'skillctl.lock.json'
    if locked.exists():
        preview=skillctl(root,'lock','restore','--file',str(locked))
        if not preview.get('ok'):raise ValueError(json.dumps(preview))
        receipt={'restore_preview':preview}
        if preview.get('plan_id'):receipt['restore_apply']=skillctl(root,'lock','apply',preview['plan_id'])
        receipt['lock_check']=skillctl(root,'lock','check','--file',str(locked))
        (Path(root)/'.hwb/skill-restoration.json').write_text(json.dumps(receipt,indent=2)+'\n')
        return receipt
    preview=skillctl(root,'preview','install','benchmark-summary')
    if not preview.get('ok'):raise ValueError(json.dumps(preview))
    receipt={'preview':preview}
    if preview.get('plan_id'):receipt['apply']=skillctl(root,'apply',preview['plan_id'])
    lock=skillctl(root,'lock','create','benchmark-summary','--file',str(Path(root)/'skillctl.lock.json'))
    receipt['lock_preview']=lock
    if lock.get('plan_id'):receipt['lock_apply']=skillctl(root,'lock','apply',lock['plan_id'])
    receipt['lock_check']=skillctl(root,'lock','check','--file',str(Path(root)/'skillctl.lock.json'))
    (Path(root)/'.hwb/skill-installation.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt


def plan(root, task):
    root=Path(root);capabilities=root/'.hwb/models.json'
    # This MVP live profile is explicit. Other providers require a capability-bound profile.
    capabilities.write_text(json.dumps({'gemini-3.8-flash':['medium']}))
    result=agentctl(root,'plan',task,'--models',str(capabilities),'--skills',str(root/'.hwb/skill-list.json'),
                    '--slots','1','--strict','--save')
    selected=next(a for a in result['agents'] if a['role']=='implementer')
    if selected['downgraded']:raise ValueError('Unapproved reasoning downgrade')
    return result,{'model':selected['model'],'effort':selected['effort'],
                  'selection_reason':'Explicit supported capability; standard reporting implementation; strict no downgrade',
                  'agentctl_fallback':selected['fallback'],'effective_internal_effort':'unverified'}


def prepare_demo(workbench):
    root=workbench.root
    existing=workbench.find('benchmark-portability-v1')
    if existing:
        current=workbench.status(existing)
        workbench._protected(current['spec'])
        return {'task_id':existing,'reattached':True,'state':current['state'],
                'selection':current['spec']['selection']}
    listing=skillctl(root,'list','--query','benchmark-summary')
    (root/'.hwb/skill-list.json').write_text(json.dumps(listing))
    task='使用 benchmark-summary 技能新增 benchmark 摘要 API，依序實作並以固定案例審查'
    routing,selection=plan(root,task)
    (root/'.hwb/routing.json').write_text(json.dumps(routing,indent=2)+'\n')
    registry=json.loads((root/'agents.json').read_text())
    spec={'schema_version':1,'goal':task,'max_requests':8,'selection':selection,
          'agentctl_plan_id':routing.get('id'),'agentctl_projection':{k:routing[k] for k in ['level','reasons','agents']},
          'agent_registry_sha256':digest(registry),'native_codex_model':'unknown; preserve existing login',
          'protected_paths':['agents.json','deps.lock.json','skillctl.lock.json',
             '.agents/skills/benchmark-summary/SKILL.md','checks/verify_summary.py','checks/verify_review.py'],
          'phases':[{'role':'implementer','agent_version':registry['roles']['implementer']['version'],
            'write_paths':['demo/summary.py'],'check':'checks/verify_summary.py',
            'instruction':'Read context, then WRITE demo/summary.py immediately. Implement summarize(rows): rows is a list of dicts with runtime, baseline_p95_ms, candidate_p95_ms, quality_passed. Numeric times must be finite positive int/float excluding bool, else raise ValueError. Require quality_passed bool. Return one dict per input row preserving order: runtime, speedup=baseline/candidate, accepted=(quality_passed is True and candidate<baseline). Do not add unrelated validation or imports outside standard library. Then call check. No hardware or new HTP claims.'},
           {'role':'reviewer','agent_version':registry['roles']['reviewer']['version'],
            'write_paths':['demo/review.md'],'check':'checks/verify_review.py',
            'instruction':'Read saved implementation, verify independent malformed-number cases, write a concise review in demo/review.md with PASS or FAIL, actual limits, and state no HTP inference was performed. Do not change implementation.'}]}
    identity=workbench.create('benchmark-portability-v1',spec)
    return {'task_id':identity,'agentctl_plan':routing,'selection':selection}

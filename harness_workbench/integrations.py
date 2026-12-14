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
    names=json.loads((Path(root)/'catalog.json').read_text())['skills']
    receipt={'installations':[]}
    for name in names:
        preview=skillctl(root,'preview','install',name)
        if not preview.get('ok'):raise ValueError(json.dumps(preview))
        item={'preview':preview}
        if preview.get('plan_id'):item['apply']=skillctl(root,'apply',preview['plan_id'])
        receipt['installations'].append(item)
    lock=skillctl(root,'lock','create',*names,'--file',str(Path(root)/'skillctl.lock.json'))
    receipt['lock_preview']=lock
    if lock.get('plan_id'):receipt['lock_apply']=skillctl(root,'lock','apply',lock['plan_id'])
    receipt['lock_check']=skillctl(root,'lock','check','--file',str(Path(root)/'skillctl.lock.json'))
    (Path(root)/'.hwb/skill-installation.json').write_text(json.dumps(receipt,indent=2)+'\n')
    return receipt


def plan(root, task, models_file):
    root=Path(root);capabilities=Path(models_file).resolve()
    if not capabilities.is_file():raise ValueError('Supply actual harness model/effort capabilities')
    result=agentctl(root,'plan',task,'--models',str(capabilities),'--skills',str(root/'.hwb/skill-list.json'),
                    '--slots','1','--strict','--save')
    selected=next(a for a in result['agents'] if a['role']=='implementer')
    if selected['downgraded']:raise ValueError('Unapproved reasoning downgrade')
    return result,{'model':selected['model'],'effort':selected['effort'],
                  'selection_reason':'Agentctl role proposal using caller-supplied capabilities; strict no downgrade',
                  'agentctl_fallback':selected['fallback'],'effective_internal_effort':'unverified'}


def prepare_profile(workbench, name, models_file):
    root=workbench.root
    if not name or any(c not in 'abcdefghijklmnopqrstuvwxyz0123456789-_' for c in name):
        raise ValueError('Invalid project profile name')
    relative='profiles/'+name+'/profile.json'
    profile=json.loads(workbench.path(relative).read_text())
    if profile.get('template_only'):
        raise ValueError('Profile is a template: bind project-specific assets and acceptance tools before execution')
    existing=workbench.find(profile['request_id'])
    if existing:
        current=workbench.status(existing)
        workbench._protected(current['spec'])
        return {'task_id':existing,'reattached':True,'state':current['state'],
                'selection':current['spec']['selection']}
    protected=['agents.json','deps.lock.json','skillctl.lock.json',relative]+profile['protected_paths']
    protected+=['.agents/skills/'+skill+'/SKILL.md' for skill in profile['skills']]
    for path in protected:
        if not workbench.path(path).is_file():raise ValueError('Missing profile input: '+path)
    listing=skillctl(root,'list')
    (root/'.hwb/skill-list.json').write_text(json.dumps(listing))
    task=profile['goal']
    routing,selection=plan(root,task,models_file)
    (root/'.hwb'/('routing-'+name+'.json')).write_text(json.dumps(routing,indent=2)+'\n')
    registry=json.loads((root/'agents.json').read_text())
    phases=json.loads(json.dumps(profile['phases']))
    for phase in phases:
        agent=registry['roles'][phase.get('agent',phase['role'])]
        phase['agent_version']=agent['version']
    spec={'schema_version':1,'goal':task,'max_requests':profile['max_requests'],'selection':selection,
          'agentctl_plan_id':routing.get('id'),'agentctl_projection':{k:routing[k] for k in ['level','reasons','agents']},
          'agent_registry_sha256':digest(registry),'native_codex_model':'unknown; preserve existing login',
          'protected_paths':protected,'phases':phases}
    if profile.get('checks'):spec['checks']=profile['checks']
    identity=workbench.create(profile['request_id'],spec)
    return {'task_id':identity,'agentctl_plan':routing,'selection':selection}

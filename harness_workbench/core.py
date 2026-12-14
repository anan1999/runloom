"""Transactional task ownership, immutable checks and portable checkpoints."""
from contextlib import contextmanager
import hashlib
import json
from pathlib import Path, PurePosixPath
import secrets
import sqlite3
import subprocess
import sys
import time
import uuid


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


class Workbench:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        private = self.root / '.hwb'
        if private.is_symlink():
            raise ValueError('Private state must not be a symlink')
        private.mkdir(exist_ok=True, mode=0o700)
        self.db = private / 'state.sqlite3'
        if self.db.is_symlink():
            raise ValueError('State database must not be a symlink')
        with self.connect() as con:
            con.executescript('''
            CREATE TABLE IF NOT EXISTS tasks(
              id TEXT PRIMARY KEY, request_id TEXT UNIQUE NOT NULL, fingerprint TEXT NOT NULL,
              spec TEXT NOT NULL, stage INTEGER NOT NULL, state TEXT NOT NULL, owner TEXT,
              token TEXT, used INTEGER NOT NULL DEFAULT 0, blocked INTEGER NOT NULL DEFAULT 0,
              checkpoint TEXT, verified TEXT);
            CREATE TABLE IF NOT EXISTS events(seq INTEGER PRIMARY KEY AUTOINCREMENT,
              task TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT NOT NULL, time REAL NOT NULL);
            ''')

    @contextmanager
    def connect(self):
        con = sqlite3.connect(self.db, timeout=10, isolation_level=None)
        con.row_factory = sqlite3.Row
        try:
            con.execute('BEGIN IMMEDIATE')
            yield con
            con.commit()
        except Exception:
            con.rollback()
            raise
        finally:
            con.close()

    def path(self, name):
        if not isinstance(name, str) or not name or '\\' in name or ':' in name:
            raise ValueError('Use a relative POSIX path')
        rel = PurePosixPath(name)
        if rel.is_absolute() or any(x in ('..', '.hwb', '.git') for x in rel.parts):
            raise ValueError('Path outside task scope')
        path = self.root.joinpath(*rel.parts)
        cursor = path
        while cursor != self.root:
            if cursor.is_symlink():
                raise ValueError('Symlink paths are not accepted')
            cursor = cursor.parent
        if not path.resolve().is_relative_to(self.root):
            raise ValueError('Escaping path')
        return path

    @staticmethod
    def event(con, identity, kind, detail):
        con.execute('INSERT INTO events(task,kind,detail,time) VALUES(?,?,?,?)',
                    (identity, kind, json.dumps(detail), time.time()))

    def _get(self, con, identity):
        row = con.execute('SELECT * FROM tasks WHERE id=?', (identity,)).fetchone()
        if not row:
            raise ValueError('Unknown task')
        return dict(row)

    def _owned(self, con, identity, token):
        task = self._get(con, identity)
        if not token or not secrets.compare_digest(task['token'] or '', token):
            raise ValueError('Task lease is not owned by this run')
        return task

    def _protected(self, spec):
        for name, sha in spec['protected'].items():
            if file_hash(self.path(name)) != sha:
                raise ValueError('Pinned file changed: ' + name)

    def _files(self, spec):
        names = set(spec['protected'])
        for phase in spec['phases']:
            names.update(phase['write_paths'])
        return {name: file_hash(self.path(name)) for name in sorted(names) if self.path(name).is_file()}

    def _check_command(self, spec, name):
        if name in spec['protected']:
            return [sys.executable,'-B',str(self.path(name)),str(self.root)],60,spec['protected'][name]
        check=spec.get('checks',{}).get(name,{})
        argv=check.get('argv');inputs=check.get('inputs');timeout=check.get('timeout',60)
        if (not isinstance(argv,list) or not argv or not all(isinstance(a,str) and a for a in argv)
                or not isinstance(inputs,list) or not inputs or any(p not in spec['protected'] for p in inputs)
                or type(timeout) is not int or not 1<=timeout<=300):
            raise ValueError('Named check needs argv, pinned inputs and a bounded timeout')
        expanded=[a.replace('{python}',sys.executable).replace('{root}',str(self.root)) for a in argv]
        return expanded,timeout,digest(check)

    def create(self, request_id, spec):
        spec = json.loads(json.dumps(spec))
        if spec.get('schema_version') != 1 or type(spec.get('max_requests')) is not int or not 0 <= spec['max_requests'] <= 100:
            raise ValueError('Invalid task budget or schema')
        if not isinstance(spec.get('phases'), list) or not spec['phases']:
            raise ValueError('Task phases required')
        names = spec.pop('protected_paths', None)
        if names is not None:
            spec['protected'] = {name: file_hash(self.path(name)) for name in names}
        if not spec.get('protected'):
            raise ValueError('Pinned checks and skills required')
        for phase in spec['phases']:
            if not phase.get('write_paths') or not phase.get('check'):
                raise ValueError('Each phase needs owned files and a pinned check')
            self._check_command(spec,phase['check'])
            for name in phase['write_paths']:
                self.path(name)
                if name in spec['protected']:
                    raise ValueError('Owned paths overlap protected files')
        self._protected(spec)
        fingerprint = digest(spec)
        with self.connect() as con:
            previous = con.execute('SELECT * FROM tasks WHERE request_id=?', (request_id,)).fetchone()
            if previous:
                if previous['fingerprint'] != fingerprint:
                    raise ValueError('Request ID already binds different task bytes')
                return previous['id']
            identity = 'task_' + uuid.uuid4().hex
            con.execute('INSERT INTO tasks(id,request_id,fingerprint,spec,stage,state) VALUES(?,?,?,?,0,?)',
                        (identity, request_id, fingerprint, json.dumps(spec), 'ready'))
            self.event(con, identity, 'created', {'fingerprint': fingerprint})
            return identity

    def status(self, identity):
        with self.connect() as con:
            task = self._get(con, identity)
            task.pop('token')
            task['spec'] = json.loads(task['spec'])
            task['remaining_requests'] = task['spec']['max_requests'] - task['used']
            task['checkpoint'] = json.loads(task['checkpoint']) if task['checkpoint'] else None
            task['verified'] = json.loads(task['verified']) if task['verified'] else None
            return task

    def find(self, request_id):
        with self.connect() as con:
            row=con.execute('SELECT id FROM tasks WHERE request_id=?',(request_id,)).fetchone()
            return row['id'] if row else None

    def claim(self, identity, harness):
        if harness not in ('goose', 'codex', 'claude-code', 'fixture'):
            raise ValueError('Unsupported harness adapter')
        with self.connect() as con:
            task = self._get(con, identity)
            if task['owner'] or task['state'] != 'ready':
                raise ValueError('Task is active, blocked, or complete; do not relaunch')
            spec = json.loads(task['spec'])
            self._protected(spec)
            if task['checkpoint'] and json.loads(task['checkpoint'])['files'] != self._files(spec):
                raise ValueError('Checkpoint files changed before continuation')
            token = secrets.token_hex(24)
            con.execute('UPDATE tasks SET owner=?,token=?,verified=NULL,state=? WHERE id=?',
                        (harness, token, 'running', identity))
            self.event(con, identity, 'claimed', {'harness': harness, 'stage': task['stage']})
            return token

    def context(self, identity, token):
        with self.connect() as con:
            task = self._owned(con, identity, token)
            spec = json.loads(task['spec']); self._protected(spec)
            phase = spec['phases'][task['stage']]
            visible=set(phase['write_paths'])
            for previous in spec['phases'][:task['stage']]:visible.update(previous['write_paths'])
            files = {p: {'sha256': file_hash(self.path(p)), 'text': self.path(p).read_bytes().decode('utf-8')}
                     for p in sorted(visible) if self.path(p).exists()}
            skills = {p: {'sha256': spec['protected'][p], 'text': self.path(p).read_text(encoding='utf-8')}
                      for p in spec['protected'] if p.endswith('/SKILL.md')}
            self.event(con, identity, 'context_read', {'harness': task['owner'], 'skills': {p: x['sha256'] for p, x in skills.items()}})
            return {'task_id': identity, 'stage': task['stage'], 'goal': spec['goal'], 'assignment': phase,
                    'files': files, 'skills': skills,
                    'model_selection': phase.get('selection',spec.get('selection')) if task['owner']=='goose' else
                       {'model':None,'effort':None,'source':'existing native harness session; identity unchanged'},
                    'remaining_requests': spec['max_requests']-task['used'], 'retry_policy': 'no automatic paid retry'}

    def write(self, identity, token, name, text, expected_sha256):
        if not isinstance(text, str) or len(text.encode()) > 100_000:
            raise ValueError('Bounded UTF-8 source text required')
        with self.connect() as con:
            task = self._owned(con, identity, token);spec=json.loads(task['spec']);self._protected(spec)
            if name not in spec['phases'][task['stage']]['write_paths']:
                raise ValueError('File not owned by this task phase')
            path = self.path(name)
            actual = file_hash(path) if path.exists() else None
            if actual != expected_sha256:
                raise ValueError('File changed since read')
            path.parent.mkdir(parents=True, exist_ok=True)
            temp = path.with_name(path.name+'.'+secrets.token_hex(4)+'.tmp')
            temp.write_text(text, encoding='utf-8', newline='\n');temp.replace(path)
            con.execute('UPDATE tasks SET verified=NULL WHERE id=?', (identity,))
            self.event(con,identity,'file_written',{'path':name,'sha256':file_hash(path),'harness':task['owner']})
            return {'path':name,'sha256':file_hash(path)}

    def reserve(self, identity, token, model, effort):
        with self.connect() as con:
            task=self._owned(con,identity,token);spec=json.loads(task['spec'])
            if task['blocked'] or task['used'] >= spec['max_requests']:
                raise ValueError('Gateway request budget exhausted or previous request failed')
            selection=spec['phases'][task['stage']].get('selection',spec['selection'])
            if (model,effort)!=(selection['model'],selection['effort']):
                raise ValueError('Model/effort differs from frozen role selection')
            count=task['used']+1
            con.execute('UPDATE tasks SET used=? WHERE id=?',(count,identity))
            self.event(con,identity,'gateway_reserved',{'sequence':count,'model':model,'requested_effort':effort})
            return count

    def response(self, identity, token, sequence, usage, failed=False):
        with self.connect() as con:
            self._owned(con,identity,token)
            self.event(con,identity,'gateway_result',{'sequence':sequence,'usage':usage,'failed':failed,'cost':None})
            if failed:con.execute('UPDATE tasks SET blocked=1 WHERE id=?',(identity,))

    def check(self, identity, token):
        with self.connect() as con:
            task=self._owned(con,identity,token);spec=json.loads(task['spec']);self._protected(spec)
            before=self._files(spec);check=spec['phases'][task['stage']]['check']
            argv,timeout,check_sha256=self._check_command(spec,check)
        result=subprocess.run(argv,cwd=self.root,capture_output=True,text=True,timeout=timeout)
        with self.connect() as con:
            current=self._owned(con,identity,token);self._protected(spec)
            if current['stage']!=task['stage'] or before!=self._files(spec):
                raise ValueError('Files changed during verification')
            receipt={'passed':result.returncode==0,'check':check,'check_sha256':check_sha256,
                     'files':before,'stdout':result.stdout[-5000:],'stderr':result.stderr[-1000:],
                     'returncode':result.returncode,'harness':task['owner']}
            con.execute('UPDATE tasks SET verified=? WHERE id=?',(json.dumps(receipt),identity))
            self.event(con,identity,'checked',receipt)
            return receipt

    def checkpoint(self, identity, token):
        with self.connect() as con:
            task=self._owned(con,identity,token);spec=json.loads(task['spec']);self._protected(spec)
            receipt=json.loads(task['verified']) if task['verified'] else None
            if task['blocked'] or not receipt or not receipt['passed'] or receipt['files']!=self._files(spec):
                raise ValueError('A current passing external check is required')
            next_stage=task['stage']+1
            state='complete' if next_stage==len(spec['phases']) else 'ready'
            checkpoint={'from_harness':task['owner'],'completed_stage':task['stage'],'files':receipt['files'],
                        'receipt_sha256':digest(receipt),'used_requests':task['used']}
            con.execute('UPDATE tasks SET stage=?,state=?,owner=NULL,token=NULL,checkpoint=?,verified=NULL WHERE id=?',
                        (next_stage,state,json.dumps(checkpoint),identity))
            self.event(con,identity,'checkpoint',checkpoint)
            return checkpoint

    def stop(self, identity, token, reason):
        with self.connect() as con:
            self._owned(con,identity,token)
            con.execute('UPDATE tasks SET state=?,owner=NULL,token=NULL,blocked=1 WHERE id=?',('blocked',identity))
            self.event(con,identity,'stopped',{'reason':reason,'automatic_retry':False})

    def events(self, identity):
        with self.connect() as con:
            return [{'seq':r['seq'],'kind':r['kind'],'detail':json.loads(r['detail']),'time':r['time']}
                    for r in con.execute('SELECT * FROM events WHERE task=? ORDER BY seq',(identity,))]

    def export(self, identity):
        task=self.status(identity)
        if task['owner'] or not task['checkpoint']:
            raise ValueError('Export requires a stopped checkpoint')
        if task['checkpoint']['files'] != self._files(task['spec']):
            raise ValueError('Checkpoint changed')
        payload={'schema_version':1,'task':task,'files':{p:self.path(p).read_bytes().decode('utf-8')
                  for p in task['checkpoint']['files']},'events':self.events(identity)}
        if len(json.dumps(payload).encode())>1_000_000:
            raise ValueError('Portable capsule limit is 1 MB; keep large artifacts externally')
        return {'payload':payload,'sha256':digest(payload)}

    def restore(self, capsule):
        payload=capsule['payload']
        if digest(payload)!=capsule['sha256'] or payload.get('schema_version')!=1:
            raise ValueError('Invalid capsule digest or schema')
        task=payload['task'];spec=task['spec']
        if task.get('owner') or not task.get('checkpoint') or task['fingerprint']!=digest(spec):
            raise ValueError('Only stopped, pinned tasks can be restored')
        if (type(task['used']) is not int or not 0 <= task['used'] <= spec['max_requests']
                or task['state'] not in ('ready','complete') or task['blocked']
                or type(task['stage']) is not int or not 1 <= task['stage'] <= len(spec['phases'])
                or (task['state']=='complete') != (task['stage']==len(spec['phases']))):
            raise ValueError('Invalid restored state or budget')
        hashes={p:hashlib.sha256(v.encode()).hexdigest() for p,v in payload['files'].items()}
        if hashes!=task['checkpoint']['files']:
            raise ValueError('Exported file hashes do not match checkpoint')
        for p,text in payload['files'].items():
            path=self.path(p)
            if path.exists() and path.read_bytes()!=text.encode():
                raise ValueError('Restore conflicts with existing file: '+p)
        with self.connect() as con:
            if con.execute('SELECT 1 FROM tasks WHERE id=? OR request_id=?',(task['id'],task['request_id'])).fetchone():
                raise ValueError('Task already exists; resume its current state')
            for p,text in payload['files'].items():
                path=self.path(p);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(text.encode())
            self._protected(spec)
            # Import is an archive, never a second spend authority. Live harnesses share the canonical host DB.
            con.execute('INSERT INTO tasks(id,request_id,fingerprint,spec,stage,state,used,blocked,checkpoint) VALUES(?,?,?,?,?,?,?,?,?)',
                        (task['id'],task['request_id'],task['fingerprint'],json.dumps(spec),task['stage'],'archived',task['used'],task['blocked'],json.dumps(task['checkpoint'])))
            for event in payload['events']:self.event(con,task['id'],event['kind'],event['detail'])
            self.event(con,task['id'],'restored',{'capsule_sha256':capsule['sha256'],'read_only':True,'source_state':task['state']})
        return task['id']

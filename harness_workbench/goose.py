"""Transient native Goose launcher with a persistent, no-retry Gateway budget gate."""
import hmac
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import json
import os
from pathlib import Path
import secrets
import shlex
import signal
import ssl
import subprocess
import sys
import threading
import urllib.error
import urllib.request

from . import integrations


def settings(config):
    # Explicit host-local integration: reuse an existing credential loader, never copy its files.
    path=Path(config['gateway_loader']).expanduser().resolve()
    sys.path.insert(0,str(path.parent))
    spec=importlib.util.spec_from_file_location('hwb_host_gateway',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.configuration(with_key=True)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError('Gateway redirects are not automatically followed')


class Gate:
    def __init__(self, workbench, identity, lease, gateway, selection):
        self.w=workbench;self.identity=identity;self.lease=lease
        self.gateway=gateway;self.selection=selection;self.token=secrets.token_hex(24)
        self.lock=threading.Lock()
        self.client=urllib.request.build_opener(NoRedirect(),urllib.request.HTTPSHandler(
            context=ssl.create_default_context(cafile=gateway.get('ca_file'))))

    def start(self):
        gate=self
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def send(self,status,body):
                data=json.dumps(body).encode();self.send_response(status)
                self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)))
                self.end_headers();self.wfile.write(data)
            def do_GET(self):
                if self.path!='/v1/models':return self.send(404,{'error':'unknown route'})
                return self.send(200,{'object':'list','data':[{'id':gate.selection['model'],'object':'model'}]})
            def do_POST(self):
                if self.path!='/v1/chat/completions':return self.send(404,{'error':'unknown route'})
                if not hmac.compare_digest(self.headers.get('Authorization',''),'Bearer '+gate.token):
                    return self.send(403,{'error':'invalid local run token'})
                with gate.lock:
                    sequence=None
                    try:
                        length=int(self.headers.get('Content-Length','0'))
                        if not 0<length<=2_000_000:raise ValueError('Request body limit exceeded')
                        body=json.loads(self.rfile.read(length))
                        if body.get('model')!=gate.selection['model']:raise ValueError('Unapproved model')
                        sequence=gate.w.reserve(gate.identity,gate.lease,body['model'],gate.selection['effort'])
                        body['stream']=False;body['max_tokens']=4096
                        body.pop('max_completion_tokens',None)
                        if gate.selection['effort']=='default':body.pop('reasoning_effort',None)
                        else:body['reasoning_effort']=gate.selection['effort']
                        request=urllib.request.Request(gate.gateway['base'].rstrip('/')+'/chat/completions',
                            data=json.dumps(body).encode(),headers={'Content-Type':'application/json',
                            'Authorization':'Bearer '+gate.gateway['key']})
                        # Exactly one upstream attempt. Failures poison this run before any subsequent call.
                        with gate.client.open(request,timeout=90) as response:
                            payload=json.loads(response.read(8_000_001))
                        choices=payload.get('choices',[])
                        if not choices or any(x.get('finish_reason') in ('length','max_tokens') for x in choices):
                            raise ValueError('Missing or truncated model response')
                        gate.w.response(gate.identity,gate.lease,sequence,payload.get('usage'))
                        return self.send(200,payload)
                    except Exception as error:
                        if sequence is not None:
                            gate.w.response(gate.identity,gate.lease,sequence,None,failed=True)
                        return self.send(400,{'error':{'message':type(error).__name__+': request stopped; no automatic retry','type':'workbench_stop'}})
        self.server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        self.server.daemon_threads=True
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start()
        return 'http://127.0.0.1:'+str(self.server.server_port)+'/v1'

    def close(self):
        self.server.shutdown();self.server.server_close();self.thread.join(timeout=3)


def run(w, identity, config):
    if os.name!='posix':raise ValueError('Live Goose process-tree cleanup is currently tested on Linux only')
    task=w.status(identity)
    if task['state']!='ready':raise ValueError('Only a stopped ready task can start; do not retry a blocked run')
    phase=task['spec']['phases'][task['stage']]
    executable=Path(config['goose_executable']).expanduser().resolve()
    if not executable.is_file():raise ValueError('Native Goose executable missing')
    gateway=settings(config);selection=phase.get('selection',task['spec']['selection'])
    if selection['model'] not in gateway['models']:raise ValueError('Selected model absent from registered Gateway capabilities')
    lease=w.claim(identity,'goose')
    directory=w.root/'.hwb/runs'/secrets.token_hex(8);directory.mkdir(parents=True)
    gate=Gate(w,identity,lease,gateway,selection);base=gate.start()
    home=directory/'goose';providers=home/'config/custom_providers';providers.mkdir(parents=True)
    provider={'name':'custom_workbench','engine':'openai','display_name':'Workbench scoped Gateway',
              'description':'Transient task-scoped native harness transport',
              'api_key_env':'HWB_GATEWAY_TOKEN','base_url':base,
              'models':[{'name':selection['model'],'context_limit':32768}],
              'supports_streaming':False,'requires_auth':True}
    (providers/'custom_workbench.json').write_text(json.dumps(provider))
    (home/'config/config.yaml').write_text('extensions: {}\nGOOSE_MODE: auto\n')
    prompt=directory/'instructions.txt'
    prompt.write_text('''Complete the implementation as the only active harness. Only use workbench tools.
1. Call context ONCE. It contains the complete concise skill, owned files, previous artifacts and assignment.
2. Follow assignment.instruction. Write only its owned paths, using their current sha256 from context, or null for a missing file. Write the required source/report before running checks. For a reviewer role do not change previous implementation files.
3. Call check. Fix only if it fails and budget remains, then finish with a short factual report.
Do not delegate, use another harness, modify checks, claim HTP measurements, or retry a failed model request.
The launcher will independently recheck and checkpoint after you exit.
''')
    env=dict(os.environ)
    for key in ['OPENAI_API_KEY','ANTHROPIC_API_KEY','GEMINI_API_KEY','GOOGLE_API_KEY']:
        env.pop(key,None)
    env.update(GOOSE_PATH_ROOT=str(home),GOOSE_MODE='auto',HWB_GATEWAY_TOKEN=gate.token,
               GOOSE_DISABLE_SESSION_NAMING='true',GOOSE_DISABLE_KEYRING='true',OTEL_SDK_DISABLED='true',
               GOOSE_CONTEXT_LIMIT='32768',GOOSE_MAX_TOKENS='4096',PYTHONUTF8='1',PYTHONPATH=str(w.root))
    extension='workbench:'+shlex.join([sys.executable,'-B','-m','harness_workbench','--root',str(w.root),
                                     'mcp',identity,'--token',lease])
    argv=[str(executable),'run','--no-profile','--no-session','--provider','custom_workbench',
          '--model',selection['model'],'--max-turns','8','--max-tool-repetitions','2',
          '--output-format','stream-json','--with-extension',extension,'--instructions',str(prompt)]
    plan_id=task['spec'].get('agentctl_plan_id')
    role=phase.get('role')
    proc=None
    try:
        proc=subprocess.Popen(argv,cwd=w.root,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                              text=True,start_new_session=True)
        if plan_id:integrations.agentctl(w.root,'record',plan_id,role,'running',
                                         '--model',selection['model'],'--effort',selection['effort'])
        try:stdout,stderr=proc.communicate(timeout=240)
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid,signal.SIGTERM)
            try:stdout,stderr=proc.communicate(timeout=5)
            except subprocess.TimeoutExpired:
                os.killpg(proc.pid,signal.SIGKILL);stdout,stderr=proc.communicate(timeout=5)
            raise ValueError('Native Goose deadline expired; not retried')
        (directory/'events.jsonl').write_text(stdout)
        (directory/'stderr.log').write_text(stderr)
        if proc.returncode:raise ValueError('Native Goose returned '+str(proc.returncode))
        if w.status(identity)['blocked']:raise ValueError('A Gateway request failed; preserve attempt')
        # Core performs the actual check, never trusts a model's completion text.
        receipt=w.check(identity,lease)
        if not receipt['passed']:raise ValueError('Independent implementation check failed')
        checkpoint=w.checkpoint(identity,lease)
        projection='recorded'
        if plan_id:
            try:integrations.agentctl(w.root,'record',plan_id,role,'succeeded')
            except Exception:
                projection='needs_reconciliation'
                with w.connect() as con:w.event(con,identity,'agentctl_projection_error',{'role':role})
        return {'task_id':identity,'harness':'goose','checkpoint':checkpoint,
                'remaining_requests':w.status(identity)['remaining_requests'],'agentctl_projection':projection,'cost':None}
    except Exception as error:
        if proc is not None and proc.poll() is None:
            os.killpg(proc.pid,signal.SIGKILL);proc.wait(timeout=5)
        w.stop(identity,lease,type(error).__name__+': '+str(error))
        if plan_id:
            try:integrations.agentctl(w.root,'record',plan_id,role,'failed')
            except Exception:pass
        raise
    finally:gate.close()

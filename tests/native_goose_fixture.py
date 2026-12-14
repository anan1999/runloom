"""Opt-in real native Goose/MCP fixture; fake HTTP model, no paid inference."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading

from harness_workbench.core import Workbench
from harness_workbench.goose import run

SOURCE='''import math
def summarize(rows):
    out=[]
    for row in rows:
        a,b=row['baseline_p95_ms'],row['candidate_p95_ms']
        if any(isinstance(x,bool) or not isinstance(x,(int,float)) or not math.isfinite(x) or x<=0 for x in [a,b]):
            raise ValueError('Invalid time')
        if type(row['quality_passed']) is not bool:raise ValueError('Invalid quality flag')
        out.append({'runtime':row['runtime'],'speedup':a/b,'accepted':row['quality_passed'] and b<a})
    return out
'''


def main(executable):
    counter=[]
    actions=[{'action':'context'},{'action':'write','path':'demo/summary.py','text':SOURCE,'expected_sha256':None},
             {'action':'check'},None,{'action':'context'},
             {'action':'write','path':'demo/review.md','text':'PASS. Fixture-only independent review. No HTP inference was performed. This review is deterministic model-free test data, not a live model result.','expected_sha256':None},
             {'action':'check'},None]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_POST(self):
            body=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            names=[t['function']['name'] for t in body['tools']]
            tool=next((name for name in names if 'workbench' in name),names[0])
            i=len(counter);counter.append({'turn':i,'tools':names,'selected':tool})
            if i<len(actions) and actions[i] is not None:
                message={'role':'assistant','content':None,'tool_calls':[{'id':'call_'+str(i),
                  'type':'function','function':{'name':tool,'arguments':json.dumps(actions[i])}}]}
                reason='tool_calls'
            else:message={'role':'assistant','content':'Fixture implementation and check finished.'};reason='stop'
            payload={'id':'fixture_'+str(i),'object':'chat.completion','created':1,'model':'fixture-model',
                     'choices':[{'index':0,'message':message,'finish_reason':reason}],
                     'usage':{'prompt_tokens':5,'completion_tokens':5,'total_tokens':10}}
            data=json.dumps(payload).encode();self.send_response(200)
            self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)))
            self.end_headers();self.wfile.write(data)
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
    original=Path(__file__).resolve().parents[1]
    try:
        with tempfile.TemporaryDirectory(prefix='hwb-native-fixture-') as temp:
            root=Path(temp)
            shutil.copytree(original/'harness_workbench',root/'harness_workbench')
            shutil.copytree(original/'examples/benchmark-summary/checks',root/'checks')
            (root/'skills').mkdir();(root/'skills/SKILL.md').write_text('Only implement the scoped reporting API; fixture only.\n')
            loader=root/'fixture_loader.py'
            loader.write_text('def configuration(with_key=False):\n    return '+repr({
              'base':'http://127.0.0.1:'+str(server.server_port)+'/v1','models':['fixture-model'],'key':'fixture-only'})+'\n')
            w=Workbench(root)
            spec={'schema_version':1,'goal':'native transport fixture, not a live model result','max_requests':8,
               'selection':{'model':'fixture-model','effort':'low'},
               'protected_paths':['checks/verify_summary.py','checks/verify_review.py','skills/SKILL.md'],
               'phases':[{'role':'implementer','write_paths':['demo/summary.py'],'check':'checks/verify_summary.py'},
                         {'role':'reviewer','write_paths':['demo/review.md'],'check':'checks/verify_review.py'}]}
            task=w.create('native-fixture',spec)
            try:
                result=run(w,task,{'goose_executable':executable,'gateway_loader':str(loader)})
            except Exception:
                print(json.dumps({'fixture_failed':True,'requests':counter,'verification':w.status(task)['verified'],
                                  'events':[{'kind':e['kind'],'detail':e['detail']} for e in w.events(task)]}))
                raise
            assert w.status(task)['stage']==1 and len(counter)==4,(result,counter)
            assert any(e['kind']=='context_read' for e in w.events(task))
            run(w,task,{'goose_executable':executable,'gateway_loader':str(loader)})
            assert w.status(task)['state']=='complete' and len(counter)==8
            print(json.dumps({'passed':True,'scope':'real native Goose and MCP with deterministic HTTP fixture',
                              'paid_model_calls':0,'fixture_requests':len(counter),'same_task':task,
                              'checkpoint_stage':w.status(task)['stage'],'single_harness_all_stages':True}))
    finally:
        server.shutdown();server.server_close();thread.join(timeout=3)


if __name__=='__main__':main(sys.argv[1])

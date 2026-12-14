"""Minimal stdio MCP for a single leased workbench task. No shell or network tools."""
import json
import sys
from .core import Workbench


def serve(root, identity, token):
    workbench=Workbench(root)
    tool={'name':'workbench','description':'Read the complete concise task context, write an owned source file with its expected hash, or run the pinned check.',
          'inputSchema':{'type':'object','properties':{'action':{'enum':['context','write','check']},
             'path':{'type':'string'},'text':{'type':'string'},'expected_sha256':{'type':['string','null']}},
             'required':['action'],'additionalProperties':False}}
    for line in sys.stdin:
        request={}
        try:
            parsed=json.loads(line)
            if not isinstance(parsed,dict):raise ValueError('JSON-RPC object required')
            request=parsed;method=request.get('method');args=request.get('params',{})
            if 'id' not in request:continue
            if method=='initialize':
                result={'protocolVersion':'2024-11-05','capabilities':{'tools':{}},'serverInfo':{'name':'harness-workbench','version':'0.1.0'}}
            elif method=='tools/list':result={'tools':[tool]}
            elif method=='ping':result={}
            elif method=='tools/call':
                if args.get('name')!='workbench':raise ValueError('Unknown tool')
                a=args['arguments'];action=a['action']
                if action=='context':value=workbench.context(identity,token)
                elif action=='check':value=workbench.check(identity,token)
                elif action=='write':value=workbench.write(identity,token,a['path'],a['text'],a.get('expected_sha256'))
                else:raise ValueError('Unsupported action')
                result={'content':[{'type':'text','text':json.dumps(value,ensure_ascii=False)}]}
            else:
                print(json.dumps({'jsonrpc':'2.0','id':request['id'],'error':{'code':-32601,'message':'Unsupported method'}}),flush=True);continue
            print(json.dumps({'jsonrpc':'2.0','id':request['id'],'result':result}),flush=True)
        except json.JSONDecodeError:
            print(json.dumps({'jsonrpc':'2.0','id':None,'error':{'code':-32700,'message':'Invalid JSON'}}),flush=True)
        except Exception as error:
            print(json.dumps({'jsonrpc':'2.0','id':request.get('id'),
                'result':{'content':[{'type':'text','text':json.dumps({'error':str(error)})}],'isError':True}}),flush=True)

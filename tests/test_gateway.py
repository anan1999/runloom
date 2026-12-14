from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
import threading
import unittest
import urllib.error
import urllib.request

from harness_workbench.goose import Gate
import test_core


class GatewayTests(unittest.TestCase):
    setUp=test_core.TaskTests.setUp
    def test_http_failure_blocks_a_second_upstream_call(self):
        calls=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                calls.append(1);self.send_response(503);self.end_headers()
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        lease=self.w.claim(self.id,'goose')
        gate=Gate(self.w,self.id,lease,{'base':'http://127.0.0.1:'+str(server.server_port)+'/v1','key':'fixture-only'},
                  {'model':'fixture','effort':'low'})
        base=gate.start()
        try:
            data=json.dumps({'model':'fixture','messages':[]}).encode()
            for _ in range(2):
                req=urllib.request.Request(base+'/chat/completions',data=data,
                    headers={'Authorization':'Bearer '+gate.token,'Content-Type':'application/json'})
                with self.assertRaises(urllib.error.HTTPError):urllib.request.urlopen(req,timeout=5)
            self.assertEqual(len(calls),1)
            self.assertEqual(self.w.status(self.id)['used'],1)
            self.assertEqual(self.w.status(self.id)['blocked'],1)
        finally:
            gate.close();server.shutdown();server.server_close();thread.join(timeout=3)

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


class ProtocolTests(unittest.TestCase):
    def test_malformed_packet_does_not_break_next_initialize(self):
        with tempfile.TemporaryDirectory() as root:
            command=[sys.executable,'-B','-m','harness_workbench','--root',root,'mcp','not-used','--token','fixture']
            messages='{\n'+json.dumps({'jsonrpc':'2.0','id':1,'method':'initialize','params':{}})+'\n'
            result=subprocess.run(command,input=messages,capture_output=True,text=True,timeout=10)
            self.assertEqual(result.returncode,0,result.stderr)
            responses=[json.loads(line) for line in result.stdout.splitlines()]
            self.assertEqual(responses[0]['error']['code'],-32700)
            self.assertEqual(responses[1]['id'],1)
            self.assertEqual(responses[1]['result']['serverInfo']['name'],'harness-workbench')

import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from harness_workbench.core import Workbench
from harness_workbench import integrations
import test_core


class NamedCheckTests(unittest.TestCase):
    setUp=test_core.TaskTests.setUp

    def test_named_argv_uses_project_cwd_and_pinned_inputs(self):
        spec=dict(self.spec)
        spec['checks']={'project':{'argv':['{python}','-c',"from pathlib import Path;assert Path('skill.md').is_file();print('NAMED_CHECK')"],
                                  'inputs':['skill.md'],'timeout':10}}
        spec['phases']=[{'write_paths':['source.py'],'check':'project'}]
        identity=self.w.create('named',spec);token=self.w.claim(identity,'fixture')
        result=self.w.check(identity,token)
        self.assertTrue(result['passed']);self.assertIn('NAMED_CHECK',result['stdout'])

    def test_named_check_rejects_unpinned_input(self):
        spec=dict(self.spec);spec['checks']={'x':{'argv':['{python}','-c','pass'],'inputs':['untracked.py']}}
        spec['phases']=[{'write_paths':['source.py'],'check':'x'}]
        with self.assertRaises(ValueError):self.w.create('bad-check',spec)

    def test_named_check_rejects_shell_text_and_unbounded_timeout(self):
        for argv,timeout in [('echo unsafe',10),(['{python}','-c','pass'],301)]:
            spec=dict(self.spec);spec['checks']={'x':{'argv':argv,'inputs':['skill.md'],'timeout':timeout}}
            spec['phases']=[{'write_paths':['source.py'],'check':'x'}]
            with self.assertRaises(ValueError):self.w.create('bad-argv',spec)


class ProfileTests(unittest.TestCase):
    def test_generic_profile_round_trip_without_a_model(self):
        source=Path(__file__).resolve().parents[1]
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            for name in ['agents.json','deps.lock.json']:shutil.copy2(source/name,root/name)
            (root/'skillctl.lock.json').write_text('{"fixture":true}')
            shutil.copytree(source/'profiles/software',root/'profiles/software')
            skill=root/'.agents/skills/project-delivery/SKILL.md';skill.parent.mkdir(parents=True)
            shutil.copy2(source/'skills/project-delivery/SKILL.md',skill)
            capabilities=root/'models.json';capabilities.write_text('{"fixture":["low"]}')
            w=Workbench(root)
            routing={'id':'fixture-plan','level':'standard','reasons':['fixture'],
                     'agents':[{'role':'implementer','model':'fixture','effort':'low'}]}
            with patch.object(integrations,'skillctl',return_value={'skills':[]}),patch.object(integrations,'plan',return_value=(routing,{'model':'fixture','effort':'low'})):
                result=integrations.prepare_profile(w,'software',capabilities)
                self.assertEqual(integrations.prepare_profile(w,'software',capabilities)['task_id'],result['task_id'])
            identity=result['task_id'];token=w.claim(identity,'fixture')
            w.write(identity,token,'demo/solution.py',"def unique_items(values):\n if not isinstance(values,list) or any(type(x) is not str for x in values):raise ValueError()\n return {'count':len(values),'unique':sorted(set(values))}\n",None)
            self.assertTrue(w.check(identity,token)['passed']);w.checkpoint(identity,token)
            token=w.claim(identity,'codex');self.assertIn('demo/solution.py',w.context(identity,token)['files'])
            w.write(identity,token,'demo/review.md','PASS. Model-free fixture review: checked input validation, ordering and input preservation. This is not a live harness result.',None)
            self.assertTrue(w.check(identity,token)['passed']);w.checkpoint(identity,token)
            self.assertEqual(w.status(identity)['state'],'complete');self.assertEqual(w.status(identity)['used'],0)

    def test_template_profile_refuses_execution_before_dependency_calls(self):
        with tempfile.TemporaryDirectory() as folder:
            w=Workbench(folder);p=w.root/'profiles/template/profile.json';p.parent.mkdir(parents=True)
            p.write_text('{"template_only":true}')
            with patch.object(integrations,'skillctl') as helper:
                with self.assertRaises(ValueError):integrations.prepare_profile(w,'template','missing-models.json')
                helper.assert_not_called()

    def test_model_capabilities_must_be_supplied(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaises(ValueError):integrations.plan(Path(folder),'task',Path(folder)/'missing.json')

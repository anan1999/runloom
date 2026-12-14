import copy
import json
from pathlib import Path
import tempfile
import unittest

from harness_workbench.core import Workbench,digest


class TaskTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);(self.root/'check.py').write_text('print("PASS")\n')
        (self.root/'skill.md').write_text('pinned\n')
        self.w=Workbench(self.root)
        self.spec={'schema_version':1,'goal':'fixture only','max_requests':2,
           'selection':{'model':'fixture','effort':'low'},'protected_paths':['check.py','skill.md'],
           'phases':[{'write_paths':['source.py'],'check':'check.py'},
                     {'write_paths':['review.md'],'check':'check.py'}]}
        self.id=self.w.create('one',self.spec)

    def checkpoint(self):
        token=self.w.claim(self.id,'fixture');self.w.reserve(self.id,token,'fixture','low')
        self.w.write(self.id,token,'source.py','value=1\n',None)
        self.assertTrue(self.w.check(self.id,token)['passed']);self.w.checkpoint(self.id,token)

    def test_same_request_reattaches_without_reset(self):
        self.checkpoint();self.assertEqual(self.w.create('one',self.spec),self.id)
        self.assertEqual(self.w.status(self.id)['used'],1)

    def test_changed_request_rejected(self):
        spec=copy.deepcopy(self.spec);spec['goal']='different'
        with self.assertRaises(ValueError):self.w.create('one',spec)

    def test_one_owner(self):
        self.w.claim(self.id,'goose')
        with self.assertRaises(ValueError):self.w.claim(self.id,'codex')

    def test_owned_paths_and_cas(self):
        token=self.w.claim(self.id,'fixture')
        with self.assertRaises(ValueError):self.w.write(self.id,token,'review.md','x',None)
        self.w.write(self.id,token,'source.py','x=1',None)
        with self.assertRaises(ValueError):self.w.write(self.id,token,'source.py','x=2',None)

    def test_changed_check_blocks(self):
        token=self.w.claim(self.id,'fixture');(self.root/'check.py').write_text('print("different")')
        with self.assertRaises(ValueError):self.w.check(self.id,token)

    def test_unchecked_and_stale_candidates_cannot_checkpoint(self):
        token=self.w.claim(self.id,'fixture')
        with self.assertRaises(ValueError):self.w.checkpoint(self.id,token)
        self.w.check(self.id,token);self.w.write(self.id,token,'source.py','x=1',None)
        with self.assertRaises(ValueError):self.w.checkpoint(self.id,token)

    def test_harness_switch_preserves_identity_and_budget(self):
        self.checkpoint();token=self.w.claim(self.id,'codex')
        context=self.w.context(self.id,token)
        self.assertEqual(context['task_id'],self.id);self.assertEqual(context['stage'],1)
        self.assertEqual(context['remaining_requests'],1)
        self.assertEqual(context['files']['source.py']['text'],'value=1\n')

    def test_failed_upstream_is_not_retried(self):
        token=self.w.claim(self.id,'goose');n=self.w.reserve(self.id,token,'fixture','low')
        self.w.response(self.id,token,n,None,failed=True)
        with self.assertRaises(ValueError):self.w.reserve(self.id,token,'fixture','low')

    def test_reservation_survives_reopen(self):
        token=self.w.claim(self.id,'goose');self.w.reserve(self.id,token,'fixture','low')
        self.assertEqual(Workbench(self.root).status(self.id)['used'],1)

    def test_changed_snapshot_refuses_continuation(self):
        self.checkpoint();(self.root/'source.py').write_text('tampered')
        with self.assertRaises(ValueError):self.w.claim(self.id,'codex')

    def test_export_requires_stopped_checkpoint(self):
        self.w.claim(self.id,'goose')
        with self.assertRaises(ValueError):self.w.export(self.id)

    def test_capsule_restores_without_native_chat(self):
        self.checkpoint();capsule=self.w.export(self.id)
        dest=Workbench(self.root/'new-host');self.assertEqual(dest.restore(capsule),self.id)
        self.assertEqual(dest.status(self.id)['used'],1)
        self.assertEqual(dest.status(self.id)['stage'],1)
        self.assertEqual(dest.status(self.id)['state'],'archived')
        with self.assertRaises(ValueError):dest.claim(self.id,'codex')

    def test_tampered_capsule_and_existing_conflict(self):
        self.checkpoint();capsule=self.w.export(self.id)
        bad=copy.deepcopy(capsule);bad['payload']['task']['used']=0
        with self.assertRaises(ValueError):Workbench(self.root/'a').restore(bad)
        dest=Workbench(self.root/'b');(dest.root/'source.py').write_text('private change')
        with self.assertRaises(ValueError):dest.restore(capsule)
        self.assertEqual((dest.root/'source.py').read_text(),'private change')

    def test_traversal_and_symlink(self):
        for path in ['../outside','/absolute','.hwb/state.sqlite3','x\\y','C:/x']:
            with self.assertRaises(ValueError):self.w.path(path)
        try:(self.root/'link').symlink_to(self.root/'skill.md')
        except OSError:self.skipTest('Host does not allow creating symlinks')
        with self.assertRaises(ValueError):self.w.path('link')

    def test_original_token_is_fenced_after_handoff(self):
        token=self.w.claim(self.id,'goose');self.w.check(self.id,token);self.w.checkpoint(self.id,token)
        self.w.claim(self.id,'codex')
        with self.assertRaises(ValueError):self.w.write(self.id,token,'review.md','x',None)

    def test_crlf_capsule_is_byte_exact(self):
        token=self.w.claim(self.id,'fixture')
        self.w.write(self.id,token,'source.py','value=1\r\n',None)
        self.w.check(self.id,token);self.w.checkpoint(self.id,token)
        destination=Workbench(self.root/'other')
        destination.restore(self.w.export(self.id))
        self.assertEqual((destination.root/'source.py').read_bytes(),b'value=1\r\n')

    def test_failed_request_cannot_be_sealed_as_success(self):
        token=self.w.claim(self.id,'goose');n=self.w.reserve(self.id,token,'fixture','low')
        self.w.response(self.id,token,n,None,failed=True);self.w.check(self.id,token)
        with self.assertRaises(ValueError):self.w.checkpoint(self.id,token)


if __name__=='__main__':unittest.main()

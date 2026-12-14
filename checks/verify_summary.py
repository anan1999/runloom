"""Frozen acceptance for the reporting API; not editable by the demo worker."""
import importlib.util
import math
from pathlib import Path
import sys


def load(root):
    path=Path(root)/'demo/summary.py'
    spec=importlib.util.spec_from_file_location('candidate_summary',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    return module.summarize


def verify(root):
    summarize=load(root)
    rows=[{'runtime':'onnx','baseline_p95_ms':4.,'candidate_p95_ms':2.,'quality_passed':True},
          {'runtime':'tflite','baseline_p95_ms':4.,'candidate_p95_ms':5.,'quality_passed':True},
          {'runtime':'native','baseline_p95_ms':4.,'candidate_p95_ms':2.,'quality_passed':False}]
    result=summarize(rows)
    assert [x['runtime'] for x in result]==['onnx','tflite','native']
    assert [x['accepted'] for x in result]==[True,False,False]
    assert [x['speedup'] for x in result]==[2.,.8,2.]
    assert summarize([])==[]
    for value in [0,-1,float('nan'),float('inf'),True,'2',None]:
        for field in ['baseline_p95_ms','candidate_p95_ms']:
            bad=dict(rows[0]);bad[field]=value
            try:summarize([bad])
            except ValueError:pass
            else:raise AssertionError('Invalid time accepted: '+repr(value))
    print('SUMMARY_ACCEPTANCE_PASSED 18 cases; synthetic metadata only')


if __name__=='__main__':verify(sys.argv[1])

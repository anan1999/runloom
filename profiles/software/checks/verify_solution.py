"""Small language-neutral-workflow example implemented as a Python check."""
import importlib.util
from pathlib import Path
import sys


def verify(root):
    spec=importlib.util.spec_from_file_location('solution',Path(root)/'demo/solution.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    values=['z','a','z'];before=list(values)
    assert module.unique_items(values)=={'count':3,'unique':['a','z']}
    assert values==before
    assert module.unique_items([])=={'count':0,'unique':[]}
    for invalid in ['text',None,[1],[True],['a',None]]:
        try:module.unique_items(invalid)
        except ValueError:pass
        else:raise AssertionError('Invalid input accepted')
    print('SOFTWARE_PROFILE_CHECK_PASSED')


if __name__=='__main__':verify(sys.argv[1])

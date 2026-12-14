"""Separate final review gate with additional cases and a required written review."""
from pathlib import Path
import sys
from verify_summary import load, verify

root=Path(sys.argv[1]);verify(root)
summarize=load(root)
for bad in ['true',1,None,[],{}]:
    try:summarize([{'runtime':'x','baseline_p95_ms':2,'candidate_p95_ms':1,'quality_passed':bad}])
    except ValueError:pass
    else:raise AssertionError('Invalid quality flag accepted')
equal=summarize([{'runtime':'x','baseline_p95_ms':2,'candidate_p95_ms':2,'quality_passed':True}])
assert equal[0]['accepted'] is False
text=(root/'demo/review.md').read_text()
assert 'PASS' in text and len(text)>80
assert 'HTP' in text
print('INDEPENDENT_REVIEW_ACCEPTANCE_PASSED 6 additional cases')

from pathlib import Path
import sys
from verify_solution import verify

root=Path(sys.argv[1]);verify(root)
review=(root/'demo/review.md').read_text()
assert 'PASS' in review and len(review)>80
print('SOFTWARE_REVIEW_CHECK_PASSED')

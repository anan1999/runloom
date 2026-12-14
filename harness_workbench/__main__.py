from .cli import main
import json
import sys
try:
    main()
except (ValueError,FileNotFoundError) as error:
    print(json.dumps({'error':str(error)}),file=sys.stderr)
    raise SystemExit(2)

"""NC24 one neutral source-admission attempt only; no scientific scoring."""
import json
import sys
from prior import Prior

if __name__ == '__main__':
    if len(sys.argv) != 1:
        raise SystemExit('NC24 qualification accepts no input arguments')
    try:
        p = Prior()
        result = p.qualify_neutral()
        print(json.dumps(result, ensure_ascii=False, sort_keys=True, allow_nan=False), flush=True)
    except Exception as exc:
        print(json.dumps({'status': 'UNQUALIFIED', 'error_type': type(exc).__name__, 'reason': str(exc),
                          'semantic_evidence': False}, ensure_ascii=False, allow_nan=False), flush=True)
        raise SystemExit(1)

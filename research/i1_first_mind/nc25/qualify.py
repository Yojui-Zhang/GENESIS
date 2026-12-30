"""NC25 one fixed neutral source qualification; not research extraction."""
import json
import sys
from representation import Representation


def emit(kind, **fields):
    print(json.dumps(dict(kind=kind,**fields),ensure_ascii=False,sort_keys=True,allow_nan=False),flush=True)

if __name__ == '__main__':
    if len(sys.argv) != 1:
        raise SystemExit('NC25 qualification accepts no input arguments')
    try:
        r=Representation()
        emit('metadata',metadata=r.metadata(),actual_forwards=r.forward_count,semantic_evidence=False)
        samples=[]
        for repeats in (1,6,12):
            d=r.qualify_neutral(repeats);samples.append(d);emit('qualify_item',**d)
        emit('summary',status='QUALIFIED_LOCAL_REPRESENTATION',actual_forwards=r.forward_count,
             max_item_cpu_ns=max(x['cpu_ns'] for x in samples),max_item_wall_ns=max(x['wall_ns'] for x in samples),
             load_cpu_ns=r.metadata()['load_cpu_ns'],load_wall_ns=r.metadata()['load_wall_ns'],
             max_tokens=max(x['token_count'] for x in samples),peak_rss_kib=r.metadata()['peak_rss_kib'],
             dim=1024,semantic_evidence=False)
    except Exception as e:
        emit('failure',status='UNQUALIFIED',error_type=type(e).__name__,reason=str(e),semantic_evidence=False)
        raise SystemExit(1)

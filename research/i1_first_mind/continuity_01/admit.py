"""Static independent case admission: no target binary, candidate import or experiment."""
import hashlib,itertools,json,re,sys
from pathlib import Path
OPS=('STATUS','RECALL','EXPLAIN')
PAIRS=('XY','YZ','XZ')
H=tuple(itertools.product(itertools.permutations(OPS),('forward','reverse')))
SC=('complete','complete','partial','partial','correction','correction','contradiction','contradiction')
raw=Path(sys.argv[1]).read_bytes()
j=json.loads(raw)
errors=[]; rows=[]
def ck(x,msg):
    if not x: errors.append(msg)
def order(m,d,p):
    q=tuple(m['XYZ'.index(x)] for x in p)
    return q if d=='forward' else q[::-1]
def phrase(s):
    return isinstance(s,str) and 0<len(s.encode('utf8'))<=256 and bool(s.strip()) and not any(ord(x)<32 or 127<=ord(x)<=159 for x in s)
ck(isinstance(j,dict) and set(j)=={'seed','cases'} and isinstance(j.get('seed'),str) and bool(re.fullmatch('[0-9a-f]{64}',j['seed'])),'fixed seed/schema')
cs=j.get('cases',[])
ck(isinstance(cs,list) and len(cs)==8 and [c.get('id') for c in cs]==[f'C{i:02}' for i in range(1,9)],'formal 8 fixed IDs')
ck(tuple(c.get('scenario') for c in cs)==SC,'balanced scenario order')
ck(len({c.get('epoch') for c in cs})==8,'fresh independent epochs')
all_names=set()
for c in cs:
    cid=c['id']
    ck(set(c)=={'id','owner','epoch','tokens','phrases','mapping','direction','scenario','demo_order'},cid+' exact schema')
    t,p,m,d,sc,seq=(c[k] for k in ('tokens','phrases','mapping','direction','scenario','demo_order'))
    ck(c['owner'] in ('A','B','test') and isinstance(c['epoch'],str) and bool(re.fullmatch('[A-Za-z0-9_.-]{1,48}',c['epoch'])),cid+' legal native identity and no overlap with deterministic cut suffix')
    ck(isinstance(t,list) and len(t)==len(set(t))==3 and all(isinstance(x,str) and bool(re.fullmatch('[A-Za-z][A-Za-z0-9_-]{2,31}',x)) and x.upper() not in OPS for x in t),cid+' opaque tokens')
    ck(not (all_names & set(t)),cid+' independent token vocabulary')
    all_names.update(t)
    ck(isinstance(p,list) and len(p)==len(set(p))==3 and all(phrase(x) for x in p) and not(set(t)&set(p)),cid+' valid exact native phrases')
    ck(isinstance(m,list) and len(m)==3 and set(m)==set(OPS) and d in ('forward','reverse'),cid+' finite bijection/direction')
    ck(seq==['XY','XY'] if sc=='contradiction' else isinstance(seq,list) and len(seq)==3 and set(seq)==set(PAIRS),cid+' prospective demo schedule')
    if not(isinstance(seq,list) and all(x in PAIRS for x in seq) and len(m)==3 and set(m)==set(OPS) and d in ('forward','reverse')):continue
    h=list(H);trace=[]
    for i,q in enumerate(seq):
        o=order(m,d,q)
        if sc=='contradiction' and i==1:o=o[::-1]
        h=[(a,b) for a,b in h if order(a,b,q)==o]
        trace.append(len(h))
    ck(trace==([2,0] if sc=='contradiction' else [2,1,1]),cid+' true finite learning/contradiction identifiable')
    # Each actual pair consumes two native opportunities, plus <=4 post-cut
    # confirmations/work invocations per pair; no extra activity at restore.
    ck(2*len(seq)+8<=24,cid+' conservative formal actual horizon')
    rows.append({'id':cid,'scenario':sc,'candidate_counts':trace,'cut1_count':trace[0] if sc=='partial' else trace[-1],'cut2_count':trace[-1] if sc=='partial' else None})
out={'status':'PASS' if not errors else 'INSUFFICIENT_DURABLE_LEARNING_SOURCE','input_sha256':hashlib.sha256(raw).hexdigest(),'static_only':True,'case_count':len(cs),'diagnostics':rows,'errors':errors}
Path('CASE_ADMISSION.json').write_text(json.dumps(out,indent=2)+'\n')
print(json.dumps(out))
sys.exit(0 if not errors else 1)

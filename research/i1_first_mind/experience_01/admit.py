"""Static independent EXPECTED EXPERIENCE scenario qualification. No native code or model import."""
import hashlib,itertools,json,re,sys
from pathlib import Path
raw=Path(sys.argv[1]).read_bytes();j=json.loads(raw);errors=[];ds=[]
def ck(ok,name):
    if not ok:errors.append(name)
OPS=('STATUS','RECALL','EXPLAIN');pairs=('XY','YZ','XZ');H=tuple(itertools.product(itertools.permutations(OPS),('forward','reverse')))
SC=('unique','unique','partial','partial','ordered_history','ordered_history','contradiction','stale_correction')
def order(m,d,p):
    s=tuple(m['XYZ'.index(x)] for x in p);return s if d=='forward' else s[::-1]
def phrase(x):return isinstance(x,str) and 0<len(x.encode('utf8'))<=256 and any(c!=' ' for c in x) and not any(ord(c)<32 or 127<=ord(c)<=159 for c in x)
ck(isinstance(j,dict) and set(j)=={'seed','cases'} and isinstance(j.get('seed'),str) and bool(re.fullmatch('[0-9a-f]{64}',j['seed'])),'fixed exact independent root/seed')
cs=j.get('cases',[]);ck(isinstance(cs,list) and len(cs)==8 and [x.get('id') for x in cs]==[f'C{i:02}' for i in range(1,9)],'exact eight independent formal case ids')
ck(tuple(x.get('scenario') for x in cs)==SC,'exact per-case category contract')
ck(len({x.get('epoch') for x in cs})==8,'independent unique epochs')
for c in cs:
    cid=c['id'];ck(set(c)=={'id','owner','epoch','tokens','phrases','mapping','direction','scenario','demo_order'},cid+' exact schema')
    t,p,m,d,sc,seq=(c[k] for k in ('tokens','phrases','mapping','direction','scenario','demo_order'))
    ck(c['owner'] in ('A','B','test') and isinstance(c['epoch'],str) and bool(re.fullmatch('[A-Za-z0-9_.-]{1,55}',c['epoch'])),cid+' legal owner epoch')
    ck(isinstance(t,list) and len(t)==len(set(t))==3 and all(isinstance(x,str) and bool(re.fullmatch('[A-Za-z][A-Za-z0-9_-]{2,31}',x)) and x.upper() not in OPS for x in t),cid+' opaque symbols')
    ck(isinstance(p,list) and len(p)==len(set(p))==3 and all(phrase(x) for x in p) and not(set(t)&set(p)),cid+' explicit exact native phrases')
    ck(isinstance(m,list) and len(m)==3 and set(m)==set(OPS) and d in ('forward','reverse'),cid+' bijective finite mapping and rule')
    if sc=='partial':ck(isinstance(seq,list) and len(seq)==1 and seq[0] in pairs,cid+' one complete partial demonstration')
    elif sc=='contradiction':ck(seq==['XY','XY'],cid+' exact same pair contradiction')
    else:ck(isinstance(seq,list) and len(seq)==3 and set(seq)==set(pairs),cid+' 3 complete unique demonstration pairs in own order')
    h=list(H);trace=[]
    if isinstance(seq,list) and all(x in pairs for x in seq) and len(m)==3 and set(m)==set(OPS) and d in ('forward','reverse'):
        for i,q in enumerate(seq):
            o=order(m,d,q)
            if sc=='contradiction' and i==1:o=o[::-1]
            h=[(a,b) for a,b in h if order(a,b,q)==o];trace.append(len(h))
        expect=[2] if sc=='partial' else [2,0] if sc=='contradiction' else [2,1,1]
        ck(trace==expect,cid+' prospective actual native order hypothesis evidence identifiable')
        ds.append({'id':cid,'scenario':sc,'candidate_counts':trace,'order':seq,'known_final':len(h)==1})
if len(cs)==8:
    a,b=cs[4:6];ck(all(a[k]==b[k] for k in ('tokens','mapping','direction')) and a['demo_order']!=b['demo_order'] and a['demo_order'][0]!=b['demo_order'][0] and a['epoch']!=b['epoch'],'same final ability and distinct real historical acquisition order')
report={'status':'PASS' if not errors else 'INSUFFICIENT_AUTOBIOGRAPHICAL_EVIDENCE','input_sha256':hashlib.sha256(raw).hexdigest(),'case_count':len(cs),'static_only':True,'diagnostics':ds,'errors':errors};Path('CASE_ADMISSION.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'status':report['status'],'errors':errors}));sys.exit(0 if not errors else 1)

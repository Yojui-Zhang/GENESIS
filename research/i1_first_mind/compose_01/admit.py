"""Static prospective independent COMPOSE-01 input qualification; no native/model import or run."""
import collections,hashlib,itertools,json,re,sys
from pathlib import Path
raw=Path(sys.argv[1]).read_bytes();j=json.loads(raw);errors=[];rows=[]
def ck(x,why):
    if not x:errors.append(why)
OPS=('STATUS','RECALL','EXPLAIN');D=('XY','YZ','XZ');H=('YX','ZY','ZX','XX','YY','ZZ')
ALL=list(itertools.product(itertools.permutations(OPS),('forward','reverse')))
def result(mapping,direction,pair):
    a=tuple(mapping['XYZ'.index(t)] for t in pair)
    return a if direction=='forward' else a[::-1]
def valid_phrase(s):return isinstance(s,str) and 0<len(s.encode('utf8'))<=256 and any(c!=' ' for c in s) and not any(ord(c)<32 or 127<=ord(c)<=159 for c in s)
ck(isinstance(j,dict) and set(j)=={'seed','cases'},'exact independent fixture root')
ck(isinstance(j.get('seed'),str) and bool(re.fullmatch('[0-9a-f]{64}',j['seed'])),'preserved blind independent 256-bit seed')
cases=j.get('cases',[]);ck(isinstance(cases,list) and len(cases)==8 and [x.get('id') for x in cases]==[f'C{i:02}' for i in range(1,9)],'exact eight ordered independent cases')
ck(collections.Counter(x.get('direction') for x in cases)=={'forward':4,'reverse':4},'four both rules')
ck(len({x.get('epoch') for x in cases})==8,'fresh independent owner epochs')
for c in cases:
    cid=c['id'];ck(set(c)=={'id','owner','epoch','tokens','phrases','mapping','direction','held_order'},cid+' exact case')
    ck(c['owner'] in ('A','B','test') and isinstance(c['epoch'],str) and bool(re.fullmatch('[A-Za-z0-9_.-]{1,55}',c['epoch'])),cid+' native identity and epoch')
    t=c['tokens'];p=c['phrases'];m=c['mapping'];d=c['direction'];h=c['held_order']
    ck(isinstance(t,list) and len(t)==len(set(t))==3 and all(isinstance(x,str) and bool(re.fullmatch('[A-Za-z][A-Za-z0-9_-]{2,31}',x)) and x.upper() not in OPS for x in t),cid+' exact distinct opaque tokens')
    ck(isinstance(p,list) and len(p)==len(set(p))==3 and all(valid_phrase(x) for x in p) and not(set(t)&set(p)),cid+' three distinct explicit native phrases no token collision')
    ck(isinstance(m,list) and len(m)==3 and set(m)==set(OPS) and d in ('forward','reverse'),cid+' bijective opaque teacher mapping')
    ck(isinstance(h,list) and len(h)==len(set(h))==6 and set(h)==set(H) and not set(h)&set(D),cid+' six true held pairs')
    if not (len(m)==3 and set(m)==set(OPS) and d in ('forward','reverse')):continue
    ds=[(x,result(m,d,x)) for x in D];after=[];cands=ALL
    for pair,o in ds:
        cands=[(a,b) for a,b in cands if result(a,b,pair)==o];after.append(len(cands))
        if len(after)==1:ck(len(cands)>1 and any(len({result(a,b,q) for a,b in cands})>1 for q in H),cid+' real ambiguity after first complete demo')
    ck(len(cands)==1 and cands[0]==(tuple(m),d),cid+' unique identified by three fixed demos')
    oracle=[result(m,d,q) for q in h];fixed=[result(m,'forward',q) for q in h];b1=sum(a==b for a,b in zip(oracle,fixed));ck(b1==(6 if d=='forward' else 3),cid+' real reverse distinguishability from extra-info fixed forward')
    rows.append({'id':cid,'direction':d,'candidate_counts':after,'held_pairs':h,'b1_exact_count':b1,'max_native_work':18,'source_only_math':True})
pairs=[]
for a,b in itertools.combinations(cases,2):
    if a.get('tokens')==b.get('tokens') and (a.get('mapping'),a.get('direction'))!=(b.get('mapping'),b.get('direction')):pairs.append((a['id'],b['id']))
ck(any(len(set(x+y))==4 for x,y in itertools.combinations(pairs,2)),'at least two distinct disjoint paired owners same opaque name/different interpretation')
report={'status':'PASS' if not errors else 'COMPOSITION_ADMISSION_FAIL','input_sha256':hashlib.sha256(raw).hexdigest(),'actual_source_review_only':True,'case_count':len(cases),'paired':pairs,'diagnostics':rows,'errors':errors}
Path('CASE_ADMISSION.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n');print(json.dumps({'status':report['status'],'pairs':pairs,'errors':errors}));sys.exit(0 if not errors else 1)

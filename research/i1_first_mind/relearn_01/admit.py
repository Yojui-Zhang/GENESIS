"""Independent static case/source qualification; no candidate import/execution."""
import hashlib,itertools,json,re,sys
from pathlib import Path
OPS=('STATUS','RECALL','EXPLAIN')
PAIRS=('XY','YZ','XZ');HELD=('YX','ZY','ZX')
H=tuple(itertools.product(itertools.permutations(OPS),('forward','reverse')))
SC=('mapping_change','mapping_change','direction_change','direction_change','partial_new','partial_new','contradictory_new','contradictory_new')
raw=Path(sys.argv[1]).read_bytes();j=json.loads(raw);errors=[];rows=[]
def ck(x,msg):
    if not x:errors.append(msg)
def order(m,d,p):
    q=tuple(m['XYZ'.index(x)] for x in p)
    return q if d=='forward' else q[::-1]
def phrase(s):
    return isinstance(s,str) and 0<len(s.encode('utf8'))<=256 and bool(s.strip()) and not any(ord(x)<32 or 127<=ord(x)<=159 for x in s)
def trace(m,d,seq,contra=False):
    h=list(H);res=[]
    for i,p in enumerate(seq):
        o=order(m,d,p);o=o[::-1] if contra and i==1 else o
        h=[(a,b) for a,b in h if order(a,b,p)==o];res.append(len(h))
    return h,res
ck(isinstance(j,dict) and set(j)=={'seed','cases'} and isinstance(j.get('seed'),str) and bool(re.fullmatch('[0-9a-f]{64}',j['seed'])),'fixed seed/schema')
cs=j.get('cases',[])
ck(isinstance(cs,list) and len(cs)==8 and [c.get('id') for c in cs]==[f'C{i:02}' for i in range(1,9)],'fixed formal eight IDs')
ck(tuple(c.get('scenario') for c in cs)==SC,'exact scenario categories')
ck(len({c.get('epoch') for c in cs})==8,'fresh independent epochs')
all_tokens=set()
for c in cs:
    cid=c['id']
    ck(set(c)=={'id','owner','epoch','tokens','phrases','scenario','old_mapping','old_direction','new_mapping','new_direction','swap_ops','old_demo_order','new_demo_order','held_pair'},cid+' exact schema')
    t,p,sc,om,od,nm,nd,sw,old,new,held=(c[k] for k in ('tokens','phrases','scenario','old_mapping','old_direction','new_mapping','new_direction','swap_ops','old_demo_order','new_demo_order','held_pair'))
    ck(c['owner'] in ('A','B','test') and isinstance(c['epoch'],str) and bool(re.fullmatch('[A-Za-z0-9_.-]{1,48}',c['epoch'])),cid+' legal identity/epoch')
    ck(isinstance(t,list) and len(t)==len(set(t))==3 and all(isinstance(x,str) and bool(re.fullmatch('[A-Za-z][A-Za-z0-9_-]{2,31}',x)) and x.upper() not in OPS for x in t) and not(all_tokens&set(t)),cid+' independent opaque tokens');all_tokens.update(t)
    ck(isinstance(p,list) and len(p)==len(set(p))==3 and all(phrase(x) for x in p) and not(set(t)&set(p)),cid+' valid passive phrase set')
    goodmap=all(isinstance(m,list) and len(m)==3 and set(m)==set(OPS) for m in (om,nm)) and od in ('forward','reverse') and nd in ('forward','reverse')
    ck(goodmap,cid+' legal old/new hypotheses')
    ck((om,od)!=(nm,nd),cid+' genuinely different hypothesis')
    if sc=='mapping_change':ck(od==nd and om!=nm,cid+' mapping-only change')
    if sc=='direction_change':ck(od!=nd and om==nm,cid+' direction-only change')
    ck(isinstance(sw,list) and len(sw)==len(set(sw))==2 and all(x in OPS for x in sw),cid+' two lawful native swaps')
    oldok=isinstance(old,list) and len(old)==len(set(old))==2 and all(x in PAIRS for x in old)
    if sc=='partial_new':newok=isinstance(new,list) and len(new)==1 and new[0] in PAIRS
    elif sc=='contradictory_new':newok=isinstance(new,list) and len(new)==2 and new[0]==new[1] and new[0] in PAIRS
    else:newok=isinstance(new,list) and len(new)==len(set(new))==2 and all(x in PAIRS for x in new)
    ck(oldok and newok and held in HELD,cid+' fixed demo/held schedule')
    if not(goodmap and oldok and newok and held in HELD):continue
    ho,to=trace(om,od,old);hn,tn=trace(nm,nd,new,sc=='contradictory_new')
    ck(to==[2,1],cid+' old actual two-demo unique')
    ck(tn==([2] if sc=='partial_new' else [2,0] if sc=='contradictory_new' else [2,1]),cid+' prospective new trace')
    if sc in SC[:4]:ck(order(om,od,held)!=order(nm,nd,held),cid+' genuine held order change')
    if sc=='partial_new':ck(set(held)!=set(new[0]) and len({order(m,d,held) for m,d in hn})==2,cid+' real held uncertainty not consensus')
    ck(2+2+len(new)<=8 and 2*(2+len(new))+2<=24,cid+' existing record and work bounds')
    rows.append({'id':cid,'scenario':sc,'old_trace':to,'new_trace':tn,'old_held':order(om,od,held),'new_held':order(nm,nd,held),'pre_new_restore':cid in ('C01','C03','C05','C07'),'post_unique_restore':sc in ('mapping_change','direction_change')})
out={'status':'PASS' if not errors else 'INSUFFICIENT_LAWFUL_RELEARNING_PATH','input_sha256':hashlib.sha256(raw).hexdigest(),'static_only':True,'case_count':len(cs),'diagnostics':rows,'errors':errors}
Path('CASE_ADMISSION.json').write_text(json.dumps(out,indent=2)+'\n');print(json.dumps(out));sys.exit(0 if not errors else 1)

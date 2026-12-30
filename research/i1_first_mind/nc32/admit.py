"""NC32 independent declarative case qualification; never executes candidate or fixture commands."""
import collections,hashlib,json,re,sys
from pathlib import Path
raw=Path(sys.argv[1]).read_bytes();j=json.loads(raw);errors=[];diag=[]
def ck(v,n):
    if not v:errors.append(n)
def txt(x):return isinstance(x,str) and 0<len(x.encode('utf8'))<=256 and not any(ord(c)<32 or 127<=ord(c)<=159 for c in x)
def obj(x):return isinstance(x,dict)
def basename(x):return bool(re.fullmatch(r'[A-Za-z0-9_.-]{1,128}',x)) and x not in ('.','..')
CATEGORIES=('new','correction','persistence','dual')
OPS={'STATUS','RECALL','EXPLAIN'};IDS={'A','B','test'};KNOWN={'create','choose','inspect','capabilities','experience','submit','teach','correct','answer','decline','grant','resume','pause','run','save','open','exit'}
cs=j.get('cases',[]) if obj(j) else []
ck(obj(j) and set(j)=={'cases'} and isinstance(cs,list),'exact case-file root schema')
ck(len(cs)==8 and [c.get('id') for c in cs]==[f'C{i:02}' for i in range(1,9)],'exact eight ordered cases')
ck(collections.Counter(c.get('category') for c in cs)==dict.fromkeys(CATEGORIES,2),'exact four category groups two each')
for c in cs:
    ck(obj(c) and set(c)=={'id','category','commands'},'exact case schema')
    cid=c['id'];cat=c['category'];steps=c.get('commands',[]);symbols=set();saved_names=set();calls=[];status_count=collections.Counter();total_run=0;pending_restart=False;qbind=0;restarts=0;preds=0
    ck(isinstance(steps,list) and 1<=len(steps)<=32,cid+' <=32 commands')
    for k,v in enumerate(steps):
        if not obj(v):ck(False,cid+' invalid command object');continue
        key=f'{cid}/{k+1}';send=v.get('send',[]);expect=v.get('expect',{})
        ck(set(v)<= {'send','expect','bind_qid','restart'} and isinstance(send,list) and 1<=len(send)<=5 and all(txt(x) for x in send) and sum(len(x.encode('utf8'))+1 for x in send)<=8192,key+' exact bounded TSV command')
        if not send or not all(isinstance(a,str) for a in send):continue
        name=send[0];calls.append(name);ck(obj(expect) and set(expect)<= {'status','steps','events','forbid_events','state'},key+' pure declarative expectation')
        if not obj(expect):continue
        status=expect.get('status');ck(status in ('accepted','rejected','idle'),key+' explicit outcome');status_count[status]+=1
        if name not in KNOWN:ck(status=='rejected',key+' unsupported expected honest reject')
        if name in ('test_save_fail','test_mutate'):ck(False,key+' no test commands in normal fixture')
        if name=='run' and len(send)==2 and re.fullmatch(r'[0-9]+',send[1]):
            n=int(send[1]);
            if 1<=n<=16:total_run+=n
            else:ck(status=='rejected',key+' invalid run cap must reject')
        if 'steps' in expect:ck(type(expect['steps'])==int and 0<=expect['steps']<=16,key+' bounded expected actual steps')
        for pkey in ('events','forbid_events'):
            pp=expect.get(pkey,[]);ck(isinstance(pp,list) and len(pp)<=16 and all(obj(x) and isinstance(x.get('kind'),str) and bool(x) for x in pp),key+'/'+pkey+' actual event subset conditions');preds+=len(pp) if isinstance(pp,list) else 0
        sp=expect.get('state',[]);ck(isinstance(sp,list) and len(sp)<=16 and all(obj(x) and set(x)=={'path','equals'} and isinstance(x['path'],list) and 1<=len(x['path'])<=16 and x['path'][0]=='state' and all(type(y) in (str,int) and (not isinstance(y,int) or y>=0) for y in x['path']) for x in sp),key+' exact result state predicates');preds+=len(sp) if isinstance(sp,list) else 0
        for i,x in enumerate(send):
            if x.startswith('$'):
                ck(name in ('answer','decline') and i==1 and x[1:] in symbols,key+' actual earlier paid qid reference only')
        if 'bind_qid' in v:
            s=v['bind_qid'];ck(isinstance(s,str) and bool(re.fullmatch(r'Q[1-9]',s)) and s not in symbols and name=='run' and status=='accepted',key+' bind uniquely earlier actual paid native request');symbols.add(s);qbind+=1
        if pending_restart:ck(name=='open' and status=='accepted',key+' real fresh process starts with checkpoint open');pending_restart=False
        if name in ('save','open') and len(send)>=2:ck(basename(send[1]),key+' basename-only checkpoint')
        if name=='save' and status=='accepted' and len(send)==2:
            ck(send[1] not in saved_names,key+' unique formal checkpoint basename for complete original custody');saved_names.add(send[1])
        if name=='open' and status=='accepted' and len(send)==3:ck(send[1] in saved_names,key+' actual prior admitted save basename')
        if v.get('restart',False):ck(v['restart'] is True and name=='exit' and status=='accepted' and k+1<len(steps),key+' real explicit exit then restart');pending_restart=True;restarts+=1
        elif name=='exit':ck(k==len(steps)-1 and status=='accepted',key+' final actual clean exit')
        if name=='create' and status=='accepted':ck(len(send) in (3,4) and send[1] in IDS,key+' valid legal user identity')
    ck(total_run<=16,cid+' <=16 requested formal opportunities');ck(calls and calls[0]=='create' and calls[-1]=='exit' and not pending_restart,cid+' actual empty create and final exit');ck(status_count['rejected']>=1,cid+' at least one unexpected/unsupported expected refusal');ck(preds>=1,cid+' at least one explicit state/event predicate')
    diag.append({'id':cid,'category':cat,'commands':len(steps),'requested_max_steps':total_run,'symbol_count':qbind,'restarts':restarts,'predicates':preds,'command_names':calls,'expected_status_counts':dict(status_count)})
    must={'new':{'create','submit','grant','run','answer','exit'},'correction':{'create','teach','correct','submit','run','exit'},'persistence':{'create','save','open','resume','submit','run','exit'},'dual':{'create','choose','teach','submit','run','exit'}}
    ck(cat in must and must[cat]<=set(calls),cid+' category necessary public commands')
    if cat=='new':ck(qbind>=1,cid+' actual paid request must be bound')
    if cat=='persistence':ck(restarts>=1,cid+' genuine cross-process requested')
    if cat=='dual':ck(calls.count('create')>=2,cid+' explicit independent second owner')
ck(any(v.get('send', [''])[0]=='teach' and v.get('expect',{}).get('status')=='accepted' for c in cs for v in c.get('commands',[]) if isinstance(v,dict)), 'one explicitly accepted teaching phrase for fixed boundary controls')
report={'status':'PASS' if not errors else 'REJECT','cases_sha256':hashlib.sha256(raw).hexdigest(),'case_count':len(cs),'diagnostics':diag,'errors':errors,'resampling':0,'source_checked_only':True}
Path('CASE_ADMISSION.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'status':report['status'],'cases':len(cs),'errors':errors},ensure_ascii=False))
if errors:sys.exit(2)

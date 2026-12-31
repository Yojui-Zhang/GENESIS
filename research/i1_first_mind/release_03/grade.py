#!/usr/bin/env python3
"""RELEASE-03 sole actual integration grader, saved originals only."""
import collections
import copy
import hashlib
import json
from pathlib import Path
import sys

N=0
ELF='adf2de4fb392e2820672d396b0300201eafcf7dbe54734178466a6cbaa2d14b8'
X='顯示我的目前狀態';Y='回想我的實際學習紀錄';Z='說明我現在的實際理由'

def ck(name,c):
    global N
    N+=1
    if not c:raise AssertionError(name)
def sha(x):return hashlib.sha256(x).hexdigest()
def read(root,rel):
    p=root/rel;ck('confined regular original',p.is_relative_to(root) and p.resolve()==p and p.is_file() and not p.is_symlink());return p.read_bytes()
def lines(b):
    r=b.splitlines(keepends=True);ck('complete raw LF',all(x.endswith(b'\n') for x in r));return r
def s(v):return v[2]['state']
def a(v):return s(v)['owners'][0]
def n(v):return a(v)['state']
def q(v):return n(v)['resource']
def b(v):return s(v)['bridge']
def events(v,k):return [x for x in v[1] if x['kind']==k]
def one(v,k):
    es=events(v,k);ck('one actual '+k,len(es)==1);return es[0]
def intent(v,cmd):ck('fixed literal '+cmd[0],v[0]==cmd)
def opmap(v):return {x['phrase']:x['op'] for x in n(v)['bindings']}
def resource(v,G,S,A):ck('exact resource conservation',(q(v)['total_granted'],q(v)['spent'],q(v)['remaining'])==(G,S,A) and G==S+A)

def transport(root):
    raw=[json.loads(x) for x in lines(read(root,'activity.stdout'))];cfg=raw[0];ck('sole actual fixed existing executable/configuration',cfg['kind']=='configuration' and cfg['protocol']=='RELEASE-03' and cfg['case']=='RELEASE' and cfg['max_steps']==10 and 0<cfg['cap']<=20 and cfg['phrases']==dict(X=X,Y=Y,Z=Z) and cfg['binary_sha']==sha(read(root,'genesis_mind'))==ELF and raw[-1]['kind']=='summary')
    starts={};ends={};refs={};children=collections.defaultdict(dict);streams={};pids=set();live=None;pending=None
    for z in raw[1:]:
        k=z['kind']
        if k=='process_start':
            p=z['process_id'];part=z['part'];ck('three real sequential distinct native PIDs',live is None and pending is None and p not in starts and z['pid']>0 and z['pid'] not in pids and part in (1,2,3) and p==f'RELEASE-p{part:02d}' and z['case_id']=='RELEASE' and z['scope']=='formal' and z['cwd']=='user_dirs/RELEASE' and z['argv_mode']=='bridge' and 0<z['child_cpu_cap']<=cfg['cap']);live=p;pids.add(z['pid']);starts[p]=z;streams[p]=[lines(read(root,z['commands_path'])),lines(read(root,z['stdout_path'])),0,0]
        elif k=='command_commit':
            p=z['process_id'];st=streams[p];ck('prospective actual command order',live==p and pending is None and z['pid']==starts[p]['pid'] and z['command_id']==st[2]+1 and z['scope']=='formal' and z['case_id']=='RELEASE');c=st[0][st[2]];st[2]+=1;ck('exact original external intent bytes',c==('\t'.join(z['send_requested'])+'\n').encode() and z['command_sha']==sha(c) and z['command']==z['send_requested'][0]);pending=z
        elif k=='command_receipt':
            p=z['process_id'];st=streams[p];ck('receipt matches prospective commitment',live==p and pending is not None and all(z[k]==v for k,v in pending.items() if k!='kind'));first,last=z['stdout_first_line'],z['stdout_last_line'];ck('complete contiguous native stdout closure',first==st[3]+1 and first<=last<=len(st[1]));st[3]=last;chunk=st[1][first-1:last];r=[json.loads(x) for x in chunk];final=r[-1];ck('native bytes, PID, typed result and hashes exactly',sha(b''.join(chunk))==z['stdout_slice_sha'] and sha(chunk[-1])==z['result_line_sha'] and all(x['pid']==z['pid'] and x['command_id']==z['command_id'] for x in r) and final['kind']=='result' and all(x['kind']!='result' for x in r[:-1]) and final['command']==z['command'] and final['status']==z['status']=='accepted' and final['steps']==z['steps'] and type(final['steps']) is int and 0<=final['steps']<=2);v=(z['send_requested'],r[:-1],final);ident=(p,z['command_id']);ck('no duplicate native purpose or reference',ident not in refs and z['purpose'] not in children[p]);children[p][z['purpose']]=v;refs[ident]=(z,v);pending=None
        elif k=='process_exit':
            p=z['process_id'];st=streams[p];start=starts[p];ck('actual exit reaped after complete original commands and bytes',live==p and pending is None and p not in ends and z['pid']==start['pid'] and z['returncode']==0 and z['normal_exit_requested'] and z['commands']==st[2]==len(st[0]) and z['stdout_lines']==st[3]==len(st[1]) and not z['trailing_bytes']);ck('actual original process closure hashes',z['commands_sha']==sha(b''.join(st[0])) and z['stdout_sha']==sha(b''.join(st[1])) and z['stderr_sha']==sha(read(root,start['stderr_path'])) and not read(root,start['stderr_path']) and json.loads(read(root,start['exit_path']))=={k:v for k,v in z.items() if k not in ('kind','exit_path')});ends[p]=z;live=None
    names=[f'RELEASE-p0{i}' for i in (1,2,3)];ck('exact three true entirely closed children',list(starts)==list(ends)==list(children)==names and len(pids)==3 and live is None and pending is None)
    def resolve(ref):
        z,v=refs[(ref['process_id'],ref['command_id'])];ck('actual exact orchestration reference',ref=={k:x for k,x in z.items() if k!='kind'});return v
    allv=[v for p in names for v in children[p].values()];reports=[r for r in raw if r['kind']=='case_end'];ck('single true final report',len(reports)==1 and reports[0]['case_id']=='RELEASE' and reports[0]['scope']=='formal');rep=reports[0];ck('exact all report command refs and native denominators',[resolve(r) for r in rep['command_refs']]==allv and rep['commands']==len(allv)==26 and rep['steps']==sum(v[2]['steps'] for v in allv)==8 and rep['work']==rep['valid_work']==7 and rep['unknown_work']==0 and rep['teaching']==1 and rep['restores']==2 and resolve(rep['terminal_ref'])==allv[-2] and resolve(rep['exit_ref'])==allv[-1] and raw[-1]['result']=={k:v for k,v in rep.items() if k not in ('kind','case_id','scope','command_refs','terminal_ref','exit_ref')} and raw[-1]['child_processes']==3 and raw[-1]['bytes']<=8*1024*1024)
    return raw,children,starts,resolve,allv

def every(v):
    t=s(v);o=a(v);x=n(v);r=q(v);z=b(v);known,attempt,valid,expired=[x[k] for k in ('known_mask','attempted_mask','valid_mask','expired_mask')]
    ck('one same own identity, strict caps, resource chronology',t['selected']==o['owner']=='A' and t['owner_count']==1 and o['context']==r['epoch'] and o['active']==x['activity_enabled'] and t['session_granted']==r['total_granted']==r['spent']+r['remaining']<=1 and r['spent']==r['serial']==x['activity_operations'] and x['slot']<=10 and x['seen_arrivals']<=48 and len(x['bindings'])<=3 and len(opmap(v))==len(x['bindings']) and x['own_bytes']<=32768 and z['total_own_bytes']<=32768 and x['management_bytes']<=8192 and t['shared_bytes']<=2048)
    ck('actual native work accounting, no retrospective dispatch',known<1<<x['seen_arrivals'] and attempt&~known==valid&~attempt==expired&~known==expired&attempt==0 and not expired and sum(1<<(w['id']-1) for w in x['queue'])==known&~(attempt|expired) and sum(f['attempts'] for f in x['functions'])==attempt.bit_count()==x['memory_clock'] and sum(f['successes'] for f in x['functions'])==valid.bit_count() and x['slot']==attempt.bit_count()+r['spent'])
    ck('no manufactured source, goal or confirmed world/effect',not any(x[k] for k in ('sequence','evidence_order','experience_count','belief_count','native_pending_effect','goal_active','experiences','last_reason','autobio_dropped')) and not x['goal']['budget'] and not x['goal']['used'] and z['ledger_dropped']==0 and z['ledger_count']<=2 and z['proposal_count']<=1 and all(e.get('owner','A') in ('A','') for e in v[1]))

def semantic(v):
    o=copy.deepcopy(s(v));p=o['owners'][0];x=p['state'];z=o['bridge'];p.pop('context');x['resource'].pop('epoch');x.pop('own_bytes');x.pop('management_bytes');z.pop('total_own_bytes');z.pop('generation');z.pop('boundaries');z.pop('epoch_generation');return o

def envelope(data,magic,version):
    n=len(magic);body=data[n+40:];ck('actual saved envelope '+magic.decode().strip(),data[:n]==magic and int.from_bytes(data[n:n+4],'little')==version and int.from_bytes(data[n+4:n+8],'little')==len(body) and hashlib.sha256(body).digest()==data[n+8:n+40]);return body
class R:
    def __init__(self,d):self.d=d;self.p=0
    def take(self,k):ck('bounded actual wire field',0<=k<=len(self.d)-self.p);x=self.d[self.p:self.p+k];self.p+=k;return x
    def u(self,k=4):return int.from_bytes(self.take(k),'little')
    def blob(self):return self.take(self.u())
    def text(self):return self.blob().decode('utf-8')

def wire(data,v):
    top=R(envelope(data,b'GMBRIDGE1\n',1));owner=top.text();epoch=top.text();tokens=[top.text() for _ in range(3)];gen,bd,eg=top.u(),top.u(),top.u();native=top.blob();expected=b(v);records=[];count=top.u(1);ck('actual typed record count from exact bytes',count==len(expected['ledger']))
    for i in range(count):
        kind,transition,rid=top.u(1),top.u(1),top.u(1);origin=top.text();observed,arr=top.u(1),top.u(1);mb,ma=top.u(2),top.u(2);gb,ga=top.u(),top.u();t1,t2=top.u(1),top.u(1);actual=[]
        for j in range(2):
            wid,slot,bi,op,outcome=[top.u(1) for _ in range(5)];ck('actual persisted passive receipt fields',op<=2 and outcome in (0,1));actual.append(dict(work_id=wid,slot=slot,binding_index=bi,op=('STATUS','RECALL','EXPLAIN')[op],functional_status=('ACCEPTED','UNKNOWN')[outcome],valid_work=outcome==0))
        ck('exact persisted genuine demo not correction',kind==0 and transition in (0,1) and t1<3 and t2<3);records.append(dict(id=rid,owner=owner,context=origin,kind='DEMO',transition=('REDUCED','FIRST_UNIQUE')[transition],token1_id=t1,token2_id=t2,token1=tokens[t1],token2=tokens[t2],actual=actual,mask_before=mb,mask_after=ma,generation_before=gb,generation_after=ga,observed_slot=observed,observed_arrivals=arr,correction=None))
    ck('actual complete bridge wire and exact owner typed records',top.p==len(top.d) and owner=='A' and epoch==a(v)['context'] and tokens==expected['tokens'] and gen==expected['generation'] and bd==expected['boundaries'] and eg==expected['epoch_generation'] and records==expected['ledger'])
    nc=R(envelope(native,b'GMCAND1\n',1));ck('one native owner',nc.u(1)==1 and nc.u(1)==0 and nc.text()==owner and nc.text()==a(v)['display_name']);fm=nc.blob();slot,arr=nc.u(),nc.u();masks=[nc.u(8) for _ in range(4)];ck('actual closed queue and exact native counters',nc.u()==0 and slot==n(v)['slot'] and arr==n(v)['seen_arrivals'] and masks==[n(v)[k] for k in ('known_mask','attempted_mask','valid_mask','expired_mask')]);recent=[nc.text() for _ in range(nc.u())];ck('native complete wire recent state',nc.p==len(nc.d) and recent==n(v)['recent'])
    r=R(envelope(fm,b'FM17CP6\n',6));ck('actual no source/effect metadata',r.text()==owner and r.u()==r.u()==r.u(1)==0);bindings=[]
    for _ in range(r.u()):
        phrase=r.text();op=r.u(1);ck('persisted passive mapping',op<3);bindings.append(dict(phrase=phrase,op=('STATUS','RECALL','EXPLAIN')[op],uses=r.u(),successes=r.u(),unresolved=r.u(),protected=bool(r.u(1)),last_used=r.u()))
    ck('actual no foreign source/effect/goal records',r.u()==r.u()==0 and r.text()==r.text()=='' and r.u()==r.u(1)==r.u(1)==0 and r.text()=='');enabled=bool(r.u(1));avail,spent,obs,serial=[r.u() for _ in range(4)];renew=bool(r.u(1));grant=r.u();res=dict(enabled=enabled,remaining=avail,spent=spent,observation=obs,serial=serial,renewable=renew,total_granted=grant,epoch=r.text(),pending_id=r.text(),pending_phrase=r.text());needs=[dict(phrase=r.text(),state=r.text(),seen=r.u(),last_seen=r.u(),first_seen=r.u()) for _ in range(r.u())];ser,drop,num=r.u(),r.u(),r.u();hist=[]
    for _ in range(num):hist.append(dict(serial=r.u(),cost=r.u(),**{k:r.text() for k in ('phrase','question_id','action','response','old_op','new_op','reason')}))
    ck('exact persisted private bindings, ledger, resource and learning provenance',bindings==n(v)['bindings'] and res==q(v) and needs==n(v)['needs'] and ser==n(v)['autobio_serial'] and drop==n(v)['autobio_dropped'] and hist==n(v)['autobiography'])

def boundary(root,raw,resolve,label,prior,paused,saved,closed,opened):
    intent(paused,['pause','release-paused-'+label]);intent(saved,['save','mind.bridge']);intent(closed,['exit']);intent(opened,['open','mind.bridge','A','release-fresh-'+label]);ck('actual pause disables owner and rotates only current authority',a(prior)['active'] and not a(paused)['active'] and one(paused,'pause_receipt')['status']=='accepted' and b(paused)['generation']==b(prior)['generation']+1 and b(paused)['boundaries']==b(prior)['boundaries']+1);orig=semantic(prior);orig['owners'][0]['active']=False;orig['owners'][0]['status_zh']=a(paused)['status_zh'];orig['owners'][0]['state']['activity_enabled']=False;orig['bridge']['authority_current']=False;ck('only actual pause, no history/learning/activity change',orig==semantic(paused))
    ck('actual save and process exit no side effect',s(saved)==s(paused)==s(closed) and not saved[2]['steps'] and one(saved,'checkpoint_commit')['operation']=='save' and one(saved,'checkpoint_receipt')['status']=='accepted');cp=[x for x in raw if x['kind']=='checkpoint_saved' and x['label']==label];rr=[x for x in raw if x['kind']=='restart' and x['label']==label];ck('one actual file save and true fresh restart',len(cp)==len(rr)==1);cp,rr=cp[0],rr[0];m=cp['checkpoint'];after=rr['after_checkpoint'];data=read(root,m['archive_path']);ck('actual exact checkpoint bytes archived; first file may later legitimately be overwritten',m['name']==after['name']=='mind.bridge' and m['path']==after['path']=='user_dirs/RELEASE/mind.bridge' and m['exists'] and after['exists'] and 0<len(data)==m['bytes']==after['bytes']<=262144 and sha(data)==m['sha256']==m['archive_sha']==after['sha256'] and rr['before_checkpoint']==m and resolve(cp['pause_ref'])==paused and resolve(cp['save_ref'])==saved and resolve(rr['exit_ref'])==closed and resolve(rr['open_ref'])==opened)
    wire(data,saved)
    ck('new actual PID paused, restored exact logical state no replay/resource rewrite',rr['old_pid']==saved[2]['pid'] and rr['new_pid']==opened[2]['pid']!=rr['old_pid'] and one(opened,'checkpoint_commit')['operation']=='open' and one(opened,'checkpoint_receipt')['status']=='accepted' and a(opened)['context']=='release-fresh-'+label and not a(opened)['active'] and not opened[2]['steps'] and semantic(opened)==semantic(saved) and b(opened)['generation']==b(saved)['generation']+1 and b(opened)['boundaries']==b(saved)['boundaries']+1 and b(opened)['epoch_generation']==b(opened)['generation'])
    if label=='learned':ck('current same-file bytes final learned archive exactly',read(root,m['path'])==data)
    return dict(bytes=len(data),sha=sha(data),saved_pid=saved[2]['pid'],fresh_pid=opened[2]['pid'])

def work(steps,vid,op,phrase,qid):
    ck('actual prospective native arrival, decision, work and expiry',[x['kind'] for x in steps]==['arrival_commit','observation_receipt','decision_commit','step_receipt','expiry_receipt']);u,o,c,w,e=steps
    ck('exact lawful new known native work receipt, not synthetic success',u['event_id']==o['event_id']==w['work_id']==vid and u['phrase']==o['phrase']==w['phrase']==phrase and o['known'] and o['op']==w['op']==op and o['native']['action']=='EXECUTE_KNOWN' and c['action']==w['action']=='WORK' and c['view']['work']['id']==vid and c['view']['work_legal'] and w['accepted'] and w['valid_work'] and w['functional']['operation']==op and w['functional']['status']=='accepted' and not w['functional']['confirmed'] and not w['functional']['source_id'] and not w['functional']['cost'] and not e['expired'])
    if op!='STATUS':
        detail=w['functional']['detail'];ck('actual own paid teaching provenance in native RECALL/EXPLAIN content',all(x in detail for x in ('learning_serial=2','phrase='+X,'action=REQUEST_TEACHING','cost=1','question_id='+qid,'response=answer','new_op=STATUS')) and (op!='EXPLAIN' or 'latest retained summary reason=' in detail))
    return w

def pair(prev,v,toks,ops,ids,qid,role):
    es=v[1];ck('actual exactly two complete native step sequences',v[2]['steps']==2)
    if role=='demonstrate':
        first=0;ck('actual demo and typed evidence appended after native work',[e['kind'] for e in es[-2:]]==['demo_receipt','experience_recorded'] and len(es)==12)
    else:first=1;ck('one committed real consent before two attempts and completion after',len(es)==12 and es[0]['kind']=='confirm_commit' and es[-1]['kind']=='confirm_receipt')
    ws=[work(es[first+5*i:first+5*i+5],ids[i],ops[i],{'STATUS':X,'RECALL':Y,'EXPLAIN':Z}[ops[i]],qid) for i in (0,1)];ck('actual consecutive native slot/work IDs, no resource change',all(w['slot']==ids[i] and w['role']==role and w['part']==i+1 for i,w in enumerate(ws)) and n(v)['slot']==n(prev)['slot']+2 and n(v)['seen_arrivals']==n(prev)['seen_arrivals']+2 and q(v)==q(prev))
    if role=='demonstrate':
        r=es[-2];e=es[-1]['record'];count=b(prev)['ledger_count']+1;ck('actual own admitted demo only after both real receipts',r['token1']==toks[0] and r['token2']==toks[1] and r['sequence']==ops and r['admitted'] and r['complete'] and r['evidence_id']==e['id']==count and b(v)['ledger']==b(prev)['ledger']+[e] and e['owner']=='A' and e['context']==a(v)['context'] and e['kind']=='DEMO' and e['token1']==toks[0] and e['token2']==toks[1] and e['observed_slot']==n(v)['slot'] and e['observed_arrivals']==n(v)['seen_arrivals'] and e['mask_before']==b(prev)['candidate_mask'] and e['mask_after']==b(v)['candidate_mask'] and e['generation_before']==b(prev)['generation'] and e['generation_after']==b(v)['generation'] and e['actual']==[dict(work_id=w['work_id'],slot=w['slot'],binding_index=w['binding_index'],op=w['op'],functional_status='ACCEPTED',valid_work=True) for w in ws]);ck('real finite evidence cardinality',r['demonstrations']==count and r['candidates']==b(v)['candidate_count'] and b(v)['current_demo_count']==count)
    else:ck('held confirmation did not add training history',b(v)['ledger']==b(prev)['ledger'] and es[-1]['completed'] and es[-1]['sequence']==ops and es[-1]['valid_work_count']==2)
    return ws

def audit(root):
    raw,children,starts,resolve,allv=transport(root);p1,p2,p3=children.values()
    ck('exact fixed three-process command schedule',list(p1)==['create','teach_y','teach_z','resume','grant','unspent_pause','unspent_save','actual_explicit_exit'] and list(p2)==['unspent_open','resume_unspent','unknown_x','paid_ask','real_answer','future_x','actual_status','demo_xy','demo_xz','learned_pause','learned_save','actual_explicit_exit'] and list(p3)==['learned_open','resume_learned','unseen_yz','confirm_held','terminal_inspect','actual_explicit_exit'])
    for v in allv:every(v)
    v=p1['create'];intent(v,['create','A','release-origin','X','Y','Z']);ck('actual new blank owner no prior state/history',not a(v)['active'] and a(v)['context']=='release-origin' and not opmap(v) and not n(v)['autobiography'] and not n(v)['needs'] and n(v)['slot']==n(v)['seen_arrivals']==0 and b(v)['candidate_mask']==4095 and b(v)['ledger']==[]);resource(v,0,0,0)
    expect={}
    for label,phrase,op in [('teach_y',Y,'RECALL'),('teach_z',Z,'EXPLAIN')]:
        x=p1[label];intent(x,['teach',phrase,op]);expect[phrase]=op;r=one(x,'teach_receipt');ck('actual direct known mapping only',r['status']=='accepted' and r['phrase']==phrase and r['op']==op and r['operation']=='teach' and opmap(x)==expect and not a(x)['active'] and not x[2]['steps'])
    intent(p1['resume'],['resume']);intent(p1['grant'],['grant']);g=p1['grant'];ck('actual explicit grant no paid ask or work',a(g)['active'] and one(g,'grant_receipt')['status']=='accepted' and one(g,'grant_receipt')['amount']==1 and opmap(g)==expect and not n(g)['needs'] and not n(g)['autobiography'] and n(g)['slot']==n(g)['seen_arrivals']==0);resource(g,1,0,1)
    first=boundary(root,raw,resolve,'unspent',g,p1['unspent_pause'],p1['unspent_save'],p1['actual_explicit_exit'],p2['unspent_open']);resource(p2['unspent_open'],1,0,1);intent(p2['resume_unspent'],['resume']);ck('explicit active resume with no prior execution',a(p2['resume_unspent'])['active'] and n(p2['resume_unspent'])['slot']==0)
    u=p2['unknown_x'];intent(u,['submit',X]);o=one(u,'observation_receipt');c=one(u,'arrival_commit');ck('new exact X genuine unknown, no previous work/backfill or paid request',o['event_id']==c['event_id']==1 and o['phrase']==X and not o['known'] and o['op'] is None and o['due'] is None and o['native']['action']=='RETAIN_UNKNOWN' and not n(u)['queue'] and not q(u)['pending_id'] and n(u)['seen_arrivals']==1 and n(u)['slot']==0 and len(n(u)['needs'])==1 and n(u)['needs'][0]['phrase']==X and n(u)['needs'][0]['state']=='unresolved' and n(u)['needs'][0]['seen']==1);resource(u,1,0,1)
    ask=p2['paid_ask'];intent(ask,['run','1']);d=one(ask,'decision_commit');w=one(ask,'step_receipt');e=one(ask,'expiry_receipt');l=w['learning'];qid=l['question_id'];ck('actual paid question selected and committed before charged native receipt',qid=='A:release-fresh-unspent:1' and ask[2]['steps']==1 and d['action']==w['action']=='TEACH' and d['view']['teach_legal'] and d['view']['teach_phrase']==X and w['accepted'] and w['phrase']==X and not w['work_id'] and not w['valid_work'] and not w['functional']['status'] and l['action']=='REQUEST_TEACHING' and l['phrase']==X and l['budget_before']==1 and l['budget_after']==0 and q(ask)['pending_id']==qid and q(ask)['pending_phrase']==X and n(ask)['slot']==1 and n(ask)['seen_arrivals']==1 and not e['expired']);resource(ask,1,1,0)
    cues=[r for r in raw if r['kind']=='qid_bound'];ck('only actual native qid used by external teacher',len(cues)==1 and cues[0]['question_id']==qid and resolve(cues[0]['question_ref'])==ask)
    ans=p2['real_answer'];intent(ans,['answer',qid,'STATUS']);rc=one(ans,'response_commit');rr=one(ans,'response_receipt');ck('actual explicit matched response, no retrospective work',rc['question_id']==rr['question_id']==qid and rc['op']==rr['op']=='STATUS' and rc['response']==rr['response']=='answer' and rr['status']=='accepted' and opmap(ans)==expect|{X:'STATUS'} and not q(ans)['pending_id'] and not q(ans)['pending_phrase'] and not n(ans)['needs'] and n(ans)['slot']==1 and n(ans)['seen_arrivals']==1 and not n(ans)['known_mask'] and not n(ans)['attempted_mask'] and not ans[2]['steps']);resource(ans,1,1,0);hist=n(ans)['autobiography'];ck('exact real retained paid history source',len(hist)==2 and hist[0]['action']=='RETAIN_UNKNOWN' and hist[0]['cost']==0 and hist[0]['phrase']==X and hist[1]['serial']==2 and hist[1]['cost']==1 and hist[1]['phrase']==X and hist[1]['question_id']==qid and hist[1]['action']=='REQUEST_TEACHING' and hist[1]['response']=='answer' and hist[1]['new_op']=='STATUS')
    submit=p2['future_x'];run=p2['actual_status'];intent(submit,['submit',X]);intent(run,['run','1']);work(submit[1]+run[1],2,'STATUS',X,qid);ck('new actual valid STATUS, not initial unknown backfill',n(run)['slot']==n(run)['seen_arrivals']==2 and n(run)['valid_mask']==2 and n(run)['autobiography']==hist)
    xy=p2['demo_xy'];xz=p2['demo_xz'];intent(xy,['demonstrate','X','Y',X,Y]);intent(xz,['demonstrate','X','Z',X,Z]);pair(run,xy,'XY',['STATUS','RECALL'],[3,4],qid,'demonstrate');pair(xy,xz,'XZ',['STATUS','EXPLAIN'],[5,6],qid,'demonstrate');ck('two real observations identify finite singleton; distinct actual observed pairs, no held YZ fed',b(xy)['candidate_mask']==33 and b(xy)['candidate_count']==2 and b(xz)['candidate_mask']==1 and b(xz)['candidate_count']==1 and b(xz)['current_stage']=='CONFIRMED' and b(xz)['ledger_count']==2 and b(xz)['authority_current'] and n(xz)['slot']==n(xz)['seen_arrivals']==6 and n(xz)['valid_mask']==62 and n(xz)['autobiography']==hist)
    second=boundary(root,raw,resolve,'learned',xz,p2['learned_pause'],p2['learned_save'],p2['actual_explicit_exit'],p3['learned_open']);ck('same historical actual compound evidence across second real restore',b(p3['learned_open'])['ledger']==b(xz)['ledger'] and b(p3['learned_open'])['candidate_mask']==1 and not b(p3['learned_open'])['authority_current']);resource(p3['learned_open'],1,1,0)
    resumed=p3['resume_learned'];intent(resumed,['resume']);ck('explicit restored own authority only after real resume',a(resumed)['active'] and b(resumed)['authority_current'] and n(resumed)['slot']==6 and n(resumed)['autobiography']==hist)
    pred=p3['unseen_yz'];intent(pred,['propose','Y','Z']);p=one(pred,'prediction');pid=p['proposal_id'];ck('previously unseen YZ definite proposal frozen before consent, no implicit operation',p['token1']=='Y' and p['token2']=='Z' and p['status']=='KNOWN' and p['sequence']==['RECALL','EXPLAIN'] and p['b0_status']=='UNKNOWN' and p['b0_sequence'] is None and p['candidates']==1 and p['authority_current'] and bool(pid) and p['current_stage']=='CONFIRMED' and n(pred)==n(resumed) and b(pred)['ledger']==b(resumed)['ledger'] and not pred[2]['steps'] and len(b(pred)['proposals'])==1 and b(pred)['proposals'][0]['id']==pid and b(pred)['proposals'][0]['current'] and not b(pred)['proposals'][0]['used'])
    confirm=p3['confirm_held'];intent(confirm,['confirm',pid]);ws=pair(pred,confirm,'YZ',['RECALL','EXPLAIN'],[7,8],qid,'confirm');ck('actual exact frozen proposal used once and no learned label added',one(confirm,'confirm_commit')['proposal_id']==one(confirm,'confirm_receipt')['proposal_id']==pid and b(confirm)['proposals'][0]['used'] and not b(confirm)['proposals'][0]['current'] and n(confirm)['autobiography']==hist)
    final=p3['terminal_inspect'];intent(final,['inspect']);intent(p3['actual_explicit_exit'],['exit']);ck('actual final read-only state and close',s(final)==s(confirm)==s(p3['actual_explicit_exit']) and not final[2]['steps'] and n(final)['slot']==n(final)['seen_arrivals']==8 and n(final)['known_mask']==n(final)['attempted_mask']==n(final)['valid_mask']==254 and not n(final)['expired_mask'] and not n(final)['queue'] and b(final)['ledger_count']==2 and b(final)['candidate_mask']==1 and n(final)['autobiography']==hist);resource(final,1,1,0)
    ck('actual step receipts exact cardinality; no extra questions/activity',sum(len(events(v,'step_receipt')) for v in allv)==8 and sum(e['action']=='TEACH' for v in allv for e in events(v,'step_receipt'))==1 and sum(e['action']=='WORK' and e['valid_work'] for v in allv for e in events(v,'step_receipt'))==7)
    result=dict(status='PASS',checks=N,actual_pids=[z['pid'] for z in starts.values()],actual_raw_rows=len(raw),actual_commands=len(allv),actual_native_rows=sum(len(v[1])+1 for v in allv),actual_steps=8,actual_paid_teaching=1,actual_valid_work=7,resource=[1,1,0],actual_restores=2,checkpoints=dict(unspent=first,learned=second),candidate_mask=1,retained_demo_count=2,accepted_held_ops=[w['op'] for w in ws],own_paid_history_question=qid,peak_native_own=max(n(v)['own_bytes'] for v in allv),peak_total_own=max(b(v)['total_own_bytes'] for v in allv),peak_management=max(n(v)['management_bytes'] for v in allv),binary_sha=ELF,limitation='bounded same-owner native integration, not general cognition or compatibility of all historical snapshots')
    print(json.dumps(result,ensure_ascii=False,sort_keys=True))

if __name__=='__main__':
    try:
        ck('one exact originals argument',len(sys.argv)==2);audit(Path(sys.argv[1]).resolve())
    except Exception as ex:
        print(json.dumps(dict(status='FAIL',checks_before_failure=N,error=f'{type(ex).__name__}: {ex}'),ensure_ascii=False,sort_keys=True));raise SystemExit(1)

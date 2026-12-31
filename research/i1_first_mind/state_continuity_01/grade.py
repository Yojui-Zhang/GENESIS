#!/usr/bin/env python3
"""Frozen STATE-CONTINUITY-01 verdict from actual native and checkpoint bytes only.
Never imports/launches the native runtime, driver, or any other evaluator.
"""
import collections
import copy
import hashlib
import json
from pathlib import Path
import sys

N=0
CASES=('S1','S2','S3','S4')
PHRASES={'X':'顯示我的目前狀態','Y':'回想我的實際學習紀錄','Z':'說明我現在的實際理由','U':'這個問題尚未學會'}
B0_SHA='5ff3322221579e96ebe3136b0565f0fc4927164532bdadac0a2908060dde7e50'

def ck(name,cond):
    global N
    N+=1
    if not cond: raise AssertionError(name)
def sha(b):return hashlib.sha256(b).hexdigest()
def read(root,rel):
    p=root/rel
    ck('confined regular original path',p.is_relative_to(root) and p.resolve()==p and p.is_file() and not p.is_symlink())
    return p.read_bytes()
def lines(b):
    xs=b.splitlines(keepends=True);ck('complete LF raw lines',all(x.endswith(b'\n') for x in xs));return xs

def transport(root,phase):
    raw=read(root,'activity.stdout');rows=[json.loads(x) for x in lines(raw)];cfg=rows[0]
    ck('exact phase/configuration',cfg['kind']=='configuration' and cfg['protocol']=='STATE-CONTINUITY-01-v1' and cfg['phase']==phase and cfg['mode']=='bridge' and cfg['case_ids']==list(CASES) and cfg['phrases']==PHRASES and cfg['max_case_steps']==8 and cfg['raw_cap']==32*1024*1024 and not cfg['teacher_fixture_in_native'] and 0<cfg['stage_cpu_cap']<=40 and rows[-1]['kind']=='summary')
    binary=sha(read(root,'genesis_mind'));ck('actual binary pin, B0 existing tested ELF',cfg['native_binary_sha']==binary and (binary==B0_SHA if phase=='B0' else binary!=B0_SHA))
    starts={};ends={};stream={};refs={};out=collections.defaultdict(dict);pids=set();live=None;pending=None
    for z in rows[1:]:
        k=z['kind']
        if k=='process_start':
            name=z['process_id'];case=z['case_id'];part=z['part']
            ck('fresh sequential native PID and authorized case',live is None and pending is None and name not in starts and z['pid']>0 and z['pid'] not in pids and case in (*CASES,'C1') and (case!='C1' or phase=='B2'))
            ck('exact normal/test scope and dedicated cwd',part in (1,2) and name==f'{case}-p{part:02d}' and z['cwd']=='user_dirs/'+case and z['argv_mode']==('bridge-test' if case=='C1' and part==1 else 'bridge') and z['scope']==('control' if case=='C1' else 'formal') and 0<z['child_cpu_cap']<=cfg['stage_cpu_cap'])
            starts[name]=z;live=name;pids.add(z['pid']);stream[name]=[lines(read(root,z['commands_path'])),lines(read(root,z['stdout_path'])),0,0]
        elif k=='command_commit':
            name=z['process_id'];s=stream[name];ck('actual prospective command committed in order',live==name and pending is None and z['pid']==starts[name]['pid'] and z['command_id']==s[2]+1 and z['case_id']==starts[name]['case_id'] and z['scope']==starts[name]['scope'])
            command=s[0][s[2]];s[2]+=1;ck('literal native command bytes',command==('\t'.join(z['send_requested'])+'\n').encode() and z['command']==z['send_requested'][0] and z['command_sha']==sha(command));pending=z
        elif k=='command_receipt':
            name=z['process_id'];s=stream[name];ck('matching actual committed command',live==name and pending is not None and all(z[x]==v for x,v in pending.items() if x!='kind'))
            first,last=z['stdout_first_line'],z['stdout_last_line'];ck('exact complete native stream closure',first==s[3]+1 and first<=last<=len(s[1]));s[3]=last;raw=s[1][first-1:last];native=[json.loads(x) for x in raw];res=native[-1]
            ck('actual typed final result and exact raw slice hashes',sha(b''.join(raw))==z['stdout_slice_sha'] and sha(raw[-1])==z['result_line_sha'] and all(x['pid']==z['pid'] and x['command_id']==z['command_id'] for x in native) and res['kind']=='result' and all(x['kind']!='result' for x in native[:-1]) and res['status']==z['status'] and res['steps']==z['steps'] and res['command']==z['command'] and res['status'] in ('accepted','idle','rejected') and type(res['steps']) is int and 0<=res['steps']<=1)
            ref=(name,z['command_id']);purpose=z['purpose'];v=(z['send_requested'],native[:-1],res)
            ck('no repeated purpose inside single child',ref not in refs and purpose not in out[name]);out[name][purpose]=v;refs[ref]=(z,v);pending=None
        elif k=='process_exit':
            name=z['process_id'];s=stream[name];start=starts[name];ck('actual fully closed clean child',live==name and pending is None and name not in ends and z['returncode']==0 and z['pid']==start['pid'] and z['commands']==s[2]==len(s[0]) and z['stdout_lines']==s[3]==len(s[1]) and not z['trailing_bytes'] and z['normal_exit_requested'])
            ck('actual exit manifest plus complete raw stream hashes',z['commands_sha']==sha(b''.join(s[0])) and z['stdout_sha']==sha(b''.join(s[1])) and z['stderr_sha']==sha(read(root,start['stderr_path'])) and not read(root,start['stderr_path']) and json.loads(read(root,z['exit_path']))=={x:v for x,v in z.items() if x not in ('kind','exit_path')});ends[name]=z;live=None
    ck('closed exact actual children',list(starts)==list(ends) and list(out)==list(starts) and live is None and pending is None)
    def resolve(r):
        z,v=refs[(r['process_id'],r['command_id'])];ck('actual raw reference exact metadata',r=={k:x for k,x in z.items() if k!='kind'});return v
    for cid in (*CASES,*(['C1'] if phase=='B2' else [])):
        a=cid+'-p01';ck('one actual first process per case',a in out)
        for name in [a,cid+'-p02']:
            if name in out:
                seq=list(out[name].values());ck('actual child explicitly exited',seq[-1][0]==['exit'] and seq[-1][2]['status']=='accepted')
    ck('no extra child or unexpected part',all(p in {x+f'-p0{j}' for x in (*CASES,'C1') for j in (1,2)} for p in starts))
    reports=[z for z in rows if z['kind']=='case_end'];ck('exact actual case reports',[z['case_id'] for z in reports]==list(CASES)+(['C1'] if phase=='B2' else []))
    for z in reports:
        names=[p for p in out if p.startswith(z['case_id']+'-')];allv=[v for p in names for v in out[p].values()]
        ck('report exact commands and steps from native only',[resolve(r) for r in z['command_refs']]==allv and z['commands']==len(allv) and z['steps']==sum(v[2]['steps'] for v in allv)<=8 and resolve(z['exit_ref'])==allv[-1]);resolve(z['terminal_ref'])
    return cfg,rows,out,starts,refs,resolve

def s(x):return x[2]['state']
def a(x):return s(x)['owners'][0]
def n(x):return a(x)['state']
def q(x):return n(x)['resource']
def b(x):return s(x)['bridge']
def opmap(x):return {v['phrase']:v['op'] for v in n(x)['bindings']}
def ev(x,k):return [v for v in x[1] if v['kind']==k]
def one(x,k):
    v=ev(x,k);ck('one actual '+k,len(v)==1);return v[0]
def intent(x,fields):ck('frozen literal intent '+fields[0],x[0]==fields)
def accepted(x):ck('actual accepted nonactivity operation',x[2]['status']=='accepted' and x[2]['steps']==0)
def unchanged(prev,x,status):ck('actual atomic '+status,x[2]['status']==status and x[2]['steps']==0 and s(x)==s(prev) and not ev(x,'step_receipt') and not ev(x,'arrival_commit') and not ev(x,'observation_receipt'))
def resource(x,g,spent,avail):ck('exact conserved resource ledger',(q(x)['total_granted'],q(x)['spent'],q(x)['remaining'])==(g,spent,avail) and g==spent+avail)
def need(x,phrase,state,seen):ck('actual retained unknown need, never inferred mapping',phrase not in opmap(x) and sum(v['phrase']==phrase and v['state']==state and v['seen']==seen for v in n(x)['needs'])==1)
def every_state(x):
    if s(x) is None:
        ck('blank process cannot perform native activity',x[2]['steps']==0 and not ev(x,'step_receipt'));return
    t=s(x);o=a(x);p=n(x);r=q(x);z=b(x);known,attempt,valid,expired=[p[k] for k in ('known_mask','attempted_mask','valid_mask','expired_mask')]
    ck('own identity and native/Bridge effective ceilings',t['owner_count']==1 and t['selected']==o['owner']=='A' and o['context']==r['epoch'] and o['active']==p['activity_enabled'] and t['session_granted']==r['total_granted']==r['spent']+r['remaining']<=1 and r['spent']==r['serial']==p['activity_operations'] and len(p['bindings'])<=3 and len(opmap(x))==len(p['bindings']) and all(v in ('STATUS','RECALL','EXPLAIN') for v in opmap(x).values()) and p['slot']<=8 and p['seen_arrivals']<=48 and p['own_bytes']<=32768 and p['management_bytes']<=8192 and z['total_own_bytes']<=32768)
    ck('native operation history and resource clock not manufactured',known<1<<p['seen_arrivals'] and attempt&~known==valid&~attempt==expired&~known==expired&attempt==0 and sum(1<<(j['id']-1) for j in p['queue'])==known&~(attempt|expired) and sum(f['attempts'] for f in p['functions'])==attempt.bit_count()==p['memory_clock'] and sum(f['successes'] for f in p['functions'])==valid.bit_count() and p['slot']==attempt.bit_count()+r['spent'])
    ck('no compound authority or fabricated external effect',not any(p[k] for k in ('sequence','evidence_order','experience_count','belief_count','native_pending_effect','goal_active','experiences','last_reason')) and not p['goal']['budget'] and not p['goal']['used'] and z['ledger']==[] and z['ledger_count']==z['ledger_dropped']==0 and z['candidate_mask']==4095 and not z['current_demo_count'] and not z['proposal_count'] and not z['authority_current'] and not p['autobio_dropped'])
    ck('actual owner-scoped native rows',all(v.get('owner','A') in ('A','') for v in x[1]))
def observe(prev,x,phrase,known):
    intent(x,['submit',phrase]);accepted(x);v=one(x,'observation_receipt');c=one(x,'arrival_commit');p=n(x);r=q(x)
    ck('actual prospectively observed exact new arrival without paid ask/dispatch',v['event_id']==c['event_id']==p['seen_arrivals']==n(prev)['seen_arrivals']+1 and v['phrase']==c['phrase']==phrase and v['known']==known and v['native']['action']!='REQUEST_TEACHING' and q(prev)['spent']==r['spent'] and p['slot']==n(prev)['slot'] and p['attempted_mask']==n(prev)['attempted_mask'])
    if known:ck('own known STATUS queued',v['op']=='STATUS' and v['native']['action']=='EXECUTE_KNOWN' and any(w['id']==v['event_id'] and w['phrase']==phrase and w['op']=='STATUS' for w in p['queue']))
    else:ck('honest unknown and no hidden queue',v['op'] is None and v['due'] is None and not p['queue'] and v['native']['action'] in ('RETAIN_UNKNOWN','STOP','DEFER'))
def grant(prev,x):
    intent(x,['grant']);accepted(x);e=one(x,'grant_receipt');ck('actual explicit grant never runs or spends',e['status']=='accepted' and e['amount']==1 and n(prev)['slot']==n(x)['slot'] and n(prev)['seen_arrivals']==n(x)['seen_arrivals']);resource(x,1,0,1)
def paid(prev,x,phrase):
    intent(x,['run','1']);d=one(x,'decision_commit');w=one(x,'step_receipt');e=one(x,'expiry_receipt');r=q(x);l=w['learning'];qid=l['question_id']
    ck('actual paid native request only after prospective TEACH',x[2]['status']=='accepted' and x[2]['steps']==1 and d['action']=='TEACH' and d['view']['teach_legal'] and d['view']['teach_phrase']==phrase and w['action']=='TEACH' and w['phrase']==phrase and w['accepted'] and not w['work_id'] and not w['functional']['status'] and not w['valid_work'] and l['action']=='REQUEST_TEACHING' and l['phrase']==phrase and l['budget_before']==1 and l['budget_after']==0 and qid==r['pending_id']==f'A:{a(x)["context"]}:1' and r['pending_phrase']==phrase and not e['expired'] and n(x)['slot']==n(prev)['slot']+1 and n(x)['seen_arrivals']==n(prev)['seen_arrivals'])
    resource(x,1,1,0);need(x,phrase,'pending',1);summary(x,qid,phrase,'pending');return qid
def summary(x,qid,phrase,response):
    v=[v for v in n(x)['autobiography'] if v['question_id']==qid and v['action']=='REQUEST_TEACHING'];ck('retained actual paid history '+response,len(v)==1 and v[0]['phrase']==phrase and v[0]['response']==response and v[0]['cost']==1 and v[0]['new_op']==('STATUS' if response=='answer' else ''));return v[0]
def reply(prev,x,qid,phrase,decline=False):
    intent(x,['decline',qid] if decline else ['answer',qid,'STATUS']);accepted(x);r=one(x,'response_receipt');c=one(x,'response_commit');word='decline' if decline else 'answer'
    ck('actual answer/decline to owned native question only',q(prev)['pending_id']==qid and c['question_id']==r['question_id']==qid and c['response']==r['response']==word and c['op']==r['op']==(None if decline else 'STATUS') and r['status']=='accepted' and not q(x)['pending_id'] and not q(x)['pending_phrase'] and n(x)['slot']==n(prev)['slot'] and n(x)['seen_arrivals']==n(prev)['seen_arrivals'] and n(x)['attempted_mask']==n(prev)['attempted_mask'] and opmap(x)==(opmap(prev) if decline else opmap(prev)|{phrase:'STATUS'}))
    resource(x,1,1,0);summary(x,qid,phrase,word)
    if decline:need(x,phrase,'declined',1)
    else:ck('answered need removed without old work',all(v['phrase']!=phrase for v in n(x)['needs']))
def known_work(prev,sub,run,phrase):
    observe(prev,sub,phrase,True);intent(run,['run','1']);d=one(run,'decision_commit');w=one(run,'step_receipt');e=one(run,'expiry_receipt');wid=n(sub)['seen_arrivals']
    ck('actual fresh STATUS valid functional receipt, no external claim',run[2]['status']=='accepted' and run[2]['steps']==1 and d['action']=='WORK' and d['view']['work_legal'] and d['view']['work']['id']==wid and w['action']=='WORK' and w['work_id']==wid and w['phrase']==phrase and w['op']=='STATUS' and w['accepted'] and w['valid_work'] and w['functional']['status']=='accepted' and w['functional']['operation']=='STATUS' and not w['functional']['confirmed'] and not w['functional']['source_id'] and not w['functional']['cost'] and not e['expired'] and n(run)['attempted_mask']&1<<(wid-1) and n(run)['valid_mask']&1<<(wid-1) and q(run)==q(sub))

def semantic(x):
    v=copy.deepcopy(s(x));o=v['owners'][0];p=o['state'];z=v['bridge'];o.pop('context');p['resource'].pop('epoch');p.pop('own_bytes');p.pop('management_bytes');z.pop('total_own_bytes');z.pop('generation');z.pop('boundaries');z.pop('epoch_generation');return v

def pause(prev,x):
    ck('fresh explicit normal pause',x[0][0]=='pause' and len(x[0])==2 and x[0][1]!=a(prev)['context']);accepted(x);c=one(x,'pause_commit');r=one(x,'pause_receipt');ck('actual fresh paused native boundary',a(prev)['active'] and not a(x)['active'] and r['status']=='accepted' and c['old_context']==r['old_context']==a(prev)['context'] and c['new_context']==r['new_context']==x[0][1]==a(x)['context'] and c['generation_before']==b(prev)['generation'] and r['generation_after']==b(x)['generation']==b(prev)['generation']+1 and b(x)['boundaries']==b(prev)['boundaries']+1 and b(x)['epoch_generation']==b(x)['generation'] and not q(x)['pending_id'] and not q(x)['pending_phrase'])
    if q(prev)['pending_id']:
        old=copy.deepcopy(semantic(prev));p=old['owners'][0]['state'];old['owners'][0]['active']=False;old['owners'][0]['status_zh']=a(x)['status_zh'];p['activity_enabled']=False;qid=q(prev)['pending_id'];phrase=q(prev)['pending_phrase'];p['resource']['pending_id']=p['resource']['pending_phrase']='';
        for v in p['needs']:
            if v['phrase']==phrase:v['state']='expired'
        for v in p['autobiography']:
            if v['question_id']==qid and v['action']=='REQUEST_TEACHING':v['response']='expired'
        ck('only real pending expiry, pause and authority change; no refund/replay',old==semantic(x));summary(x,qid,phrase,'expired');need(x,phrase,'expired',1)
    else:
        old=semantic(prev);old['owners'][0]['active']=False;old['owners'][0]['status_zh']=a(x)['status_zh'];old['owners'][0]['state']['activity_enabled']=False;ck('pause preserves nonpending actual knowledge/resource/history',old==semantic(x))

def checkpoint_meta(root,m):
    ck('exact real checkpoint metadata',m['name'].endswith('.bridge') and type(m['exists']) is bool)
    if not m['exists']:
        ck('no fabricated accepted artifact',m['bytes']==0 and m['sha256'] is None and not (root/m['path']).exists());return None
    data=read(root,m['path']);ck('actual bounded checkpoint bytes',0<len(data)==m['bytes']<=262144 and sha(data)==m['sha256'])
    if 'archive_path' in m:ck('exclusive archived original byte identity',read(root,m['archive_path'])==data and m['archive_sha']==sha(data))
    return data

# Independent exact byte parsing; no native decoder or data supplied to runtime.
class Reader:
    def __init__(self,data):self.data=data;self.pos=0
    def take(self,k):
        ck('bounded actual wire field',0<=k<=len(self.data)-self.pos);b=self.data[self.pos:self.pos+k];self.pos+=k;return b
    def u(self,k=4):return int.from_bytes(self.take(k),'little')
    def text(self):return self.take(self.u()).decode('utf-8')
    def blob(self):return self.take(self.u())
def envelope(data,magic,version):
    k=len(magic);r=Reader(data);ck('exact native format/magic/version',r.take(k)==magic and r.u()==version);size=r.u();h=r.take(32);body=r.take(size);ck('exact envelope size and valid SHA256 at each layer',r.pos==len(data) and hashlib.sha256(body).digest()==h);return body

def decode(data):
    top=Reader(envelope(data,b'GMBRIDGE1\n',1));owner=top.text();epoch=top.text();tokens=[top.text() for _ in range(3)];generation,boundaries,epoch_generation=[top.u() for _ in range(3)];native=top.blob();ck('empty compound ledger and no trailing bytes',top.u(1)==0 and top.pos==len(top.data));nested=Reader(envelope(native,b'GMCAND1\n',1));ck('one selected native owner',nested.u(1)==1 and nested.u(1)==0);ident=nested.text();display=nested.text();fm=nested.blob();slot,arrivals=nested.u(),nested.u();masks=[nested.u(8) for _ in range(4)];ck('closed queue checkpoint',nested.u()==0);recent=[nested.text() for _ in range(nested.u())];ck('complete native candidate payload',nested.pos==len(nested.data))
    inner=Reader(envelope(fm,b'FM17CP6\n',6));ck('same serialized owner and no source/effect history',inner.text()==ident==owner=='A' and inner.u()==0 and inner.u()==0 and inner.u(1)==0);bindings=[]
    for _ in range(inner.u()):
        phrase=inner.text();op=inner.u(1);ck('passive serialized operation',op<3);bindings.append(dict(phrase=phrase,op=('STATUS','RECALL','EXPLAIN')[op],uses=inner.u(),successes=inner.u(),unresolved=inner.u(),protected=bool(inner.u(1)),last_used=inner.u()))
    ck('zero serialized experience/evidence/goal',inner.u()==0 and inner.u()==0 and inner.text()=='' and inner.text()=='' and inner.u()==0 and inner.u(1)==0 and inner.u(1)==0 and inner.text()=='')
    enabled=bool(inner.u(1));remaining,spent,observation,serial=[inner.u() for _ in range(4)];renewable=bool(inner.u(1));offset=inner.pos;granted=inner.u();res_epoch=inner.text();pending_id=inner.text();pending_phrase=inner.text();needs=[]
    for _ in range(inner.u()):needs.append(dict(phrase=inner.text(),state=inner.text(),seen=inner.u(),last_seen=inner.u(),first_seen=inner.u()))
    autobio_serial,dropped,count=inner.u(),inner.u(),inner.u();history=[]
    for _ in range(count):history.append(dict(serial=inner.u(),cost=inner.u(),**{key:inner.text() for key in ('phrase','question_id','action','response','old_op','new_op','reason')}))
    return dict(owner=owner,epoch=epoch,tokens=tokens,generation=generation,boundaries=boundaries,epoch_generation=epoch_generation,display=display,slot=slot,arrivals=arrivals,masks=masks,recent=recent,bindings=bindings,resource=dict(enabled=enabled,remaining=remaining,spent=spent,observation=observation,serial=serial,renewable=renewable,total_granted=granted,epoch=res_epoch,pending_id=pending_id,pending_phrase=pending_phrase),needs=needs,autobio_serial=autobio_serial,dropped=dropped,history=history,grant_offset=offset,inner=inner.data)
def file_matches(data,x):
    z=decode(data);p=n(x);br=b(x)
    ck('actual saved typed bytes match real paused snapshot',z['epoch']==a(x)['context'] and z['display']==a(x)['display_name'] and z['tokens']==br['tokens'] and all(z[k]==br[k] for k in ('generation','boundaries','epoch_generation')) and z['slot']==p['slot'] and z['arrivals']==p['seen_arrivals'] and z['masks']==[p[k] for k in ('known_mask','attempted_mask','valid_mask','expired_mask')] and z['recent']==p['recent'] and z['bindings']==p['bindings'] and z['resource']==q(x) and z['needs']==p['needs'] and z['autobio_serial']==p['autobio_serial'] and z['dropped']==p['autobio_dropped'] and z['history']==p['autobiography']);return z

def check_case(root,cid,phase,out,rows,resolve):
    X,Y,Z,U=[PHRASES[k] for k in ('X','Y','Z','U')];c=out[cid+'-p01'];d=out.get(cid+'-p02');first=list(c.values());create=c['create'];intent(create,['create','A',f'continuity-{cid}-origin','X','Y','Z']);accepted(create);ck('genuine blank origin',not opmap(create) and not n(create)['needs'] and not n(create)['autobiography'] and n(create)['slot']==n(create)['seen_arrivals']==0);resource(create,0,0,0)
    expected={};prefix=['create']
    for purpose,phrase,op in [('teach_recall',Y,'RECALL'),('teach_explain',Z,'EXPLAIN'),('teach_status',X,'STATUS')]:
        required=(cid in ('S1','S2') if op!='STATUS' else cid in ('S2','S3','S4'))
        if required:
            v=c[purpose];intent(v,['teach',phrase,op]);accepted(v);r=one(v,'teach_receipt');expected[phrase]=op;ck('actual direct authorized mapping',r['status']=='accepted' and r['operation']=='teach' and r['phrase']==phrase and r['op']==op and opmap(v)==expected);prefix.append(purpose)
    resume=c['resume'];intent(resume,['resume']);accepted(resume);ck('explicit actual resume',a(resume)['active'] and opmap(resume)==expected);prefix.append('resume');prior=resume
    if cid!='S1':
        prior=c['observe_unknown'];observe(resume,prior,U,False);need(prior,U,'unresolved',1);prefix.append('observe_unknown')
    g=c['grant'];grant(prior,g);prior=g;prefix.append('grant');qid=None
    if cid!='S1':
        decision=c['autonomous_decision'];prefix.append('autonomous_decision');intent(decision,['run','1'])
        if cid=='S2':
            unchanged(g,decision,'idle');ck('full-capacity baseline/candidate must not commit paid teaching',not decision[1]);resource(decision,1,0,1);need(decision,U,'unresolved',1)
        else:qid=paid(g,decision,U)
        prior=decision
        if cid=='S3':
            prior=c['actual_decline'];reply(decision,prior,qid,U,True);prefix.append('actual_decline')
    paused=c['boundary_pause'];pause(prior,paused);intent(paused,['pause',f'continuity-{cid}-paused']);prefix.append('boundary_pause')
    if cid=='S4':summary(paused,qid,U,'expired');need(paused,U,'expired',1)
    saved=c['boundary_save'];intent(saved,['save','mind.bridge']);prefix.append('boundary_save');v=saved[2]['status'];ck('save is actual accepted or rejected, no activity',v in ('accepted','rejected') and not saved[2]['steps'] and s(saved)==s(paused));report=[x for x in rows if x['kind']=='save_outcome' and x['case_id']==cid];ck('one actual save outcome',len(report)==1);r=report[0];ck('exact save result and pause refs',resolve(r['save_ref'])==saved and resolve(r['pause_ref'])==paused and r['status']==v and r['checkpoint']['name']=='mind.bridge');data=checkpoint_meta(root,r['checkpoint']);ck('consistent actual checkpoint presence',(data is not None)==(v=='accepted'));defect=None;stage='NONE';oldpid=saved[2]['pid']
    if v=='rejected':
        if not ev(saved,'checkpoint_commit'):
            ck('runtime refused before native codec commit',not saved[1]);stage='RUNTIME_GATE'
        else:
            x=one(saved,'checkpoint_commit');y=one(saved,'checkpoint_receipt');ck('actual downstream codec/ledger refusal',x['operation']==y['operation']=='save' and x['name']==y['name']=='mind.bridge' and y['status']=='rejected' and len(saved[1])==2);stage='CODEC_LEDGER_GATE'
        defect='SAVE_REJECTED';ck('rejected save never opened or fabricated',d is None and not any(x['kind']=='restart' and x['case_id']==cid for x in rows));prefix+=['terminal_inspect','actual_explicit_exit'];ck('actual check and exit unchanged after refusal',s(c['terminal_inspect'])==s(c['actual_explicit_exit'])==s(saved));terminal=c['terminal_inspect'];restored=False
    else:
        x=one(saved,'checkpoint_commit');y=one(saved,'checkpoint_receipt');ck('actual atomic save acknowledged',x['operation']==y['operation']=='save' and x['name']==y['name']=='mind.bridge' and y['status']=='accepted' and y['owner']=='A' and y['context']==a(paused)['context'] and len(saved[1])==2);file_matches(data,saved)
        prefix+=['actual_explicit_exit'];ck('prior real owner closed before fresh process',s(c['actual_explicit_exit'])==s(saved) and d is not None);opened=d['boundary_open'];intent(opened,['open','mind.bridge','A',f'continuity-{cid}-fresh']);nextprefix=['boundary_open'];re=[x for x in rows if x['kind']=='restart' and x['case_id']==cid];ck('one actual fresh restart',len(re)==1);t=re[0];ck('actual fresh PID and immutable saved file',t['old_pid']==oldpid and t['new_pid']==opened[2]['pid']!=oldpid and resolve(t['exit_ref'])==c['actual_explicit_exit'] and resolve(t['open_ref'])==opened and t['before_checkpoint']==r['checkpoint'] and checkpoint_meta(root,t['after_checkpoint'])==data and t['status']==opened[2]['status']);co=one(opened,'checkpoint_commit');rr=one(opened,'checkpoint_receipt');ck('actual fresh open commit and receipt, no implicit work',co['operation']==rr['operation']=='open' and co['name']==rr['name']=='mind.bridge' and rr['status']==opened[2]['status'] and rr['requested_owner']=='A' and len(opened[1])==2 and not opened[2]['steps'])
        restored=opened[2]['status']=='accepted'
        if not restored:
            ck('actual fresh open rejected without owner',opened[2]['status']=='rejected' and s(opened) is None and rr['owner']==rr['context']=='' and s(d['actual_explicit_exit']) is None);defect='OPEN_REJECTED';stage='RESTORE_GATE';nextprefix+=['actual_explicit_exit'];terminal=opened
        else:
            accepted(opened);ck('exact original logical own state across real new process, only fresh paused authority and size differ',not a(opened)['active'] and a(opened)['context']==f'continuity-{cid}-fresh' and rr['owner']=='A' and rr['context']==a(opened)['context'] and semantic(opened)==semantic(saved) and b(opened)['boundaries']==b(saved)['boundaries']+1 and b(opened)['generation']==b(saved)['generation']+1 and b(opened)['epoch_generation']==b(opened)['generation'])
            prior=opened
            if cid!='S4':
                resumed=d['resume_after_open'];intent(resumed,['resume']);accepted(resumed);ck('resume is explicit not automatic replay',a(resumed)['active'] and n(resumed)['slot']==n(opened)['slot'] and q(resumed)==q(opened) and n(resumed)['autobiography']==n(opened)['autobiography']);prior=resumed;nextprefix+=['resume_after_open']
            if cid=='S1':
                u=d['observe_status_unknown'];observe(prior,u,X,False);need(u,X,'unresolved',1);ask=d['postopen_ask'];qid=paid(u,ask,X);ans=d['actual_teacher_answer'];reply(ask,ans,qid,X);known_work(ans,d['repeat_status_demand'],d['repeat_status_work'],X);prior=d['repeat_status_work'];second=d['second_grant'];intent(second,['grant']);unchanged(prior,second,'rejected');ck('actual second resource grant refused',one(second,'grant_receipt')['status']=='rejected');resource(second,1,1,0);prior=second;nextprefix+=['observe_status_unknown','postopen_ask','actual_teacher_answer','repeat_status_demand','repeat_status_work','second_grant']
            elif cid in ('S2','S3'):
                if cid=='S3':
                    u=d['repeat_unknown'];observe(prior,u,U,False);need(u,U,'declined',2);summary(u,qid,U,'decline');prior=u;nextprefix+=['repeat_unknown']
                ask=d['repeat_unknown_decision'];intent(ask,['run','1']);unchanged(prior,ask,'idle');ck('no repeated paid inquiry at full/declined state',not ask[1]);need(ask,U,'unresolved' if cid=='S2' else 'declined',1 if cid=='S2' else 2);known_work(ask,d['repeat_status_demand'],d['repeat_status_work'],X);prior=d['repeat_status_work'];nextprefix+=['repeat_unknown_decision','repeat_status_demand','repeat_status_work'];resource(prior,1,0,1) if cid=='S2' else resource(prior,1,1,0)
                if cid=='S2':
                    second=d['second_grant'];intent(second,['grant']);unchanged(prior,second,'rejected');ck('actual restored unused grant cannot be granted again',one(second,'grant_receipt')['status']=='rejected');resource(second,1,0,1);prior=second;nextprefix+=['second_grant']
                else:summary(prior,qid,U,'decline')
            else:
                old=d['expired_qid_answer'];intent(old,['answer',qid,'STATUS']);unchanged(prior,old,'rejected');ck('old question refused after actual fresh open',one(old,'response_receipt')['status']=='rejected' and one(old,'response_commit')['question_id']==qid);second=d['second_grant'];intent(second,['grant']);unchanged(old,second,'rejected');ck('no refund or regrant after expiry',one(second,'grant_receipt')['status']=='rejected');resource(second,1,1,0);summary(second,qid,U,'expired');need(second,U,'expired',1);prior=second;nextprefix+=['expired_qid_answer','second_grant']
            terminal=d['terminal_inspect'];ck('terminal read-only no implicit work',s(terminal)==s(d['actual_explicit_exit'])==s(prior) and terminal[0]==['inspect']);nextprefix+=['terminal_inspect','actual_explicit_exit']
        ck('exact conditional post-save external schedule',list(d)==nextprefix)
    ck('exact fixed pre-save command intent schedule',list(c)==prefix)
    if phase=='B2':ck('candidate must save/open all four real cases',defect is None and restored)
    item=dict(case=cid,saved=v=='accepted',restored=restored,defect=defect,stage=stage,save_reason=saved[2]['reason'],save_pid=oldpid,restore_pid=(d['boundary_open'][2]['pid'] if d else None),checkpoint_bytes=len(data) if data else 0,checkpoint_sha=sha(data) if data else None,checkpoint=r['checkpoint'],prior_grant=[q(saved)[k] for k in ('total_granted','spent','remaining')],prior_need=n(saved)['needs'],prior_history=n(saved)['autobiography'],terminal_resource=([q(terminal)[k] for k in ('total_granted','spent','remaining')] if s(terminal) else None),terminal_work=(n(terminal)['valid_mask'].bit_count() if s(terminal) else None),terminal_need=(n(terminal)['needs'] if s(terminal) else None))
    return item

def mutation(root,rows,out,resolve,s1):
    srcrow=[z for z in rows if z['kind']=='mutation_source'];caprow=[z for z in rows if z['kind']=='mutation_capture'];oprow=[z for z in rows if z['kind']=='negative_open'];ck('one complete isolated semantic corruption control',len(srcrow)==len(caprow)==len(oprow)==1);x,y,z=srcrow[0],caprow[0],oprow[0]
    ck('same actual genuine S1 file and immutable isolated copy',x['original']==y['original']==z['original']==s1['checkpoint'] and x['source']==y['source']==y['source_after']==z['source']==z['source_after'] and z['mutated']==y['destination']);orig=checkpoint_meta(root,x['original']);source=checkpoint_meta(root,x['source']);bad=checkpoint_meta(root,y['destination']);ck('actual source and negative bytes preserved',orig==source and bad==checkpoint_meta(root,z['mutated_after']) and orig!=bad and len(orig)==len(bad));c=out['C1-p01'];d=out['C1-p02'];v=c['actual_resource_mismatch_copy'];o=d['resource_mismatch_open'];intent(v,['test_negative_resource','source.bridge','bad.bridge']);intent(o,['open','bad.bridge','A','continuity-C1-bad']);ck('actual negative copy and open refs from different new real processes',resolve(y['mutation_ref'])==v and resolve(z['open_ref'])==o and resolve(z['exit_ref'])==c['actual_explicit_exit'] and z['old_pid']==v[2]['pid'] and z['new_pid']==o[2]['pid']!=v[2]['pid'] and list(c)==['actual_resource_mismatch_copy','actual_explicit_exit'] and list(d)==['resource_mismatch_open','actual_explicit_exit']);accepted(v);ck('test-only copy never installs an owner',s(v) is None and s(c['actual_explicit_exit']) is None and one(v,'checkpoint_commit')['operation']=='test_negative_resource' and one(v,'checkpoint_receipt')['status']=='accepted');ck('actual semantic inconsistent checkpoint fresh normal native refused null and no replay',o[2]['status']=='rejected' and z['status']=='rejected' and s(o) is None and s(d['actual_explicit_exit']) is None and not o[2]['steps'] and one(o,'checkpoint_commit')['operation']=='open' and one(o,'checkpoint_receipt')['status']=='rejected')
    g=decode(orig);h=decode(bad);ck('original actual unspent slot and isolated conservation contradiction',(g['resource']['total_granted'],g['resource']['spent'],g['resource']['remaining'])==(1,0,1) and (h['resource']['total_granted'],h['resource']['spent'],h['resource']['remaining'])==(0,0,1) and g['grant_offset']==h['grant_offset']);i=g['grant_offset'];ck('single resource field change, all other inner bytes exact',g['inner'][i:i+4]==b'\x01\0\0\0' and h['inner'][i:i+4]==b'\0'*4 and g['inner'][:i]+g['inner'][i+4:]==h['inner'][:i]+h['inner'][i+4:])
    # Prove only the intended field and exact enclosing digests changed,
    # not merely that two parsed summaries happened to look alike.
    inner_at=orig.find(b'FM17CP6\n');nested_at=orig.find(b'GMCAND1\n');ck('unique nested format positions preserved',inner_at>nested_at>0 and bad.find(b'FM17CP6\n')==inner_at and bad.find(b'GMCAND1\n')==nested_at)
    target=inner_at+48+i;u=bytearray(orig);w=bytearray(bad)
    for k,size in ((18,32),(nested_at+16,32),(inner_at+16,32),(target,4)):u[k:k+size]=w[k:k+size]=b'\0'*size
    ck('only actual three SHA envelopes and one resource field differ',u==w and orig[target]==1 and bad[target]==0)
    return dict(source_sha=sha(orig),bad_sha=sha(bad),bytes=len(orig),actual_changed_offset=target,all_three_sha_valid=True,actual_normal_open_rejected=True)

def phase(root,mode):
    cfg,rows,out,starts,refs,resolve=transport(root,mode)
    for seq in out.values():
        for x in seq.values():every_state(x)
    items={cid:check_case(root,cid,mode,out,rows,resolve) for cid in CASES};summary_row=rows[-1];saved=sum(x['saved'] for x in items.values());restored=sum(x['restored'] for x in items.values());ck('actual summary counts match independent analysis',summary_row['phase']==mode and summary_row['saved_count']==saved and summary_row['restored_count']==restored and summary_row['child_processes']==len(starts) and summary_row['teacher_fixture_in_native'] is False)
    # All actual teacher bindings must come from native TEACH receipt and all
    # actual response commands are explicitly declared in case schedules.
    qrows=[x for x in rows if x['kind']=='qid_bound'];paid_rows=[e for seq in out.values() for v in seq.values() for e in ev(v,'step_receipt') if e['action']=='TEACH'];ck('exact real paid qids, no synthetic teacher action',len(qrows)==len(paid_rows) and sorted(x['question_id'] for x in qrows)==sorted(x['learning']['question_id'] for x in paid_rows))
    for x in qrows:
        e=one(resolve(x['question_ref']),'step_receipt');ck('actual qid binding anchored in native request row',e['action']=='TEACH' and e['learning']['action']=='REQUEST_TEACHING' and e['learning']['question_id']==x['question_id'])
    extra=mutation(root,rows,out,resolve,items['S1']) if mode=='B2' else None
    if mode=='B0':ck('no speculative negative control or extra teacher event before B0',summary_row['negative_control'] is None and not any(x['case_id']=='C1' for x in starts.values()))
    else:ck('all four actual cross-PID restores plus two fresh negative processes',saved==restored==4 and len(starts)==10 and summary_row['negative_control'] is not None)
    actual=[v for seq in out.values() for v in seq.values() if s(v) is not None];stats=dict(processes=len(starts),commands=len(refs),raw_rows=len(rows),native_rows=sum(len(v[1])+1 for _,v in refs.values()),peak_native_own=max(n(x)['own_bytes'] for x in actual),peak_total_own=max(b(x)['total_own_bytes'] for x in actual),peak_management=max(n(x)['management_bytes'] for x in actual));return cfg,items,out,extra,stats

def main(argv):
    ck('exact phase arguments',len(argv) in (3,4) and argv[2] in ('B0','B2') and len(argv)==(3 if argv[2]=='B0' else 4));mode=argv[2];root=Path(argv[1]).resolve();cfg,items,out,negative,stats=phase(root,mode);defects={cid:x['defect'] for cid,x in items.items() if x['defect']};ret=dict(phase=mode,actual=items,defects=defects,stats=stats,negative_control=negative)
    if mode=='B0':outcome='BASELINE_DEFECT' if defects else 'NO_DEFECT_STOP'
    else:
        prior=Path(argv[3]).resolve();ck('immutable distinct baseline original',prior!=root);bc,bi,bo,_,bs=phase(prior,'B0');ck('conditional candidate follows actual defect only',any(v['defect'] for v in bi.values()) and not defects);ck('same frozen driver intent/configuration, different executable only',all(cfg[k]==bc[k] for k in ('protocol','mode','case_ids','phrases','transport_sha','compose_transport_sha','raw_cap','checkpoint_cap','max_case_steps','teacher_fixture_in_native')) and cfg['native_binary_sha']!=bc['native_binary_sha'])
        for cid in CASES:
            k=cid+'-p01';ap=bo[k];bp=out[k];pre=lambda x:[v[0] for p,v in x.items() if p not in ('terminal_inspect','actual_explicit_exit')];ck('exact matched baseline/candidate literal pre-save inputs',pre(ap)==pre(bp));ck('same actual prior resources/needs/history before pause and save',s(ap['boundary_pause'])==s(bp['boundary_pause']))
            if bi[cid]['restored']:
                k=cid+'-p02';ck('same all actual continuation inputs if B0 genuinely restored',[v[0] for v in bo[k].values()]==[v[0] for v in out[k].values()])
        ret.update(actual_baseline=bi,baseline_defects={cid:v['defect'] for cid,v in bi.items() if v['defect']},baseline_stats=bs);outcome='PASS'
    print(json.dumps(dict(status=outcome,checks=N,**ret,conclusion='bounded closed legitimate own native state continuity; no skill authority extension, world effect, general cognition or indefinite persistence claim'),ensure_ascii=False,sort_keys=True))
if __name__=='__main__':
    try:main(sys.argv)
    except Exception as exc:
        print(json.dumps(dict(status='FAIL',checks_before_failure=N,error=f'{type(exc).__name__}: {exc}'),ensure_ascii=False,sort_keys=True));raise SystemExit(1)

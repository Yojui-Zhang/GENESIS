#!/usr/bin/env python3
"""Independent LIFETIME-01 audit of saved actual CLI+checkpoint bytes; no native replay."""
import collections, hashlib, itertools, json, struct, sys
from pathlib import Path

N=0;OPS=('STATUS','RECALL','EXPLAIN');X='顯示我的目前狀態';Y='回想我的實際學習紀錄';Z='說明我現在的實際理由'
U=('我能感知目前的碰撞嗎','我現在有多少可用能量','我能辨認前方障礙物嗎','我是否能自主記錄世界事件','我能否辨認另一個個體','我能直接查證外部資料嗎')
MASKS=('known_mask','attempted_mask','valid_mask','expired_mask');CUT=(997048309,997048309,997048308,0);FINAL=(4218273781,4218273781,4218273780,0)

def ck(label,x):
    global N
    N+=1
    if not x:raise AssertionError(label)
def sha(b):return hashlib.sha256(b).hexdigest()
def raw(root,rel):
    p=root/rel;ck('actual confined original path',p.resolve()==p and p.is_relative_to(root) and p.is_file() and not p.is_symlink());return p.read_bytes()
def ls(b):
    x=b.splitlines(keepends=True);ck('actual complete newline lines',all(z.endswith(b'\n') for z in x));return x

def transport(root,rows):
    starts={};ends={};pidset=set();raws={};live=None;pending=None;cases=collections.defaultdict(dict);ref={};order=[]
    for z in rows:
        k=z['kind']
        if k=='process_start':
            name=z['process_id'];ck('actual sequential fresh PID launch',live is None and pending is None and name not in starts and z['pid'] not in pidset and z['pid']>0);live=name;starts[name]=z;pidset.add(z['pid']);order.append(name)
            expected_profile='A26' if z['case_id']=='A26' else 'B24x2';argv=['--lifetime-a26' if expected_profile=='A26' else '--lifetime-b']+(['--test'] if name=='RETIRED-p01' else [])
            ck('actual selected fixed profile and test-only negative process',z['profile']==expected_profile and z['argv_mode']==argv and z['cwd']=='user_dirs/'+('B' if z['case_id']=='RETIRED' else z['case_id']) and 0<z['child_cpu_cap']<=180)
            raws[name]=[ls(raw(root,z['commands_path'])),ls(raw(root,z['stdout_path'])),0,0]
        elif k=='command_commit':
            name=z['process_id'];d=raws[name];ck('actual prospective external command in fresh PID',live==name and pending is None and z['pid']==starts[name]['pid'] and z['command_id']==d[2]+1);d[2]+=1;x=d[0][d[2]-1];ck('actual exact original command bytes',sha(x)==z['command_sha'] and x==('\t'.join(z['send_requested'])+'\n').encode());pending=z
        elif k=='command_receipt':
            name=z['process_id'];d=raws[name];ck('actual result corresponds to previous commit',live==name and pending is not None and all(z[key]==val for key,val in pending.items() if key!='kind'));a,b=z['stdout_first_line'],z['stdout_last_line'];ck('actual native slices exact contiguous',a==d[3]+1 and a<=b<=len(d[1]));out=d[1][a-1:b];d[3]=b;r=[json.loads(x) for x in out];res=r[-1];ck('native actual complete typed result and hashes',sha(b''.join(out))==z['stdout_slice_sha'] and sha(out[-1])==z['result_line_sha'] and res['kind']=='result' and all(x['kind']!='result' for x in r[:-1]) and all(x['command_id']==z['command_id'] and x['pid']==z['pid'] for x in r) and res['status']==z['status'] and res['steps']==z['steps'] and res['command']==z['command'])
            purpose=name+'_exit' if z['command']=='exit' else z['purpose'];v=(z['send_requested'],r[:-1],res);ck('unique external purpose in case',purpose not in cases[z['case_id']]);cases[z['case_id']][purpose]=v;ref[(name,z['command_id'])]=(z,v);pending=None
        elif k=='process_exit':
            name=z['process_id'];d=raws[name];p=starts[name];ck('actual exited process closed all committed commands',live==name and pending is None and z['pid']==p['pid'] and name not in ends and z['returncode']==0 and z['normal_exit_requested'] and z['commands']==d[2]==len(d[0]) and z['stdout_lines']==d[3]==len(d[1]) and not z['trailing_bytes']);ck('actual original exit metadata and bytes',z['commands_sha']==sha(b''.join(d[0])) and z['stdout_sha']==sha(b''.join(d[1])) and z['stderr_sha']==sha(raw(root,p['stderr_path'])) and not raw(root,p['stderr_path']) and json.loads(raw(root,z['exit_path']))=={k:v for k,v in z.items() if k not in ('kind','exit_path')});ends[name]=z;live=None
    ck('actual eight real sequential child exits',live is None and pending is None and order==list(ends)==['A26-p01','A26-p02','B-p01','B-p02','QUEUE-p01','PENDING-p01','RETIRED-p01','RETIRED-p02'])
    def resolve(x):
        z,v=ref[(x['process_id'],x['command_id'])];ck('actual raw reference exact metadata',x=={k:v for k,v in z.items() if k!='kind'});return v
    for report in [r for r in rows if r['kind']=='case_end']:
        c=cases[report['case_id']];ck('all actual case command references, counts exact',[resolve(x) for x in report['command_refs']]==list(c.values()) and report['commands']==len(c) and report['steps']==sum(x[2]['steps'] for x in c.values()) and resolve(report['exit_ref'])[0]==['exit']);
        if report['terminal_ref'] is not None:ck('actual terminal inspect reference',resolve(report['terminal_ref'])[0]==['inspect'])
    return cases,resolve,starts

def state(x):return x[2]['state']
def own(x):return state(x)['owners'][0]
def native(x):return own(x)['state']
def learning(x):return state(x)['bridge']
def life(x):return state(x)['lifetime']
def events(x,kind):return [v for v in x[1] if v['kind']==kind]
def one(x,kind):
    a=events(x,kind);ck('exact actual event '+kind,len(a)==1);return a[0]
def receipt(x):return one(x,'step_receipt')
def reject(before,after):ck('actual refused unchanged no native work or observation',after[2]['status']=='rejected' and not after[2]['steps'] and state(before)==state(after) and not events(after,'step_receipt') and not events(after,'observation_receipt'))
def value(x):return tuple(x[k] for k in MASKS)

FAMILY=list(itertools.product(itertools.permutations(OPS),(False,True)))
def prune(mask,pair,ops):
    return sum(1<<i for i,(p,rev) in enumerate(FAMILY) if mask&(1<<i) and [p[j] for j in (pair[::-1] if rev else pair)]==ops)
def audit_state(cmd,profile):
    s=state(cmd)
    if s is None:return
    o=own(cmd);n=native(cmd);b=learning(cmd);l=life(cmd);r=l['retired'];c=l['current'];q=n['resource'];k,a,v,e=value(n);f=n['functions']
    ck('actual one owner and unchanged resource authority',s['owner_count']==1 and s['selected']==o['owner']=='A' and o['context']==q['epoch'] and o['active']==n['activity_enabled'] and q['total_granted']==q['spent']+q['remaining']==s['session_granted']<=1 and q['spent']==q['serial']==n['activity_operations'])
    ck('actual global ordinal/cap and private memory bounds',l['profile']==profile and l['global_slot']==n['slot']<=26 and l['global_arrivals']==n['seen_arrivals']<=48 and n['own_bytes']<=32768 and b['total_own_bytes']<=32768 and n['management_bytes']<=8192 and b['additional_private_bytes']<=2048 and l['metadata_bytes']==53<=l['metadata_limit']==512 and 0<l['metadata_memory_bytes']<=512 and len(b['ledger'])==b['ledger_count']<=6 and not b['ledger_dropped'])
    ck('actual global native custody and immutable per-function accounting',a&~k==v&~a==e&~k==e&a==0 and k<1<<n['seen_arrivals'] and sum(x['attempts'] for x in f)==a.bit_count()==n['memory_clock'] and sum(x['successes'] for x in f)==v.bit_count() and n['slot']==a.bit_count()+q['spent'] and sum(1<<(w['id']-1) for w in n['queue'])==k&~(a|e))
    ck('actual no forbidden world/evidence, no fabricated confirmed effects',not any([n['sequence'],n['evidence_order'],n['experience_count'],n['belief_count'],n['goal_active'],n['native_pending_effect'],n['goal']['budget'],n['goal']['used'],n['experiences'],n['last_reason']]) and n['memory_policy']=='K0' and len(n['bindings'])<=3 and not n['autobio_dropped'] and n['autobio_count']==len(n['autobiography'])==n['autobio_serial'])
    if l['segment']==0:
        ck('pre-switch local masks are actual global, no retired prefix',not r['switched'] and not any(r[k] for k in ('arrivals','spent','granted','observation',*MASKS)) and l['local_slot']==n['slot'] and l['local_arrivals']==n['seen_arrivals'] and value(c)==value(n) and l['opportunity_end']==(26 if profile=='A26' else 24))
    else:
        ck('actual retired slice and disjoint local current union',profile=='B24x2' and l['segment']==1 and r['switched'] and r['arrivals']==30 and r['spent']==r['granted']==1 and r['observation']==7 and value(r)==CUT and l['local_slot']==n['slot']-24 and l['local_arrivals']==n['seen_arrivals']-r['arrivals'] and tuple(x|(y<<r['arrivals']) for x,y in zip(value(r),value(c)))==value(n) and l['opportunity_end']==26)
    mask=4095
    for rr in b['ledger']:
        ck('actual typed own evidence before finite prior',rr['mask_before']==mask and rr['owner']=='A')
        if rr['kind']=='CORRECTION':
            mask=4095;cc=rr['correction'];ck('actual correction summary source',any(x['serial']==cc['summary_serial'] and x['action']=='CORRECTION' and x['old_op']==cc['old_op'] and x['new_op']==cc['new_op'] for x in n['autobiography']))
        else:
            ops=[x['op'] for x in rr['actual']];mask=prune(mask,[rr['token1_id'],rr['token2_id']],ops);ck('actual work and valid bits retained including retired prefix',all(a&(1<<(z['work_id']-1)) and bool(v&(1<<(z['work_id']-1)))==z['valid_work'] for z in rr['actual']))
        ck('actual finite mask reconstructed exactly',mask==rr['mask_after'])
    ck('real current derived mask',mask==b['candidate_mask'] and mask.bit_count()==b['candidate_count'])

def workcheck(x,slot,wid,op,ok=True):
    z=receipt(x);ck('actual accepted native attempt, current op and immutable distinct work ID/slot',z['accepted'] and z['action']=='WORK' and z['slot']==slot and z['work_id']==wid and z['op']==op and z['functional']['status']==('accepted' if ok else 'unknown') and z['valid_work']==ok and z['functional']['operation']==op and not z['functional']['confirmed'] and not z['functional']['source_id'] and not z['functional']['cost'] and not z['learning']['question_id'] and x[2]['steps']==1);return z

def paircheck(x,slots,ids,ops):
    z=events(x,'step_receipt');raw=[r for r in x[1] if r['kind'] in ('arrival_commit','observation_receipt','decision_commit','step_receipt','expiry_receipt')];ck('two actual prospective commits and complete native receipts',[(r['kind'],r['part']) for r in raw]==[(k,i) for i in (1,2) for k in ('arrival_commit','observation_receipt','decision_commit','step_receipt','expiry_receipt')] and len(z)==2 and x[2]['steps']==2)
    for i in range(2):
        a,o,d,r,e=raw[5*i:5*i+5];ck('actual pair work source and functional success',all(y['slot']==slots[i] for y in (a,o,d,r,e)) and a['event_id']==o['event_id']==d['view']['work']['id']==r['work_id']==ids[i] and a['phrase']==o['phrase']==d['view']['work']['phrase']==r['phrase'] and o['known'] and o['op']==r['op']==ops[i] and d['view']['work_legal'] and not d['view']['teach_legal'] and o['native']['budget_before']==o['native']['budget_after']==0 and r['accepted'] and r['valid_work'] and r['functional']['status']=='accepted' and r['functional']['operation']==ops[i] and not r['functional']['confirmed'] and not r['functional']['source_id'] and not r['functional']['cost'] and not e['expired'])
    return z

def formal(c,profile):
    ck('actual blank owner and exact direct teaching',c['create'][0]==['create','A','lifetime-origin','X','Y','Z'] and not native(c['create'])['bindings'] and c['teach_recall'][0]==['teach',Y,'RECALL'] and c['teach_explain'][0]==['teach',Z,'EXPLAIN'])
    workcheck(c['blank_recall_work'],1,1,'RECALL',False);ck('genuine initially unavailable historical content',not native(c['blank_recall_work'])['autobiography'])
    p=receipt(c['paid_ask'])['learning'];qid=p['question_id'];ck('actual one paid teaching step2 and explicit answer to actual ID',p['action']=='REQUEST_TEACHING' and p['budget_before']==1 and p['budget_after']==0 and c['actual_answer'][0]==['answer',qid,'STATUS'] and native(c['actual_answer'])['attempted_mask']==1 and native(c['actual_answer'])['seen_arrivals']==2 and native(c['actual_answer'])['slot']==2)
    workcheck(c['future_status_work'],3,3,'STATUS');ck('actual first retained new independent need',c['unknown_u1'][0]==['submit',U[0]] and not one(c['unknown_u1'],'observation_receipt')['known'] and native(c['paid_closed'])['needs'][0]['phrase']==U[0] and native(c['paid_closed'])['slot']==3)
    old=paircheck(c['old_xy'],[4,5],[5,6],['STATUS','RECALL']);paircheck(c['old_xz'],[6,7],[7,8],['STATUS','EXPLAIN']);p=one(c['old_yz_propose'],'prediction');ck('actual previous learned proposal',p['sequence']==['RECALL','EXPLAIN'] and c['old_yz_confirm'][0]==['confirm',p['proposal_id']]);paircheck(c['old_yz_confirm'],[8,9],[9,10],p['sequence'])
    ck('two actual corrections preserve original immutable evidence and reset finite prior',c['correct_y'][0]==['correct',Y,'EXPLAIN'] and c['correct_z'][0]==['correct',Z,'RECALL'] and learning(c['correct_y'])['candidate_mask']==learning(c['correct_z'])['candidate_mask']==4095 and learning(c['correct_z'])['ledger'][:2]==learning(c['old_xz'])['ledger'] and learning(c['correct_z'])['ledger_count']==4)
    paircheck(c['new_xy'],[10,11],[11,12],['STATUS','EXPLAIN']);paircheck(c['new_xz'],[12,13],[13,14],['STATUS','RECALL']);ck('actual six immutable records and newly learned distinct order',learning(c['new_xz'])['ledger_count']==6 and learning(c['new_xz'])['candidate_mask']==4 and [a['mask_after'] for a in learning(c['new_xz'])['ledger']]==[33,1,4095,4095,516,4])
    for i,phrase in enumerate(U[1:],2):
        need=c[f'unknown_u{i}'];nr=one(need,'observation_receipt');uid=15+3*(i-2);sl=14+2*(i-2);a=workcheck(c[f'u{i}_recall_work'],sl,uid+1,'RECALL');e=workcheck(c[f'u{i}_explain_work'],sl+1,uid+2,'EXPLAIN');s=native(need)['autobiography'][-1]
        ck('genuine newly distinct unsupported input and retained STOP summary, no fabricated world answer',need[0]==['submit',phrase] and nr['event_id']==uid and not nr['known'] and nr['op'] is None and nr['native']['action']=='STOP' and not need[2]['steps'] and s['phrase']==phrase and s['action']=='STOP' and s['cost']==0)
        needle=f"learning_serial={s['serial']}; phrase={phrase}; action=STOP; cost=0"
        ck('actual two distinct real native memory/why outputs from this new actual observation',needle in a['functional']['detail'] and needle in e['functional']['detail'] and '(not confirmed effect)' in a['functional']['detail'] and e['functional']['detail'].endswith('latest retained summary reason='+s['reason']) and qid in a['functional']['detail'] and qid in e['functional']['detail'])
    workcheck(c['slot24_inventory_work'],24,30,'STATUS');z=c['precut_inspect'];n=native(z);l=life(z);ck('actual 24 opportunities/30 arrivals and precise one-paid prefix',n['slot']==24 and n['seen_arrivals']==30 and value(n)==CUT and n['resource']['spent']==n['resource']['total_granted']==1 and not n['resource']['remaining'] and not n['queue'] and len(n['needs'])==6 and len(n['autobiography'])==10 and n['resource']['observation']==7 and l['segment']==0)
    idle=c['closed_idle'];ck('actual closed idle no count or state change',idle[2]['status']=='idle' and not idle[2]['steps'] and state(idle)==state(z))
    if profile!='A26':
        reject(idle,c['old_segment_cap_refusal']);p=c['boundary_pause'];s=c['explicit_one_segment_switch'];ck('actual one paused closed switch no native activity, generation or epoch mutation',one(s,'lifetime_switch_receipt')['status']=='accepted' and not s[2]['steps'] and not own(s)['active'] and own(s)['context']==own(p)['context'] and {k:v for k,v in native(s).items() if k!='management_bytes'}=={k:v for k,v in native(p).items() if k!='management_bytes'} and learning(s)==learning(p) and life(s)['segment']==1 and life(s)['local_slot']==life(s)['local_arrivals']==0 and value(life(s)['current'])==(0,0,0,0) and value(life(s)['retired'])==CUT)
        reject(c['boundary_open'],c['duplicate_switch_refusal']);reject(c['duplicate_switch_refusal'],c['no_new_grant_after_open'])
    else:reject(c['boundary_open'],c['no_new_grant_after_open'])
    save,opened=c['boundary_save'],c['boundary_open'];a=native(save);o=native(opened);ra=dict(a['resource']);ro=dict(o['resource']);ra.pop('epoch');ro.pop('epoch');ck('actual fresh process opens paused, no automatically added segment/refund/replay',opened[2]['pid']!=save[2]['pid'] and own(opened)['context']=='lifetime-fresh' and not own(opened)['active'] and life(opened)==life(save) and ra==ro and all(a[k]==o[k] for k in a if k not in ('resource','management_bytes','own_bytes')) and learning(save)['ledger']==learning(opened)['ledger'] and learning(opened)['generation']==learning(save)['generation']+1 and not learning(opened)['proposal_count'])
    stale=one(c['real_unconsumed_precut_proposal'],'prediction')['proposal_id'];ck('actual unconsumed old proposal captured with two-slot room; no replay',stale and c['old_proposal_after_boundary'][0]==['confirm',stale] and len([x for x in learning(c['real_unconsumed_precut_proposal'])['proposals'] if x['id']==stale and not x['used']])==1);reject(c['resume_after_restore'],c['old_proposal_after_boundary'])
    p=one(c['fresh_learned_yz'],'prediction');ck('actual fresh current explicit new proposal matches post-correction order',p['proposal_id']!=stale and p['sequence']==['EXPLAIN','RECALL'] and c['fresh_yz_confirm'][0]==['confirm',p['proposal_id']]);z=paircheck(c['fresh_yz_confirm'],[25,26],[31,32],p['sequence']);ck('actual final learned functions read last new own STOP, authentic earlier paid answer, no world claim',all(U[-1] in x['functional']['detail'] and qid in x['functional']['detail'] and '(not confirmed effect)' in x['functional']['detail'] for x in z))
    for proposal,confirmed in (('old_yz_propose','old_yz_confirm'),('fresh_learned_yz','fresh_yz_confirm')):
        pp=one(c[proposal],'prediction');cc=one(c[confirmed],'confirm_commit');rr=one(c[confirmed],'confirm_receipt');ck('actual explicit frozen confirmation before native pair with valid functional outcomes',cc['proposal_id']==rr['proposal_id']==pp['proposal_id'] and cc['sequence']==rr['sequence']==pp['sequence'] and rr['completed'] and rr['valid_work_count']==2 and c[confirmed][1].index(cc)<c[confirmed][1].index(events(c[confirmed],'arrival_commit')[0]))
    final=c['terminal_inspect'];n=native(final);ck('actual same-owner full lifetime final counts and retained history',n['slot']==26 and n['seen_arrivals']==32 and value(n)==FINAL and n['resource']['total_granted']==n['resource']['spent']==1 and n['resource']['observation']==7 and len(n['needs'])==6 and len(n['autobiography'])==10 and learning(final)['ledger']==learning(c['new_xz'])['ledger'] and learning(final)['ledger_count']==6 and sum(x[2]['steps'] for x in c.values())==26)
    actual=[r for x in c.values() for r in events(x,'step_receipt')];ck('actual full native function and paid teaching denominator',collections.Counter((r['action'],r['functional']['status']) for r in actual)=={('WORK','accepted'):24,('WORK','unknown'):1,('TEACH',''):1});return actual,final

class Reader:
    def __init__(self,b):self.b=b;self.at=0
    def take(self,n):ck('bounded actual binary field',0<=n<=len(self.b)-self.at);r=self.b[self.at:self.at+n];self.at+=n;return r
    def u(self,n):return int.from_bytes(self.take(n),'little')
    def blob(self):return self.take(self.u(4))
    def text(self):return self.blob().decode()
    def end(self):ck('complete actual binary parse',self.at==len(self.b))
def unwrap(x,magic,ver):
    p=len(magic);ck('actual magic/version/size and SHA',x[:p]==magic and len(x)<=262144 and struct.unpack_from('<II',x,p)==(ver,len(x)-p-40) and x[p+8:p+40]==hashlib.sha256(x[p+40:]).digest());return x[p+40:]
def decode(data):
    body=unwrap(data,b'GMLIFE1\n',1);r=Reader(body);owner,epoch=r.text(),r.text();tokens=[r.text() for _ in range(3)];gen,bound,eg=r.u(4),r.u(4),r.u(4);nested=r.blob();after_nested=r.at;records=[]
    for _ in range(r.u(1)):
        kind,trans,rid=r.u(1),r.u(1),r.u(1);context=r.text();slot,arr=r.u(1),r.u(1);before,after=r.u(2),r.u(2);gb,ga=r.u(4),r.u(4);x=dict(kind=kind,id=rid,context=context,slot=slot,arr=arr,before=before,after=after,gb=gb,ga=ga)
        if kind==0:x['tokens']=[r.u(1),r.u(1)];x['actual']=[[r.u(1) for _ in range(5)] for _ in range(2)]
        else:ck('known correction kind',kind==1);x['correction']=[r.u(1),r.u(1),r.u(1),r.u(4)]
        records.append(x)
    r.end();nb=unwrap(nested,b'GMLNAT1\n',1);n=Reader(nb);ck('exact one actual native owner',n.u(1)==1 and n.u(1)==0 and n.text()==owner=='A' and tokens==['X','Y','Z']);display=n.text();fm=n.blob();unwrap(fm,b'FM17CP6\n',6);slot,arr=n.u(4),n.u(4);local=tuple(n.u(8) for _ in range(4));ck('no live queue at actual saved cut',n.u(4)==0);recent=[n.text() for _ in range(n.u(4))];pos=n.at;profile=n.u(4);switched=bool(n.u(1));ret=dict(switched=switched,arrivals=n.u(4),spent=n.u(4),granted=n.u(4),observation=n.u(4));ret.update({k:n.u(8) for k in MASKS});n.end();ck('exact 53 new metadata bytes, no persisted extra union copy',len(nb)-pos==53)
    return dict(body=body,nested=nested,nested_body=nb,fm=fm,nested_payload_at=after_nested-len(nested),meta_at=pos,owner=owner,epoch=epoch,gen=gen,bound=bound,eg=eg,slot=slot,arr=arr,local=local,recent=recent,profile=profile,retired=ret,records=records)

def checkpoint(root,row,resolve):
    m=row['checkpoint'];data=raw(root,m['archive_path']);ck('actual complete archive equals saved exact byte/hash',len(data)==m['bytes'] and sha(data)==m['sha256']==m['archive_sha']);d=decode(data);save=resolve(row['save_ref']);n=native(save);l=life(save);b=learning(save);ck('actual saved owner, native global ordinals/current masks and retired prefix',d['epoch']==own(save)['context'] and d['slot']==n['slot']==24 and d['arr']==n['seen_arrivals']==30 and d['local']==value(l['current']) and d['retired']==l['retired'] and d['recent']==n['recent'] and d['profile']==(1 if row['profile']=='A26' else 2) and d['gen']==b['generation'] and d['bound']==b['boundaries'] and d['eg']==b['epoch_generation'] and len(d['records'])==6)
    for z,e in zip(d['records'],b['ledger']):
        ck('exact typed historical record through segment boundary',z['id']==e['id'] and z['context']==e['context'] and z['slot']==e['observed_slot'] and z['arr']==e['observed_arrivals'] and z['before']==e['mask_before'] and z['after']==e['mask_after'] and z['gb']==e['generation_before'] and z['ga']==e['generation_after'])
        if z['kind']==0:ck('exact original native demo work IDs, slot, binding, op and outcome',z['actual']==[[x['work_id'],x['slot'],x['binding_index'],OPS.index(x['op']),0 if x['valid_work'] else 1] for x in e['actual']])
        else:ck('exact original correction provenance',z['correction']==[e['correction']['binding_index'],OPS.index(e['correction']['old_op']),OPS.index(e['correction']['new_op']),e['correction']['summary_serial']])
    return data,d

def main():
    root=Path(sys.argv[1]).resolve();rows=[json.loads(x) for x in ls(raw(root,'activity.stdout'))];cfg=rows[0];ck('fixed formal protocol and tested native binary',cfg['kind']=='configuration' and rows[-1]['kind']=='summary' and cfg['protocol']=='LIFETIME-01-v1' and cfg['native_binary_sha']==sha(raw(root,'genesis_mind')) and cfg['expected_slots']==26 and cfg['expected_arrivals']==32 and cfg['expected_grant']==1 and cfg['expected_records']==6 and cfg['phrases']=={'X':X,'Y':Y,'Z':Z,'unknown':list(U)})
    cases,resolve,starts=transport(root,rows);A=cases['A26'];B=cases['B'];q=cases['QUEUE'];p=cases['PENDING'];r=cases['RETIRED']
    for cid,case in cases.items():
        for cmd in case.values():audit_state(cmd,'A26' if cid=='A26' else 'B24x2')
    aa,af=formal(A,'A26');bb,bf=formal(B,'B24x2')
    def semantic(z):return {k:v for k,v in z.items() if k not in ('pid','command_id')}
    ck('exact same observable actual native 26-step event payloads/operations/receipts',list(map(semantic,aa))==list(map(semantic,bb)))
    common=[k for k in A if not k.endswith('_exit')];ck('same actual accepted external workload and order; B-only explicit negative/switch',common==[k for k in B if not k.endswith('_exit') and k not in ('old_segment_cap_refusal','explicit_one_segment_switch','duplicate_switch_refusal')])
    for key in common:
        x,y=A[key],B[key];ck('same literal external actual inputs and outcomes',x[0]==y[0] and x[2]['status']==y[2]['status'] and x[2]['steps']==y[2]['steps'])
        a,b=native(x),native(y);ck('same lifetime native actual semantic state, measured allocation separately',all(a[k]==b[k] for k in a if k not in ('own_bytes','management_bytes')) and learning(x)['ledger']==learning(y)['ledger'] and learning(x)['candidate_mask']==learning(y)['candidate_mask'])
    ck('A26 true one segment vs B current 2 slots at actual final lifetime',life(af)['segment']==0 and life(af)['local_slot']==26 and life(bf)['segment']==1 and life(bf)['local_slot']==life(bf)['local_arrivals']==2 and value(life(bf)['current'])==(3,3,3,0) and value(life(bf)['retired'])==CUT)
    reject(q['known_live_queue'],q['queue_pause_refusal']);reject(q['queue_pause_refusal'],q['switch_live_queue_refusal']);ck('real nonempty queue earlier active state retained no false exact cap+queue conjunction',native(q['switch_live_queue_refusal'])['queue'] and life(q['switch_live_queue_refusal'])['segment']==0 and native(q['switch_live_queue_refusal'])['slot']==0 and native(q['switch_live_queue_refusal'])['seen_arrivals']==1 and 'nonempty actual work queue' in one(q['switch_live_queue_refusal'],'lifetime_switch_receipt')['reason'])
    z=receipt(p['pending_actual_ask']);old=native(p['pending_actual_ask']);new=native(p['pause_actual_expiry']);ck('separate genuine paid pending then legal native epoch expiry without refund or work',z['action']=='TEACH' and z['learning']['question_id']==old['resource']['pending_id'] and old['resource']['spent']==new['resource']['spent']==old['resource']['total_granted']==new['resource']['total_granted']==1 and not new['resource']['remaining'] and not new['resource']['pending_id'] and new['slot']==old['slot']==1 and one(p['pause_actual_expiry'],'pause_receipt')['status']=='accepted' and new['needs'][0]['state']=='expired' and any(x['question_id']==z['learning']['question_id'] and x['response']=='expired' for x in new['autobiography']));reject(p['pause_actual_expiry'],p['expired_qid_rejection']);reject(p['expired_qid_rejection'],p['no_refund_or_second_grant'])
    saved=[x for x in rows if x['kind']=='boundary_saved'];ck('two true actual boundary files',[(x['profile'],x['checkpoint']['name']) for x in saved]==[('A26','mind.lifetime'),('B24x2','mind.lifetime')]);a_data,a=checkpoint(root,saved[0],resolve);b_data,b=checkpoint(root,saved[1],resolve)
    for x in [z for z in rows if z['kind']=='restart']:
        ck('actual distinct reaped process and unchanged physical checkpoint bytes',x['old_pid']!=x['new_pid'] and resolve(x['exit_ref'])[0]==['exit'] and resolve(x['open_ref'])[0][0]=='open' and x['before']['sha256']==x['after']['sha256'])
    ck('same actual native private payload/typed records while B persists retired exact prefix without union duplication',a['fm']==b['fm'] and a['records']==b['records'] and a['local']==CUT and not a['retired']['switched'] and b['local']==(0,0,0,0) and b['retired']['switched'] and value(b['retired'])==CUT)
    mut=next(x for x in rows if x['kind']=='mutation_capture');bad_data=raw(root,mut['destination']['archive_path']);bad=decode(bad_data);off=b['meta_at']+9;ck('real rehashed retired.spent semantic corruption only 1→0 nested field, native private blob untouched',b['nested_body'][off]==1 and bad['nested_body']==b['nested_body'][:off]+b'\0'+b['nested_body'][off+1:] and len(bad['nested'])==len(b['nested']) and bad['body']==b['body'][:b['nested_payload_at']]+bad['nested']+b['body'][b['nested_payload_at']+len(b['nested']):] and b['fm']==bad['fm'] and b['records']==bad['records'] and bad['retired']['spent']==0 and b['retired']['spent']==1 and mut['destination']['sha256']==sha(bad_data) and mut['source']['sha256']==mut['source_after']['sha256']==sha(b_data))
    ck('real semantic corrupted retired file refused null state in fresh normal PID, no work and original physical checkpoint unchanged',r['actual_retired_mismatch_refusal'][2]['status']=='rejected' and state(r['actual_retired_mismatch_refusal']) is None and not r['actual_retired_mismatch_refusal'][2]['steps'] and raw(root,'user_dirs/B/bad.lifetime')==bad_data and raw(root,'user_dirs/B/mind.lifetime')==b_data)
    # Actual source/profile metadata overhead and real per-trajectory child
    # cost (monotonic process elapsed). No performance superiority inferred.
    end={z['process_id']:z for z in rows if z['kind']=='process_exit'};sizes={}
    for name,c,f,d in [('A26',A,af,a_data),('B',B,bf,b_data)]:sizes[name]=dict(final_native_own_bytes=native(f)['own_bytes'],final_management_bytes=native(f)['management_bytes'],final_total_own_bytes=learning(f)['total_own_bytes'],lifetime_metadata_bytes=life(f)['metadata_bytes'],lifetime_metadata_memory_bytes=life(f)['metadata_memory_bytes'],actual_cut_checkpoint_bytes=len(d),actual_child_elapsed_ns=sum(v['elapsed_ns'] for k,v in end.items() if k.startswith(name+'-p')),actual_save_roundtrip_wall_ns=next(x['save_elapsed_ns'] for x in rows if x['kind']=='boundary_saved' and x['case_id']==name),actual_open_roundtrip_wall_ns=next(x['open_elapsed_ns'] for x in rows if x['kind']=='restart' and x['case_id']==name),save_open_native_commands=2)
    print(json.dumps({'status':'PASS','checks':N,'formal_slots_each':26,'formal_arrivals_each':32,'formal_work_each':25,'formal_valid_each':24,'formal_unknown_each':1,'formal_paid_each':1,'same_observable_functional_receipts':True,'retired_segment_actual':True,'sizes_and_cost':sizes,'conclusion':'bounded two-segment engineering only; A26 comparator tie; no unbounded adoption conclusion'},ensure_ascii=False,sort_keys=True))

if __name__=='__main__':
    try:main()
    except Exception as e:
        print(json.dumps({'status':'FAIL','checks_before_failure':N,'error':f'{type(e).__name__}: {e}'},ensure_ascii=False,sort_keys=True));raise SystemExit(1)

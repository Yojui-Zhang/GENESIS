#!/usr/bin/env python3
"""BRIDGE-02 independent grade from captured real TSV/JSONL/checkpoint bytes only."""
import collections
import hashlib
import itertools
import json
import struct
import sys
from pathlib import Path

checks=0
OPS=('STATUS','RECALL','EXPLAIN')
WORK_EVENTS=['arrival_commit','observation_receipt','decision_commit','step_receipt','expiry_receipt']
PHRASES={'X':'顯示我的目前狀態','Y':'回想我的實際學習紀錄','Z':'說明我現在的實際理由','OTHER':'這個問題尚未學會'}

def ck(name,yes):
    global checks
    checks+=1
    if not yes:raise AssertionError(name)
def sha(data):return hashlib.sha256(data).hexdigest()
def exactref(record):return {k:v for k,v in record.items() if k!='kind'}
def path(root,rel):
    p=root/rel;ck('confined genuine original',p.resolve()==p and p.is_relative_to(root) and p.is_file() and not p.is_symlink());return p
def lines(p):
    x=p.read_bytes().splitlines(keepends=True);ck('complete raw newline boundaries',all(v.endswith(b'\n') for v in x));return x

def audit_raw(root,rows):
    allrec={};stages=collections.defaultdict(dict);live=None;pending=None;starts={};exits={};pids=set()
    for rec in rows:
        k=rec['kind']
        if k=='process_start':
            pid=rec['pid'];name=rec['process_id'];ck('actual sequential unique new native PID',live is None and pending is None and name not in starts and pid not in pids and pid>0)
            ck('actual expected scope/argv/cwd',rec['case_id'] in ('FORMAL','CONTROL') and rec['scope']==('formal' if rec['case_id']=='FORMAL' else 'control') and rec['cwd']=='user_dirs/'+rec['case_id'] and rec['argv_mode']==('bridge-test' if name=='CONTROL-p01' else 'bridge') and 0<rec['child_cpu_cap']<=180 and name==f"{rec['case_id']}-p{rec['part']:02d}")
            pids.add(pid);starts[name]=rec;live=name
            cmds=lines(path(root,rec['commands_path']));out=lines(path(root,rec['stdout_path']));ck('native actual stdout/commands exist',cmds and out);stages[name]={'cmds':cmds,'out':out,'last':0,'n':0,'start':rec}
        elif k=='command_commit':
            name=rec['process_id'];d=stages[name];ck('actual commit before result in correct PID',live==name and pending is None and rec['pid']==starts[name]['pid'] and rec['command_id']==d['n']+1)
            d['n']+=1;line=d['cmds'][d['n']-1];fields=line.decode('utf-8').removesuffix('\n').split('\t')
            ck('exact native committed command bytes and requested fields',rec['send_requested']==fields and rec['command']==fields[0] and rec['command_sha']==sha(line));pending=rec
        elif k=='command_receipt':
            name=rec['process_id'];d=stages[name];ck('one matching actual receipt and command closure',live==name and pending is not None and all(rec[key]==val for key,val in pending.items() if key!='kind'))
            a,b=rec['stdout_first_line'],rec['stdout_last_line'];ck('contiguous complete native output slices',a==d['last']+1 and a<=b<=len(d['out']));raw=d['out'][a-1:b];ev=[json.loads(x) for x in raw];d['last']=b
            ck('exact actual output bytes and one result sentinel',rec['stdout_slice_sha']==sha(b''.join(raw)) and rec['result_line_sha']==sha(raw[-1]) and ev[-1]['kind']=='result' and all(x['kind']!='result' for x in ev[:-1]) and all(x['pid']==rec['pid'] and x['command_id']==rec['command_id'] for x in ev))
            z=ev[-1];ck('actual result fields',z['status']==rec['status'] and z['steps']==rec['steps'] and z['command']==rec['command'] and type(z['steps']) is int and 0<=z['steps']<=2 and bool(z['reason_zh']))
            ref=exactref(rec);key=(name,rec['command_id']);purpose=name+'_exit' if rec['command']=='exit' else rec['purpose'];ck('unique raw reference and purpose',key not in allrec and purpose not in stages[rec['case_id']+'.purpose']);value=(rec['send_requested'],ev[:-1],z,ref);allrec[key]=value;stages[rec['case_id']+'.purpose'][purpose]=value;pending=None
        elif k=='process_exit':
            name=rec['process_id'];d=stages[name];st=starts[name];ck('actual native process exit and reap after all raw receipts',live==name and pending is None and rec['pid']==st['pid'] and name not in exits and rec['returncode']==0 and rec['normal_exit_requested'] and rec['commands']==d['n']==len(d['cmds']) and rec['stdout_lines']==d['last']==len(d['out']) and not rec['trailing_bytes'])
            ck('actual archived process bytes/exit record',rec['commands_sha']==sha(b''.join(d['cmds'])) and rec['stdout_sha']==sha(b''.join(d['out'])) and rec['stderr_sha']==sha(path(root,st['stderr_path']).read_bytes()) and json.loads(path(root,rec['exit_path']).read_bytes())=={k:v for k,v in rec.items() if k not in ('kind','exit_path')})
            ck('actual stderr has no unexpected failure',path(root,st['stderr_path']).stat().st_size==0);exits[name]=rec;live=None
    ck('all five real sequential actual process exits',live is None and pending is None and list(starts)==list(exits)==['FORMAL-p01','FORMAL-p02','FORMAL-p03','CONTROL-p01','CONTROL-p02'] and len(pids)==5)
    def resolve(ref):
        x=allrec[(ref['process_id'],ref['command_id'])];ck('exact archived reference not reconstructed',x[3]==ref);return x
    for report in [x for x in rows if x['kind']=='case_end']:
        case=report['case_id'];refs=[resolve(x) for x in report['command_refs']];actual=[v for k,v in allrec.items() if k[0].startswith(case+'-p')]
        ck('case closes every actual command in order',refs==actual and report['commands']==len(actual) and report['steps']==sum(x[2]['steps'] for x in actual) and resolve(report['terminal_ref'])[0]==['inspect'] and resolve(report['exit_ref'])[0]==['exit'])
    return stages['FORMAL.purpose'],stages['CONTROL.purpose'],resolve,starts,allrec

def data(cmd):return cmd[2]['state']
def own(cmd):return data(cmd)['owners'][0]
def native(cmd):return own(cmd)['state']
def bridge(cmd):return data(cmd)['bridge']
def events(cmd,kind):return [x for x in cmd[1] if x['kind']==kind]
def one(cmd,kind):
    x=events(cmd,kind);ck(f'one actual {kind}',len(x)==1);return x[0]
def actual_work(cmd):return events(cmd,'step_receipt')
def reject(before,after):
    ck('actual rejected command exact state and no native action',after[2]['status']=='rejected' and after[2]['steps']==0 and data(before)==data(after) and not any(e['kind'] in WORK_EVENTS for e in after[1]))

def evaluate(h,pair):
    mapping,direction=h;m=[mapping['XYZ'.index(t)] for t in pair];return m if direction=='forward' else m[::-1]
def prune(mask,pair,actual):
    family=list(itertools.product(itertools.permutations(OPS),('forward','reverse')))
    return sum(1<<i for i,h in enumerate(family) if mask&(1<<i) and evaluate(h,pair)==actual)
def infer(mask,pair):
    family=list(itertools.product(itertools.permutations(OPS),('forward','reverse')))
    found={tuple(evaluate(h,pair)) for i,h in enumerate(family) if mask&(1<<i)}
    return list(next(iter(found))) if len(found)==1 else None

def audit_state(cmd):
    s=data(cmd)
    if s is None:return
    o=own(cmd);n=native(cmd);b=bridge(cmd);q=n['resource'];func=n['functions'];k,a,v,e=[n[z] for z in ('known_mask','attempted_mask','valid_mask','expired_mask')]
    ck('single actual native owner, exact native limits and resource conservation',s['owner_count']==1 and s['selected']==o['owner']=='A' and o['context']==q['epoch'] and o['active']==n['activity_enabled'] and q['enabled'] and q['renewable'] and s['session_granted']==q['total_granted']==q['spent']+q['remaining'] and q['total_granted']<=1 and q['spent']==q['serial']==n['activity_operations'] and q['remaining']<=1 and n['slot']<=24 and n['seen_arrivals']<=48)
    ck('actual own and management and new learning bounds',n['own_bytes']<=32768 and n['management_bytes']<=8192 and b['additional_private_bytes']<=2048 and b['total_own_bytes']<=32768 and b['ledger_count']==len(b['ledger'])<=6 and b['ledger_dropped']==0 and b['candidate_count']==b['candidate_mask'].bit_count())
    live=sum(1<<(w['id']-1) for w in n['queue']);ck('actual historical work masks/queue and work/teaching clock',a&~k==v&~a==e&~k==e&a==0 and live==k&~(a|e) and k<1<<n['seen_arrivals'] and sum(f['attempts'] for f in func)==a.bit_count()==n['memory_clock'] and sum(f['successes'] for f in func)==v.bit_count() and a.bit_count()+q['spent']==n['slot'])
    ck('no actual forbidden source/effect/memory substitution',not n['sequence'] and not n['evidence_order'] and not n['experience_count'] and not n['belief_count'] and not n['goal_active'] and not n['native_pending_effect'] and not n['goal']['used'] and not n['goal']['budget'] and not n['experiences'] and not n['last_reason'] and n['memory_policy']=='K0' and len(n['bindings'])<=3 and n['autobio_dropped']==0 and n['autobio_count']==len(n['autobiography'])==n['autobio_serial'])
    mask=4095;count=0;historical=0;last_correction=0
    for i,r in enumerate(b['ledger'],1):
        ck('actual ordered immutable own record and prior mask',r['id']==i and r['owner']==o['owner'] and r['mask_before']==mask and r['generation_after']==r['generation_before']+1)
        if r['kind']=='CORRECTION':
            mask=4095;count=0;last_correction=i
            ck('correction record genuine native own summary separate from confirmed effect',any(x['serial']==r['correction']['summary_serial'] and x['action']=='CORRECTION' and x['old_op']==r['correction']['old_op'] and x['new_op']==r['correction']['new_op'] for x in n['autobiography']))
        else:
            ck('actual two native work references exist in own attempted mask',r['kind']=='DEMO' and len(r['actual'])==2 and all(a&(1<<(x['work_id']-1)) and bool(v&(1<<(x['work_id']-1)))==x['valid_work'] and x['functional_status']==('ACCEPTED' if x['valid_work'] else 'UNKNOWN') for x in r['actual']))
            mask=prune(mask,r['token1']+r['token2'],[x['op'] for x in r['actual']]);count+=1;historical+=1
        ck('derived current finite mask reflects actual evidence, no hidden truth',r['mask_after']==mask)
    stage='INVALIDATED' if last_correction and not count else 'UNKNOWN' if not count else 'CONTRADICTION' if not mask else 'CONFIRMED' if mask.bit_count()==1 else 'PARTIAL'
    ck('actual derived learner and history counts',b['candidate_mask']==mask and b['current_demo_count']==b['demonstration_count']==count and b['historical_demo_count']==historical and b['last_correction_id']==last_correction and b['current_stage']==stage)

def setup(d):
    p=PHRASES
    ck('actual blank owner created and legally named tokens without hidden mapping',d['create'][0][0]=='create' and d['create'][0][1]=='A' and d['create'][0][3:6]==['X','Y','Z'] and not own(d['create'])['active'] and not native(d['create'])['bindings'] and not native(d['create'])['autobiography'] and not native(d['create'])['slot'])
    ck('actual explicit only two initial teach operations',d['teach_recall'][0]==['teach',p['Y'],'RECALL'] and d['teach_explain'][0]==['teach',p['Z'],'EXPLAIN'] and len(native(d['teach_explain'])['bindings'])==2)
    z=one(d['blank_recall_work'],'step_receipt');ck('real blank native recall UNKNOWN retained as unsuccessful',z['op']=='RECALL' and z['action']=='WORK' and z['work_id']==1 and z['slot']==1 and z['accepted'] and z['functional']['status']=='unknown' and not z['valid_work'] and native(d['blank_recall_work'])['valid_mask']==0 and not native(d['blank_recall_work'])['autobiography'])
    obs=one(d['observe_status_need'],'observation_receipt');ck('real unknown observed no backfill/work',obs['event_id']==2 and obs['phrase']==p['X'] and not obs['known'] and obs['op'] is None and obs['native']['action']=='STOP' and not d['observe_status_need'][2]['steps'])
    q=native(d['explicit_grant'])['resource'];ck('actual one authorized grant available before paid request',q['total_granted']==q['remaining']==1 and not q['spent'])
    z=one(d['paid_request'],'step_receipt');qid=z['learning']['question_id'];ck('real native actual paid question uses one opportunity no work/arrival',z['action']=='TEACH' and z['slot']==2 and z['work_id']==0 and z['learning']['action']=='REQUEST_TEACHING' and z['learning']['phrase']==p['X'] and z['learning']['budget_before']==1 and z['learning']['budget_after']==0 and qid and qid==native(d['paid_request'])['resource']['pending_id'])
    ck('explicit response to actual exact qid adds STATUS binding with no memory of fictional work',d['teacher_answer'][0]==['answer',qid,'STATUS'] and native(d['teacher_answer'])['slot']==2 and native(d['teacher_answer'])['seen_arrivals']==2 and native(d['teacher_answer'])['attempted_mask']==1 and native(d['teacher_answer'])['valid_mask']==0 and not native(d['teacher_answer'])['resource']['pending_id'])
    work=one(d['future_status_work'],'step_receipt');ck('future actual resubmitted status accepted',work['work_id']==3 and work['slot']==3 and work['op']=='STATUS' and work['functional']['status']=='accepted' and work['valid_work'])
    obs=one(d['observe_separate_unknown'],'observation_receipt');ck('second actual distinct unresolved unknown no execution',obs['event_id']==4 and obs['phrase']==p['OTHER'] and not obs['known'] and obs['native']['action']=='STOP' and not d['observe_separate_unknown'][2]['steps'])
    s=native(d['paid_closed_inspect']);q=s['resource'];a=s['autobiography'];ck('actual closed paid source G=S1 A0, nonaligned history and unresolved need',s['slot']==3 and s['seen_arrivals']==4 and s['known_mask']==s['attempted_mask']==5 and s['valid_mask']==4 and q['total_granted']==q['spent']==q['serial']==1 and not q['remaining'] and not q['pending_id'] and not s['queue'] and s['needs']==[{'phrase':p['OTHER'],'state':'unresolved','seen':1,'first_seen':2,'last_seen':2}])
    paid=[x for x in a if x['question_id']==qid];ck('genuine paid answer autobiographical provenance',len(paid)==1 and paid[0]['response']=='answer' and paid[0]['action']=='REQUEST_TEACHING' and paid[0]['new_op']=='STATUS' and paid[0]['cost']==1 and a[-1]['action']=='STOP')
    return paid[0],s

def duo(cmd,role,work_ids,slots,expected):
    raw=[x for x in cmd[1] if x['kind'] in WORK_EVENTS];ck('two actual prospective commit/observation/decision/work/expiry sequences',[(x['kind'],x['part']) for x in raw]==[(k,j) for j in (1,2) for k in WORK_EVENTS] and cmd[2]['steps']==2)
    actual=[]
    for j in range(2):
        a,o,d,t,e=raw[j*5:j*5+5];w=work_ids[j];slot=slots[j];f=t['functional']
        ck('actual work IDs distinct from time, exact current known operational authority',all(x['slot']==slot for x in (a,o,d,t,e)) and a['event_id']==o['event_id']==d['view']['work']['id']==t['work_id']==w and a['phrase']==o['phrase']==d['view']['work']['phrase']==t['phrase'] and o['known'] and o['op']==t['op']==d['view']['work']['op']==expected[j] and o['due']==slot+2 and d['view']['work_legal'] and not d['view']['teach_legal'] and o['native']['budget_before']==o['native']['budget_after']==0 and not e['expired'])
        ck('actual accepted native valid work, no hidden learning/source/effect',t['accepted'] and t['action']=='WORK' and t['valid_work'] and f['operation']==t['op'] and f['status']=='accepted' and not f['confirmed'] and not f['cost'] and not f['source_id'] and not f['handle'] and not t['learning']['question_id'])
        actual.append(t['op'])
    return raw,actual

def recorded_demo(cmd,expected_id,pair,expected_ops,work_ids,slots,before_mask):
    ck('actual fixed demonstration commands use exact existing native phrases, no hidden op answer',cmd[0]==['demonstrate',*pair,*[PHRASES[x] for x in pair]])
    raw,actual=duo(cmd,'demonstrate',work_ids,slots,expected_ops);r=one(cmd,'demo_receipt');e=one(cmd,'experience_recorded')['record'];new=prune(before_mask,pair,actual)
    ck('actual demo receipt and immutable native record tied to two actual primitive receipts',r['complete'] and r['admitted'] and r['sequence']==actual and r['token1']+r['token2']==pair and e['id']==expected_id and e['kind']=='DEMO' and e['mask_before']==before_mask and e['mask_after']==new and e['observed_arrivals']==work_ids[-1] and e['observed_slot']==slots[-1] and [x['work_id'] for x in e['actual']]==work_ids and [x['slot'] for x in e['actual']]==slots and [x['op'] for x in e['actual']]==actual and all(x['functional_status']=='ACCEPTED' and x['valid_work'] for x in e['actual']) and bridge(cmd)['ledger'][-1]==e)
    return new

def confirmed_target(proposed,cmd,mask,expected,work_ids,slots,paid):
    p=one(proposed,'prediction');ck('actual unseen YZ independent finite singleton prediction before any actual target dispatch',proposed[0]==['propose','Y','Z'] and not proposed[2]['steps'] and p['status']=='KNOWN' and p['token1']=='Y' and p['token2']=='Z' and p['sequence']==infer(mask,'YZ')==expected and p['proposal_id'] and p['candidates']==1 and cmd[0]==['confirm',p['proposal_id']])
    raw,actual=duo(cmd,'confirm',work_ids,slots,expected);c=one(cmd,'confirm_commit');r=one(cmd,'confirm_receipt');ck('actual explicit one-use consent before actual work, all native accepted target receipts',cmd[1].index(c)<cmd[1].index(raw[0]) and r['completed'] and r['valid_work_count']==2 and c['proposal_id']==r['proposal_id']==p['proposal_id'] and c['sequence']==r['sequence']==actual and len(bridge(proposed)['ledger'])==len(bridge(cmd)['ledger']))
    needle=f"learning_serial={paid['serial']}; phrase={paid['phrase']}; action=REQUEST_TEACHING; cost=1; question_id={paid['question_id']}; response=answer; new_op=STATUS"
    ck('actual functional content contains own genuine paid summary and expressly not effect',all(needle in x['functional']['detail'] and '(not confirmed effect)' in x['functional']['detail'] for x in raw if x['kind']=='step_receipt'))
    return p['proposal_id'],actual

def preserved_open(saved,opened,epoch):
    a,b=native(saved),native(opened);x,y=bridge(saved),bridge(opened)
    ca,cb=dict(a['resource']),dict(b['resource']);ca.pop('epoch');cb.pop('epoch')
    nkeys=set(a)-{'own_bytes','management_bytes','resource'}
    ck('fresh actual paused owner/context, no replay/grant or changed own learning/work state',not own(opened)['active'] and own(saved)['context']!=own(opened)['context']==epoch and own(saved)['owner']==own(opened)['owner']=='A' and ca==cb and all(a[k]==b[k] for k in nkeys) and b['slot']==a['slot'] and not opened[2]['steps'])
    ck('derived learning and immutable history survive genuine restart, transient authority cleared',x['ledger']==y['ledger'] and x['candidate_mask']==y['candidate_mask'] and x['current_stage']==y['current_stage'] and y['boundaries']==x['boundaries']+1 and y['generation']==x['generation']+1 and y['epoch_generation']==y['generation'] and y['proposal_count']==0 and not y['authority_current'])

class Reader:
    def __init__(self,b):self.b=b;self.at=0
    def take(self,n):
        ck('actual bounded binary field',0<=n<=len(self.b)-self.at);x=self.b[self.at:self.at+n];self.at+=n;return x
    def u(self,n):return int.from_bytes(self.take(n),'little')
    def blob(self):return self.take(self.u(4))
    def text(self):return self.blob().decode('utf-8')
    def end(self):ck('no opaque trailing checkpoint body',self.at==len(self.b))
def unwrap(x,magic,version):
    h=len(magic);ck('actual bounded typed envelope version and SHA',len(x)<=262144 and x[:h]==magic and struct.unpack_from('<II',x,h)==(version,len(x)-h-40) and x[h+8:h+40]==hashlib.sha256(x[h+40:]).digest());return x[h+40:]
def decode_bridge(x):
    body=unwrap(x,b'GMBRIDGE1\n',1);r=Reader(body);owner,epoch=r.text(),r.text();tokens=[r.text() for _ in range(3)];gen,bound,egen=[r.u(4) for _ in range(3)];nb=r.blob()
    nr=Reader(unwrap(nb,b'GMCAND1\n',1));ck('one actual nested existing native owner',nr.u(1)==1 and nr.u(1)==0);nid,display,native_file=nr.text(),nr.text(),nr.blob();unwrap(native_file,b'FM17CP6\n',6)
    slot,arr=nr.u(4),nr.u(4);masks=[nr.u(8) for _ in range(4)];queue=[]
    for _ in range(nr.u(4)):queue.append((nr.u(4),nr.u(4),nr.u(4),nr.text(),nr.u(1)))
    recent=[nr.text() for _ in range(nr.u(4))];nr.end();records=[];work_offset=None
    for _ in range(r.u(1)):
        kind,trans,rid=r.u(1),r.u(1),r.u(1);context=r.text();s,a=r.u(1),r.u(1);before,after=r.u(2),r.u(2);gb,ga=r.u(4),r.u(4);d=dict(kind=kind,transition=trans,id=rid,context=context,slot=s,arrivals=a,before=before,after=after,generation_before=gb,generation_after=ga)
        if kind==0:
            d['tokens']=[r.u(1),r.u(1)]
            if work_offset is None:work_offset=r.at
            d['actual']=[[r.u(1) for _ in range(5)] for i in range(2)]
        else:
            ck('known correction tag',kind==1);d['correction']=[r.u(1),r.u(1),r.u(1),r.u(4)]
        records.append(d)
    r.end();ck('actual native nested owner and fixed token set',owner==nid=='A' and tokens==['X','Y','Z'] and len(records)<=6)
    return dict(body=body,nested=nb,owner=owner,epoch=epoch,generation=gen,boundaries=bound,epoch_generation=egen,slot=slot,arrivals=arr,masks=masks,queue=queue,recent=recent,records=records,work_offset=work_offset,display=display)
def verify_saved(checkpoint,raw_snapshot):
    actual=decode_bridge(raw_snapshot);o=own(checkpoint);n=native(checkpoint);b=bridge(checkpoint);ck('wire native metadata matches actual paused owner and exact typed stage',actual['epoch']==o['context'] and actual['display']==o['display_name'] and actual['slot']==n['slot'] and actual['arrivals']==n['seen_arrivals'] and actual['masks']==[n[k] for k in ('known_mask','attempted_mask','valid_mask','expired_mask')] and actual['recent']==n['recent'] and not actual['queue'] and actual['generation']==b['generation'] and actual['boundaries']==b['boundaries'] and actual['epoch_generation']==b['epoch_generation'] and len(actual['records'])==len(b['ledger']))
    for w,r in zip(actual['records'],b['ledger']):
        ck('typed immutable binary ledger vs actual raw receipt provenance',w['id']==r['id'] and w['context']==r['context'] and w['slot']==r['observed_slot'] and w['arrivals']==r['observed_arrivals'] and w['before']==r['mask_before'] and w['after']==r['mask_after'] and w['generation_before']==r['generation_before'] and w['generation_after']==r['generation_after'])
        if w['kind']==0:ck('exact persisted native demo IDs/outcome/operation',r['kind']=='DEMO' and w['tokens']==[r['token1_id'],r['token2_id']] and w['actual']==[[a['work_id'],a['slot'],a['binding_index'],OPS.index(a['op']),0 if a['functional_status']=='ACCEPTED' else 1] for a in r['actual']])
        else:ck('exact persisted correction record',r['kind']=='CORRECTION' and w['correction']==[r['correction']['binding_index'],OPS.index(r['correction']['old_op']),OPS.index(r['correction']['new_op']),r['correction']['summary_serial']])
    return actual

def main():
    root=Path(sys.argv[1]).resolve();rows=[json.loads(x) for x in lines(root/'activity.stdout')];cfg,summary=rows[0],rows[-1]
    ck('single fixed experiment configuration and actual terminal report',cfg['kind']=='configuration' and summary['kind']=='summary' and cfg['fixed_protocol']=='BRIDGE-02-v1' and cfg['phrases']==PHRASES and not cfg['teacher_fixture_in_native'] and cfg['native_binary_sha']==sha(path(root,'genesis_mind').read_bytes()) and cfg['formal_owners']==1 and cfg['formal_restores']==2 and cfg['formal_slots']==15 and cfg['formal_arrivals']==16 and cfg['formal_grant']==1 and cfg['formal_ledger']==6 and cfg['controls']==7 and cfg['raw_cap']==32*1024*1024)
    f,c,resolve,starts,allrec=audit_raw(root,rows)
    common=['create','teach_recall','teach_explain','resume','blank_recall_submit','blank_recall_work','observe_status_need','explicit_grant','paid_request','teacher_answer','future_status_submit','future_status_work','observe_separate_unknown','paid_closed_inspect']
    canonical_formal=common+['old_demo_xy','old_demo_xz','old_evidence','old_current','old_unseen_yz','old_confirm','old_unconsumed_yz','correction_y','intermediate_duplicate_scope_refusal','old_authority_refusal_intermediate','correction_z','corrected_without_fresh_evidence','invalidated_old_record','invalidated_current','formal_cut1_pause','formal_cut1_save','FORMAL-p01_exit','formal_cut1_open','restart1_old_evidence','restart1_invalidated','old_confirmation_after_new_pid','resume_after_first_open','new_demo_xy','new_demo_xz','new_evidence','new_current','new_unseen_yz','new_confirm','duplicate_consumed_confirmation','formal_cut2_pause','formal_cut2_save','FORMAL-p02_exit','formal_cut2_open','final_old_evidence','final_new_evidence','final_current','terminal_inspect','FORMAL-p03_exit']
    canonical_control=common+['control_demo_xy','control_demo_xz','control_prior_pause','control_prior_save','semantic_bad_evidence_copy','control_resume_for_newer_state','control_real_newer_correction','control_newer_pause','actual_partial_write_failure','CONTROL-p01_exit','foreign_owner_wrong_file','semantic_bad_evidence_open','legitimate_prior_open','control_retained_prior','terminal_inspect','CONTROL-p02_exit']
    ck('only fixed admitted normal CLI command sequence, no extra operation',list(f)==canonical_formal and list(c)==canonical_control)
    qids=[x for x in rows if x['kind']=='qid_bound'];ck('exact one actually derived external qid in each setup',len(qids)==2 and all(x['question_id']==one(resolve(x['question_ref']),'step_receipt')['learning']['question_id'] and x['question_ref']['purpose']=='paid_request' for x in qids))
    for cmd in allrec.values():audit_state(cmd)
    paid,source=setup(f);setup(c)
    old1=recorded_demo(f['old_demo_xy'],1,'XY',['STATUS','RECALL'],[5,6],[4,5],4095)
    old2=recorded_demo(f['old_demo_xz'],2,'XZ',['STATUS','EXPLAIN'],[7,8],[6,7],old1)
    oldid,oldseq=confirmed_target(f['old_unseen_yz'],f['old_confirm'],old2,['RECALL','EXPLAIN'],[9,10],[8,9],paid)
    stale=one(f['old_unconsumed_yz'],'prediction')['proposal_id'];ck('actual distinct unconsumed old proposal before correction',stale!=oldid and stale and f['old_authority_refusal_intermediate'][0]==['confirm',stale] and f['old_confirmation_after_new_pid'][0]==['confirm',stale])
    first=f['correction_y'];second=f['correction_z'];a=bridge(first);b=bridge(second)
    ck('actual native two explicit corrections swap current labels, invalidate old derived authority and preserve original ledger',first[0]==['correct',PHRASES['Y'],'EXPLAIN'] and second[0]==['correct',PHRASES['Z'],'RECALL'] and one(first,'teach_receipt')['status']=='accepted' and one(second,'teach_receipt')['status']=='accepted' and a['current_stage']==b['current_stage']=='INVALIDATED' and a['candidate_mask']==b['candidate_mask']==4095 and a['ledger'][:2]==b['ledger'][:2]==bridge(f['old_demo_xz'])['ledger'] and a['ledger'][-1]['correction']['summary_serial']==4 and b['ledger'][-1]['correction']['summary_serial']==5 and [x['op'] for x in native(first)['bindings']].count('EXPLAIN')==2 and sorted(x['op'] for x in native(second)['bindings'])==sorted(OPS) and native(second)['slot']==9 and native(second)['seen_arrivals']==10)
    reject(first,f['intermediate_duplicate_scope_refusal']);reject(f['intermediate_duplicate_scope_refusal'],f['old_authority_refusal_intermediate']);reject(second,f['corrected_without_fresh_evidence']);p=one(f['corrected_without_fresh_evidence'],'prediction');ck('current corrected scope no new evidence gives no executable order',p['status']=='INVALIDATED' and p['proposal_id'] is None and p['sequence'] is None)
    preserved_open(f['formal_cut1_save'],f['formal_cut1_open'],'bridge-formal-r1');reject(f['restart1_invalidated'],f['old_confirmation_after_new_pid'])
    new1=recorded_demo(f['new_demo_xy'],5,'XY',['STATUS','EXPLAIN'],[11,12],[10,11],4095)
    new2=recorded_demo(f['new_demo_xz'],6,'XZ',['STATUS','RECALL'],[13,14],[12,13],new1)
    newid,newseq=confirmed_target(f['new_unseen_yz'],f['new_confirm'],new2,['EXPLAIN','RECALL'],[15,16],[14,15],paid);reject(f['new_confirm'],f['duplicate_consumed_confirmation']);ck('actual old prediction wrong for new stage; B1 same-info independent new receipt order equals native B2',oldseq!=newseq and infer(old2,'YZ')==oldseq and infer(new2,'YZ')==newseq and f['duplicate_consumed_confirmation'][0]==['confirm',newid])
    preserved_open(f['formal_cut2_save'],f['formal_cut2_open'],'bridge-formal-r2')
    for name in ('old_evidence','old_current','invalidated_old_record','invalidated_current','restart1_old_evidence','restart1_invalidated','new_evidence','new_current','final_old_evidence','final_new_evidence','final_current'):
        cmd=f[name];v=one(cmd,'experience_receipt');ck('scoped actual read-only query, no invented evidence/native activity',cmd[2]['steps']==0 and v['requested_owner']=='A' and all(x in bridge(cmd)['ledger'] for x in v['evidence']) and (v['record'] is None or v['record'] in bridge(cmd)['ledger']))
    for collection in (f,c):
        prev=None
        for name,cmd in collection.items():
            if cmd[0][0] in ('recall','explain','inspect') and prev is not None:ck('read-only history/inspection leaves actual full state unchanged',data(cmd)==data(prev))
            prev=cmd
    final=f['terminal_inspect'];n=native(final);b=bridge(final);q=n['resource'];ck('final actual one durable owner paused with exact expected sources, work and immutable six records',not own(final)['active'] and not b['authority_current'] and n['slot']==15 and n['seen_arrivals']==16 and n['known_mask']==n['attempted_mask']==65525 and n['valid_mask']==65524 and not n['expired_mask'] and q['total_granted']==q['spent']==q['serial']==1 and not q['remaining'] and not q['pending_id'] and n['needs']==source['needs'] and b['ledger_count']==6 and b['ledger'][:4]==bridge(second)['ledger'] and b['current_stage']=='CONFIRMED' and b['candidate_count']==1 and b['current_demo_count']==2 and b['historical_demo_count']==4)
    ck('actual complete formal native denominator work success versus unknown and teaching',sum(x[2]['steps'] for x in f.values())==15 and collections.Counter((z['action'],z['functional']['status']) for x in f.values() for z in actual_work(x))=={('WORK','accepted'):13,('WORK','unknown'):1,('TEACH',''):1})
    # Three final formal/control boundary originals and the one semantic
    # corrupted copy, all genuine bytes. The old formal archived copy is
    # exclusively for custody, never fed to a native open command.
    saves=[x for x in rows if x['kind']=='checkpoint_saved'];ck('exact two formal saves to same durable file plus focused control prior',[(x['case_id'],x['label'],x['checkpoint']['name']) for x in saves]==[('FORMAL','formal_cut1','mind.bridge'),('FORMAL','formal_cut2','mind.bridge'),('CONTROL','control_prior','control.bridge')])
    decoded={};archived={}
    for x in saves:
        m=x['checkpoint'];raw=path(root,m['archive_path']).read_bytes();ck('exact actual archived save bytes',m['bytes']==len(raw) and m['sha256']==m['archive_sha']==sha(raw));decoded[x['label']]=verify_saved(resolve(x['pause_ref']),raw);archived[x['label']]=raw;resolve(x['save_ref'])
    ck('actual final same working file equals second save; prior archived differs',path(root,'user_dirs/FORMAL/mind.bridge').read_bytes()==archived['formal_cut2'] and archived['formal_cut1']!=archived['formal_cut2'])
    restarts=[x for x in rows if x['kind']=='restart'];ck('two actual fresh formal and one focused genuine restore',[(x['case_id'],x['label']) for x in restarts]==[('FORMAL','formal_cut1'),('FORMAL','formal_cut2'),('CONTROL','control_prior')])
    for r in restarts:
        ck('actual exited prior PID and distinct next PID, identical checkpoint bytes metadata',r['old_pid']!=r['new_pid']==starts[r['process_id']]['pid'] and resolve(r['exit_ref'])[0]==['exit'] and r['before_checkpoint']['sha256']==r['after_checkpoint']['sha256'] and r['before_checkpoint']['bytes']==r['after_checkpoint']['bytes'] and resolve(r['open_ref'])[0][0]=='open')
    mutation=next(x for x in rows if x['kind']=='mutation_capture');bad=path(root,mutation['destination']['archive_path']).read_bytes();good=archived['control_prior'];w=decode_bridge(bad);orig=decoded['control_prior'];offset=orig['work_offset'];ck('real deliberate valid-digest semantic mismatch only first demonstrated work ID changed to prior actual unknown arrival2',w['nested']==orig['nested'] and w['body']==orig['body'][:offset]+b'\x02'+orig['body'][offset+1:] and orig['body'][offset]!=2 and orig['masks'][0]&2==0 and path(root,'user_dirs/CONTROL/bad.bridge').read_bytes()==bad and sha(bad)==mutation['destination']['sha256'])
    partial=next(x for x in rows if x['kind']=='partial_save_control');reject(c['control_newer_pause'],c['actual_partial_write_failure']);ck('real newer live corrected state differs from prior; actual partial failure preserved exact prior bytes',bridge(c['control_newer_pause'])['ledger_count']==3 and bridge(c['control_prior_save'])['ledger_count']==2 and partial['prior']['sha256']==partial['after']['sha256']==sha(good) and path(root,'user_dirs/CONTROL/control.bridge').read_bytes()==good)
    for name in ('foreign_owner_wrong_file','semantic_bad_evidence_open'):
        cmd=c[name];ck('actual wrong/invalid open rejected before any owner/native load or work',cmd[2]['status']=='rejected' and data(cmd) is None and not cmd[2]['steps'] and not any(x['kind'] in WORK_EVENTS for x in cmd[1]))
    preserved_open(c['control_prior_save'],c['legitimate_prior_open'],'bridge-control-r1');ck('prior valid checkpoint restored original ledger, not unsaved newer state',bridge(c['legitimate_prior_open'])['ledger']==bridge(c['control_prior_save'])['ledger'] and bridge(c['legitimate_prior_open'])['current_stage']=='CONFIRMED')
    maxown=max(bridge(x)['total_own_bytes'] for x in allrec.values() if data(x) is not None);maxmg=max(native(x)['management_bytes'] for x in allrec.values() if data(x) is not None)
    print(json.dumps({'status':'PASS','checks':checks,'native_processes':len(starts),'formal_restores':2,'formal_work':14,'formal_valid_work':13,'formal_unknown':1,'formal_paid_ask':1,'formal_slots':15,'formal_arrivals':16,'formal_ledger':6,'target_sequences':[oldseq,newseq],'actual_target_successes':4,'B0_old_historical_order_wrong':True,'B1_same_info_equals_B2':True,'required_negative_controls':7,'peak_total_own_bytes':maxown,'peak_management_bytes':maxmg,'limits':'bounded native research integration, no general synthesis, world or open-ended lifecycle'},ensure_ascii=False,sort_keys=True))

if __name__=='__main__':
    try:main()
    except Exception as e:
        print(json.dumps({'status':'FAIL','checks_before_failure':checks,'error':f'{type(e).__name__}: {e}'},ensure_ascii=False,sort_keys=True));raise SystemExit(1)

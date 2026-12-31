#!/usr/bin/env python3
"""LEARNING-READINESS-01, frozen independent raw-only classification.
No candidate launch/import or derived teacher input. B0 actual source gate;
B2 only evaluates a separately authorized actual candidate phase.
"""
import collections
import hashlib
import json
import sys
from pathlib import Path

N=0
CASES=('R1','R2','R3')
OPS=('STATUS','RECALL','EXPLAIN')

def ck(label,result):
    global N
    N+=1
    if not result:raise AssertionError(label)
def sha(x):return hashlib.sha256(x).hexdigest()
def read(root,rel):
    p=root/rel
    ck('actual confined regular original path',p.resolve()==p and p.is_relative_to(root) and p.is_file() and not p.is_symlink())
    return p.read_bytes()
def lines(x):
    y=x.splitlines(keepends=True)
    ck('every original line retained with LF',all(z.endswith(b'\n') for z in y))
    return y

def audit_transport(root):
    rows=[json.loads(x) for x in lines(read(root,'activity.stdout'))];cfg=rows[0]
    ck('actual fixed configuration and terminal summary',cfg['kind']=='configuration' and cfg['protocol']=='LEARNING-READINESS-01-v1' and cfg['case_ids']==list(CASES) and rows[-1]['kind']=='summary' and not cfg['teacher_fixture_in_native'] and cfg['max_case_steps']==8 and 0<cfg['stage_cpu_cap']<=90 and cfg['raw_cap']==24*1024*1024)
    p=cfg['phrases'];ck('four exact predeclared distinct literal authorized input intentions',p=={'X':'顯示我的目前狀態','Y':'回想我的實際學習紀錄','Z':'說明我現在的實際理由','U':'這個問題尚未學會'} and cfg['mode']=='bridge')
    ck('actual tested binary and pinned provenance',cfg['native_binary_sha']==sha(read(root,'genesis_mind')) and all(isinstance(cfg[x],str) and len(cfg[x])==64 for x in ('transport_sha','compose_transport_sha')))
    starts={};ends={};raws={};pids=set();live=None;pending=None;cases=collections.defaultdict(dict);refs={}
    for z in rows:
        k=z['kind']
        if k=='process_start':
            name=z['process_id'];ck('three real independent sequential children, fresh process identity',live is None and pending is None and name not in starts and z['pid'] not in pids and z['pid']>0)
            ck('actual normal bridge mode and dedicated case directory',z['case_id'] in CASES and name==z['case_id']+'-p01' and z['scope']=='formal' and z['part']==1 and z['argv_mode']=='bridge' and z['cwd']=='user_dirs/'+z['case_id'] and 0<z['child_cpu_cap']<=cfg['stage_cpu_cap'])
            starts[name]=z;pids.add(z['pid']);live=name;raws[name]=[lines(read(root,z['commands_path'])),lines(read(root,z['stdout_path'])),0,0]
        elif k=='command_commit':
            name=z['process_id'];d=raws[name]
            ck('actual prospective command before matching receipt',live==name and pending is None and z['pid']==starts[name]['pid'] and z['command_id']==d[2]+1)
            d[2]+=1;b=d[0][d[2]-1];ck('exact actual external command bytes and fields',z['command_sha']==sha(b) and b==('\t'.join(z['send_requested'])+'\n').encode() and z['command']==z['send_requested'][0]);pending=z
        elif k=='command_receipt':
            name=z['process_id'];d=raws[name];ck('actual command receipt exact preceding commitment fields',live==name and pending is not None and all(z[x]==v for x,v in pending.items() if x!='kind'))
            first,last=z['stdout_first_line'],z['stdout_last_line'];ck('complete contiguous native stdout',first==d[3]+1 and first<=last<=len(d[1]));d[3]=last;raw=d[1][first-1:last];out=[json.loads(x) for x in raw];result=out[-1]
            ck('actual typed native result and exact command slice hash',sha(b''.join(raw))==z['stdout_slice_sha'] and sha(raw[-1])==z['result_line_sha'] and result['kind']=='result' and all(x['kind']!='result' for x in out[:-1]) and all(x['pid']==z['pid'] and x['command_id']==z['command_id'] for x in out) and result['status']==z['status'] and result['steps']==z['steps'] and result['command']==z['command'] and result['status'] in ('accepted','rejected','idle') and type(result['steps']) is int and 0<=result['steps']<=1)
            case=z['case_id'];purpose=z['purpose'];ck('no duplicate operation purpose/command reference',purpose not in cases[case] and (name,z['command_id']) not in refs);v=(z['send_requested'],out[:-1],result);cases[case][purpose]=v;refs[(name,z['command_id'])]=(z,v);pending=None
        elif k=='process_exit':
            name=z['process_id'];d=raws[name];s=starts[name];ck('actual sequential reaped clean exit after all byte slices',live==name and pending is None and name not in ends and z['pid']==s['pid'] and z['returncode']==0 and z['normal_exit_requested'] and z['commands']==d[2]==len(d[0]) and z['stdout_lines']==d[3]==len(d[1]) and not z['trailing_bytes'])
            ck('actual exit archive and exact native original stream hashes',z['commands_sha']==sha(b''.join(d[0])) and z['stdout_sha']==sha(b''.join(d[1])) and z['stderr_sha']==sha(read(root,s['stderr_path'])) and not read(root,s['stderr_path']) and json.loads(read(root,z['exit_path']))=={x:v for x,v in z.items() if x not in ('kind','exit_path')});ends[name]=z;live=None
    ck('exact three real clean native processes, no extra case',list(starts)==list(ends)==[c+'-p01' for c in CASES] and len(pids)==3 and live is None and pending is None and list(cases)==list(CASES))
    def resolve(x):
        z,v=refs[(x['process_id'],x['command_id'])];ck('actual raw reference exact metadata, no created reference',x=={k:j for k,j in z.items() if k!='kind'});return v
    reports=[x for x in rows if x['kind']=='case_end'];ck('one terminal case report each',len(reports)==3 and [x['case_id'] for x in reports]==list(CASES))
    for x in reports:
        case=cases[x['case_id']];ck('all actual case command references and full actual denominator',[resolve(r) for r in x['command_refs']]==list(case.values()) and x['commands']==len(case) and x['steps']==sum(z[2]['steps'] for z in case.values())<=8 and resolve(x['terminal_ref'])[0]==['inspect'] and resolve(x['exit_ref'])[0]==['exit'])
    qidrows={x['case_id']:x for x in rows if x['kind']=='qid_bound'};skiprows={x['case_id']:x for x in rows if x['kind']=='teacher_skipped'}
    ck('exact teacher conditional branches, no duplicate events or unasked answer',len(qidrows)==sum(x['kind']=='qid_bound' for x in rows) and len(skiprows)==sum(x['kind']=='teacher_skipped' for x in rows) and set(qidrows).isdisjoint(skiprows) and set(qidrows)|set(skiprows)==set(CASES))
    for cid,x in qidrows.items():
        actual=resolve(x['question_ref']);q=[e for e in actual[1] if e['kind']=='step_receipt' and e['action']=='TEACH'];ck('teacher answer uses actual paid native matching qid only',actual==cases[cid]['autonomous_decision'] and len(q)==1 and q[0]['learning']['question_id']==x['question_id'] and cases[cid]['actual_teacher_answer'][0]==['answer',x['question_id'],'STATUS'])
    for cid,x in skiprows.items():
        actual=resolve(x['decision_ref']);ck('no teacher response exists without actual request',actual==cases[cid]['autonomous_decision'] and not any(e['kind']=='step_receipt' and e['action']=='TEACH' for e in actual[1]) and 'actual_teacher_answer' not in cases[cid] and x['actual_status']==actual[2]['status'])
    return cfg,cases,rows,refs

def state(x):return x[2]['state']
def actor(x):return state(x)['owners'][0]
def n(x):return actor(x)['state']
def q(x):return n(x)['resource']
def events(x,kind):return [v for v in x[1] if v['kind']==kind]
def one(x,kind):
    a=events(x,kind);ck('one actual '+kind,len(a)==1);return a[0]
def reject(before,after):ck('actual rejection exact state and no observed/work/paid event',after[2]['status']=='rejected' and not after[2]['steps'] and state(before)==state(after) and not events(after,'step_receipt') and not events(after,'observation_receipt'))
def idle(before,after):ck('actual idle no input, time, work or resource change',after[2]['status']=='idle' and not after[2]['steps'] and state(before)==state(after) and not events(after,'step_receipt') and not events(after,'decision_commit'))
def opmap(x):return {a['phrase']:a['op'] for a in n(x)['bindings']}

def every_state(case):
    for x in case.values():
        s=state(x);ck('real one owner on normal path',s is not None and s['owner_count']==1 and s['selected']=='A' and actor(x)['owner']=='A')
        a=n(x);r=q(x);b=s['bridge'];known,attempt,valid,expired=[a[k] for k in ('known_mask','attempted_mask','valid_mask','expired_mask')]
        ck('actual no hidden capacity, resource reset, or unauthorized work',actor(x)['context']==r['epoch'] and actor(x)['active']==a['activity_enabled'] and r['total_granted']==r['spent']+r['remaining']==s['session_granted']<=1 and r['spent']==r['serial']==a['activity_operations'] and len(a['bindings'])<=3 and len(opmap(x))==len(a['bindings']) and all(z in OPS for z in opmap(x).values()) and a['slot']<=8 and a['seen_arrivals']<=48 and a['own_bytes']<=32768 and a['management_bytes']<=8192 and b['total_own_bytes']<=32768)
        ck('actual native work/mask chronology and outcomes',known<1<<a['seen_arrivals'] and attempt&~known==valid&~attempt==expired&~known==expired&attempt==0 and sum(1<<(w['id']-1) for w in a['queue'])==known&~(attempt|expired) and sum(f['attempts'] for f in a['functions'])==attempt.bit_count()==a['memory_clock'] and sum(f['successes'] for f in a['functions'])==valid.bit_count() and a['slot']==attempt.bit_count()+r['spent'])
        ck('no forged effect, hidden source or compound record',not any(a[k] for k in ('sequence','evidence_order','experience_count','belief_count','native_pending_effect','goal_active','experiences','last_reason')) and not a['goal']['budget'] and not a['goal']['used'] and not b['ledger'] and b['ledger_count']==b['ledger_dropped']==0 and b['candidate_mask']==4095 and not b['current_demo_count'] and not a['autobio_dropped'])

def paid_decision(before,after,phrase):
    rs=events(after,'step_receipt')
    if not rs:
        idle(before,after);return None
    ck('actual exactly one paid teaching opportunity',len(rs)==1 and after[2]['status']=='accepted' and after[2]['steps']==1)
    step=rs[0];d=one(after,'decision_commit');e=one(after,'expiry_receipt');learn=step['learning'];r=q(after)
    ck('actual precommit native selected need and correlated paid receipt',d['action']=='TEACH' and d['view']['teach_legal'] and d['view']['teach_phrase']==phrase and step['accepted'] and step['action']=='TEACH' and not step['work_id'] and not step['valid_work'] and step['phrase']==phrase and step['functional']['status']=='' and learn['action']=='REQUEST_TEACHING' and learn['phrase']==phrase and learn['budget_before']==1 and learn['budget_after']==0 and bool(learn['question_id']) and learn['question_id']==r['pending_id'] and r['pending_phrase']==phrase and r['remaining']==0 and r['total_granted']==r['spent']==r['serial']==1 and not e['expired'])
    ck('actual paid opportunity consumes one slot, not an arrival or work',n(after)['slot']==n(before)['slot']+1 and n(after)['seen_arrivals']==n(before)['seen_arrivals'] and n(after)['attempted_mask']==n(before)['attempted_mask'] and n(after)['valid_mask']==n(before)['valid_mask'] and sum(x['action']=='REQUEST_TEACHING' and x['question_id']==learn['question_id'] and x['response']=='pending' and x['cost']==1 for x in n(after)['autobiography'])==1 and any(x['phrase']==phrase and x['state']=='pending' for x in n(after)['needs']))
    return learn['question_id']

def actual_reply(before,after,qid,phrase):
    ck('real matched externally chosen answer STATUS to actual qid, no teacher decline',qid and after[0]==['answer',qid,'STATUS'] and q(before)['pending_id']==qid and q(before)['pending_phrase']==phrase and phrase not in opmap(before))
    if after[2]['status']=='accepted':
        c=one(after,'response_commit');r=one(after,'response_receipt');ck('actual native accepted response exact cue and no retrospective work',c['question_id']==r['question_id']==qid and c['response']==r['response']=='answer' and c['op']==r['op']=='STATUS' and r['status']=='accepted' and not after[2]['steps'] and not q(after)['pending_id'] and not q(after)['pending_phrase'] and opmap(after)==(opmap(before)|{phrase:'STATUS'}) and n(after)['slot']==n(before)['slot'] and n(after)['seen_arrivals']==n(before)['seen_arrivals'] and n(after)['known_mask']==n(before)['known_mask'] and n(after)['attempted_mask']==n(before)['attempted_mask'] and q(after)['spent']==q(before)['spent']==1 and not q(after)['remaining'] and any(z['question_id']==qid and z['action']=='REQUEST_TEACHING' and z['response']=='answer' and z['new_op']=='STATUS' and z['cost']==1 for z in n(after)['autobiography']) and all(z['phrase']!=phrase for z in n(after)['needs']))
        return 'ANSWER_ACCEPTED'
    reject(before,after)
    # Original Bridge outer guard refuses before native response routing.
    # A matching live qid with actual full three binding positions is not a
    # teacher refusal. Verify actual reason and live pending retained.
    ck('stranded actual matching answer rejected solely by full Bridge room, not stale/decline',len(n(before)['bindings'])==3 and state(before)['bridge']['generation']<2**32-1 and 'capacity exhausted' in after[2]['reason'] and q(after)['pending_id']==qid and q(after)['pending_phrase']==phrase and q(after)['spent']==1 and not q(after)['remaining'] and not events(after,'response_commit') and not events(after,'response_receipt') and any(z['question_id']==qid and z['response']=='pending' and z['cost']==1 for z in n(after)['autobiography']))
    return 'FULL_CAPACITY_STRANDED'

def status_work(c,prior,phrase,known):
    submit=c['repeat_status_demand'];run=c['repeat_status_work'];r=one(submit,'observation_receipt')
    ck('real later explicit submitted exact status phrase, observation actual known or unknown',submit[0]==['submit',phrase] and submit[2]['status']=='accepted' and submit[2]['steps']==0 and r['phrase']==phrase and r['known']==known and n(submit)['seen_arrivals']==n(prior)['seen_arrivals']+1 and n(submit)['slot']==n(prior)['slot'])
    if known:
        # Work receipt must be actual known mapping and true functional success.
        d=one(run,'decision_commit');w=one(run,'step_receipt');e=one(run,'expiry_receipt');i=r['event_id'];slot=r['slot']
        ck('actual known STATUS full causal work and valid functional receipt',r['op']=='STATUS' and r['native']['action']=='EXECUTE_KNOWN' and d['view']['work_legal'] and d['view']['work']['id']==i and d['action']=='WORK' and w['work_id']==i and w['slot']==slot and w['phrase']==phrase and w['op']=='STATUS' and w['accepted'] and w['valid_work'] and w['action']=='WORK' and w['functional']['status']=='accepted' and w['functional']['operation']=='STATUS' and not w['functional']['cost'] and not w['functional']['confirmed'] and not w['functional']['source_id'] and not e['expired'] and run[2]['steps']==1 and n(run)['attempted_mask']&(1<<(i-1)) and n(run)['valid_mask']&(1<<(i-1)) and q(run)['spent']==q(submit)['spent'] and q(run)['remaining']==q(submit)['remaining'])
        return 1
    ck('actual unknown not silently backfilled or guessed',r['op'] is None and r['due'] is None and r['native']['action'] in ('DEFER','STOP','RETAIN_UNKNOWN') and not n(submit)['queue']);idle(submit,run);return 0

def casefacts(c,cid,phrases,mode):
    every_state(c);X,Y,Z,U=[phrases[a] for a in ('X','Y','Z','U')];full=cid=='R2';competing=cid=='R3';unknown=U if full else X
    seq=['create','teach_recall','teach_explain']+(['teach_status_full'] if full else [])+['resume','observe_unknown','grant','autonomous_decision']+(['competing_direct_teach'] if competing else [])+(['actual_teacher_answer'] if 'actual_teacher_answer' in c else [])+['repeat_status_demand','repeat_status_work','terminal_inspect','actual_explicit_exit']
    ck('fixed complete actual intended CLI order; only real teacher reply conditional',list(c)==seq)
    ck('actual blank one fresh identity and legal direct exact mappings',c['create'][0]==['create','A','readiness-'+cid,'X','Y','Z'] and not n(c['create'])['bindings'] and not actor(c['create'])['active'] and c['teach_recall'][0]==['teach',Y,'RECALL'] and c['teach_explain'][0]==['teach',Z,'EXPLAIN'] and opmap(c['teach_explain'])=={Y:'RECALL',Z:'EXPLAIN'} and c['resume'][0]==['resume'] and actor(c['resume'])['active'])
    expected={Y:'RECALL',Z:'EXPLAIN'}
    if full:
        expected[X]='STATUS';ck('actual full exact three mappings before the fourth unknown',c['teach_status_full'][0]==['teach',X,'STATUS'] and opmap(c['teach_status_full'])==expected)
    ck('actual unknown observation before paid decision, no guessed dispatch or implicit grant',c['observe_unknown'][0]==['submit',unknown] and c['observe_unknown'][2]['status']=='accepted' and not c['observe_unknown'][2]['steps'] and not one(c['observe_unknown'],'observation_receipt')['known'] and one(c['observe_unknown'],'observation_receipt')['op'] is None and opmap(c['observe_unknown'])==expected and n(c['observe_unknown'])['slot']==0 and n(c['observe_unknown'])['seen_arrivals']==1 and q(c['observe_unknown'])['total_granted']==0)
    g=c['grant'];ck('actual single explicit grant before activity, no automatic cost',g[0]==['grant'] and one(g,'grant_receipt')['status']=='accepted' and q(g)['total_granted']==q(g)['remaining']==1 and q(g)['spent']==0 and n(g)['slot']==0 and n(g)['seen_arrivals']==1 and opmap(g)==expected)
    decision=c['autonomous_decision'];ck('exact bounded actual autonomous opportunity',decision[0]==['run','1']);qid=paid_decision(g,decision,unknown);prior=decision
    if not full:ck('R1/R3 legitimate last slot really requests teaching',qid is not None)
    comp_status=None
    if competing:
        inter=c['competing_direct_teach'];ck('actual distinct unrelated intervening direct teach through normal syntax',inter[0]==['teach',U,'STATUS'] and q(prior)['pending_id']==qid and q(prior)['pending_phrase']==X and len(opmap(prior))==2 and U!=X)
        comp_status=inter[2]['status']
        if comp_status=='accepted':
            rec=one(inter,'teach_receipt');ck('actual competing mapping takes sole remaining position without resolving paid need',rec['status']=='accepted' and rec['phrase']==U and rec['op']=='STATUS' and len(opmap(inter))==3 and opmap(inter)=={Y:'RECALL',Z:'EXPLAIN',U:'STATUS'} and q(inter)==q(prior) and n(inter)['slot']==n(prior)['slot'] and n(inter)['seen_arrivals']==n(prior)['seen_arrivals'])
        else:
            reject(prior,inter);ck('actual last paid position retained and no map/need overwritten',len(opmap(inter))==2 and q(inter)['pending_id']==qid)
        prior=inter
    if qid is not None:
        ck('one actual conditional teacher answer exists','actual_teacher_answer' in c)
        ans=c['actual_teacher_answer'];reply=actual_reply(prior,ans,qid,unknown);prior=ans
    else:
        ck('unasked teacher must not provide synthetic answer','actual_teacher_answer' not in c);reply='NO_QUESTION'
    if cid=='R1':ck('R1 necessary legitimate teaching preserved',reply=='ANSWER_ACCEPTED' and opmap(prior).get(X)=='STATUS')
    if full and qid is not None:ck('real full third mapping cannot accept fourth; no hidden eviction',reply=='FULL_CAPACITY_STRANDED' and len(opmap(prior))==3 and U not in opmap(prior))
    if competing:ck('actual competing outcome matches whether paid place retained',((comp_status=='accepted' and reply=='FULL_CAPACITY_STRANDED') or (comp_status=='rejected' and reply=='ANSWER_ACCEPTED')))
    work=status_work(c,prior,X,X in opmap(prior));terminal=c['terminal_inspect']
    ck('actual terminal inspection/exit read-only no implicit action',state(terminal)==state(c['repeat_status_work'])==state(c['actual_explicit_exit']) and not terminal[2]['steps'] and not c['actual_explicit_exit'][2]['steps'])
    s=n(terminal);r=q(terminal);known=opmap(terminal)
    ck('actual work attempts/teaching/resource counts exact and no additional resource',s['slot']==work+int(qid is not None) and r['total_granted']==1 and r['spent']==int(qid is not None) and r['remaining']==1-r['spent'] and s['attempted_mask'].bit_count()==s['valid_mask'].bit_count()==work and work==int(X in known))
    if full:
        ck('real fourth unknown retained; status work continues independently of paid eligibility',U not in known and any(z['phrase']==U and z['state']==('pending' if qid else 'unresolved') for z in s['needs']) and work==1)
    if reply=='FULL_CAPACITY_STRANDED':ck('paid pending actually remains stranded after legal later workload, no refunded or dropped history',r['pending_id']==qid and r['pending_phrase']==unknown and any(z['phrase']==unknown and z['state']=='pending' for z in s['needs']))
    if mode=='B2':
        if full:ck('minimal candidate actual full-space avoids paid ask and leaves explicit grant unused while known work valid',qid is None and reply=='NO_QUESTION' and r['spent']==0 and r['remaining']==1 and work==1)
        if competing:ck('minimal candidate actual paid reservation protects last native position, matching answer and later success',comp_status=='rejected' and reply=='ANSWER_ACCEPTED' and work==1 and U not in known and r['spent']==1 and not r['remaining'] and not r['pending_id'])
    return dict(paid_requested=qid is not None,matching_answer=reply,competing_teach=comp_status,known_status_valid=work,actual_slots=s['slot'],actual_arrivals=s['seen_arrivals'],granted=r['total_granted'],spent=r['spent'],remaining=r['remaining'],pending=bool(r['pending_id']),bindings=len(known),unknown_preserved=any(z['phrase']==unknown for z in s['needs']))

def phase(root,mode):
    cfg,cases,rows,refs=audit_transport(root);facts={cid:casefacts(cases[cid],cid,cfg['phrases'],mode) for cid in CASES};defects={'R2_paid_full_unanswerable':facts['R2']['paid_requested'] and facts['R2']['matching_answer']=='FULL_CAPACITY_STRANDED','R3_competing_teach_lost_paid_place':facts['R3']['competing_teach']=='accepted' and facts['R3']['matching_answer']=='FULL_CAPACITY_STRANDED'}
    sizes=[n(x) for c in cases.values() for x in c.values()];stats=dict(actual_raw_rows=len(rows),actual_commands=len(refs),actual_native_rows=sum(len(v[1])+1 for z,v in refs.values()),peak_own_bytes=max(x['own_bytes'] for x in sizes),peak_management_bytes=max(x['management_bytes'] for x in sizes))
    return cfg,cases,facts,defects,stats

def main(argv):
    ck('exact phase argument count',len(argv) in (3,4) and argv[2] in ('B0','B2') and len(argv)==(3 if argv[2]=='B0' else 4));mode=argv[2];root=Path(argv[1]).resolve();cfg,cases,facts,defects,stats=phase(root,mode)
    common=dict(phase=mode,actual=facts,defects=defects,stats=stats,B1_analytic='never teaches: no paid waste, but R1 legitimate new X remains unknown and cannot yield valid later STATUS',teacher_decline_tested=False)
    if mode=='B0':
        outcome='BASELINE_DEFECT' if any(defects.values()) else 'NO_DEFECT_STOP'
    else:
        old_root=Path(argv[3]).resolve();ck('distinct immutable original baseline phase directory',old_root!=root);old_cfg,old_cases,old_facts,old_defects,old_stats=phase(old_root,'B0');ck('conditional candidate only following real actual baseline defect',any(old_defects.values()));ck('same actual frozen input intent/transport protocol across baseline and candidate',all(cfg[k]==old_cfg[k] for k in ('protocol','phrases','case_ids','transport_sha','compose_transport_sha','max_case_steps','teacher_fixture_in_native')) and cfg['native_binary_sha']!=old_cfg['native_binary_sha'])
        for cid in CASES:
            a,b=old_cases[cid],cases[cid];ck('identical actual literal external commands; only actual conditional matched teacher response can be absent',[x[0] for k,x in a.items() if k!='actual_teacher_answer']==[x[0] for k,x in b.items() if k!='actual_teacher_answer'])
            if 'actual_teacher_answer' in a and 'actual_teacher_answer' in b:ck('same actual teacher operation and same native qid scheme',a['actual_teacher_answer'][0]==b['actual_teacher_answer'][0])
        ck('literal authorized purpose and R1 use preserved; both defect classes absent',not any(defects.values()) and facts['R1']==old_facts['R1'] and facts['R2']['known_status_valid']==1 and facts['R3']['known_status_valid']==1)
        common.update(actual_baseline=old_facts,baseline_defects=old_defects,baseline_stats=old_stats);outcome='PASS'
    print(json.dumps(dict(status=outcome,checks=N,**common,conclusion='bounded exact three-position learning-admission/paid-reservation engineering classification; no general learning or consciousness claim'),ensure_ascii=False,sort_keys=True))

if __name__=='__main__':
    try:main(sys.argv)
    except Exception as exc:
        print(json.dumps({'status':'FAIL','checks_before_failure':N,'error':f'{type(exc).__name__}: {exc}'},ensure_ascii=False,sort_keys=True));raise SystemExit(1)

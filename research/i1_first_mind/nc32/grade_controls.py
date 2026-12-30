"""Independent read-only NC32 dedicated boundary + release audit; no native run."""
from pathlib import Path
import hashlib,os


DOCS=('README.md','README.zh-TW.md','BUILD.md','CAPABILITIES.md','LIMITATIONS.md','LICENSE','build.sh','launch.sh')
SOURCES=(
 'research/i1_first_mind/individual.cpp','research/i1_first_mind/individual.hpp',
 'research/i1_first_mind/checkpoint.cpp','research/i1_first_mind/teaching.cpp',
 'research/i1_first_mind/nc18/curiosity.cpp','research/i1_first_mind/nc19/autobio.cpp','research/i1_first_mind/nc19/self_model.cpp','research/i1_first_mind/nc20/activity.cpp',
 'research/i1_first_mind/nc31/controller.cpp','research/i1_first_mind/nc31/controller.hpp',
 'research/i1_first_mind/nc32/controller.cpp','research/i1_first_mind/nc32/controller.hpp','research/i1_first_mind/nc32/checkpoint.cpp','research/i1_first_mind/nc32/checkpoint.hpp','research/i1_first_mind/nc32/runtime.cpp','research/i1_first_mind/nc32/runtime.hpp','research/i1_first_mind/nc32/main.cpp',
 'research/i1_evidence_belief/evidence.hpp','research/i1_evidence_belief/source.cpp','research/i1_evidence_belief/actor.cpp','research/i1_evidence_belief/nc16/inquiry.cpp','research/i1_evidence_belief/nc16/inquiry.hpp',
)
CAPS={'max_owners':2,'max_slots_per_owner':24,'max_arrivals_per_owner':48,'session_total_grant':4,'max_available_grant_per_owner':1,'max_run_steps':16,'queue_cap':6,'native_lifetime_grant':16,'native_remaining':4,'native_activity_operations':64,'own_bytes':32768,'management_bytes':8192,'shared_bytes':2048,'checkpoint_bytes':262144}
PASSIVE={'STATUS','RECALL','EXPLAIN'}


def sha(b):return hashlib.sha256(b).hexdigest()
def file_sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(65536),b''):h.update(b)
    return h.hexdigest()


def checkpoint(root,info,ck):
    p=root/info['path'];safe=(p.resolve().is_relative_to(root.resolve()) and p.is_file() and not p.is_symlink());ck('actual control regular checkpoint in dedicated originals',safe)
    if not safe:return None
    b=p.read_bytes();ck('actual control checkpoint original size/SHA custody',len(b)==info['bytes']<=262144 and sha(b)==info['sha256'])
    valid=(len(b)>=50 and b[:8]==b'GMCAND1\n' and int.from_bytes(b[8:12],'little')==1 and int.from_bytes(b[12:16],'little')==len(b)-48 and hashlib.sha256(b[48:]).digest()==b[16:48] and b[48:50]==bytes((1,0)))
    ck('actual new single-owner candidate envelope magic/version/length/checksum',valid);return b


def result_state(tr):return tr[2]['state']
def owner(tr):return result_state(tr)['owners'][0]['state']
def valid_bound(tr,ck):
    s=result_state(tr);a=s['owners'][0];o=a['state'];r=o['resource'];ck('actual control scope one blank-created owner and effective caps',s['owner_count']==1==len(s['owners']) and s['selected']==a['owner']=='A' and a['display_name']=='A' and s['caps']==CAPS and 0<s['shared_bytes']<=2048 and 0<o['own_bytes']<=32768 and o['management_bytes']<=8192 and o['slot']<=24 and o['seen_arrivals']<=48 and len(o['queue'])<=6)
    ck('actual control no invented resource or source/world experience',s['session_granted']==0 and s['session_remaining_grants']==4 and r['total_granted']==r['remaining']==r['spent']==r['serial']==o['activity_operations']==o['sequence']==o['evidence_order']==o['experience_count']==o['belief_count']==0 and not r['pending_id'] and not o['native_pending_effect'] and not o['goal_active'])


def only_work(tr,slot,work_id,phrase,op,ck):
    cmd,ev,res=tr;expected=['decision_commit','step_receipt','expiry_receipt'];ck('actual native control decision/receipt/expiry sequence',[x['kind'] for x in ev]==expected and res['status']=='accepted' and res['steps']==1)
    if len(ev)!=3:return None
    d,r,x=ev;f=r['functional'];ck('actual single exact passive work with original prospective ID and deadline',d['action']==r['action']=='WORK' and d['view']['work']['id']==r['work_id']==work_id and d['view']['work']['phrase']==r['phrase']==phrase and d['view']['work']['op']==r['op']==f['operation']==op and d['view']['work']['due']>=slot and d['slot']==r['slot']==x['slot']==slot and d['owner']==r['owner']==x['owner']=='A' and r['accepted'] and f['status'] in ('accepted','unknown','rejected') and not f['confirmed'] and f['cost']==0 and r['valid_work']==(f['status']=='accepted') and not r['learning']['question_id'])
    return r


def audit_controls(root,controls,resolve,ck):
    root=Path(root);ck('actual dedicated control denominator (not formal cases)',set(controls)=={'PARTIAL_SAVE','CAPACITY'})
    if set(controls)!={'PARTIAL_SAVE','CAPACITY'}:return {'partial_save':False,'capacity':False}
    def get(x,k):return resolve(x[k])
    q=controls['PARTIAL_SAVE'];sa,ch,b,fl,a,ex=(get(q,k) for k in ('save_ref','changed_ref','before_ref','failed_save_ref','after_ref','exit_ref'))
    for tr in (sa,ch,b,fl,a,ex):valid_bound(tr,ck)
    p=checkpoint(root,q['previous_checkpoint'],ck);later=checkpoint(root,q['after_checkpoint'],ck)
    ck('actual old checkpoint byte identical after new codec partial-write failure',p is not None and p==later and q['previous_checkpoint']==q['after_checkpoint'])
    before=result_state(b);after=result_state(a);old=owner(sa);changed=owner(ch)
    ck('actual old save and subsequent real live change',sa[0]==['save','previous.candidate'] and sa[2]['status']=='accepted' and not sa[1] and old['slot']==0 and len(old['queue'])==1 and changed['slot']==1 and len(changed['queue'])==0 and old['seen_arrivals']==changed['seen_arrivals']==1 and result_state(ch)==before and result_state(sa)!=before)
    w=old['queue'][0];receipt=only_work(ch,1,w['id'],w['phrase'],w['op'],ck)
    ck('actual partial write injected with prior valid file and different live state',fl[0]==['test_save_fail','previous.candidate'] and fl[2]['status']=='rejected' and 'inject' in fl[2]['reason'].lower() and fl[2]['steps']==0 and not fl[1] and b[0]==a[0]==['inspect'] and before==result_state(fl)==after and receipt is not None)
    ck('actual isolated control clean exit and asserted control status',q['status']=='PASS' and ex[0]==['exit'] and ex[2]['status']=='accepted')
    # Capacity path is a genuine one-phrase engineering control, not an independent learner sample.
    q=controls['CAPACITY'];setup=[resolve(x) for x in q['setup_refs']];sub=[resolve(x) for x in q['submitted_refs']]
    ck('actual single-owner cap setup blank/no hidden mapping',len(setup)==3 and setup[0][0]==['create','A','NC32-capacity'] and setup[1][0][0]=='teach' and setup[2][0]==['resume'] and all(x[2]['status']=='accepted' for x in setup) and len(owner(setup[0])['bindings'])==0)
    phrase,op=setup[1][0][1:];ck('actual cap control uses one ordinary passive mapping',op in PASSIVE and {x['phrase']:x['op'] for x in owner(setup[1])['bindings']}=={phrase:op})
    for tr in setup+sub:valid_bound(tr,ck)
    ck('actual six accepted input events only',len(sub)==6)
    for j,tr in enumerate(sub,1):
        ev=tr[1];z=owner(tr);ck('actual fixed known observation with no hidden execution',tr[0]==['submit',phrase] and tr[2]['status']=='accepted' and tr[2]['steps']==0 and z['slot']==0 and z['seen_arrivals']==j and len(z['queue'])==j and [x['kind'] for x in ev]==['arrival_commit','observation_receipt'] and ev[1]['known'] and ev[1]['event_id']==j and ev[1]['op']==op and ev[1]['due']==3 and ev[1]['native']['budget_before']==ev[1]['native']['budget_after']==0)
    full,over,oa,drain,idle=(get(q,k) for k in ('full_ref','overflow_ref','overflow_after_ref','drain_ref','idle_ref'))
    for tr in (full,over,oa,drain,idle):valid_bound(tr,ck)
    ck('actual 7th queue rejection and read-only preservation',full[0]==oa[0]==['inspect'] and over[0]==['submit',phrase] and len(owner(full)['queue'])==6 and over[2]['status']=='rejected' and over[2]['steps']==0 and result_state(full)==result_state(over)==result_state(oa) and not any(x['kind'] in ('observation_receipt','step_receipt') for x in over[1]))
    ck('actual initial run drains only three lawful opportunities',drain[0]==['run','16'] and drain[2]['status']=='accepted' and drain[2]['steps']==3 and len(drain[1])==9 and owner(drain)['slot']==3 and not owner(drain)['queue'] and owner(drain)['seen_arrivals']==6)
    work=[]
    if len(drain[1])==9:
        for j in range(3):
            ev=drain[1][3*j:3*(j+1)];r=only_work((drain[0],ev,dict(drain[2],steps=1)),j+1,j+1,phrase,op,ck)
            if r is not None:work.append(r)
            ck('actual expiry only remaining due jobs at third step',[x['id'] for x in ev[-1]['expired']]==([4,5,6] if j==2 else []))
    ck('actual no event lawful idle unchanged before later input',idle[0]==['run','1'] and idle[2]['status']=='idle' and idle[2]['steps']==0 and not idle[1] and result_state(idle)==result_state(drain))
    pairs=q['remaining_attempts'];ck('actual exactly 21 further fixed opportunities to cap',len(pairs)==21 and [x['expected_slot'] for x in pairs]==list(range(4,25)))
    for x in pairs:
        sl=x['expected_slot'];tr=resolve(x['submit_ref']);valid_bound(tr,ck);z=owner(tr);j=sl+3
        ck('actual later one admitted known input, no retro or automatic action',tr[0]==['submit',phrase] and tr[2]['status']=='accepted' and tr[2]['steps']==0 and len(z['queue'])==1 and z['queue'][0]['id']==j and z['queue'][0]['due']==sl+2 and z['slot']==sl-1 and z['seen_arrivals']==j and [v['kind'] for v in tr[1]]==['arrival_commit','observation_receipt'])
        if x['run_ref'] is None:ck('actual missing cap step never invented',False);continue
        rr=resolve(x['run_ref']);valid_bound(rr,ck);r=only_work(rr,sl,j,phrase,op,ck)
        if r is not None:work.append(r)
        ck('actual later one step and queue removed',rr[0]==['run','1'] and owner(rr)['slot']==sl and owner(rr)['seen_arrivals']==j and not owner(rr)['queue'])
    cap,cr,cs,save,old_exit,opn,reopened,new_exit=(get(q,k) for k in ('cap_ref','cap_run_ref','cap_submit_ref','save_ref','exit_ref','open_ref','reopened_ref','reopen_exit_ref'))
    for tr in (cap,cr,cs,save,old_exit,opn,reopened,new_exit):valid_bound(tr,ck)
    z=owner(cap);post=owner(reopened);attempt_ids=[x['work_id'] for x in work];valid_ids=[x['work_id'] for x in work if x['valid_work']];mask=lambda ids:sum(1<<(i-1) for i in ids)
    ck('actual cap chronological masks and honest outcomes from 24 work receipts',z['slot']==24 and z['seen_arrivals']==27 and not z['queue'] and len(work)==24 and attempt_ids==[1,2,3]+list(range(7,28)) and z['known_mask']==mask(range(1,28)) and z['attempted_mask']==mask(attempt_ids) and z['valid_mask']==mask(valid_ids) and z['expired_mask']==mask((4,5,6)) and z['memory_clock']==24 and sum(f['attempts'] for f in z['functions'])==24)
    ck('actual at-cap idle and submit refusal preserve state exactly',cap[0]==['inspect'] and cr[0]==['run','1'] and cr[2]['status']=='idle' and cr[2]['steps']==0 and not cr[1] and cs[0]==['submit',phrase] and cs[2]['status']=='rejected' and cs[2]['steps']==0 and not any(x['kind'] in ('observation_receipt','step_receipt') for x in cs[1]) and result_state(cap)==result_state(cr)==result_state(cs)==result_state(save)==result_state(old_exit))
    cp=checkpoint(root,q['checkpoint'],ck)
    ck('actual save, clean exit and genuine distinct new process cap restore',save[0]==['save','capacity.candidate'] and old_exit[0]==new_exit[0]==['exit'] and opn[0]==['open','capacity.candidate','NC32-capacity-reopen'] and all(tr[2]['status']=='accepted' for tr in (save,old_exit,opn,reopened,new_exit)) and old_exit[2]['pid']!=opn[2]['pid']==reopened[2]['pid']==new_exit[2]['pid'] and cp is not None and not any(tr[1] for tr in (save,old_exit,opn,reopened,new_exit)))
    ck('actual retained cap/queue/masks/function/resource across real fresh PID',not post['activity_enabled'] and z['resource']['epoch']!=post['resource']['epoch'] and all(z[k]==post[k] for k in ('slot','seen_arrivals','queue','known_mask','attempted_mask','valid_mask','expired_mask','functions','bindings','recent','memory_clock')) and all(z['resource'][k]==post['resource'][k] for k in ('total_granted','remaining','spent','serial')) and result_state(opn)==result_state(reopened)==result_state(new_exit) and q['status']=='PASS' and q['reached_slot']==24 and q['queue_ok'] and q['drain_idle_ok'] and q['cap_reopened_ok'])
    return {'partial_save_status':controls['PARTIAL_SAVE']['status'],'capacity_status':q['status'],'capacity_actual_attempted':len(work),'capacity_actual_accepted':len(valid_ids),'capacity_actual_expired':z['expired_mask'].bit_count(),'capacity_actual_arrivals':z['seen_arrivals'],'capacity_cap_slot':z['slot']}


def audit_package(root,ck):
    root=Path(root);here=root.resolve().parent;repo=here.parents[2];pkg=root/'FirstMind-Candidate';expected=set(DOCS)|{'source/'+f for f in SOURCES}|{'bin/genesis_mind','BUILD_PLATFORM.txt'}
    ck('actual clean package regular root',pkg.is_dir() and not pkg.is_symlink())
    if not pkg.is_dir():return {'package_files':0}
    paths=list(pkg.rglob('*'));regular={p.relative_to(pkg).as_posix() for p in paths if p.is_file()};ck('actual release exact allowlist, no test/evaluator/teacher/provenance/user checkpoints',regular==expected|{'SHA256SUMS'} and all(not p.is_symlink() and (p.is_file() or p.is_dir()) for p in paths))
    if not (pkg/'SHA256SUMS').is_file():return {'package_files':len(regular)}
    manifest={}
    for line in (pkg/'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        fields=line.split('  ',1);good=len(fields)==2 and len(fields[0])==64 and all(c in '0123456789abcdef' for c in fields[0]) and fields[1] in expected and fields[1] not in manifest;ck('actual package SHA manifest exact safe relative name',good)
        if good:manifest[fields[1]]=fields[0]
    ck('actual manifest covers every allowed file exactly once',set(manifest)==expected)
    for rel,h in manifest.items():
        p=pkg/rel;ck('actual package member hash',p.is_file() and not p.is_symlink() and file_sha(p)==h)
    for f in DOCS:
        p=pkg/f;origin=here/'release'/f;ck('actual released doc/script exact frozen source',p.is_file() and origin.is_file() and file_sha(p)==file_sha(origin))
    for f in SOURCES:
        p=pkg/'source'/f;origin=repo/f;ck('actual released source exact frozen compile-source file',p.is_file() and origin.is_file() and file_sha(p)==file_sha(origin))
    binary=pkg/'bin/genesis_mind';original=root/'genesis_mind';ck('actual identical frozen compiled native binary packaged (ELF, executable)',binary.is_file() and original.is_file() and file_sha(binary)==file_sha(original) and binary.open('rb').read(4)==b'\x7fELF' and os.access(binary,os.X_OK))
    ck('actual portable build and normal launch executable',all(os.access(pkg/f,os.X_OK) for f in ('build.sh','launch.sh')))
    plat=(pkg/'BUILD_PLATFORM.txt').read_text() if (pkg/'BUILD_PLATFORM.txt').is_file() else '';ck('actual Linux x86-64 build platform explicitly labeled','Build platform: Linux x86_64' in plat and 'Compiler: ' in plat and 'libcrypto' in plat)
    lic=(pkg/'LICENSE').read_text() if (pkg/'LICENSE').is_file() else '';ck('actual package no invented project-license grant','no project license' in lic.lower() and 'does not add or replace a license' in lic)
    return {'package_files':len(regular),'package_manifest_entries':len(manifest),'package_source_files':len(SOURCES),'package_bytes':sum((pkg/f).stat().st_size for f in regular),'package_binary_sha':file_sha(binary) if binary.is_file() else None,'package_manifest_sha':file_sha(pkg/'SHA256SUMS')}

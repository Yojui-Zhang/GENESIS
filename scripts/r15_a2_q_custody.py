"""The original pre-goal restricted projection, cold-byte originals, append-only later tables and external OS timing."""
from r15_a2_q_common import *
from r15_a2_q_data import dbcon
def attachment(base,d):
    need(type(d) is dict,'custody_descriptor');p=child(base,d['path']);b=raw(p)
    eq((len(b),dig(b)),(d['bytes'],pin(d['sha256'])),'external_attachment_digest')
    return b
def records(b):
    try:j=unjson(b);return j if isinstance(j,list) else [j]
    except json.JSONDecodeError:return [unjson(x) for x in b.splitlines()]
def hierarchy(D,a):
    cm=D.custody;shared=D.root;eq(cm.parent.resolve(),shared.parent.resolve(),'external_source_pair');jobs=cm.parent
    eq(a['schema'],'R15_A2_PREGOAL_CUSTODY_V1','phase_schema');eq(a['phase'],'ACQUISITION_ONLY','phase_scope')
    eq(a['fixture_sha256'],FIX,'phase_input_pin')
    eq(a['pregoal_index_sha256'],dig(raw(child(shared,'pregoal-index.json'))),'original_phase_barrier_link')
    p=a['projection'];eq(p['path'],'custody/acquisition-projection.json','projection_fixed_path')
    original_projection=attachment(jobs,p)
    expected={'schema':'R15_A2_ACQUISITION_V1','apparatus':D.fixture['apparatus'],'parents':[]}
    for pid,v in D.parents.items():
        projection={k:v[k] for k in ('id','actors','geometry','schedule')};projection['early_admin']=[r for r in v['admin'] if r['op']=='EARLY']
        eq(D.projections[pid],projection,'strict_early_projection_in_db');expected['parents'].append(projection)
    eq(unjson(original_projection),expected,'pre_goals_in_entire_input_file')
    w=a['early_writer'];eq(w['exit_code'],0,'early_writer_not_closed');eq(w['stdin_sha256'],dig(original_projection),'actual_early_input_digest')
    need(0<pos(w['start_monotonic_ns'],'writer_birth')<pos(w['exit_monotonic_ns'],'writer_close')<=D.barrier,'early_writer_phase_clock')
    ct=pos(a['closed_monotonic_ns'],'phase_close');need(w['exit_monotonic_ns']<=ct and ct<min(x['start_monotonic_ns'] for x in D.pr.values() if x['role']=='DECISION'),'late_starts_before_escrow')
    ds=index(a['databases'],'parent_id');eq(set(ds),set(D.parents),'twenty_cold_pre_goal_files')
    for pid,d in ds.items():
        desc=d['copy'];name='custody/pregoal-db/'+pid+'.sqlite';eq(desc['path'],name,'not_the_approved_early_db_copy')
        bb=attachment(jobs,desc);eq(d['original_db_sha256'],dig(bb),'not_raw_early_db_copy')
        eq(d['meta_raw_hex'],{k:v.hex() for k,v in D.early_meta[pid].items()},'pre_goal_meta_original_bytes')
        con=dbcon(child(jobs,name))
        try:
            schema=con.execute("SELECT name,sql FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name").fetchall()
            reported=sorted((r['name'],r['sql']) for r in d['sqlite_schema'])
            eq(reported,schema,'raw_early_schema')
            exp={k:con.execute('SELECT COUNT(*) FROM '+k).fetchone()[0] for k,_ in schema if k!='meta'}
            eq(d['rows'],exp,'raw_early_db_binding')
        finally:con.close()
    af=a['attachments'];need(type(af) is dict and len(af)>=4,'external_supervision_missing')
    D.phase_attachments={};D.att_names=[]
    for k,v in af.items():
        need(type(k) is str and re.fullmatch(r'[A-Za-z0-9._/-]+',k) and Path(v['path']).parts[0]=='custody','external_witness_path')
        bb=attachment(jobs,v);D.phase_attachments[k]=records(bb);D.att_names.append(v['path'])
    return w,ct
def fdset(data):
    if isinstance(data,dict):return {int(k):str(v) for k,v in data.items()}
    return {integer(r['fd'],'fd_integer'):r['target'] for r in data}
def exact_stdios(fs):
    f=fdset(fs);eq(set(f),{0,1,2},'unauthorized_inherited_handle')
    need(all(type(t) is str and t and ('pipe:[' in t or t=='/dev/null' or t.startswith('socket:[') or t.endswith('.stderr') or t.endswith('.log')) for t in f.values()),'fd_not_local_semantic_pipe')
    need('pipe:[' in f[0] and 'pipe:[' in f[1],'policy_not_only_semantic_pipe')
def phase(D):
    a=unjson(raw(child(D.custody,'pregoal-phase.json')));w,ct=hierarchy(D,a)
    keys(w,'pid proc_start exit_code start_monotonic_ns exit_monotonic_ns initial_fds argv stdin_sha256'.split(),'external_writer_witness')
    need(w['argv'] and not any(re.search(r'(public_cases|branches|terminal[_-]goal|forced[_-]uL|late[_-]goal)',str(s),re.I) for s in w['argv']),'early_argv_discloses_late_task')
    no_unapproved_fds(w['initial_fds'])
    real_phase_edges(D,w,ct)
def no_unapproved_fds(data):
    f=fdset(data);need({0,1,2}<=set(f) and all(re.fullmatch(r'/proc/(?:self|[0-9]+)/fd',t) for k,t in f.items() if k>2),'early_writer_unexpected_inherited_fd')
    need(all('public_cases' not in str(t) and 'terminal' not in str(t) and '.sqlite' not in str(t) for t in f.values()),'inherited_subject_data')

def real_phase_edges(D,w,ct):
    at=D.phase_attachments;names={'acquire-writer-start.json','acquire-writer-close.json','acquire-process.json','early-open-fds.jsonl','actor-fds.jsonl','writer-relay-waits.jsonl','relay-lifetimes.jsonl','seal-durability.jsonl'}
    eq(set(at),names,'missing_external_os_records')
    for n in ('acquire-writer-start.json','acquire-writer-close.json','acquire-process.json','writer-relay-waits.jsonl'):eq(len(at[n]),1,'phase_record_count')
    aa=at['acquire-writer-start.json'][0];z=at['acquire-writer-close.json'][0];witness=at['acquire-process.json'][0]
    eq(witness,w,'external_process_origin');eq((aa['pid'],aa['proc_start'],aa['argv']),(w['pid'],w['proc_start'],w['argv']),'early_writer_start_identity')
    no_unapproved_fds(aa['fd']);eq(z['pid'],w['pid'],'writer_not_genuinely_closed')
    need(w['start_monotonic_ns']<=aa['monotonic_ns']<=z['monotonic_ns']<=w['exit_monotonic_ns']<=D.barrier,'early_writer_timeline')
    # All original early effects and bank updates must exist even if no late phase ever ran.
    seqmax=max([r['effect']['seq'] for pid in D.parents for r in D.by['physical'][pid] if r['branch_id'] is None and r['effect'] is not None]+[r['seq'] for r in D.rows['memory'] if r['branch_id'] is None]+[r['seq'] for r in D.rows['admin'] if r['op']=='EARLY'])
    need(z['last_seq']>=seqmax and z['last_seq']<min(t['intent_seq'] for t in D.rows['terminals']),'early_close_sequence')
    dbsnap=index(at['early-open-fds.jsonl'],'parent_id');eq(set(dbsnap),set(D.parents),'missing_early_fd_census')
    for pid,rec in dbsnap.items():
        eq(rec['pid'],w['pid'],'one_hydraulic_writer');fd=fdset(rec['fd'])
        need(aa['monotonic_ns']<=rec['captured_ns']<=z['monotonic_ns'],'early_fd_sample_time')
        actual=child(D.root,'db/'+pid+'.sqlite')
        need(any(Path(s)==actual.resolve() for s in fd.values()),'no_actual_early_database_handle')
        for i,s in fd.items():
            if i<3:continue
            if re.fullmatch(r'/proc/(?:self|[0-9]+)/fd',s) or s.startswith('pipe:[') or s.startswith('socket:[') or s.startswith('anon_inode:'):continue
            p=Path(s)
            # Only the nominated root DB or its real transaction auxiliary while open; input is already on stdin.
            need(p in (actual,Path(str(actual)+'-journal'),Path(str(actual)+'-wal'),Path(str(actual)+'-shm')),'unapproved_readable_file_during_acquisition')
    acts=index(at['actor-fds.jsonl'],'process_ordinal');eq(set(acts),set(range(1,41)),'pre_goal_actor_os_fd_census')
    executable=set()
    for n,x in acts.items():
        q=D.pr[n];eq((x['pid'],x['proc_start']),(q['pid'],q['proc_start']),'actor_fd_kernel_birth')
        need(q['start_monotonic_ns']<=x['captured_ns']<=q['exit_monotonic_ns'],'actor_os_sample_outside_lifetime')
        exact_stdios(x['fd']);executable.add(x['exe'])
    eq(len(executable),1,'online_actors_have_different_programs')
    events=at['relay-lifetimes.jsonl'];eq(len(events),2,'true_early_relay_process_count')
    start,end=sorted(events,key=lambda x:x['mono_ns']);wait=at['writer-relay-waits.jsonl'][0]
    eq((start['pid'],start['pid'],start['start_ticks'],wait['exit_code']),(wait['relay_pid'],end['pid'],wait['proc_start'],0),'real_early_relay_wait')
    need(start['pid']!=w['pid'] and start['pid'] not in {r['pid'] for r in D.pr.values() if r['role']=='ONLINE'},'independent_relay_process')
    need(start['mono_ns']<=min(D.pr[i]['start_monotonic_ns'] for i in range(1,41)) and max(D.pr[i]['exit_monotonic_ns'] for i in range(1,41))<=end['mono_ns']<=wait['wait_monotonic_ns']<=w['exit_monotonic_ns']<=D.barrier,'relay_wait_outside_phase')
    for i,s in fdset(start['fd']).items():
        if i>2:need(s.startswith(('pipe:[','socket:[','anon_inode:')) or re.fullmatch(r'/proc/(?:self|[0-9]+)/fd',s) or (Path(s).parent in (D.root,D.custody) and not any(a in s for a in ('cases','sqlite','projection','pregoal','goal'))),'early_relay_datapath')
    seals=index(at['seal-durability.jsonl'],'parent_id','owner');eq(set(seals),set(D.preg),'durable_seal_coverage')
    for k,r in seals.items():
        pr=D.preg[k];n=pr['online_process_ordinal'];last=D.pr[n]['last_ordinal'];eq((r['frame_ordinal'],r['source_memory_id'],r['bytes'],r['sha256']),(last,pr['source_memory_id'],2,pr['sha256']),'actual_close_content')
        need(D.fr[last]['output_monotonic_ns']<=pos(r['fsync_monotonic_ns'],'actual_flush_time')<=D.pr[n]['exit_monotonic_ns']<=D.barrier,'checkpoint_not_durable_before_exit')
    # Evidence is about this cooperative computation, not a security claim against a privileged hostile host.

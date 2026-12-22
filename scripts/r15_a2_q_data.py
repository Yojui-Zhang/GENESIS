"""Only reads two cold SQLite generations, raw blobs, the public fixture and submitted JSONL."""
from r15_a2_q_common import *
import contextlib
from types import SimpleNamespace
TABLES={'meta':('k','v'),'steps':('revision','parent_revision','branch_id','tick','request_id','state_json','effect_json','world_sha256','event_sha256'),'probes':('request_id','row_json'),'currents':('owner','row_json'),'memories':('memory_id','row_json','before_payload','after_payload'),'intents':('branch_id','row_json'),'routes':('branch_id','row_json'),'intent_proposals':('branch_id','row_json'),'authorized_requests':('request_id','original_payload','revision')}
def scope(q,early):
    objs=q.execute("SELECT type,name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%'").fetchall()
    need(all(t in ('table','index') for t,n,s in objs),'unexpected_executable_schema')
    tabs={n:s for t,n,s in objs if t=='table'}
    need(set(tabs) in (set(TABLES),set(TABLES)-{'routes'}) if early else set(tabs)==set(TABLES),'unexpected_or_missing_tables')
    out={}
    for t,ddl in tabs.items():
        need('VIRTUAL' not in ddl.upper(),'virtual_table_not_admitted')
        cols=[x[1] for x in q.execute('pragma table_info('+t+')')]
        eq(set(cols),set(TABLES[t]),'table_columns')
        rs=q.execute('SELECT '+','.join(TABLES[t])+' FROM '+t+' ORDER BY '+TABLES[t][0]).fetchall()
        out[t]={r[0]:r[1:] for r in rs};eq(len(out[t]),len(rs),'nonunique_sql_primary')
    return out
def read_db(path,early=False):
    with contextlib.closing(dbcon(path)) as db:return scope(db,early)
def blob(x):need(type(x) is bytes,'missing_original_blob');return x
def unpack_meta(rows):
    return {k:blob(v[0]) for k,v in rows.items()}
def check_metadata(e,l,p,app):
    eq(set(e),{'schema','geometry_json','apparatus_json','acquisition_parent_json'},'early_meta_allowlist')
    eq(set(l),set(e)|{'parent_json'},'final_meta_append_only')
    for k,v in e.items():eq(l[k],v,'early_meta_overwritten')
    eq(e['schema'],b'R15_A2_DB_V1','early_schema_exact')
    eq(unjson(e['geometry_json']),p['geometry'],'geometry_blob');eq(unjson(e['apparatus_json']),app,'apparatus_blob')
    eq(unjson(l['parent_json']),p,'late_parent_blob')
    r=unjson(e['acquisition_parent_json'])
    base={k:p[k] for k in ('id','actors','geometry','schedule')};eq({k:r[k] for k in base},base,'restricted_projection')
    eq(set(r)-set(base),{'early_admin'},'late_operands_in_early_meta')
    eq(r['early_admin'],[x for x in p['admin'] if x['op']=='EARLY'],'only_real_early_operation')
    return r
def raw_rows(fst,lst,t):
    for k,r in fst[t].items():
        need(k in lst[t],'early_row_lost');eq(lst[t][k],r,'early_original_row_changed')
def compare_typed(rows,table,pk):
    eq(set(table),{r[pk] for r in rows},'raw_row_denominator')
    for r in rows:eq(unjson(blob(table[r[pk]][0])),r,'jsonl_sqlite_original_disagree')
def store_check(D):
    for pid,parent in D.parents.items():
        pre=read_db(child(D.custody,'pregoal-db/'+pid+'.sqlite'),True)
        end=read_db(child(D.root,'db/'+pid+'.sqlite'))
        meta=unpack_meta(pre['meta']);endmeta=unpack_meta(end['meta'])
        proj=check_metadata(meta,endmeta,parent,D.fixture['apparatus'])
        D.early_meta[pid]=meta;D.projections[pid]=proj
        for t in ('steps','probes','currents','memories','intents','routes','intent_proposals','authorized_requests'):
            if t not in pre:continue
            raw_rows(pre,end,t)
        eq([len(pre[t]) for t in ('steps','probes','currents','memories','intents')],[9,4,2,8,0],'early_real_db_counts')
        eq((len(pre.get('routes',{})),len(pre['intent_proposals'])),(0,0),'early_branch_created');eq(len(pre['authorized_requests']),9,'early_request_count')
        for t,name,pk in [('probes','probes','request_id'),('currents','current','owner'),('memories','memory','memory_id'),('intents','terminals','branch_id')]:
            compare_typed(D.by[name][pid],end[t],pk)
            if name in ('probes','current','memory'):
                for r in D.by[name][pid]:
                    if name!='memory' or r['branch_id'] is None:strict_early(r,name)
        typed=index(D.by['physical'][pid],'revision');eq(set(typed),set(end['steps']),'physical_db_coverage')
        vs={};reqs=set()
        for rev,(pr,br,tick,req,s,e,w,ev) in sorted(end['steps'].items()):
            r=typed[rev];need(req not in reqs,'duplicate_accepted_request');reqs.add(req)
            for key,v in [('parent_revision',pr),('branch_id',br),('tick',tick),('request_id',req),('world_sha256',w),('event_sha256',ev)]:eq(r[key],v,'db_physical_identity')
            s=blob(s);ee=b'' if e is None else blob(e)
            eq(unjson(s),r['state'],'db_state_payload');eq(unjson(ee) if ee else None,r['effect'],'db_effect_payload')
            keys(r,'schema parent_id branch_id revision parent_revision tick request_id state effect world_sha256 event_sha256'.split(),'raw_physical_schema',True);eq(r['schema'],'R15_A2_PHYSICAL_V1','physical_schema')
            keys(r['state'],'q_uL main_volume_uL counter_volume_uL main_h_um counter_h_um delta_p_Pa potential_J signed_work_J positive_work_J recovered_work_J gross_volume_uL actor_gross_uL fees_milli'.split(),'raw_state_schema',True)
            if r['effect'] is not None:keys(r['effect'],'owner phase leg delta_volume_uL work_J debit_milli authority seq'.split(),'raw_effect_schema',True)
            eq(w,H('R15.A2.world.1',meta['geometry_json'],I(tick),s),'world_digest')
            prev='' if rev==1 else vs[pr];eq(ev,H('R15.A2.event.1',prev,pid,br or '',I(rev),I(pr),req,s,ee,w),'event_digest');vs[rev]=ev
        for r in D.by['memory'][pid]:
            k=r['memory_id'];old,new=end['memories'][k][1:];eq((blob(old).hex(),blob(new).hex()),(r['before_hex'],r['after_hex']),'immutable_bank_origin')
        eq(set(end['routes']),{r['id'] for r in parent['branches']},'actual_child_bound_routes')
        D.routes[pid]={k:unjson(blob(v[0])) for k,v in end['routes'].items()}
        D.requests[pid]=end['authorized_requests'];D.props[pid]={k:unjson(blob(v[0])) for k,v in end['intent_proposals'].items()}
        eq(set(D.props[pid]),set(D.routes[pid]),'original_precommitted_child_intents')
        for t in D.by['terminals'][pid]:
            old=D.props[pid][t['branch_id']]
            eq(old,dict(t,first_step_seq=None,step_revisions=[],closed=False),'original_pre_action_proposal_rewritten')
        expected_ids={r['request_id'] for r in D.by['physical'][pid] if r['effect'] is not None}
        eq(set(D.requests[pid]),expected_ids|{typed[1]['request_id']},'actual_original_request_coverage')
        for req_id,(rb,rev) in D.requests[pid].items():
            r=typed[rev];eq(r['request_id'],req_id,'request_does_not_bind_committed_revision')
            if rev==1:
                a0=parent['actors'][0];eq(req_id,'init','real_init_request_id');eq(unjson(blob(rb)),dict(parent_revision=0,owner=0,body=a0['body'],port=a0['port'],branch_id=None,leg=0,delta_volume_uL=0,debit_milli=0,authority='init'),'early_init_request_schema');continue
            e=r['effect'];a=parent['actors'][e['owner']];original=unjson(blob(rb))
            keys(original,'parent_revision owner body port branch_id leg delta_volume_uL debit_milli authority'.split(),'command_fields',True)
            for k,value in [('parent_revision',r['parent_revision']),('owner',e['owner']),('body',a['body']),('port',a['port']),('branch_id',r['branch_id']),('leg',e['leg']),('delta_volume_uL',e['delta_volume_uL']),('debit_milli',e['debit_milli']),('authority',e['authority'])]:
                eq(original[k],value,'request_original_differs_from_pump')
def strict_early(r,kind):
    allowed={
     'probes':'parent_id owner body port request_id local_round begin_revision peak_revision return_revision acquired_tick available_tick out_uL return_uL source_q_uL source_dp_Pa beam_offsets_um first_hit signal update_frame_ordinal',
     'current':'parent_id owner body port at_revision tick q_uL delta_p_Pa first_hit signal',
     'memory':'parent_id owner body port branch_id memory_id previous_memory_id generation kind source_request_id source_revision acquired_tick available_tick frame_ordinal before_hex after_hex seq bank_sha256'}
    keys(r,allowed[kind].split(),'unregistered_early_data_column',True)
def load_data(cases,root,custody):
    root=Path(root);custody=Path(custody);fixture_bytes=raw(cases);eq(dig(fixture_bytes),FIX,'fixture_digest');eq(len(fixture_bytes),25181,'fixture_length')
    f=unjson(fixture_bytes);eq(f['schema'],'R15_A2_CASES_V1','fixture_schema');ps=index(f['parents'],'id');eq(len(ps),20,'fixture_parents')
    for pid in ps:need(re.fullmatch('P[0-9]{2}',pid),'fixed_id_scope')
    names=science_names(ps);eq(len(names),67,'original_science_list');exact_names(root,names+list(RELAY)+['pregoal-index.json'])
    D=SimpleNamespace(root=root,custody=custody,fixture=f,parents=ps,by={},rows={},projections={},early_meta={},routes={},requests={},props={})
    for name,n in zip(NAMES,NROWS):
        rows=lines(raw(child(root,name+'.jsonl')),n);D.rows[name]=rows;D.by[name]=grouped(rows,'parent_id')
        need(set(D.by[name])<=set(ps),'unknown_world')
    run=unjson(raw(child(root,'run.json')))
    for k,v in dict(schema='R15_A2_RUN_V1',status='COMPLETE',fixture_sha256=FIX,n_parents=20,n_root_initials=20,n_physical_steps=434,n_physical_snapshots=454,n_probe_excursions=80,n_sealed_individuals=40,n_terminal_branches=136,n_terminal_D=90,n_terminal_J=46,n_admin_reject=32,n_admin_replay=4,n_view_off=4,n_view_reads=8,n_policy_processes=176,n_policy_frames=376).items():eq(run[k],v,'run_denominator')
    D.all_seqs=set()
    for r in [x['effect'] for x in D.rows['physical'] if x['effect'] is not None]+D.rows['memory']+D.rows['admin']:
        s=pos(r['seq'],'sequencer');need(s not in D.all_seqs,'duplicate_global_seq');D.all_seqs.add(s)
    for r in D.rows['terminals']:
        s=pos(r['intent_seq'],'intent_seq');need(s not in D.all_seqs,'duplicate_intent_seq');D.all_seqs.add(s)
    return D

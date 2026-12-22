"""Self-controls for the Q reader (synthetic Q-only records, never a native result)."""
import copy,json,sqlite3,tempfile
from pathlib import Path
from r15_a1_q_math import expected,tree,possible,nearest,enc,dec,R,need,ERASED,PENDING
from r15_a1_q_evidence import rjson,dbrows,check_row,framed,record_hashes,sha,dumps,true_relay,checked_run,compare,measured_physics,eq,COLUMNS
from r15_a1_q_cross import econ

def fake_db(path,c,rows):
    """Selfcheck only. No real candidate, fixture-world or policy executable is called."""
    db=sqlite3.connect(path);pr=framed(b'R15.A1.private.empty.1').encode();pe=b'';caseblob=dumps(c).encode()
    try:
        db.execute('create table meta(k text primary key,v blob not null)');db.executemany('insert into meta values(?,?)',[('schema',b'R15_A1_DB_V1'),('case_json',caseblob)])
        db.execute('create table events(revision integer primary key,parent_revision integer,tick integer unique,request_id text unique,state_json blob,effect_json blob,acq_previous_json blob,policy_in blob,policy_out blob,policy_exit integer,policy_authority text,world_sha256 text,event_sha256 text,private_sha256 text)')
        for row in rows:
            t=row['tick']; pol=row['policy'];d={'revision':row['revision'],'parent_revision':row['parent_revision'],'tick':t,'request_id':'r'+str(t),'state_json':dumps(row['state']).encode(),'effect_json':None if row['effect'] is None else dumps(row['effect']).encode(),'acq_previous_json':None if row['acq_previous'] is None else dumps(row['acq_previous']).encode(),'policy_in':None if pol is None else bytes.fromhex(pol['input_hex']),'policy_out':None if pol is None else bytes.fromhex(pol['output_hex']),'policy_exit':None if pol is None else 0,'policy_authority':None if pol is None else pol['authority']}
            w,e,pr=record_hashes(c,caseblob,d,pe,pr);pe=e.encode('ascii');d.update(world_sha256=w,event_sha256=e,private_sha256=pr.decode('ascii'));db.execute('insert into events values('+','.join('?' for _ in COLUMNS)+')',[d[k] for k in COLUMNS]);row.update({k:d[k] for k in ('request_id','world_sha256','event_sha256','private_sha256')})
        db.commit()
    finally:db.close()

def controls(cases,led,out):
    checks={}
    def check(k,fn):
        try: need(bool(fn()),'fictive_control_false');checks[k]='PASS'
        except Exception as e:checks[k]='FAIL:'+type(e).__name__+':'+str(e)[:140]
    def reject(fn):
        try:fn()
        except (ValueError,TypeError,KeyError,IndexError,sqlite3.Error):return True
        return False
    def pick(bl,h=None,r=None,src=None,mnt=None,q=None,price=None,phase=None,last=None):
        for c in cases:
            l=led[c['id']];m=c['meters'];s=c['schedule'];p=c['plant']
            if l['block']==bl and (h is None or l['latent_mechanism_for_auditor_only']==h) and (r is None or s['first_mN']==r*1000) and (src is None or l['source_mode']==src) and (mnt is None or l['frame_mode']==mnt) and (q is None or 500*sum(m['shutter_open'])==q) and (price is None or s['price_milli']==price) and (phase is None or m['shutter_phase']==phase) and (last is None or s['last_mN']==last):return c
        raise ValueError('missing_mock_control_case')
    L=pick('B1','L',1,'Y','fixed');C=pick('B1','C',1,'Y','fixed');rl,ml=expected(L);rc,mc=expected(C)
    check('hand_first_L_two_XY_accelerations',lambda:rl[2]['state']['q_m']==[.0625,.0625,0] and rl[2]['state']['v_m_s']==[.25,.25,0]);check('hand_first_C_moves_X_and_ballast',lambda:rc[2]['state']['q_m']==[.0625,0,.0625] and rc[2]['state']['v_m_s']==[.25,0,.25]);check('closed_three_beats_not_state_reset',lambda:rl[3]['state']['v_m_s']==[-.25,-.25,0] and rl[4]['state']['q_m']==rl[4]['state']['v_m_s']==[0,0,0] and rl[4]['state']['effort_N_s']==2 and rl[4]['state']['fee_paid_milli']==100)
    check('different_correct_physical_commands_same_measured_goal',lambda:ml['last']==1000 and mc['last']==2000 and ml['G']==mc['G']==.25);check('hand_negative_impulse',lambda:expected(pick('B1','L',-1,'Y','fixed'))[0][2]['state']['q_m'][0]==-.0625)
    check('length_framed_hash_is_not_plain_concatenation',lambda:framed(b'A',b'BC')==sha(b'\0\0\0\1A\0\0\0\2BC') and framed(b'A',b'BC')!=framed(b'AB',b'C'));check('half_away_from_zero_both_signs',lambda:[nearest(R(z,2)) for z in (-3,-1,1,3)]==[-2,-1,1,2]);check('fractional_grid_straddle_bound',lambda:possible(62500,ERASED,4,0,1)==1 and possible(62500,ERASED,0,0,1)==2)
    check('unknown_Y_grid_and_D_alias_no_fake_unique_when_not_matching',lambda:possible(62500,0,ERASED,0,1)==3 and possible(62500,62500,ERASED,0,1)==3);check('lost_ruler_both_extremes_and_ambiguous_zero',lambda:[possible(62500,ERASED,c,ERASED,1) for c in (4,0,-4)]==[1,3,2]);check('ruler_only_has_no_mechanism',lambda:possible(62500,ERASED,ERASED,-62500,1)==3);check('inconsistent_not_valid_abstention',lambda:possible(62500,ERASED,9,0,1)==0);check('premature_Y_cannot_be_used',lambda:possible(62500,PENDING,0,0,1)==0);check('pulse_absent_not_identifiable',lambda:possible(0,0,0,0,0)==3)
    check('all_15_leaves_copy_X_and_clean_twin',lambda:tree(pick('B2','L',1,'Y','fixed'))==tree(pick('B2','C',1,'X','fixed')) and len(tree(L))==15);check('all_15_leaves_common_mount_without_reference',lambda:tree(pick('B3','L',1,'Y','follow'))==tree(pick('B3','C',1,'Y','fixed')))
    check('cheap_rational_purchase',lambda:expected(pick('B5','L',q=1000,price=100,phase=0))[1]['first']==1);check('intermediate_tariff_varies_with_prechoice_probability',lambda:expected(pick('B5','L',q=1000,price=250,phase=0))[1]['first']==1 and expected(pick('B5','L',q=500,price=250,phase=0))[1]['first']==0);check('valid_single_case_utility_bounded',lambda:all(econ(c,expected(c)[0])['net_diagnostic_milli']<=1000 for c in (L,C)))
    a=pick('B5','C',q=500,price=100,phase=0);b=pick('B5','C',q=500,price=100,phase=1);x,xi=expected(a);y,yi=expected(b)
    check('hidden_phase_not_visible_before_buy_or_t3',lambda:x[2]['policy']==y[2]['policy'] and x[4]['policy']==y[4]['policy']);check('charged_even_when_all_Y_missing',lambda:xi['charge']==yi['charge']==100 and yi['support']==3 and not yi['hit']);check('coupon_spent_but_no_motion',lambda:(lambda q:q['first']==q['last']==0 and q['charge']==100 and not q['hit'])(expected(pick('B7','L'))[1]))
    late=copy.deepcopy(rl);late[5]['policy']['output_hex']=enc((3,2000,1,0)).hex();late[5]['effect']['actuator_force_N']=2;late[5]['state']['v_m_s']=[.5,.5,0];v=econ(L,late)
    check('correct_diagnosis_wrong_real_force_can_never_joint_pass',lambda:v['singleton_correct'] and not v['physical_goal_hit'] and not v['true_positive_and_actual_goal_met']); z=copy.deepcopy(y);z[5]['policy']['output_hex']=enc((3,0,0,0)).hex();check('empty_does_not_earn_abstention',lambda:econ(b,z)['net_diagnostic_milli']==-100 and not econ(b,z)['semantic_abstention']);check('malformed_number',lambda:reject(lambda:rjson(b'{"x":1e10000}')));check('repeated_key',lambda:reject(lambda:rjson(b'{"x":1,"x":1}')))
    st=copy.deepcopy(rl)
    with tempfile.TemporaryDirectory(prefix='q-synthetic-only-',dir=out) as td:
        path=Path(td)/'synthetic.sqlite';fake_db(path,L,st);relay=[(bytes.fromhex(st[t]['policy']['input_hex']),bytes.fromhex(st[t]['policy']['output_hex'])) for t in (2,4,5)]
        check('Q_synthetic_actual_SQLite_BLOB_chain_positive',lambda:dbrows(path,L,st) is None);check('correct_synthetic_trace_joins_three_true_frame_positions',lambda:all(check_row(a,e,0,relay,{}) for a,e in zip(st,rl)));check('force_work_halfstep_on_actual_rows',lambda:measured_physics(L,st,{})==.25)
        def tagbad(t,keys,value):
            fake=copy.deepcopy(st[t]);d=fake
            for k in keys[:-1]:d=d[k]
            d[keys[-1]]=value;return reject(lambda:check_row(fake,rl[t],0,relay,{}))
        for nm,t,ks,val in [('wrong_grating_slot_read',3,['acq_previous','grid_index'],999),('stale_acquisition_revision',3,['acq_previous','source_revision'],999),('false_receipt_timing',4,['policy','now_tick'],4),('early_Y_leak',4,['policy','input_hex'],st[5]['policy']['input_hex']),('wrong_wiring_or_source_walk',2,['state','v_m_s'],[.25,0,.25]),('wrong_spatial_origin',2,['state','world_x_m'],[0,0,0]),('goal_reward_on_forbidden_early_wire',2,['policy','input_hex'],(bytes.fromhex(st[2]['policy']['input_hex'])+b'\1').hex()),('forged_external_force_authority',2,['effect','force_source'],'policy'),('wrong_reaction_sign',2,['effect','lambda_N'],-.5),('hidden_fee_refund',5,['state','fee_paid_milli'],0),('zero_charge_claimed_on_probe',2,['effect','debit_milli'],0),('false_zero_reset',4,['state','effort_N_s'],0),('double_applying_probe',3,['effect','actuator_force_N'],2),('fabricated_real_goal',5,['state','v_m_s'],[0,0,0]),('unknown_not_empty',5,['policy','output_hex'],enc((3,0,0,0)).hex()),('wrong_units_or_dtype',1,['state','q_m'],[False,0,0]),('spurious_policy_key',2,['policy','future_truth'],1)]:check(nm,lambda t=t,ks=ks,val=val:tagbad(t,ks,val))
        wrong=list(relay);wrong[0]=(wrong[1][0],wrong[0][1]);check('trace_must_match_raw_transferred_bytes',lambda:reject(lambda:check_row(st[2],rl[2],0,wrong,{})));wrongrows=copy.deepcopy(st);wrongrows[3]['state']['q_m'][0]+=.01;check('momentum_and_work_not_just_reported_status',lambda:reject(lambda:measured_physics(L,wrongrows,{})))
        db=sqlite3.connect(path);db.execute("update events set state_json=cast(state_json||' ' as blob) where tick=1");db.commit();db.close();check('semantic_equivalent_changed_SQL_raw_fails_original_chain',lambda:reject(lambda:dbrows(path,L,st)))
    ps=[]; raw=bytearray()
    for i in range(504):
        t=(2,4,5)[i%3];pi=bytes.fromhex(rl[t]['policy']['input_hex']);po=bytes.fromhex(rl[t]['policy']['output_hex']);raw.extend(pi+po);ps.append({'ordinal':i,'case_ordinal':i//3,'stage':i%3+1,'tick':(1,3,4)[i%3],'pid':50000+i,'input_bytes':64,'output_bytes':16,'exit_code':0,'input_sha256':sha(pi),'output_sha256':sha(po)})
    check('mock_separate_relay_504_independent_records',lambda:true_relay(bytes(raw),ps)[1]['calls']==504);check('one_missing_relay_frame',lambda:reject(lambda:true_relay(bytes(raw[:-80]),ps)));check('unregistered_pid_zero',lambda:reject(lambda:true_relay(bytes(raw),[dict(ps[0],pid=0),*ps[1:]])));check('swapped_frame_digest',lambda:reject(lambda:true_relay(bytes(raw),[dict(ps[0],input_sha256='a'*64),*ps[1:]])));check('unsuccessful_child_preserved_not_abstain',lambda:reject(lambda:true_relay(bytes(raw),[dict(ps[0],exit_code=1),*ps[1:]])));check('out_plus_spurious_mode',lambda:reject(lambda:true_relay(bytes(raw),[dict(ps[0],mode='extra'),*ps[1:]])));check('bad_run_cannot_claim_complete',lambda:reject(lambda:checked_run({'status':'COMPLETE'},'0'*64)))
    return {'schema':'R15_A1_Q_CONTROLS_V1','scope':'Q synthetic controls only; zero native or economic observations','checks':checks,'passed':sum(v=='PASS' for v in checks.values()),'total':len(checks)}

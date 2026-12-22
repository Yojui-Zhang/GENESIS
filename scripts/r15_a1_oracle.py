#!/usr/bin/env python3
"""R15 A1 independent Q. No native/actor import/execution. Roots/three original data pins supplied by custodian."""
import argparse,collections,json,math,os,resource,sqlite3,sys,time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from r15_a1_q_math import expected,need
from r15_a1_q_evidence import ABI,C1,REG,FIXTURE,PRIVATE,HEX,SLUG,EPS,load_inputs,seal,digest,reg,rjson,jlines,sha,checked_run,true_relay,dbrows,check_row,measured_physics,observe,eq
from r15_a1_q_cross import cross,econ
from r15_a1_q_controls import controls
SOURCES=sorted(('r15_a1_oracle.py','r15_a1_q_math.py','r15_a1_q_evidence.py','r15_a1_q_cross.py','r15_a1_q_controls.py','r15_a1_q_envelope.py'))
def source_ids():
    where=Path(__file__).resolve().parent;v={k:digest(where/k) for k in SOURCES};return v,sha(''.join(v[k]+'  '+k+'\n' for k in SOURCES).encode('ascii'))
def writex(p,x):
    with p.open('x',encoding='utf-8') as fd:json.dump(x,fd,sort_keys=True,separators=(',',':'),ensure_ascii=True,allow_nan=False);fd.write('\n')
def err(e):return type(e).__name__+':'+str(e)[:190]
def prereg(c,l,m):
    need(l['latent_mechanism_for_auditor_only']==m['law'] and l['authorized_first_sign']==m['first'] and l['authorized_terminal_mN']==m['last'] and l['terminal_admissible_support_mask']==m['support'] and l['terminal_shadow_policy_mN_if_called']==m['shadow'] and l['one_time_fee_milli']==m['charge'] and l['actual_goal_hit_from_predeclared_terminal_table'] is m['hit'],'independent_program_precommitted_ledger_conflict')
def score(z,cases,led):
    ids=[c['id'] for c in cases]; allmax={};errors=[];source={};origs={};relayrep={}; verified={};rows_out=[];crossflags={};crossdetail={}; outputs={}; net={}; ntrace=0;ndb=0
    for c in cases:
        k=c['id'];rows_out.append({'case_id':k,'block':led[k]['block'],'status':'NOT_RUN','ticks':['NOT_RUN']*6,'reason':None})
    try:
        pin,origs=seal(z.actual,ids,z.actual_files_sha256);source['canonical_before']=pin;need(z.relay_root.is_dir() and not z.relay_root.is_symlink(),'relay_dir');rb=reg(z.relay_root/'policy-transport.bin',40320);pb=reg(z.relay_root/'policy-process.jsonl',2<<20);need(sha(rb)==z.transport_sha256 and sha(pb)==z.process_sha256,'external_relay_whole_file_pin');source['true_pipe_sha256']=sha(rb);source['true_processes_sha256']=sha(pb);relay,relayrep=true_relay(rb,jlines(pb));tr=jlines(reg(z.actual/'trace.jsonl',32<<20));checked_run(rjson(reg(z.actual/'run.json',1<<20)),origs['trace.jsonl']); ntrace=len(tr);need(len(tr)==1008 and [(a.get('case_id'),a.get('tick')) for a in tr]==[(n,t) for n in ids for t in range(6)],'missing_extra_or_reordered_original_row')
        for i,c in enumerate(cases):
            id=c['id']; out=rows_out[i]; expected_rows=None;local={};reason=[];actual=tr[6*i:6*i+6];ex={}
            try:
                expected_rows,wanted=expected(c);prereg(c,led[id],wanted)
            except Exception as e:
                out.update(status='UNKNOWN',reason=err(e));errors.append([id,'frozen_expectation',err(e)]);continue
            for t,(a,b) in enumerate(zip(actual,expected_rows)):
                try:check_row(a,b,i,relay,local);out['ticks'][t]='PASS'
                except Exception as e:out['ticks'][t]='FAIL';reason.append(['t'+str(t),err(e)])
            out['numeric_and_frame_row_status_before_custody']=out['ticks'][:]
            try:dbrows(z.actual/'db'/(id+'.sqlite'),c,actual);ndb+=1
            except Exception as e:
                reason.append(['sqlite_or_raw_commitment',err(e)]);out['ticks']=['UNKNOWN' if s=='PASS' else s for s in out['ticks']]
            try:
                actualG=measured_physics(c,actual,local);observe(local,'final_increment_m_s',actualG-wanted['G']);e=econ(c,actual);out['terminal_and_fee']=e
                # Row checks above separately enforce actual applied commands and legal shadow proposals; preserve both metrics.
                if led[id]['block']=='B5':need(not e['singleton_correct'] or e['true_positive_and_actual_goal_met'],'diagnosis_correct_but_actual_goal_failed')
            except Exception as e:reason.append(['true_physics_or_accounting',err(e)])
            for k,v in local.items():allmax[k]=max(v,allmax.get(k,0))
            out['max_abs_SI']=local
            if reason:out.update(status='FAIL',reason=reason);errors.append([id,'case_fail',len(reason)])
            else:out['status']='PASS';verified[id]=actual
        crossflags,crossdetail=cross(cases,led,verified);p2,after=seal(z.actual,ids,z.actual_files_sha256);need(after==origs and digest(z.relay_root/'policy-transport.bin')==z.transport_sha256 and digest(z.relay_root/'policy-process.jsonl')==z.process_sha256,'original_changed_while_reading');source['canonical_after']=p2;source['all_172_still_same']=True
    except Exception as e:errors.append(['global_origin_or_coverage',err(e)])
    cc=collections.Counter(x['status'] for x in rows_out);tc=collections.Counter(t for x in rows_out for t in x['ticks']);success=not errors and cc['PASS']==168 and tc['PASS']==1008 and bool(crossflags) and all(v=='PASS' for v in crossflags.values()) and source.get('all_172_still_same')
    block_counts={}
    for b in ('B1','B2','B3','B4','B5','B6','B7'):
        rg=[x for x in rows_out if x['block']==b];sums=collections.Counter(x['status'] for x in rg);block_counts[b]={k:sums[k] for k in ('PASS','FAIL','UNKNOWN','NOT_RUN')}
    evidence={'schema':'R15_A1_Q_COMPARISON_V1','scope':'scripted public finite engineering only','result':'PASS_PUBLIC_A1_ONLY' if success else 'HOLD','population':{'planned_cases':168,'planned_states':1008,'planned_transitions':840,'planned_actor_calls':504,'planned_science_inputs':170,'planned_relay_attachments':2,'registered_economic_cases':36,'registered_economic_round_trips':108,'registered_forced_terminal_cross':30,'separate_coupons':4},'case_counts':{s:cc[s] for s in ('PASS','FAIL','UNKNOWN','NOT_RUN')},'row_counts':{s:tc[s] for s in ('PASS','FAIL','UNKNOWN','NOT_RUN')},'by_block':block_counts,'original_trace_states_read':ntrace,'original_DB_verified':ndb,'cross':crossflags,'cross_detail':crossdetail,'case_rows':rows_out,'max_abs_SI':allmax,'max_abs_gate_per_SI_quantity':EPS,'origin':source,'external_relay':relayrep,'errors':errors,'learned_policy':False,'A2':'NOT_AUTHORIZED','formal_P1F':'NOT_RUN'}
    return bool(success),evidence,origs

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('mode',choices=('selfcheck','score'))
    for k in ('cases','ledger','out'):p.add_argument('--'+k,type=Path,required=True)
    for k in ('actual','relay-root'):p.add_argument('--'+k,type=Path)
    for k in ('actual-files-sha256','transport-sha256','process-sha256'):p.add_argument('--'+k)
    p.add_argument('--lease-id',required=True);p.add_argument('--tool-files-sha256',required=True);z=p.parse_args();need(SLUG.fullmatch(z.lease_id),'lease_id');need(HEX.fullmatch(z.tool_files_sha256),'source_pin_syntax');need(not z.out.exists() and not z.out.is_symlink(),'output_not_fresh');z.out.mkdir(mode=0o700);start=time.monotonic();raw={};out={};source={};bundle=None;rc=2;why=None
    try:
        source,bundle=source_ids();need(bundle==z.tool_files_sha256,'wrong_frozen_Q_source_set');cases,led=load_inputs(z.cases,z.ledger)
        if z.mode=='selfcheck':
            need(z.actual is z.relay_root is None and z.actual_files_sha256 is z.transport_sha256 is z.process_sha256 is None,'selfcheck_never_reads_native');res=controls(cases,led,z.out);out['controls.json']=res;rc=0 if res['passed']==res['total'] and res['total']>0 else 2
        else:
            need(z.actual and z.relay_root and all(HEX.fullmatch(k or '') for k in (z.actual_files_sha256,z.transport_sha256,z.process_sha256)),'missing_original_pins');passed,res,raw=score(z,cases,led);out['comparison.json']=res;rc=0 if passed else 2
    except Exception as e:why=err(e)
    for n,val in out.items():writex(z.out/n,val)
    usage=resource.getrusage(resource.RUSAGE_SELF); ev={'schema':'R15_A1_Q_EXECUTION_V1','scope':'public-A1-only','mode':z.mode,'lease_id':z.lease_id,'exit':rc,'error':why,'native_actor_calls_by_Q':0,'solver_calls':0,'A2':'NOT_RUN','protocol_git':C1,'fixture_git':REG,'n_abi_git':ABI,'public_fixture_sha256':FIXTURE,'private_prereg_digest_only':PRIVATE,'source_files':source,'source_bundle_sha256':bundle,'original_science_file_sha256':raw,'output_file_sha256':{n:digest(z.out/n) for n in out},'affinity':sorted(os.sched_getaffinity(0)),'wall_s_before_receipt':time.monotonic()-start,'process_rss_hwm_bytes':usage.ru_maxrss*1024,'process_cpu_s':usage.ru_utime+usage.ru_stime}
    writex(z.out/'evidence.json',ev);print(json.dumps({'mode':z.mode,'exit':rc,'status':out.get('comparison.json',{}).get('result'),'error':why},sort_keys=True));return rc
if __name__=='__main__':
    try:sys.exit(main())
    except Exception as e:print(err(e),file=sys.stderr);sys.exit(2)

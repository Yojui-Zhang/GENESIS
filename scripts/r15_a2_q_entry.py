#!/usr/bin/env python3
"""Q-only admission. The outer serial lease is the supported entry. No child/world/model invocation."""
import argparse,json,sys,os,traceback
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from r15_a2_q_common import *
from r15_a2_q_core import private_receipt,bit_table
from r15_a2_q_data import load_data,store_check
from r15_a2_q_ipc import relay
from r15_a2_q_hydraulic import hydraulic
from r15_a2_q_identity import identity
from r15_a2_q_custody import phase
from r15_a2_q_rights import rights
from r15_a2_q_controls import controls,latest_valid_controls
def attach_tree(root,phasepath):
    p=unjson(raw(phasepath));items=[p['projection']]+[r['copy'] for r in p['databases']]+list(p['attachments'].values())
    return {r['path']:dig(raw(child(root,r['path']))) for r in items}
def original_pins(root,custody,fixture,pins):
    eq(root.parent.resolve(),custody.parent.resolve(),'separate_evidence_session')
    parents=[p['id'] for p in fixture['parents']]
    got={'science':dig(inventory(root,science_names(parents))),'relay':dig(inventory(root,RELAY)),'barrier':dig(raw(child(root,'pregoal-index.json'))),'phase':dig(raw(child(custody,'pregoal-phase.json')))}
    eq(got,pins,'original_evidence_pin')
    early=attach_tree(root.parent,child(custody,'pregoal-phase.json'))
    need(len(early)==29,'unexpected_external_evidence_inventory')
    return got,early
def collect(z,results):
    cases=raw(z.cases);eq(dig(cases),FIX,'fixed_public_source');f=unjson(cases);ps={k:getattr(z,k+'_sha256') for k in ('science','relay','barrier','phase')}
    check=original_pins(z.actual,z.custody,f,ps);results['before_pins']=check[0];results['early_originals_before']=len(check[1]);err=None
    D=None
    try:
        D=load_data(z.cases,z.actual,z.custody);priv=private_receipt(z.ledger,D.parents);results['completed_gates'].append('fixed-input-original-private-commitment')
        store_check(D);results['completed_gates'].append('20-early-20-late-db-raw-row-and-hash-custody')
        relay(D);results['completed_gates'].append('376-original-wire-176-kernel-lifetimes-40-seals-before-late')
        phase(D);results['completed_gates'].append('20-real-early-db-copies-privilege-and-os-clock-proof')
        hydraulic(D,priv);results['completed_gates'].append('454-real-states-434-real-legs-real-levels-spans-energy-and-optics')
        identity(D,priv);results['completed_gates'].append('online-identity-erase-restart-and-136-real-terminal-effects')
        rights(D);results['completed_gates'].append('32-refusals-4-identical-replays-4-off-8-real-views')
        actuals={'roots':len(D.parents),'base_snapshots':9*len(D.parents),'true_probe_roundtrips':len(D.rows['probes']),'root_transitions':160,'terminal_transitions':274,'true_physical_commits':sum(D.metrics.values()),'states':len(D.rows['physical']),'true_currents':len(D.rows['current']),'bank_records':len(D.rows['memory']),'seal_files':len(D.preg),'terminal_D':sum(r['goal']!='SPAN' for r in D.results),'terminal_J':sum(r['goal']=='SPAN' for r in D.results),'terminal_rows':len(D.results),'online_updates':sum(r['kind']=='UPDATE' for r in D.rows['memory']),'online_processes':len(D.preg),'terminal_processes':len(D.pr)-len(D.preg),'actual_policy_frames':len(D.expected_frames),'semantic_transport_bytes':sum(len(a)+len(b) for a,b in D.wire.values()),'private_checks_all_before_data':True,'two_contexts_same_phenomenon_not_training':True,**dict(D.metrics),'authority_and_view':dict(D.right)}
        eq(actuals['root_transitions']+actuals['terminal_transitions'],actuals['true_physical_commits'],'real_step_totals')
        results.update({'scientific_actuals':actuals,'physical_and_epistemic':dict(D.total),'strata':{k:dict(v) for k,v in D.gr.items()},'max_abs_errors_by_named_units':D.meter.mx,'number_of_checks_by_named_units':dict(D.meter.n),'observed_commit_and_cost':{'pregoal_actors':40,'true_fee_milli_per_actor':100,'total_real_root_fee_milli':4000},'comparison_not_extra_physical_runs':{k:dict(v) for k,v in D.bases.items()},'single_code_capacity':bit_table(),'scope':'finite public engineering only; scripted two-slot state, not learning, agency or transfer'})
        results['latest_valid_comparison_not_physical_runs']={'core_unique_subject_histories_with_bright_then_dark':len(D.lastvalid_core_people),'strata':{k:dict(v) for k,v in sorted(D.lastvalid_strata.items())},'scope':'offline assess later; never uses scored H/goal to choose which earlier observation was valid'}
        by=collections.defaultdict(collections.Counter)
        for r in D.results:
            if r['shadow_only']:continue
            k=r['geometry']+':subject'+str(r['owner']);by[k]['n']+=1;by[k]['hit']+=r['physical_hits'];by[k]['legitimate_abstention']+=r['legitimate_abstentions']
        results['all_geometry_owner_denominators']={k:dict(v) for k,v in sorted(by.items())}
        with (z.out/'comparison.jsonl').open('x',encoding='utf8') as comp:
            for r in D.results:comp.write(json.dumps(r,separators=(',',':'),allow_nan=False)+'\n')
    finally:
        results['independently_checked_before_first_exit']={'terminal_physics':len(getattr(D,'real',{})),'terminal_semantics_crossed':len(getattr(D,'results',[])),'raw_frames_grounded_to_science':len(getattr(D,'expected_frames',{})),'right_and_view':dict(getattr(D,'right',{}))}
        after=original_pins(z.actual,z.custody,f,ps);eq(after,check,'original_modified_during_q_read');results['pre_post_originals_identical']=True
        results['after_pins']=after[0];results['early_originals_after']=len(after[1])
def main():
    a=argparse.ArgumentParser(description=__doc__);a.add_argument('mode',choices=('selfcheck','score'))
    for v in ('out','actual','custody','ledger','cases'):a.add_argument('--'+v,type=Path,required=v=='out')
    for v in ('lease-id','tool-sha256','science-sha256','relay-sha256','barrier-sha256','phase-sha256'):a.add_argument('--'+v,required=v in ('lease-id','tool-sha256'))
    z=a.parse_args();out=z.out;out.mkdir(mode=0o700,exist_ok=False);rc=0
    r={'schema':'R15_A2_Q_RETURN_V1','mode':z.mode,'lease_id':z.lease_id,'tool_files_sha256':z.tool_sha256,'native_calls_by_Q':0,'rho_cases_rerun_by_Q':0,'formal_P1F':0,'new_training':0,'A3':'HOLD','completed_gates':[],'exit':2}
    r['planned_denominators_not_observed']={'selfchecks':76,'added_latest_valid_selfchecks':12,'science_files':67,'relay_files':3,'barrier':1,'early_dbs':20,'physical_states':454,'physical_steps':434,'terminal_D':90,'terminal_J':46,'true_exchanges':376,'true_processes':176,'rights_reject':32,'replays':4,'view_off':4,'view_on':8}
    try:
        r['runtime']=trusted_runtime();eq(tool_manifest(),pin(z.tool_sha256),'independent_tool_pin');need(re.fullmatch('[A-Za-z][A-Za-z0-9_-]{0,95}',z.lease_id),'lease_identity')
        if z.mode=='selfcheck':
            c=controls();r['planned_controls']=len(c);r['controls_passed']=sum(x['pass'] for x in c);write_new(out/'controls.json',c);need(all(x['pass'] for x in c),'measurement_selfchecks_failed')
            extra=latest_valid_controls();r['added_latest_valid_planned']=len(extra);r['added_latest_valid_passed']=sum(x['pass'] for x in extra);write_new(out/'latest_valid_controls.json',extra);need(all(x['pass'] for x in extra),'added_latest_valid_controls_failed')
        else:collect(z,r)
        r['status']='PASS_ENGINEERING_ONLY'
    except Exception as e:
        rc=2;r['status']='HOLD_FIRST_FAILURE';r['failure_type']=type(e).__name__;r['failure']=str(e)[:180] if isinstance(e,Hold) else 'unexpected_or_missing_evidence'
        tb=traceback.extract_tb(e.__traceback__);r['source_location']=[Path(x.filename).name+':'+str(x.lineno) for x in tb[-4:]]
    r['exit']=rc;write_new(out/'evidence.json',r);return rc
if __name__=='__main__':sys.exit(main())

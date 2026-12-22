"""Crosses original commands, separate stored tank volumes and both measured heights; scores real excursions."""
from r15_a2_q_common import *
from r15_a2_q_core import invert,curve,optical,value_result
SK=('q_uL','main_volume_uL','counter_volume_uL','main_h_um','counter_h_um','delta_p_Pa','potential_J','signed_work_J','positive_work_J','recovered_work_J','gross_volume_uL','actor_gross_uL','fees_milli')
def zero(w):
    for k in SK:
        if k in ('fees_milli','actor_gross_uL'):eq(w[k],[0,0],'root_zero_accounts')
        else:need(fp(w[k],'root_number')==(262144 if k in ('main_volume_uL','counter_volume_uL') else 0),'bad_real_genesis')
def measure(a,b,g,delta,owner,debit,M):
    for w in (a,b):keys(w,SK,'missing_physics_values')
    # Next actual volume must follow the original accepted input from both independent reservoirs.
    for k,sg in [('q_uL',1),('main_volume_uL',1),('counter_volume_uL',-1)]:M.test(k+'_step_uL',b[k]-a[k],sg*delta,1)
    M.test('conservation_uL',b['main_volume_uL']+b['counter_volume_uL'],524288,1)
    M.test('q_main_uL',b['main_volume_uL']-262144,b['q_uL'],1);M.test('q_counter_uL',262144-b['counter_volume_uL'],b['q_uL'],1)
    need(abs(b['q_uL'])<=8192,'true_transfer_range')
    zm,zk,p,u=invert(g,b['main_volume_uL'],b['counter_volume_uL']);az,ak,pa,ua=invert(g,a['main_volume_uL'],a['counter_volume_uL'])
    M.test('main_h_um',b['main_h_um'],zm,10);M.test('counter_h_um',b['counter_h_um'],zk,10)
    M.test('pressure_Pa',b['delta_p_Pa'],p,.05,1e-6);M.test('pressure_from_measured_levels_Pa',b['delta_p_Pa'],.00981*(b['main_h_um']-b['counter_h_um']),.05,1e-6)
    M.test('independent_common_load_Pa',b['delta_p_Pa'],9.81*b['q_uL']*3/2048,.05,1e-6);M.test('potential_J',b['potential_J'],u,1e-6,1e-6)
    w=(b['main_volume_uL']-a['main_volume_uL'])*(p+pa)*.5e-9;M.test('potential_work_J',u-ua,w,1e-6,1e-6)
    for k,x in [('signed_work_J',w),('positive_work_J',max(w,0)),('recovered_work_J',max(-w,0))]:
        M.test(k,b[k]-a[k],x,1e-6,1e-6)
    M.test('gross_volume_uL',b['gross_volume_uL']-a['gross_volume_uL'],abs(delta),1)
    for i in (0,1):
        M.test('actor_gross_uL',b['actor_gross_uL'][i]-a['actor_gross_uL'][i],abs(delta) if i==owner else 0,1)
        eq(b['fees_milli'][i]-a['fees_milli'][i],debit if i==owner else 0,'original_fee')
    return w,zm
def hydraulic(D,priv):
    _,commands,gauges=priv;D.meter=M=Meter();D.real={};D.pinst={};D.probe={};D.curr={};D.metrics=collections.Counter()
    for pid,p in D.parents.items():
        arr=sorted(D.by['physical'][pid],key=lambda r:r['revision']);allr=index(arr,'revision');D.pinst[pid]=allr;need(len(arr)==len(allr),'repeat_physical_revision')
        base=[r for r in arr if r['branch_id'] is None];eq([r['revision'] for r in base],list(range(1,10)),'early_root_revisions')
        b=base[0];eq((b['parent_revision'],b['tick'],b['effect']),(0,0,None),'init_marker');zero(b['state'])
        def step(previous,r,d,owner,phase,leg,debit,auth):
            eq((r['parent_revision'],r['tick']),(previous['revision'],previous['tick']+1),'actual_ancestor')
            e=r['effect'];eq(tuple(e[k] for k in ('owner','phase','leg','delta_volume_uL','debit_milli','authority')),(owner,phase,leg,d,debit,auth),'actual_authorized_pump')
            w,z=measure(previous['state'],r['state'],p['geometry'],d,owner,debit,M);M.test('actual_pump_work_J',e['work_J'],w,1e-6,1e-6)
            if previous['effect']:need(e['seq']>previous['effect']['seq'],'reverse_event_order')
            D.metrics['nonzero_steps' if d else 'zero_steps']+=1
            return z
        pr=index(D.by['probes'][pid],'peak_revision');rounds=[0,0]
        eq(set(pr),{2,4,6,8},'probe_revisions')
        for j,sch in enumerate(p['schedule']):
            owner,do,open_=sch['actor'],sch['dose_uL'],sch['aperture_open'];rr=rounds[owner]=rounds[owner]+1
            y=base[2*j+1];x=base[2*j];back=base[2*j+2]
            z=step(x,y,do,owner,'ROOT',1,50,'online-probe');step(y,back,-do,owner,'ROOT',2,0,'registered-return')
            M.test('closed_round_q_uL',back['state']['q_uL'],0,1)
            r=pr[y['revision']];actor=p['actors'][owner]
            eq(tuple(r[k] for k in ('owner','body','port','request_id','local_round','begin_revision','peak_revision','return_revision','acquired_tick','available_tick','out_uL','return_uL')),(owner,actor['body'],actor['port'],y['request_id'],rr,x['revision'],y['revision'],back['revision'],y['tick'],back['tick'],do,-do),'real_probe_binding')
            M.test('probe_source_q_uL',r['source_q_uL'],y['state']['q_uL'],1);M.test('probe_source_dp_Pa',r['source_dp_Pa'],y['state']['delta_p_Pa'],.05,1e-6)
            h,s=optical(z,open_);eq((r['beam_offsets_um'],r['first_hit'],r['signal']),([-6000,6000,14000],h,s),'actual_probe_from_two_tanks')
            D.probe[pid,owner,rr]=r
        eq(base[-1]['state']['fees_milli'],[100,100],'pregoal_equal_fee')
        curr=index(D.by['current'][pid],'owner');eq(set(curr),{0,1},'two_authorized_currents')
        for own,r in curr.items():
            a=p['actors'][own];h,s=optical(base[-1]['state']['main_h_um'],True)
            eq(tuple(r[k] for k in ('body','port','at_revision','tick','first_hit','signal')),(a['body'],a['port'],9,8,h,s),'actual_common_current')
            M.test('current_q_uL',r['q_uL'],base[-1]['state']['q_uL'],1);M.test('current_dp_Pa',r['delta_p_Pa'],0,.05,1e-6);D.curr[pid,own]=r
        brstates=grouped([r for r in arr if r['branch_id'] is not None],'branch_id')
        terminals=index(D.by['terminals'][pid],'branch_id');expected={b['id'] for b in p['branches']}
        eq(set(brstates),expected,'missing_physical_branch');eq(set(terminals),expected,'missing_intent_branch')
        for br in p['branches']:
            bid=br['id'];t=terminals[bid];v=t['authorized_uL'];forced=br['mode']=='FORCE';owner=br['actor'];task=br['task']
            eq(v,br['forced_uL'] if forced else commands[bid],'frozen_branch_command_vs_real')
            eq(t['authority'],'external-forced' if forced else 'policy','real_terminal_authority')
            eq(t['closed'],True,'branch_not_closed')
            eq(tuple(t[k] for k in ('owner','mode','task','pair_id','scope_branch','parent_revision')),(owner,br['mode'],task,br['pair_id'],bid,9),'branch_identity')
            eq(t['current_read_ref'],{'parent_id':pid,'owner':owner,'at_revision':9},'actual_current_source_ref')
            rs=brstates[bid];ds=curve(v,task);eq(len(rs),len(ds),'macro_steps');eq([r['revision'] for r in rs],t['step_revisions'],'macro_original_revisions')
            eq(t['first_step_seq'],rs[0]['effect']['seq'],'first_step_seq');prev=base[-1];zs=[invert(p['geometry'],prev['state']['main_volume_uL'],prev['state']['counter_volume_uL'])[0]]
            for i,(curr_r,di) in enumerate(zip(rs,ds)):
                z=step(prev,curr_r,di,owner,'TERMINAL',i+1,0,'external-forced' if forced else ('policy' if not i else 'registered-macro'));zs.append(z);prev=curr_r
            if task=='SPAN':M.test('joint_final_q_uL',rs[-1]['state']['q_uL'],0,1)
            value,hit=value_result(task,zs);zobs=[base[-1]['state']['main_h_um']]+[r['state']['main_h_um'] for r in rs]
            measured,mhit=value_result(task,zobs);M.test('independent_true_endpoint_or_span_um',measured,value,10);eq(mhit,hit,'actual_vs_independent_hit')
            if forced:
                d,zz,hh=gauges[bid];eq((v,hit),(d,hh),'forced_truth');M.test('forced_physical_gauge_um',value,zz,10)
            else:eq(hit,v!=0,'physical_hit_is_not_merely_a_proposal')
            D.real[bid]=(hit,value)
        for pair,rs in grouped(list(terminals.values()),'pair_id').items():
            eq(len(rs),1 if rs[0]['mode']=='FORCE' else 2,'pair_size')
            need(max(r['intent_seq'] for r in rs)<min(r['first_step_seq'] for r in rs),'sibling_action_or_effect_exposed')
    eq((D.metrics['nonzero_steps'],D.metrics['zero_steps']),(266,168),'physical_step_denominators')

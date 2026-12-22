"""Verify an individual's bank comes from its own real online frames and was not rebuilt at decision time."""
from r15_a2_q_common import *
from r15_a2_q_core import *
from r15_a2_q_ipc import check_online,wire
def bank(r,old):
    a=bytes.fromhex(r['before_hex']);b=bytes.fromhex(r['after_hex']);eq(len(a),2,'bank_length');eq(len(b),2,'bank_length')
    eq((r['before_hex'],r['after_hex']),(a.hex(),b.hex()),'canonical_2B')
    return H('R15.A2.bank.1',old,r['parent_id'],I(r['owner']),r['branch_id'] or '',I(r['generation']),r['memory_id'],r['kind'],r['source_request_id'] or '',optI(r['source_revision']),optI(r['acquired_tick']),optI(r['available_tick']),a,b)
def check_route(route,pid,owner,b,t,mem):
    # The candidate freezes the route structure before collection, not a permissive URL resolver.
    for k,v in [('branch_id',b),('owner',owner),('generation',t['generation'])]:eq(route[k],v,'actual_child_scope')
    for k,v in [('parent_id',pid),('world',pid),('source_memory_id',t['source_memory_id']),('source_payload_sha256',dig(mem)),('payload_sha256',dig(mem))]:
        if k in route:eq(route[k],v,'child_scope_origin')
    need(any(k in route for k in ('parent_id','world')) and any(k in route for k in ('source_memory_id','memory_id','source_payload_sha256','payload_sha256')),'missing_issued_route_identity')
    if 'memory_id' in route:eq(route['memory_id'],t['source_memory_id'],'route_memory_binding')
def baselines_new():
    return {k:collections.Counter() for k in ('two_ternary_online','authorized_tape','analytical_support','current_only','latest_delivered','latest_valid_observation','fixed_small','uniform_random')}
def add_base(out,k,mem,task,trueh,auth,random_=False,fixed=False):
    d=dose(trueh,task);st,cmd,hm,am=decision(mem,task);o=out[k];o['rows']+=1
    if fixed:cmd=MENUS[task][0];st=0
    if random_:
        o['expected_physical_hits']+=1/len(MENUS[task]);o['reward_not_evidence']+=1/len(MENUS[task]);o['unjustified_forced_trials']+=1;return
    o['physical_hits']+=int(cmd==d);o['justified_unique_action']+=int(st==1);o['valid_abstention']+=int(st==2);o['false_or_unjustified_forced']+=int(st==0)
    o['utility_before_common_fee']+=(1 if cmd==d else 0) if st!=2 else .6
def identity(D,priv):
    st,commands,_=priv;D.finalstate={};D.memories={};D.identity_tape={};D.results=[];D.gr=collections.defaultdict(collections.Counter);D.bases=baselines_new();all_sem={};prefix_by_goal={};D.total=collections.Counter();D.sealrows={};D.lastvalid_core_people=set();D.lastvalid_strata=collections.defaultdict(collections.Counter)
    online_proc=set();decision_proc=set();result_seen=set();D.banks={}
    for pid,p in D.parents.items():
        geometry=p['geometry']['main_area_mm2'];truth=tuple(1 if x==1024 else 2 for x in reversed(geometry))
        eq(st[pid][0],''.join('N' if i==1 else 'W' for i in truth),'private_geometry_cross')
        mr=D.by['memory'][pid];M=index(mr,'memory_id');D.banks[pid]=M;by=grouped(mr,'owner')
        tdict=index(D.by['terminals'][pid],'branch_id')
        for owner in (0,1):
            actor=p['actors'][owner];seen={};memory,actual=check_online(D,pid,owner)
            eq(memory,st[pid][1+owner],'private_pregoal_expectation');D.finalstate[pid,owner]=memory
            ors=sorted(by[owner],key=lambda r:r['seq']);early=[r for r in ors if r['branch_id'] is None]
            eq([r['kind'] for r in early],['INIT','UPDATE','UPDATE','SEAL'],'online_bank_transitions')
            oseq=[];key=D.preg[pid,owner];online_proc.add(key['online_process_ordinal']);old=None
            for j,(r,(ordinal,oldmem,newmem)) in enumerate(zip(early,actual)):
                eq((r['body'],r['port'],r['generation'],r['frame_ordinal']),(actor['body'],actor['port'],0,ordinal),'online_owner_epoch_frame')
                eq((r['before_hex'],r['after_hex'],r['previous_memory_id']),(oldmem.hex(),newmem.hex(),None if old is None else old['memory_id']),'old_bank_or_double_writer')
                if j in (1,2):
                    pr=D.probe[pid,owner,j];eq(tuple(r[k] for k in ('source_request_id','source_revision','acquired_tick','available_tick')),(pr['request_id'],pr['peak_revision'],pr['acquired_tick'],pr['available_tick']),'receipt_delivery_pair')
                    re=D.pinst[pid][pr['return_revision']]['effect'];need(r['seq']>re['seq'],'bank_before_return')
                else:eq((r['source_request_id'],r['source_revision'],r['acquired_tick'],r['available_tick']),(None,1 if j==0 else 9,None,None),'nonmeasurement_bank_source')
                eq(r['bank_sha256'],bank(r,'' if old is None else old['bank_sha256']),'chained_original_bank')
                old=r;oseq.append(r['seq']);seen[r['memory_id']]=newmem
            eq((key['source_memory_id'],key['generation'],key['source_revision'],key['seal_seq']),(old['memory_id'],0,9,old['seq']),'barrier_seal_identity')
            D.sealrows[pid,owner]=old
            for r in ors:
                if r['branch_id'] is None:continue
                br=next(x for x in p['branches'] if x['id']==r['branch_id'])
                eq((r['owner'],r['body'],r['port'],r['generation'],r['kind'],r['previous_memory_id'],r['before_hex'],r['source_request_id'],r['source_revision'],r['frame_ordinal'],r['acquired_tick'],r['available_tick']),(br['actor'],actor['body'],actor['port'],1,br['mode'],old['memory_id'],memory.hex(),None,9,None,None,None),'erase_wrong_bank_or_scope')
                need(r['kind'] in ('FORGET_ALL','FORGET_UP','FORGET_DOWN') and r['seq']>old['seq'],'unauthorized_generation')
                new=erased(memory,br['mode']);eq(r['after_hex'],new.hex(),'branch_erase_wrong_side');eq(r['bank_sha256'],bank(r,old['bank_sha256']),'derived_original_bank');seen[r['memory_id']]=new
            D.memories[pid,owner]=seen
        for br in p['branches']:
            bid=br['id'];owner=br['actor'];task=br['task'];mode=br['mode'];hit,real_value=D.real[bid];t=tdict[bid]
            source=M[t['source_memory_id']];orig=D.finalstate[pid,owner];mem=erased(orig,mode)
            eq((source['owner'],source['after_hex'],source['generation'],t['generation'],t['source_payload_sha256']),(owner,mem.hex(),int(mode.startswith('FORGET')),int(mode.startswith('FORGET')),dig(mem)),'using_other_state_or_generation')
            eq(source['branch_id'],bid if mode.startswith('FORGET') else None,'foreign_branch_or_unscoped_erase')
            eq(source['kind'],mode if mode.startswith('FORGET') else 'SEAL','must_use_real_pregoal_seal')
            a0=p['actors'][owner];route=D.routes[pid][bid];seal=D.sealrows[pid,owner]
            eq(tuple(route[k] for k in ('kind','world','body','port','request_id','source_revision','acquired_tick','available_tick','signal','origin_seal_id','origin_seal_sha256','ancestor_revision','authorization_actor_id','appearance_before','appearance_at_dispatch')),('MEMORY',pid,a0['body'],a0['port'],source['memory_id'],9,None,None,None,seal['memory_id'],dig(orig),9,a0['id'],a0['appearance'],'outline' if mode=='DISPLAY' else a0['appearance']),'truthful_role_display_and_ancestor')
            need(source['seq']<t['intent_seq'],'intent_before_lawful_state');check_route(D.routes[pid][bid],pid,owner,bid,t,mem)
            fo=t['decide_frame_ordinal'];fr=D.fr[fo];po=fr['process_ordinal'];need(po not in decision_proc and po>40,'cold_restart_missing');decision_proc.add(po)
            stage=D.pr[po];eq(stage['frame_count'],1,'late_tape_not_allowed')
            ss,cmd,hm,am=decision(mem,task);eq(commands[bid],cmd,'effective_independent_private_prediction')
            eq((t['proposal_status'],t['proposal_uL'],t['H_mask'],t['action_mask']),(ss,cmd,hm,am),'specific_semantic_answer')
            inp=pack_in(4,3,bits=D.curr[pid,owner]['signal'],mem=mem,task=task);outp=pack_out(4,mem,cmd,ss,hm,am)
            wire(D,fo,inp,outp);prefix=inp[:64]
            if task in prefix_by_goal:eq(prefix,prefix_by_goal[task],'unequal_legal_current_prefix')
            prefix_by_goal[task]=prefix
            if inp in all_sem:eq(outp,all_sem[inp],'same_information_different_answer')
            all_sem[inp]=outp
            tape=[]
            for rr in (1,2):
                p0=D.probe[pid,owner,rr];a,b=D.wire[p0['update_frame_ordinal']]
                words=struct.unpack('>16i',a[:64]);d=words[4];bs=list(words[9:12])
                if mode=='FORGET_ALL' or (mode=='FORGET_UP' and d>0) or (mode=='FORGET_DOWN' and d<0):continue
                tape.append((d,bs))
            replay=b'\0\0'
            for d,bs in tape:replay=update(replay,d,bs)
            eq(replay,mem,'authorized_tape_compares_but_was_not_online_input')
            latest=update(b'\0\0',*tape[-1]) if tape else b'\0\0'
            last_valid=latest_valid_observation(tape,mode)
            if mode=='KEEP' and len(tape)==2 and tape[0][1][2]==1 and tape[1][1]==[0,0,0]:D.lastvalid_core_people.add((pid,owner))
            grp=('core_J' if task=='SPAN' else 'core_D') if mode=='KEEP' else (('forced_J' if task=='SPAN' else 'forced_D') if mode=='FORCE' else ('L4' if mode in ('FORGET_UP','FORGET_DOWN') else {'RESTART':'L1','DISPLAY':'L2','FORGET_ALL':'L3'}[mode]))
            forced=mode=='FORCE';true_unique=(hm.bit_count()==1);unique=ss==1
            vals={'branches':1,'physical_hits':int(hit),'autonomous_hits':int(hit and not forced),'justified_unique_H':int(true_unique and not forced),'justified_unique_action':int(unique and not forced),'legitimate_abstentions':int(ss==2 and not forced),'shadow_only':int(forced)}
            for k,v in vals.items():D.gr[grp][k]+=v;D.total[k]+=v
            geomname=st[pid][0];bucket=geomname+':'+str(owner)
            D.results.append({'branch':bid,'parent':pid,'owner':owner,'geometry':geomname,'stratum':grp,'goal':task,'H_support_size':hm.bit_count(),'action_support_size':am.bit_count(),'real_value_um':real_value,**vals})
            if not forced:
                for label,vv in [('latest_delivered',latest),('latest_valid_observation',last_valid)]:
                    sr,qq,_,_=decision(vv,task);bucket=D.lastvalid_strata[grp+':'+label];bucket['positions']+=1;bucket['justified_unique_action']+=int(sr==1);bucket['support_abstain']+=int(sr==2);bucket['analytic_target_hits_not_native_extra_runs']+=int(qq==dose(truth,task))
                for name,v in [('two_ternary_online',mem),('authorized_tape',replay),('analytical_support',mem),('current_only',b'\0\0'),('latest_delivered',latest),('latest_valid_observation',last_valid),('fixed_small',b'\0\0'),('uniform_random',b'\0\0')]:
                    add_base(D.bases,name,v,task,truth,cmd,random_=name=='uniform_random',fixed=name=='fixed_small')
                result_seen.add(bid)
    eq(online_proc,set(range(1,41)),'online_process_denominator');eq(decision_proc,set(range(41,177)),'fresh_terminal_process_denominator');eq(set(D.expected_frames),set(range(1,377)),'unconsumed_original_wire')
    for g,x in {'core_D':(64,32,32),'core_J':(32,8,24),'L1':(8,4,4),'L2':(8,4,4),'L3':(8,0,8),'L4':(8,2,6),'forced_D':(4,0,0),'forced_J':(4,2,0)}.items():
        a=D.gr[g];eq((a['branches'],a['physical_hits'],a['legitimate_abstentions']),x,'cross_stratum_denominator')
    eq((len(D.results),len(result_seen),D.total['autonomous_hits'],D.total['physical_hits'],D.total['legitimate_abstentions']),(136,128,50,52,78),'joint_scientific_denominator')

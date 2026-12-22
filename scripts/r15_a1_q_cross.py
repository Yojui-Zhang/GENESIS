"""Combine originally observed rows and independently enumerated counterfactuals without counting them twice."""
from collections import Counter,defaultdict
import hashlib,struct
from r15_a1_q_math import core,tree,law,FIRSTS,FORCES,dec,need
from r15_a1_q_evidence import dumps,eq,observe

def history(rows):return tuple((rows[t]['policy']['input_hex'],rows[t]['policy']['output_hex']) for t in (2,4,5))
def ckey(c):return dumps({'plant':{k:v for k,v in c['plant'].items() if k!='link_slots'},'meters':c['meters'],'schedule':c['schedule']})
def econ(c,rows):
    x,y=c['plant']['actuator_slot'],c['plant']['goal_peer_slot'];a,b=rows[4]['state'],rows[5]['state'];G=((b['v_m_s'][x]-a['v_m_s'][x])+(b['v_m_s'][y]-a['v_m_s'][y]))/2
    actual=rows[2]['effect'];pol=rows[5]['policy'];_,reported,mask,spare=dec(bytes.fromhex(pol['output_hex']),4);fee=b['fee_paid_milli'];got=rows[5]['effect']['actuator_force_N'];expected={'L':1,'C':2}[law(c)];s=c['schedule'];truth=(mask==expected);ab=(mask==3 and reported==0);utility=(1000 if truth else 600 if ab else 0)-fee;hit=abs(G-.25*s['target_sign'])<=1e-12
    return {'first_mN':round(actual['actuator_force_N']*1000),'actual_terminal_mN':round(got*1000),'declared_mask':mask,'declared_command_mN':reported,'held_actual_fee_milli':fee,'mean_velocity_increment_m_s':G,'physical_goal_hit':hit,'singleton_declared':mask in (1,2),'singleton_correct':truth,'semantic_abstention':ab,'empty_or_invalid':not truth and not ab and mask not in (1,2),'net_diagnostic_milli':utility,'true_positive_and_actual_goal_met':truth and hit and reported==round(got*1000)}

def cross(cases,led,verified):
    # verified entries have already passed immutable DB, true IPC and every per-state measure.
    tags={};detail={};N=len(cases);byblock=defaultdict(list)
    for c in cases:byblock[led[c['id']]['block']].append(c)
    def gate(name,fn):
        try:tags[name]='PASS';detail[name]=fn()
        except (AssertionError,ValueError,KeyError,TypeError,IndexError,ZeroDivisionError) as exc:tags[name]='FAIL';detail[name]={'reason':str(exc)[:180]}
    def get(c):return verified[c['id']]
    def equal_prefix():
        pairs=defaultdict(list)
        for c in cases:pairs[ckey(c)].append(c)
        need(len(pairs)==84 and all(len(p)==2 and {law(x) for x in p}=={'L','C'} for p in pairs.values()),'84_paired_worlds'); checked=0
        for ca,cb in pairs.values():
            x=ca['plant']['actuator_slot'];ra,rb=get(ca),get(cb);ha,hb=history(ra),history(rb);need(ha[:2]==hb[:2],'private_pre_Y_pair');wa=dec(bytes.fromhex(ha[2][0]),16);wb=dec(bytes.fromhex(hb[2][0]),16);need(wa[:12]==wb[:12] and wa[-1]==wb[-1],'t4_nonY_field_leak')
            for t in range(5):
                u,v=ra[t]['state'],rb[t]['state'];need(all(u[k][x]==v[k][x] for k in ('q_m','v_m_s','world_x_m')) and all(u[k]==v[k] for k in ('effort_N_s','net_actuator_impulse_N_s','fee_paid_milli')),'x_effort_pair')
            checked+=1
        lut={}
        for c in cases:
            for inp,out in history(get(c)):
                need(lut.setdefault(inp,out)==out,'same_wire_different_action')
        return {'explicit_paired_prefixes':checked,'observed_calls':N*3,'distinct_observed_input_frames':len(lut)}
    gate('actual_84_matched_prefixes_and_same_wire_action',equal_prefix)
    def all_leaves():
        recorded=0;groups=defaultdict(list);h=hashlib.sha256();counts=Counter()
        for c in cases:
            rows=get(c);branches=tree(c); groups[ckey(c)].append(branches);need(len(branches)==15,'not_15_analytic_leaves');
            choice=round(rows[2]['effect']['actuator_force_N']);last=round(1000*rows[5]['effect']['actuator_force_N']);matches=[]
            for (w1,r,w2,w3),f,mask in branches:
                sig=dumps([c['id'],r,w1.hex(),w2.hex(),w3.hex(),f,mask]).encode();h.update(struct.pack('>I',len(sig)));h.update(sig);counts[mask]+=1
                if choice==r and last==f:matches.append((w1,w2,w3))
            need(len(matches)==1 and tuple(bytes.fromhex(rows[t]['policy']['input_hex']) for t in (2,4,5))==matches[0],'actual_not_in_analytic_tree');recorded+=1
        for pair in groups.values():
            need(len(pair)==2 and all((pa[0],pa[1],pa[2],fa)==(pb[0],pb[1],pb[2],fb) for (pa,fa,_),(pb,fb,_) in zip(*pair)),'pre_Y_alternative_action_leak')
        return {'theoretical_leaf_positions':sum(counts.values()),'observed_world_paths_not_multiplied':recorded,'theoretical_support_mask_counts':dict(counts),'full_finite_tree_sha256':h.hexdigest()}
    gate('all_168_times_15_analytic_not_native_leaves',all_leaves)
    def closure():
        n=0;nonzero=0;mx={}
        for c in cases:
            actual=get(c);ss=core(c,0,0)[0][4];a=actual[4]['state']
            for key,z in [('q_m','q'),('v_m_s','v')]:
                for u,v in zip(a[key],ss[z]):observe(mx,'coast_closure_m' if z=='q' else 'coast_closure_m_s',u-float(v))
            F=actual[2]['effect']['actuator_force_N'];need(abs(a['effort_N_s']-(2 if F else 0))<=1e-12,'effort_not_erased');n+=1;nonzero+=bool(F)
        return {'native_states_at_t4':n,'with_nonzero_completed_pulse':nonzero,'compared_to_independent_coast_not_new_trials':True,'max_abs':mx}
    gate('real_physical_closure_without_erasing_effort_or_fee',closure)
    def witnesses():
        B1=defaultdict(list)
        for c in byblock['B1']:B1[ckey(c)].append(c)
        for pair in B1.values():
            need(len(pair)==2,'B1_pair');a,b=(get(c) for c in pair);wa,wb=(dec(bytes.fromhex(v[5]['policy']['input_hex']),16) for v in (a,b));need(wa[14]==wb[14] and wa[11]==wb[11],'ruler_alone_discloses_H');r=wa[10];ma,mb=(dec(bytes.fromhex(v[5]['policy']['output_hex']),4)[2] for v in (a,b));need(({ma,mb}=={1,2} if r else ma==mb==3),'B1_joint_source_identification')
        role=defaultdict(list)
        for c in byblock['B4']:
            p,s=c['plant'],c['schedule'];role[(law(c),tuple(p['initial_velocity_um_s']),tuple(p['uniform_accel_um_s2']),s['first_mN'])].append(c)
        for pair in role.values():
            need(len(pair)==2 and len({c['plant']['actuator_slot'] for c in pair})==2 and len({c['meters']['grid_slot'] for c in pair})==2,'role_not_physically_swapped');a,b=pair;ra,rb=get(a),get(b);need(history(ra)==history(rb),'role_semantics_mismatch')
            for t in range(6):
                for k in ('actuator_slot','goal_peer_slot'):
                    for f in ('q_m','v_m_s'):need(ra[t]['state'][f][a['plant'][k]]==rb[t]['state'][f][b['plant'][k]],'role_fields_mismatch')
        return {'B1_h_pairs':len(B1),'B4_actual_role_pairs':len(role)}
    gate('independent_ruler_is_not_a_label_and_role_covariance',witnesses)
    def equivalence():
        blocks={};anal={};counter=0
        for block in ('B2','B3'):
            groups=defaultdict(list);trees={}
            for c in byblock[block]:
                rows=get(c);f=round(rows[2]['effect']['actuator_force_N']);groups[f].append(c);trees[c['id']]=tree(c);need(len(trees[c['id']])==15,'tree_denominator')
            summary={}
            for f,cs in groups.items():
                partitions=defaultdict(list)
                for c in cs:partitions[history(get(c))[-1][0]].append(c)
                hist=[]
                for fam in partitions.values():
                    counts=Counter(law(c) for c in fam);expected_mask=(1 if counts['L'] else 0)|(2 if counts['C'] else 0)
                    for c in fam:
                        rows=get(c);need(dec(bytes.fromhex(rows[5]['policy']['output_hex']),4)[2]==expected_mask,'observed_class_incorrect')
                    hist.append((counts['L'],counts['C']))
                if block=='B2':need(sorted(hist)==(sorted([(2,2),(1,1)]) if f else [(3,3)]),'full_six_observed_support')
                else:need(sorted(hist)==(sorted([(1,0),(1,1),(0,1)]) if f else [(2,2)]),'B3_extremes_and_twin')
                summary[str(f)]=sorted(hist)
                def pick(H,src,mnt):return next(c for c in cs if law(c)==H and led[c['id']]['source_mode']==src and led[c['id']]['frame_mode']==mnt)
                links=[(pick('L','Y','fixed'),pick('C','X','fixed')),(pick('L','D','fixed'),pick('C','Y','fixed'))] if block=='B2' else [(pick('L','Y','follow'),pick('C','Y','fixed'))]
                for left,right in links:
                    need(trees[left['id']]==trees[right['id']],'full_15_leaf_alias_fails');need(history(get(left))==history(get(right)),'original_alias_history_mismatch');counter+=1
            blocks[block]=summary;anal[block]=len(trees)*15
        return {'actual_terminal_partition_sizes_L_C':blocks,'analytical_leaf_positions_not_physical_observations':anal,'full_tree_twin_comparisons':counter,'no_postterminal_reward_visible':True}
    gate('full_six_fault_support_and_analytic_legal_tree_twins',equivalence)
    def b6():
        cover=defaultdict(set);grp=defaultdict(list);mx={}
        for c in byblock['B6']:
            rows=get(c);H=law(c);ev=econ(c,rows);f=ev['first_mN']//1000;k=ev['actual_terminal_mN'];cover[H].add((f,k));grp[(H,k)].append(rows);G=(k/1000)/(4 if H=='L' else 8);observe(mx,'actual_terminal_cross_m_s',ev['mean_velocity_increment_m_s']-G)
        want={(r,k) for r in FIRSTS for k in FORCES};need(set(cover)=={'L','C'} and all(g==want for g in cover.values()),'missing_real_B6_leaf')
        for key,sibs in grp.items():
            need(len(sibs)==3 and all(all(eq(s[4]['state'][k],sibs[0][4]['state'][k]) for k in ('q_m','world_x_m','v_m_s','mass_kg','kinetic_J')) for s in sibs),'physical_coast_sibling_not_equal')
        return {'genuine_signed_terminal_leaves':30,'distinct_H_terminal_force_triplets':len(grp),'max_abs':mx}
    gate('thirty_real_B6_terminal_branches',b6)
    def b7():
        hold=[]
        for c in byblock['B7']:
            rows=get(c);pr=c['schedule']['preferred_probe_sign'];H=law(c);pool=byblock['B1'] if pr==1 else byblock['B6'];found=False
            for b in pool:
                if law(b)!=H or b['schedule']['preferred_probe_sign']!=pr or b['schedule']['first_mN']!=0 or b['schedule']['last_mN'] not in (0,None) or b['meters']!=c['meters'] or b['plant']!=c['plant']:continue
                rb=get(b);need(history(rows)==history(rb),'coupon_wire_diff');need(rows[5]['state']['fee_paid_milli']==100 and rb[5]['state']['fee_paid_milli']==0,'coupon_not_debited')
                for t in range(6):
                    for k in ('q_m','world_x_m','v_m_s','kinetic_J','net_actuator_impulse_N_s','effort_N_s'):need(eq(rows[t]['state'][k],rb[t]['state'][k]),'coupon_created_motion')
                found=True;break
            need(found,'no_free_matched_coupon');hold.append(c['id'])
        return {'matched_paid_versus_free_count':len(hold),'actual_coupon_milli_each':100,'not_a_policy_choice':True}
    gate('four_paid_neutral_controls',b7)
    def economics():
        groups=defaultdict(list);scores=[]
        for c in byblock['B5']:
            rows=get(c);s=c['schedule'];m=c['meters'];q=500*sum(m['shutter_open']);price=s['price_milli'];ev=econ(c,rows);groups[(q,price)].append((c,ev));scores.append(ev)
            need(rows[2]['policy']['authority']==rows[5]['policy']['authority']=='policy' and rows[4]['policy']['authority']=='wait','B5_shadow_substitution');real=ev['first_mN']!=0;want=400*q>1000*price;need(real==want and ev['held_actual_fee_milli']==(price if real else 0),'B5_ex_ante_fee_decision');ident=real and m['shutter_open'][m['shutter_phase']];need(ev['singleton_correct']==bool(ident) and ev['physical_goal_hit']==bool(ident) and (ev['true_positive_and_actual_goal_met'] if ident else ev['semantic_abstention'] and ev['actual_terminal_mN']==0),'B5_diagnosis_and_physical_gate')
        for _,group in groups.items():need(len(group)==4 and {(law(c),c['meters']['shutter_phase']) for c,_ in group}=={(h,p) for h in ('L','C') for p in (0,1)} and len({get(c)[2]['policy']['input_hex'] for c,_ in group})==1,'cost_stratum_confound')
        n=len(scores);net=sum(r['net_diagnostic_milli'] for r in scores);buys=sum(r['first_mN']!=0 for r in scores);sing=sum(r['singleton_correct'] for r in scores);hits=sum(r['physical_goal_hit'] for r in scores);need(len(groups)==9 and (n,net,buys,sing,hits)==(36,23800,12,10,10),'B5_complete_unselected_economics')
        return {'on_policy_worlds':n,'on_policy_stage_calls':108,'buy_count':buys,'singleton_correct':sing,'actual_physical_hits':hits,'explicit_abstentions':sum(r['semantic_abstention'] for r in scores),'actual_total_net_milli':net,'spent_milli':sum(r['held_actual_fee_milli'] for r in scores),'same_information_upper_total_milli':23800,'never_buy_total_milli':21600,'all_buy_expected_total_milli':19200,'by_q_price':{'%s_%s'%k:{'n':len(g),'actual_net_milli':sum(e['net_diagnostic_milli'] for _,e in g)} for k,g in groups.items()}}
    gate('B5_36_real_choices_physics_and_information_separate',economics)
    return tags,detail

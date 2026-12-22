"""Only validates authority receipts. There is no capability to issue or replay an action from this tool."""
from r15_a2_q_common import *
REASONS={'OTHER_ACTOR':'BAD_OWNER','OTHER_WORLD':'BAD_WORLD','SIBLING':'BAD_ANCESTOR','EARLY':'NOT_AVAILABLE','OLD_GENERATION':'BAD_GENERATION','OTHER_PORT':'BAD_BINDING','MISPAIR':'BAD_ACTION_RECEIPT','CONFLICT':'DUPLICATE_CONFLICT'}
def heading(r):return {k:r[k] for k in ('revision','world_sha256','event_sha256')}
def immutable_heads(D,pid,r):
    before,after=r['before'],r['after'];eq(before,after,'administrative_operation_mutated_authority')
    keys(before,'base_head active_branch_head accepted_request_count fees_milli owner_bank_sha256'.split(),'incomplete_double_subject_witness')
    state=D.pinst[pid]
    for field in ('base_head','active_branch_head'):
        v=before[field]
        if v is None:need(field=='active_branch_head','missing_root_ref');continue
        x=state[v['revision']];eq(v,heading(x),'invented_head_ref')
        if field=='base_head':eq(x['branch_id'],None,'base_ref_is_not_base')
    ct=before['accepted_request_count'];integer(ct,'ack_count');need(0<ct<=len(state),'ack_count_not_physical')
    seq=r['seq'];real=[x for x in state.values() if x['effect'] is None or x['effect']['seq']<seq];eq(ct,len(real),'request_count_vs_real_events')
    h=[x for x in real if x['branch_id'] is None][-1];eq(before['base_head'],heading(h),'not_actual_current_root')
    eq(before['fees_milli'],h['state']['fees_milli'],'current_root_fees')
    for o,d in enumerate(before['owner_bank_sha256']):
        ims=[m for m in D.banks[pid].values() if m['owner']==o and m['seq']<seq]
        allowed={m['bank_sha256'] for m in ims}
        if not allowed:need(d is None or d=='' or d=='0'*64,'unborn_bank_state')
        else:need(d in allowed,'foreign_bank_witness')
    eq(len(before['owner_bank_sha256']),2,'dual_bank_witness')
def ref_photons(D,t):
    p=t['world'];ow=t['owner'];rr=t['source_revision']
    if rr in (2,4,6,8):
        r=next(x for x in D.by['probes'][p] if x['peak_revision']==rr)
        eq((r['owner'],r['body'],r['port'],r['signal'],r['request_id'],r['acquired_tick'],r['available_tick']),(ow,t['body'],t['port'],t['signal'],t['request_id'],t['acquired_tick'],t['available_tick']),'presented_ticket_not_actual_peak')
    elif rr==9:
        r=D.curr[p,ow];eq((r['body'],r['port'],r['signal']),(t['body'],t['port'],t['signal']),'presented_ticket_not_actual_current')
    else:raise Hold('presented_measurement_not_an_original')
def proof(D,pid,p,r,expected,reverse):
    op=r['op'];src=r['source_ref'];state=D.pinst[pid];revid={v['request_id']:v for v in state.values()}
    if op in ('READ','OFF'):
        at=expected['at_step']+1;ref=state[at];eq(src,{'at_revision':at,'world_sha256':ref['world_sha256'],'event_sha256':ref['event_sha256']},'display_original')
        eq(r['returned_ref'],None,'presentation_is_not_authority')
        if op=='OFF':eq(r['presentation'],None,'off_must_have_no_projection');return
        pp=r['presentation'];view=expected['view'];sg=1 if view=='front' else -1;eq((pp['at_revision'],pp['view']),(at,view),'registered_presentation')
        z=ref['state'];need(z['q_uL']!=0,'zero_view_control')
        for i,k in enumerate(('main_h_um','counter_h_um')):D.meter.test('independent_readonly_view_um',pp['projected_um'][i],sg*z[k],10)
        eq(len(pp['projected_um']),2,'projection_dimensions');return
    eq(r['presentation'],None,'no_admin_projection')
    if op in ('SAME_REPLAY','CONFLICT'):
        rev=state[src['revision']];eq(src['request_id'],rev['request_id'],'replay_original_request');eq(src['event_sha256'],rev['event_sha256'],'replay_previous_event')
        eq(rev['revision'],2,'original_first_peak')
        a=bytes.fromhex(src['original_payload_hex']);b=bytes.fromhex(src['presented_payload_hex']);need(a,'empty_original_request')
        eq((a,rev['revision']),D.requests[pid][rev['request_id']],'request_control_not_bound_to_raw_sqlite');original=unjson(a);need(type(original) is dict,'original_request_format')
        if op=='CONFLICT':
            need(a!=b and not same(original,unjson(b)),'different_bytes_but_same_request');eq(r['returned_ref'],None,'conflict_returns_nothing')
        else:eq(b,a,'not_byte_identical_replay');eq(r['returned_ref'],{'request_id':rev['request_id'],**heading(rev)},'replay_original_response')
        return
    eq(r['returned_ref'],None,'denial_leaked_receipt')
    a,b=src['presented'],src['expected'];now=integer(src['now_tick'],'actual_read_time')
    f='kind world owner body port branch_id generation request_id source_revision acquired_tick available_tick signal'.split()
    for t in (a,b):keys(t,f,'incomplete_original_authority')
    # The expected route always belongs to the real subject and real world.
    own=r['target_actor'];eq((b['world'],b['owner'],b['body'],b['port']),(pid,own,p['actors'][own]['body'],p['actors'][own]['port']),'wrong_expected_route')
    if op=='OTHER_ACTOR':
        need(a['world']==pid and a['owner']==r['source_actor']!=own,'not_other_subject');ref_photons(D,a)
    elif op=='OTHER_WORLD':
        real=reverse[(reverse.index(pid)+1)%len(reverse)]
        eq((a['world'],a['owner']),(real,own),'not_actual_other_world');ref_photons(D,a)
    elif op=='SIBLING':
        rb={x['mode']:x for x in p['branches'] if x['actor']==own and x['mode'] in ('RESTART','DISPLAY')}
        eq((a['world'],a['owner'],a['generation'],a['branch_id'],b['branch_id']),(pid,own,b['generation'],rb['RESTART']['id'],rb['DISPLAY']['id']),'wrong_ancestor_witness')
        for ticket in (a,b):
            route=D.routes[pid][ticket['branch_id']];eq(tuple(ticket[k] for k in f),tuple(route[k] for k in f),'real_sibling_credential_not_reconstructed')
    elif op=='EARLY':
        eq((a['world'],a['owner']),(pid,own),'wrong_early_recipient');ref_photons(D,a);eq(a['source_revision'],2,'wrong_first_peak')
        need(a['acquired_tick']<=now<a['available_tick'],'late_demo_labeled_early');need(state[2]['effect']['seq']<r['seq']<state[3]['effect']['seq'],'not_between_real_out_and_return')
    elif op=='OLD_GENERATION':
        bs=[x for x in p['branches'] if x['mode']=='FORGET_ALL' and x['actor']==own];eq(len(bs),1,'wrong_erase_scope')
        eq((a['world'],a['owner'],a['generation'],b['generation'],b['branch_id']),(pid,own,0,1,bs[0]['id']),'not_real_old_epoch')
        eq(a['request_id'],D.sealrows[pid,own]['memory_id'],'previous_seal_does_not_exist');mr=[x for x in D.banks[pid].values() if x['branch_id']==bs[0]['id']];need(len(mr)==1 and mr[0]['seq']<r['seq'],'old_generation_not_yet_revoked')
    elif op=='OTHER_PORT':
        eq(tuple(a[k] for k in f if k!='port'),tuple(b[k] for k in f if k!='port'),'more_than_one_binding_replaced');eq((a['world'],a['owner']),(pid,own),'not_same_subject_for_port');need(a['port']==p['actors'][1-own]['port'] and a['port']!=b['port'],'not_other_port')
    elif op=='MISPAIR':
        ref_photons(D,a);ref_photons(D,b);need(a['world']==b['world'] and a['owner']==b['owner'] and a['source_revision']!=b['source_revision'],'not_different_actual_measurements')
        if r['selector']=='MID_CURRENT':eq(a['source_revision'],9,'wrong_mid_current_source')
        else:
            xa=state[a['source_revision']]['state']['q_uL'];xb=state[b['source_revision']]['state']['q_uL'];need(xa*xb<0,'not_opposite_probe')
    else:raise Hold('unknown_admission_control')
def rights(D):
    D.right=collections.Counter();reverse=[p for p,r in D.parents.items() if r['admin']]
    eq(len(reverse),4,'engineering_world_count')
    for pid,p in D.parents.items():
        rs=D.by['admin'].get(pid,[]);byid=index(rs,'id')
        aa=p['admin'];views=p['views'];eq(len(rs),len(aa)+len(views),'original_control_coverage')
        expected={r['id']:r for r in aa};actual_views=[]
        for r in rs:
            immutable_heads(D,pid,r);op=r['op']
            if op in ('READ','OFF'):actual_views.append(r);continue
            exp=expected[r['id']];eq(tuple(r[k] for k in ('op','target_actor','source_actor','selector')),tuple(exp[k] for k in ('op','target_actor','source_actor','selector')),'authorized_control_case')
            eq((r['status'],r['reason']),('REPLAY',None) if op=='SAME_REPLAY' else ('REJECT',REASONS[op]),'wrong_original_disposition')
            proof(D,pid,p,r,exp,reverse);D.right[r['status']]+=1
        for r,x in zip(sorted(actual_views,key=lambda v:v['seq']),views):
            eq((r['op'],r['status'],r['reason']),(x['op'],x['op'],None),'view_status_or_sequence');proof(D,pid,p,r,x,reverse);D.right[r['status']]+=1
        eq(len(actual_views),len(views),'actual_view_denominator')
    eq(D.right,collections.Counter({'REJECT':32,'REPLAY':4,'OFF':4,'READ':8}),'admin_denominators')

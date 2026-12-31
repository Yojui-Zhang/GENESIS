"""Independent actual engineering-control checks; no native/driver import or execution."""
def audit_controls(records,controls,resolve,ck):
    expected={'PARTIAL','UNKNOWN_TOKEN','INCOMPLETE','CONTRADICTION','STALE','CAP','UNSUPPORTED'}
    ck('exact seven isolated engineering controls',set(controls)==expected)
    if set(controls)!=expected:return
    def ref(c,k):return resolve(c['refs'][k])
    def st(t):return t[2]['state']
    def kind(t,k):return [e for e in t[1] if e['kind']==k]
    def result(t,s,n):return t[2]['status']==s and t[2]['steps']==n
    def pred(t):
        x=kind(t,'prediction');ck('actual single independent proposal receipt',len(x)==1);return x[0] if x else {}
    def demo(t):
        x=kind(t,'demo_receipt');ck('actual one native demo receipt',len(x)==1);return x[0] if x else {}
    def no_work(t):return t[2]['steps']==0 and not any(x['kind'] in ('arrival_commit','observation_receipt','decision_commit','step_receipt','expiry_receipt') for x in t[1])
    def unchanged(before,rejected,after):return st(before)==st(rejected)==st(after) and result(rejected,'rejected',0) and no_work(rejected)
    def work(t,n):
        r=kind(t,'step_receipt');ck('exact actual work receipts and real expiry count',len(r)==len(kind(t,'decision_commit'))==len(kind(t,'observation_receipt'))==len(kind(t,'expiry_receipt'))==n and t[2]['steps']==n and all(x['op'] in ('STATUS','RECALL','EXPLAIN') for x in r));return r
    for name,c in controls.items():
        # Independently audit every actual control command, not just driver PASS.
        slot=0;valid_mask=0;prior=None;pid=None
        for send,events,res in records[name]:
            z=res['state'];native=[e for e in events if e['kind'] in ('arrival_commit','observation_receipt','decision_commit','step_receipt','expiry_receipt')]
            ck('control actual single owner PID and native event count',pid is None or res['pid']==pid);pid=res['pid'];ck('no unaccounted control native primitive',len(native)==5*res['steps'] and (not res['steps'] or send[0] in ('demo','demo_partial','work')))
            for i in range(res['steps']):
                a,o,d,r,x=native[i*5:i*5+5];slot+=1
                ck('actual control primitive decision/receipt/expiry chronology',[v['kind'] for v in (a,o,d,r,x)]==['arrival_commit','observation_receipt','decision_commit','step_receipt','expiry_receipt'] and all(v['owner']=='A' and v['context']=='C01-CTL-'+name and v['slot']==slot and v['part']==i+1 for v in (a,o,d,r,x)) and a['event_id']==o['event_id']==r['work_id']==slot and a['phrase']==o['phrase']==r['phrase'] and a['op']==o['op']==r['op'] and r['accepted'] and r['action']==d['action']=='WORK' and d['view']['work']['id']==slot and o['op'] in ('STATUS','RECALL','EXPLAIN') and o['known'] and x['expired']==[])
                f=r['functional'];ck('real control passive receipt no external authority or false validity',f['operation']==r['op'] and f['status'] in ('accepted','unknown') and r['valid_work']==(f['status']=='accepted') and f['cost']==0 and not f['confirmed'] and not f['source_id'] and not f['handle'] and not r['learning']['question_id'] and o['native']['budget_before']==o['native']['budget_after']==0)
                ck('control actual primitive from previous exact own admitted binding',prior is not None and any(b['index']==a['binding_index']==r['binding_index'] and b['phrase']==r['phrase'] and b['op']==r['op'] for b in prior['bindings']))
                if r['valid_work']:valid_mask|=1<<(slot-1)
            q=z['resource'];ck('actual all control snapshots capped no resource/effect/foreign state',z['owner']=='A' and z['context']=='C01-CTL-'+name and z['slot']==z['arrivals']==slot<=24 and z['memory_clock']==slot and z['known_mask']==z['attempted_mask']==(1<<slot)-1 and z['valid_mask']==valid_mask and z['expired_mask']==z['queue_count']==0 and q['total_granted']==q['spent']==q['remaining']==q['serial']==q['observation']==z['activity_operations']==z['experience_count']==z['belief_count']==z['sequence']==z['evidence_order']==0 and not q['pending_id'] and not z['native_pending_effect'] and not z['goal_active'] and z['total_own_bytes']==z['own_bytes']+z['additional_private_bytes']<=32768 and z['additional_private_bytes']<=2048 and z['management_bytes']<=8192 and z['shared_bytes']<=2048)
            if res['status']=='rejected':ck('all actual control refusals retain complete prior state',prior==z and res['steps']==0)
            prior=z
        ck('control expected actual native attempt denominator',slot=={'PARTIAL':2,'UNKNOWN_TOKEN':6,'INCOMPLETE':1,'CONTRADICTION':4,'STALE':6,'CAP':23,'UNSUPPORTED':0}[name])
        ck('control lives only in isolated actual scope',c['case_id']==name and c['scope']=='control' and name in records)
        setup=[resolve(x) for x in c['refs']['setup']];ck('actually empty independent control created and native teach/resume only',setup[0][0][0]=='create' and all(x[2]['status']=='accepted' and x[2]['steps']==0 for x in setup))
        exit=resolve(c['exit_ref']);ck('actual separate control exit',exit[0]==['exit'] and result(exit,'accepted',0))
        ck('driver declared control positive but independent control required',c['status']=='PASS')
    c=controls['PARTIAL'];p=ref(c,'prior_ref');d=ref(c,'demo_ref');u=ref(c,'uncertain_ref');k=ref(c,'consensus_ref');pp=pred(p);up=pred(u);kp=pred(k);dw=work(d,2);dr=demo(d)
    ck('genuine prior ambiguity and one-demo partial ambiguity, agreement separate',pp.get('status')=='UNKNOWN' and pp.get('candidates')==12 and up.get('status')=='UNKNOWN' and up.get('candidates')==2 and kp.get('status')=='KNOWN' and kp.get('candidates')==2 and kp.get('sequence')==list(reversed([x['op'] for x in dw])) and bool(kp.get('proposal_id')) and pp.get('sequence') is None and pp.get('proposal_id') is None and up.get('sequence') is None and up.get('proposal_id') is None and no_work(p) and no_work(u) and no_work(k) and dr.get('admitted') is True)
    c=controls['UNKNOWN_TOKEN'];b=ref(c,'before_ref');r=ref(c,'rejected_ref');a=ref(c,'after_ref');ck('unknown token refused without any native/source/demonstration mutation',unchanged(b,r,a) and c['unknown_token'] in r[0] and pred(r).get('status')=='REJECTED' and pred(r).get('sequence') is None and pred(r).get('proposal_id') is None)
    c=controls['INCOMPLETE'];b=ref(c,'before_ref');r=ref(c,'partial_ref');a=ref(c,'after_ref');work(r,1);rd=demo(r);bp=pred(b);ap=pred(a);ck('actual partial one-step demo yields no valid learned model',r[0][0]=='demo_partial' and rd.get('complete') is False and rd.get('admitted') is False and rd.get('demonstrations')==0 and st(a)['demonstration_count']==0 and bp.get('proposal_id') is None and ap.get('proposal_id') is None and bp.get('status')==ap.get('status')=='UNKNOWN' and bp.get('candidates')==ap.get('candidates')==12 and no_work(b) and no_work(a))
    c=controls['CONTRADICTION'];f=ref(c,'first_demo_ref');r=ref(c,'contradictory_demo_ref');q=ref(c,'prediction_ref');fw=work(f,2);rw=work(r,2);fd=demo(f);rd=demo(r);p=pred(q);ck('actual opposite valid complete same-pair demonstrations cause sticky contradiction, no guess',f[0][1:3]==r[0][1:3] and [x['op'] for x in fw]==list(reversed([x['op'] for x in rw])) and len({x['op'] for x in fw})==2 and fd.get('admitted') is True and rd.get('admitted') is True and p.get('status')=='CONTRADICTION' and p.get('candidates')==0 and not p.get('proposal_id') and no_work(q))
    c=controls['STALE'];p=ref(c,'prediction_ref');corr=ref(c,'correction_ref');b=ref(c,'before_ref');r=ref(c,'rejected_ref');a=ref(c,'after_ref');pp=pred(p);ck('actual current-binding change after definite proposal invalidates old execution',pp.get('status')=='KNOWN' and bool(pp.get('proposal_id')) and corr[0][0]=='correct' and result(corr,'accepted',0) and corr[0][2]==c['new_op']!=c['old_op'] and r[0]==['confirm',pp.get('proposal_id')] and unchanged(b,r,a))
    c=controls['CAP'];p=ref(c,'prediction_ref');b=ref(c,'before_ref');r=ref(c,'rejected_ref');a=ref(c,'after_ref');pp=pred(p);w=[resolve(x) for x in c['refs']['work_refs']];ck('actual cap control prior composed proposal and 17 lawful single steps',pp.get('status')=='KNOWN' and len(w)==17 and all(x[0][0]=='work' and result(x,'accepted',1) for x in w));
    for q in w:work(q,1)
    ck('actual slot23 remaining one cannot partly dispatch two-op frozen proposal',st(b)['slot']==23 and r[0]==['confirm',pp.get('proposal_id')] and unchanged(b,r,a))
    c=controls['UNSUPPORTED'];b=ref(c,'before_ref');r=ref(c,'rejected_ref');a=ref(c,'after_ref');ck('unsupported VERIFY native mapping refused with exact original state',r[0][0]=='teach' and r[0][-1]=='VERIFY' and unchanged(b,r,a))

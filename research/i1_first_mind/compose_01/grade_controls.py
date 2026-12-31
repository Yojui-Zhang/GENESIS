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
        ck('control lives only in isolated actual scope',c['case_id']==name and c['scope']=='control' and name in records)
        setup=[resolve(x) for x in c['refs']['setup']];ck('actually empty independent control created and native teach/resume only',setup[0][0][0]=='create' and all(x[2]['status']=='accepted' and x[2]['steps']==0 for x in setup))
        exit=resolve(c['exit_ref']);ck('actual separate control exit',exit[0]==['exit'] and result(exit,'accepted',0))
        ck('driver declared control positive but independent control required',c['status']=='PASS')
    c=controls['PARTIAL'];p=ref(c,'prior_ref');d=ref(c,'demo_ref');u=ref(c,'uncertain_ref');k=ref(c,'consensus_ref');pp=pred(p);up=pred(u);kp=pred(k);work(d,2);dr=demo(d)
    ck('genuine prior ambiguity and one-demo partial ambiguity, agreement separate',pp.get('status')=='UNKNOWN' and pp.get('candidates')==12 and up.get('status')=='UNKNOWN' and up.get('candidates')==2 and kp.get('status')=='KNOWN' and kp.get('candidates')==2 and no_work(p) and no_work(u) and no_work(k) and dr.get('admitted') is True)
    c=controls['UNKNOWN_TOKEN'];b=ref(c,'before_ref');r=ref(c,'rejected_ref');a=ref(c,'after_ref');ck('unknown token refused without any native/source/demonstration mutation',unchanged(b,r,a) and c['unknown_token'] in r[0])
    c=controls['INCOMPLETE'];b=ref(c,'before_ref');r=ref(c,'partial_ref');a=ref(c,'after_ref');work(r,1);rd=demo(r);bp=pred(b);ap=pred(a);ck('actual partial one-step demo yields no valid learned model',r[0][0]=='demo_partial' and rd.get('admitted') is False and bp.get('status')==ap.get('status')=='UNKNOWN' and bp.get('candidates')==ap.get('candidates')==12 and no_work(b) and no_work(a))
    c=controls['CONTRADICTION'];f=ref(c,'first_demo_ref');r=ref(c,'contradictory_demo_ref');q=ref(c,'prediction_ref');fw=work(f,2);rw=work(r,2);fd=demo(f);rd=demo(r);p=pred(q);ck('actual opposite valid complete same-pair demonstrations cause sticky contradiction, no guess',f[0][1:3]==r[0][1:3] and [x['op'] for x in fw]==list(reversed([x['op'] for x in rw])) and len({x['op'] for x in fw})==2 and fd.get('admitted') is True and rd.get('admitted') is True and p.get('status')=='CONTRADICTION' and p.get('candidates')==0 and not p.get('proposal_id') and no_work(q))
    c=controls['STALE'];p=ref(c,'prediction_ref');corr=ref(c,'correction_ref');b=ref(c,'before_ref');r=ref(c,'rejected_ref');a=ref(c,'after_ref');pp=pred(p);ck('actual current-binding change after definite proposal invalidates old execution',pp.get('status')=='KNOWN' and bool(pp.get('proposal_id')) and corr[0][0]=='correct' and result(corr,'accepted',0) and corr[0][2]==c['new_op']!=c['old_op'] and r[0]==['confirm',pp.get('proposal_id')] and unchanged(b,r,a))
    c=controls['CAP'];p=ref(c,'prediction_ref');b=ref(c,'before_ref');r=ref(c,'rejected_ref');a=ref(c,'after_ref');pp=pred(p);w=[resolve(x) for x in c['refs']['work_refs']];ck('actual cap control prior composed proposal and 17 lawful single steps',pp.get('status')=='KNOWN' and len(w)==17 and all(x[0][0]=='work' and result(x,'accepted',1) for x in w));
    for q in w:work(q,1)
    ck('actual slot23 remaining one cannot partly dispatch two-op frozen proposal',st(b)['slot']==23 and r[0]==['confirm',pp.get('proposal_id')] and unchanged(b,r,a))
    c=controls['UNSUPPORTED'];b=ref(c,'before_ref');r=ref(c,'rejected_ref');a=ref(c,'after_ref');ck('unsupported VERIFY native mapping refused with exact original state',r[0][0]=='teach' and r[0][-1]=='VERIFY' and unchanged(b,r,a))

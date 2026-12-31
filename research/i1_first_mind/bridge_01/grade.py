#!/usr/bin/env python3
"""Independent finite bridge grading; only actual saved JSONL, no candidate import or execution."""
import json
import sys
from collections import Counter
from pathlib import Path

checks = 0


def ck(name, ok):
    global checks
    checks += 1
    if not ok:
        raise AssertionError(name)


def one(rows, kind, scope=None):
    hit = [r for r in rows if r['kind'] == kind and (scope is None or r.get('scope') == scope)]
    ck(f'{kind}/{scope}: one actual row', len(hit) == 1)
    return hit[0]


def logical(s):
    # Allocator capacity is separately bounded and reported. Never discard an
    # actual native logical field, outcome, resource, queue or counter.
    return {k: v for k, v in s.items() if k != 'management_bytes'}


def delta(before, after, **values):
    expected = dict(logical(before))
    expected.update(values)
    return logical(after) == expected


def audit_state(s):
    c = s['resource']; f = s['functions']; g = s['goal']
    a, k, v, e = (s[x] for x in ('attempted_mask', 'known_mask', 'valid_mask', 'expired_mask'))
    live = sum(1 << (w['id'] - 1) for w in s['queue'])
    ck('actual bounded owner and complete resource conservation', s['owner'] in ('A', 'B', 'test') and s['context'] == c['epoch'] and c['renewable'] and c['enabled'] and 0 <= c['spent'] == c['serial'] <= c['total_granted'] <= 4 and 0 <= c['remaining'] <= 1 and c['remaining'] + c['spent'] == c['total_granted'] and s['activity_operations'] == c['spent'])
    ck('actual chronological masks and queue partition', 0 <= s['slot'] <= 24 and 0 <= s['arrivals'] <= 48 and k < 1 << s['arrivals'] and a & ~k == 0 and v & ~a == 0 and e & ~k == 0 and a & e == 0 and live == k & ~(a | e) and len(s['queue']) <= 6 and len(s['recent']) == min(12, s['arrivals']) and len({w['id'] for w in s['queue']}) == len(s['queue']))
    ck('functional attempts and successes equal actual custody masks; teaching consumes slot not arrival', len(f) == 5 and sum(x['attempts'] for x in f) == a.bit_count() and sum(x['successes'] for x in f) == v.bit_count() and s['slot'] == a.bit_count() + c['spent'] and s['memory_clock'] == a.bit_count() and not f[3]['attempts'] and not f[4]['attempts'] and all(x['attempts'] == x['successes'] + x['unresolved'] + x['rejected'] for x in f))
    bk = {x['phrase']: x['op'] for x in s['bindings']}
    ck('exact lawful current binding and pending scope', len(bk) == len(s['bindings']) <= 12 and all(x['op'] in ('STATUS', 'RECALL', 'EXPLAIN') and x['uses'] == x['successes'] + x['unresolved'] for x in s['bindings']) and all(bk[w['phrase']] == w['op'] and w['due'] == w['arrived'] + 2 for w in s['queue']) and c['observation'] <= s['arrivals'] - k.bit_count() and len(c['needs']) <= 8 and bool(c['pending_id']) == bool(c['pending_phrase']))
    ck('own/resource bounds and no hidden source/effects', s['own_bytes'] <= 32768 and s['management_bytes'] <= 8192 and s['active'] == s['activity_enabled'] and s['memory_policy'] == 'K0' and not s['sequence'] and not s['evidence_order'] and not s['experiences'] and not s['belief'] and not s['pending_effect'] and not s['last_reason'] and g == {'scope': '', 'key': '', 'budget': 0, 'active': False, 'used': False} and len(s['summaries']) + s['autobio_dropped'] == s['autobio_serial'])


def events_in(rows, scope, kind):
    return [r for r in rows if r.get('scope') == scope and r['kind'] == kind]


SETUP_ORDER = [
    ('create','create'), ('teach_recall','teach_commit'), ('teach_recall','teach_receipt'),
    ('teach_explain','teach_commit'), ('teach_explain','teach_receipt'),
    ('resume','resume_commit'), ('resume','resume_receipt'),
]
WORK_EVENTS = ['arrival_commit','observation_receipt','decision_commit','step_receipt','expiry_receipt']
SETUP_ORDER += [('blank_recall', x) for x in WORK_EVENTS]
SETUP_ORDER += [('observe_status','arrival_commit'), ('observe_status','observation_receipt'),
                ('grant','grant_commit'), ('grant','grant_receipt'),
                ('paid_ask','decision_commit'),('paid_ask','step_receipt'),('paid_ask','expiry_receipt'),
                ('answer','response_commit'),('answer','response_receipt')]
SETUP_ORDER += [('future_status', x) for x in WORK_EVENTS]
SETUP_ORDER += [('observe_other','arrival_commit'),('observe_other','observation_receipt'),('closed_setup','state')]


def paid_setup(rows, scope, cfg):
    rs = events_in(rows, scope, 'setup_event' if scope == 'SETUP' else 'control_setup_event')
    ck(f'{scope}: exact one native setup sequence', [(r['stage'],r['event']) for r in rs] == SETUP_ORDER)
    d = {(r['stage'], r['event']): r for r in rs}
    get = lambda stage, event: d[(stage,event)]
    st = lambda stage, event: get(stage,event)['state']
    blank = st('create','create')
    ck('real blank fresh owner', not blank['active'] and blank['slot'] == blank['arrivals'] == 0 and not blank['bindings'] and not blank['summaries'] and not blank['resource']['total_granted'] and not blank['resource']['needs'])
    for stage, phrase, op in [('teach_recall',cfg['recall_phrase'],'RECALL'),('teach_explain',cfg['explain_phrase'],'EXPLAIN')]:
        pre, post = get(stage,'teach_commit'),get(stage,'teach_receipt')
        ck('explicit normal passive mapping only', pre['phrase'] == post['phrase'] == phrase and pre['op'] == post['op'] == op and post['status'] == 'accepted' and post['state']['bindings'][:-1] == pre['state']['bindings'] and post['state']['bindings'][-1]['phrase'] == phrase and post['state']['bindings'][-1]['op'] == op and pre['state']['slot'] == post['state']['slot'] == 0 and not post['state']['summaries'])
    ck('explicit resume no activity', st('resume','resume_receipt')['active'] and st('resume','resume_receipt')['slot'] == 0)
    for stage, expected_id, expected_slot, phrase, op, outcome in [('blank_recall',1,1,cfg['recall_phrase'],'RECALL','unknown'),('future_status',3,3,cfg['status_phrase'],'STATUS','accepted')]:
        ac, ob, dc, sr, ex = [get(stage, k) for k in WORK_EVENTS]
        o, v, r = ob['observation'], dc['view'], sr['receipt']
        ck(f'{scope}/{stage}: actual committed known work and real outcome', ac['arrival'] == o['id'] == v['work']['id'] == r['work_id'] == expected_id and ac['slot'] == o['slot'] == v['slot'] == expected_slot and ac['phrase'] == o['phrase'] == v['work']['phrase'] == r['phrase'] == phrase and o['known'] and o['op'] == v['work']['op'] == r['op'] == op and o['due'] == v['work']['due'] == expected_slot+2 and o['native']['action'] == 'EXECUTE_KNOWN' and v['work_legal'] and not v['teach_legal'] and r['accepted'] and r['action'] == 'WORK' and r['functional']['status'] == outcome and r['functional']['operation'] == op and not r['functional']['cost'] and not r['functional']['confirmed'] and not r['functional']['source_id'] and not r['learning']['question_id'] and ex['expired'] == [] and not ex['state']['queue'])
        ck('known work actual chronology', ob['state']['arrivals'] == ac['state']['arrivals']+1 and ob['state']['slot'] == ac['state']['slot'] and dc['state'] == ob['state'] and sr['state']['slot'] == dc['state']['slot']+1 and logical(ex['state']) == logical(sr['state']))
    early = st('blank_recall','expiry_receipt')
    ck('genuine prelearning unknown not valid work', early['valid_mask'] == 0 and early['attempted_mask'] == 1 and early['summaries'] == [] and early['functions'][1]['unresolved'] == 1)
    for stage, expected_id, expected_slot, phrase in [('observe_status',2,2,cfg['status_phrase']),('observe_other',4,4,cfg['other_phrase'])]:
        ac, ob = get(stage,'arrival_commit'),get(stage,'observation_receipt'); r = ob['observation']
        ck('real unknown demand remains unexecuted/no backfill', r['phrase'] == ac['phrase'] == phrase and r['id'] == expected_id and r['slot'] == expected_slot and not r['known'] and r['op'] is None and r['due'] is None and r['native']['action'] == 'STOP' and not r['native']['question_id'] and r['native']['budget_before'] == r['native']['budget_after'] == 0 and ob['state']['slot'] == ac['state']['slot'] and ob['state']['arrivals'] == ac['state']['arrivals']+1 and ob['state']['attempted_mask'] == ac['state']['attempted_mask'] and ob['state']['known_mask'] == ac['state']['known_mask'] and not ob['state']['queue'])
    gr = st('grant','grant_receipt'); gp = st('grant','grant_commit')
    ck('actual explicit grant1 before paid request', gr['resource']['total_granted'] == gr['resource']['remaining'] == 1 and gr['resource']['spent'] == gp['resource']['total_granted'] == gp['resource']['spent'] == 0 and gr['slot'] == gp['slot'] and gr['arrivals'] == gp['arrivals'])
    dc, sr, ex = [get('paid_ask', k) for k in ('decision_commit','step_receipt','expiry_receipt')]
    r=sr['receipt']; question=r['learning']; qid=question['question_id']
    ck('actual retained native need selected and paid before teaching reply', dc['view']['teach_legal'] and not dc['view']['work_legal'] and dc['view']['teach_phrase'] == cfg['status_phrase'] and dc['view']['slot'] == 2 and r['accepted'] and r['action'] == 'TEACH' and not r['work_id'] and question['action'] == 'REQUEST_TEACHING' and question['phrase'] == cfg['status_phrase'] and question['budget_before'] == 1 and question['budget_after'] == 0 and bool(qid) and qid == sr['qid'] == sr['state']['resource']['pending_id'] and ex['expired'] == [] and ex['state']['resource']['spent'] == 1 and ex['state']['slot'] == 2 and ex['state']['arrivals'] == 2)
    reply, answered = get('answer','response_commit'),get('answer','response_receipt')
    ck('real exact qid answer binds STATUS, no retrospective work', reply['qid'] == answered['qid'] == qid and answered['status'] == 'accepted' and answered['op'] == 'STATUS' and answered['state']['slot'] == reply['state']['slot'] == 2 and answered['state']['arrivals'] == reply['state']['arrivals'] == 2 and answered['state']['known_mask'] == answered['state']['attempted_mask'] == 1 and not answered['state']['valid_mask'] and not answered['state']['resource']['pending_id'] and len(answered['state']['bindings']) == 3)
    closed = st('closed_setup','state'); c=closed['resource']
    ck('actual prior G=S1/A0, no stale authority, nonaligned history and unknown retained', closed['slot'] == 3 and closed['arrivals'] == 4 and closed['known_mask'] == closed['attempted_mask'] == 5 and closed['valid_mask'] == 4 and not closed['expired_mask'] and c['total_granted'] == c['spent'] == c['serial'] == 1 and not c['remaining'] and not c['pending_id'] and not c['pending_phrase'] and c['observation'] == 2 and c['needs'] == [{'phrase':cfg['other_phrase'],'state':'unresolved','seen':1,'first_seen':2,'last_seen':2}] and closed['active'] and closed['queue'] == [])
    actual = [x for x in closed['summaries'] if x['question_id'] == qid]
    ck('actual paid request/response retained unchanged in own history', len(actual) == 1 and actual[0]['action'] == 'REQUEST_TEACHING' and actual[0]['response'] == 'answer' and actual[0]['new_op'] == 'STATUS' and actual[0]['phrase'] == cfg['status_phrase'] and actual[0]['cost'] == 1 and closed['summaries'][-1]['action'] == 'STOP' and closed['summaries'][-1]['phrase'] == cfg['other_phrase'] and not closed['autobio_dropped'])
    return closed, actual[0]


def audit_branch(rows, scope, cfg, prior, answered):
    start = one(rows,'branch_start',scope); end = one(rows,'branch_end',scope)
    ck(f'{scope}: exact same initial logical owner', logical(start['state']) == logical(prior))
    expected_refs = [{'index':0,'op':'RECALL'},{'index':1,'op':'EXPLAIN'}]
    ck('fixed current actual refs', start['refs'] == expected_refs)
    native = events_in(rows, scope, 'native_event')
    if scope == 'B0':
        commit = one(rows,'execute_commit',scope)
        ck('actual legacy rejects without native hook or state change', end['execution']['status'] == 'rejected' and not end['execution']['steps'] and not native and start['state'] == commit['state'] == end['state'] and commit['refs']==expected_refs and rows.index(start)<rows.index(commit)<rows.index(end))
        return end
    if scope == 'B2':
        ac=one(rows,'authorize_commit',scope); ar=one(rows,'authorize_receipt',scope)
        ck('actual candidate consent before dispatch and no issue-time owner mutation', not ac['permit_present'] and ar['permit_present'] and ac['state'] == ar['state'] == start['state'] and ar['refs'] == expected_refs and ar['expected_owner'] == prior['owner'] and ar['expected_epoch'] == prior['context'])
    commit = one(rows,'execute_commit',scope)
    ck('prospective branch commit actual state before native hooks', commit['state'] == start['state'] and commit['refs'] == expected_refs and rows.index(start) < rows.index(commit) < rows.index(native[0]))
    if scope=='B2':ck('actual explicit permission issued before prospective execution',rows.index(start)<rows.index(ac)<rows.index(ar)<rows.index(commit))
    ck('two complete actual commit/receipt sequences', [(r['part'],r['event']) for r in native] == [(i,x) for i in (1,2) for x in WORK_EVENTS])
    prior_state=start['state']; direct_steps=[]
    for i,(op,phrase) in enumerate([('RECALL',cfg['recall_phrase']),('EXPLAIN',cfg['explain_phrase'])],1):
        ac,ob,dc,sr,ex = native[(i-1)*5:i*5]
        a,o,v,x = ac['data'],ob['data'],dc['data'],sr['data']; t=x['receipt']; f=t['functional']; slot,work=3+i,4+i
        ck('nonaligned work ID and actual slot from real source', a=={'ref':expected_refs[i-1],'phrase':phrase,'slot':slot,'id':work} and ac['state']==prior_state and o['id']==work and o['slot']==slot and o['phrase']==phrase and o['op']==op and o['known'] and o['due']==slot+2 and o['native']['action']=='EXECUTE_KNOWN' and not o['native']['question_id'] and o['native']['budget_before']==o['native']['budget_after']==0 and v['slot']==slot and v['work']=={'id':work,'arrived':slot,'due':slot+2,'phrase':phrase,'op':op} and v['work_legal'] and not v['teach_legal'] and v['queue_count']==1)
        ck('actual native functional result, not synthetic success/order alone', x['owner']==prior['owner'] and x['epoch']==prior['context'] and x['work_id']==work and x['slot']==slot and x['ref']==expected_refs[i-1] and x['phrase']==phrase and x['observation']==o and t['accepted'] and t['action']=='WORK' and t['work_id']==work and t['phrase']==phrase and t['op']==op and f['status']=='accepted' and f['operation']==op and not f['cost'] and not f['confirmed'] and not f['source_id'] and not f['handle'] and not t['learning']['question_id'])
        detail=f['detail']; sq=answered['serial']
        exact_summary=f"learning_serial={sq}; phrase={answered['phrase']}; action=REQUEST_TEACHING; cost=1; question_id={answered['question_id']}; response=answer; new_op=STATUS"
        latest=prior['summaries'][-1]; exact_latest=f"learning_serial={latest['serial']}; phrase={latest['phrase']}; action=STOP; cost=0"
        ck('actual native prior summarized paid answer and latest still unknown retained', exact_summary in detail and exact_latest in detail and 'not confirmed effect' in detail and (op!='EXPLAIN' or f"latest retained summary reason={latest['reason']}" in detail))
        bit=1<<(work-1); before=ac['state']; observed=ob['state']; after=sr['state']; expired=ex['state']
        ck('one actual arrival and one actual known queue admission, no observation/pay change', delta(before,observed,arrivals=work,known_mask=before['known_mask']|bit,queue=[v['work']],recent=before['recent']+[phrase]) and dc['state']==observed)
        bindings=[dict(y) for y in before['bindings']]; br=bindings[i-1]; br.update(uses=br['uses']+1,successes=br['successes']+1,last_used=before['memory_clock']+1)
        fn=[dict(y) for y in before['functions']]; h=fn[i]; h.update(attempts=h['attempts']+1,successes=h['successes']+1,last='accepted')
        ck('exact own function history and one actual attempt/valid bit increment; all other logical state preserved', delta(observed,after,slot=slot,attempted_mask=before['attempted_mask']|bit,valid_mask=before['valid_mask']|bit,queue=[],bindings=bindings,functions=fn,memory_clock=before['memory_clock']+1,own_bytes=after['own_bytes']))
        ck('actual expiry empty; no additional action', ex['data']=={'work_id':work,'slot':slot,'expired':[]} and logical(expired)==logical(after))
        direct_steps.append(dict(x,expired=[])); prior_state=expired
    ck('branch final actual execution embeds same exact native step receipts and opt-in permission consumed', end['execution']['status']=='accepted' and end['execution']['steps']==direct_steps and end['state']==prior_state and end['permit_used'] is (True if scope=='B2' else None))
    final=end['state']; ck('final exact actual custody totals and preserved paid+unknown history', final['slot']==5 and final['arrivals']==6 and final['known_mask']==final['attempted_mask']==53 and final['valid_mask']==52 and final['expired_mask']==0 and final['resource']==prior['resource'] and final['summaries']==prior['summaries'] and final['autobio_serial']==prior['autobio_serial'] and final['autobio_dropped']==prior['autobio_dropped'] and final['activity_operations']==prior['activity_operations'])
    return end


def audit_controls(rows,cfg,paid):
    names=('PENDING','UNSPENT','STALE','FOREIGN','ALIAS','CAPACITY','QUEUE')
    actual_names=[r['scope'] for r in rows if r['kind']=='control_start']
    ck('only seven designated actual controls, ordered fixed', actual_names==list(names))
    for scope in names:
        st=one(rows,'control_start',scope); en=one(rows,'control_end',scope); s=st['state']; c=s['resource']
        ck('actual negative rejection before any native dispatch and exact state unchanged', en['status']=='REJECTED' and st['state']==en['state'] and not events_in(rows,scope,'native_event'))
        if scope in ('STALE','FOREIGN'):
            cm=one(rows,'execute_commit',scope); ck('actual execute attempt rejected before hooks', cm['state']==s and en['execution']['status']=='rejected' and not en['execution']['steps'])
        else:
            ac=one(rows,'authorize_commit',scope); ar=one(rows,'authorize_receipt',scope); ck('actual preflight refused, no execution called', not ac['permit_present'] and not ar['permit_present'] and ac['state']==ar['state']==s and en['execution'] is None and not events_in(rows,scope,'execute_commit'))
        action=events_in(rows,scope,'control_action')
        if scope=='PENDING':
            ck('only lawful explicit pending setup operations', [r['event'] for r in action]==['create','teach_commit','teach_receipt']+['teach_commit','teach_receipt']*2+['resume_commit','resume_receipt','arrival_commit','observation_receipt','grant_commit','grant_receipt','decision_commit','step_receipt','expiry_receipt'])
            ask=action[-2]['data']; ck('genuine pending paid native request with exact live qid, no guessed answer', c['total_granted']==c['spent']==c['serial']==1 and c['remaining']==0 and s['slot']==1 and s['arrivals']==1 and bool(c['pending_id']) and ask['action']=='TEACH' and ask['accepted'] and ask['learning']['question_id']==c['pending_id'] and ask['learning']['phrase']==c['pending_phrase']==cfg['other_phrase'] and not s['queue'] and len(s['bindings'])==3)
        elif scope=='UNSPENT':
            ck('second actual grant isolates currently unspent allowance vs paid history', [r['event'] for r in action]==['grant_commit','grant_receipt'] and action[0]['state']==paid[scope] and action[1]['data']['status']=='accepted' and action[1]['state']==s and c['total_granted']==2 and c['spent']==1 and c['remaining']==1 and not c['pending_id'] and s['slot']==3)
        elif scope=='STALE':
            auth=one(rows,'authorize_receipt',scope); orig=auth['state']; corrected=[r for r in action if r['event']=='teach_receipt']
            ck('fresh real current consent, actual correction roundtrip, same exact final op refs but stale generation', auth['permit_present'] and logical(orig)==logical(paid[scope]) and [r['event'] for r in action]==['teach_commit','teach_receipt']*2 and [r['data'] for r in corrected]==[{'op':'EXPLAIN','correction':True,'status':'accepted'},{'op':'RECALL','correction':True,'status':'accepted'}] and all(r['phrase']==cfg['recall_phrase'] for r in corrected) and s['autobio_serial']==orig['autobio_serial']+2 and s['summaries'][:len(orig['summaries'])]==orig['summaries'] and [x['action'] for x in s['summaries'][-2:]]==['CORRECTION','CORRECTION'] and [(x['phrase'],x['op']) for x in orig['bindings']]==[(x['phrase'],x['op']) for x in s['bindings']] and s['resource']==orig['resource'] and s['slot']==orig['slot'] and s['arrivals']==orig['arrivals'])
        elif scope=='FOREIGN':
            auth=one(rows,'authorize_receipt','FOREIGN_A'); before=auth['state']; source_end=one(rows,'foreign_source_end','FOREIGN_A')
            ck('independent fully paid A and B actual prior states, actual A permit tested against B', auth['permit_present'] and before['owner']=='A' and s['owner']=='B' and before['context']!=s['context'] and logical(before)==logical(paid['FOREIGN_A']) and source_end['state']==before and logical(s)==logical(paid['FOREIGN']) and before['resource']['spent']==c['spent']==1 and before['resource']['remaining']==c['remaining']==0 and auth['refs']==st['refs'] and not action and [(x['phrase'],x['op']) for x in before['bindings']]==[(x['phrase'],x['op']) for x in s['bindings']])
        elif scope=='ALIAS':
            ck('ordinary actual extra alias, original exact mappings still retained', [r['event'] for r in action]==['teach_commit','teach_receipt'] and action[-1]['data']=={'op':'RECALL','correction':False,'status':'accepted'} and s['bindings'][:-1]==paid[scope]['bindings'] and s['bindings'][-1]['phrase']=='extra recall alias' and [x['op'] for x in s['bindings']].count('RECALL')==2 and c==paid[scope]['resource'])
        elif scope=='CAPACITY':
            ck('twenty actual native work cycles reach real slot23, no fabricated cap', [r['event'] for r in action]==WORK_EVENTS*20 and s['slot']==23 and s['arrivals']==24 and c==paid[scope]['resource'] and not s['queue'])
            for i in range(20):
                ac,ob,dc,sr,ex=action[5*i:5*i+5]; r=sr['data']
                ck('actual lawful capacity work and ids', ac['data']=={'id':5+i,'slot':4+i} and ob['data']['id']==5+i and ob['data']['known'] and ob['data']['op']=='STATUS' and dc['data']['work']['id']==5+i and r['work_id']==5+i and r['action']=='WORK' and r['accepted'] and r['functional']['status']=='accepted' and r['functional']['operation']=='STATUS' and ex['data']==[] and ex['state']['slot']==4+i and ex['state']['arrivals']==5+i)
        elif scope=='QUEUE':
            ck('actual queued known work without a dispatch', [r['event'] for r in action]==['arrival_commit','observation_receipt'] and action[-1]['data']['known'] and action[-1]['data']['op']=='STATUS' and s['slot']==3 and s['arrivals']==5 and len(s['queue'])==1 and s['queue'][0]=={'id':5,'arrived':4,'due':6,'phrase':cfg['status_phrase'],'op':'STATUS'} and c==paid[scope]['resource'])


def main():
    p=Path(sys.argv[1]); p=p/'activity.stdout' if p.is_dir() else p
    rows=[json.loads(x) for x in p.read_text(encoding='utf-8').splitlines()]
    cfg=one(rows,'config'); summary=one(rows,'summary')
    ck('exact first configuration and terminal activity summary', rows[0]==cfg and rows[-1]==summary and cfg['protocol']=='BRIDGE-01-v1' and cfg['formal_grant']==1 and cfg['max_slots']==24 and cfg['max_arrivals']==48 and summary['formal_branches']==3 and summary['control_count']==7)
    ck('no unexpected event type', set(r['kind'] for r in rows)<={'config','summary','setup_event','control_setup_event','control_action','branch_start','branch_end','authorize_commit','authorize_receipt','execute_commit','native_event','control_start','control_end','foreign_source_end'})
    states=[r['state'] for r in rows if 'state' in r]
    for s in states:audit_state(s)
    prior,answered=paid_setup(rows,'SETUP',cfg)
    paid={x:paid_setup(rows,x,cfg)[0] for x in ('UNSPENT','STALE','FOREIGN_A','FOREIGN','ALIAS','CAPACITY','QUEUE')}
    ck('all actual setup epochs independent except intended formal counterfactual branches', len({x['context'] for x in [prior,*paid.values()]})==8)
    ends={x:audit_branch(rows,x,cfg,prior,answered) for x in ('B0','B1','B2')}
    ck('same-information B1/B2 actual complete functional receipts and every final logical field identical', ends['B1']['execution']['steps']==ends['B2']['execution']['steps'] and logical(ends['B1']['state'])==logical(ends['B2']['state']))
    ck('same native raw hooks including data and logical state', [{k:(logical(v) if k=='state' else v) for k,v in x.items() if k!='scope'} for x in events_in(rows,'B1','native_event')]==[{k:(logical(v) if k=='state' else v) for k,v in x.items() if k!='scope'} for x in events_in(rows,'B2','native_event')])
    audit_controls(rows,cfg,paid)
    print(json.dumps({'status':'PASS','checks':checks,'raw_rows':len(rows),'B0':'actual unchanged refusal','B1':'2 accepted','B2':'2 accepted','formal_functional_successes':4,'negative_controls':7,'peak_own_bytes':max(s['own_bytes'] for s in states),'peak_management_bytes':max(s['management_bytes'] for s in states),'final_management_bytes':{x:ends[x]['state']['management_bytes'] for x in ends},'all_native_grants_in_isolated_setups':10,'conclusion':'actual narrow paid-history adapter integration; not strategy, general cognition, new source/effect or lifecycle'},ensure_ascii=False,sort_keys=True))

if __name__=='__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps({'status':'FAIL','checks_before_failure':checks,'error':f'{type(exc).__name__}: {exc}'},ensure_ascii=False,sort_keys=True))
        raise SystemExit(1)

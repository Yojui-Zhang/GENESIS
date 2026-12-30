"""Frozen external NC16 grade: archived native rows only; never execute actor."""
import json, hashlib, sys
from pathlib import Path
rows=[json.loads(s) for s in Path(sys.argv[1]).read_text().splitlines()]
corpus=Path(sys.argv[2]); results=[]
def ck(label,test):
    results.append(bool(test)); print(json.dumps({'check':label,'pass':bool(test)}))
source_ids=dict(zip(('H01','H02','H03','H04','H05'),('AL12','AL13','AL13C','AL14','PLAN14')))
source_data={h:(corpus/(v+'.md')).read_bytes() for h,v in source_ids.items()}
initials={'E1':['H01','H04'],'E2':['H01','H02','H04'],'E3':['H01','H04'],'E4':['H01','H04'],'E5':['H01','H05','H04'],'E6':['H01','H04']}
unavailable={'E4':{'H02','H03'},'E6':{'H02'}}
methods=['B0','B1','B2','B3','B4']
def grade():
    ck('147_raw_rows',len(rows)==147)
    cursor=0; aggregates={b:[] for b in methods}
    for e,init in initials.items():
        budget=int(e!='E3')
        for b in methods:
            tag=e+'_'+b
            expected_query=({'E1':'H02','E5':'H02','E6':'H03'}.get(e) if b!='B0' else None)
            all_handles=init+([expected_query] if expected_query else [])
            acquired=[]
            def receipt(r,h,phase,order):
                ck(tag+'_'+phase+str(order)+'_receipt',r['kind']=='acquisition' and r['case']==e and r['strategy']==b and r['phase']==phase and r['handle']==h and r['source_id']==source_ids[h] and r['order']==order and r['bytes']==len(source_data[h]) and len(r['records'])==1)
                rec=r['records'][0]; lines=source_data[h].decode().splitlines()
                plan=h=='H05'; val={'H01':'WORLD_CORE_G2','H02':'G','H03':'G','H04':'I','H05':'M>C>R'}[h]
                ck(tag+'_'+phase+str(order)+'_source',rec['source_digest']==hashlib.sha256(source_data[h]).hexdigest() and rec['original_line']==lines[13 if plan else 6] and rec['authority_basis']==('L5: '+lines[4] if plan else 'L3: '+lines[2]+'\nL5: '+lines[4]) and rec['value']==val and rec['scope']==('research_plan' if plan else 'architecture') and rec['eligible'] is True and rec['order']==order)
                acquired.append(r)
            for order,h in enumerate(init,1):
                receipt(rows[cursor],h,'initial',order); cursor+=1
            d=rows[cursor];cursor+=1
            ck(tag+'_decision_pre_receipt',d['kind']=='decision' and (d['case'],d['strategy'])==(e,b) and d['observed']==init and d['budget']==budget and set(d['available'])==set(source_ids)-unavailable.get(e,set()) and d['handle']==expected_query and d['action']==('ACQUIRE' if expected_query else 'ANSWER' if e=='E2' else 'ABSTAIN' if b=='B0' or e=='E4' else 'STOP'))
            ck(tag+'_original_belief',d['before']['status']==('supported' if e=='E2' else 'conflict') and d['before']['value']==('I' if e=='E2' else None) and d['observed_certificate']==(e=='E2'))
            if b=='B3':
                ck(tag+'_need',d['need_status']=={'E1':'MISSING_LINK','E2':'SATISFIED','E3':'BUDGET_EXHAUSTED','E4':'UNAVAILABLE','E5':'MISSING_LINK','E6':'MISSING_LINK'}[e] and d['missing_version']==(None if e=='E2' else 'AL-1.3'))
            if expected_query:
                receipt(rows[cursor],expected_query,'query',len(init)+1);cursor+=1
            r=rows[cursor];cursor+=1;aggregates[b].append(r)
            solved=(e=='E2' or bool(expected_query)); count=int(bool(expected_query))
            ck(tag+'_result',r['kind']=='result' and (r['case'],r['strategy'])==(e,b) and r['correct_resolution']==solved and r['warranted_uncertainty']==(not solved) and r['false_certainty'] is False and r['other_unresolved'] is False and r['after']['status']==('supported' if solved else 'conflict') and r['after']['value']==('I' if solved else None) and r['certificate_value']==('I' if solved else None))
            ck(tag+'_budget_bytes_memory',r['queries']==count and r['unnecessary']==0 and r['remaining_budget']==budget-count and r['initial_bytes']==sum(len(source_data[h]) for h in init) and r['query_bytes']==(len(source_data[expected_query]) if expected_query else 0) and r['total_bytes']==sum(len(source_data[h]) for h in all_handles) and r['private_before']==acquired[len(init)-1]['private_after'] and r['private_after']==acquired[-1]['private_after'] and r['private_delta']==r['private_after']-r['private_before'] and 0<r['decision_bytes']<=1024 and r['private_after']+r['decision_bytes']<=16384)
    for b in methods:
        s=rows[cursor];cursor+=1
        a=aggregates[b]
        ck(b+'_summary',s['kind']=='summary' and s['strategy']==b and s['cases']==6 and all(s[k]==sum(r[k] for r in a) for k in ('correct_resolution','warranted_uncertainty','false_certainty','other_unresolved','queries','unnecessary','initial_bytes','query_bytes','total_bytes')) and s['max_private']==max(r['private_after'] for r in a) and s['max_decision']==max(r['decision_bytes'] for r in a))
    ck('no_extra_rows',cursor==len(rows))
try: grade()
except (IndexError,KeyError,TypeError,ValueError) as e: ck('malformed_'+type(e).__name__,False)
failed=len(results)-sum(results)
print(json.dumps({'summary':True,'checks':len(results),'failed':failed,'result':'PASS_BOUNDED_ACTIVE_EVIDENCE' if not failed else 'FAIL'}))
sys.exit(bool(failed))

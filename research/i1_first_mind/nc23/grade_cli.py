"""Independent frozen native resource ledger and actual wake audit."""
import json,sys
from pathlib import Path
root=Path(sys.argv[1]);checks=[]
def ck(n,y):checks.append((n,bool(y)))
def read(n):return [json.loads(s) for s in (root/n).read_text().splitlines()]
rr=[read(n+'.stdout') for n in ('a1','a2','a3b')]
rows=sum(rr,[]);d=json.loads((root/'demo.json').read_text());ids=d['ids'];forms=d['forms']
A=[r for r in rows if r.get('open') and r.get('identity')=='A'];B=[r for r in rows if r.get('open') and r.get('identity')=='B']
last={}
for r in A+B:
    s=r['resource'];c=r['curiosity'];id=r['identity']
    ck('resource matches native curiosity and bounds',s['S']==c['spent']==s['serial']==c['serial'] and s['A']==c['remaining']<=4 and s['metadata_field_bytes']<=256 and r['logical_bytes']<=32768 and len(r['bindings'])<=12)
    if id=='A':
        ck('conserved actual renewable ledger',s['mode']=='renewable' and s['G']==s['S']+s['A']<=16 and s['D']==0 and s['conservation'] is True)
    else:ck('legacy no cumulative ledger',s['mode']=='legacy' and s['G'] is None and s['S']+s['A']<=4)
    prior_row=last.get(id)
    if id in last:
        before=last[id]['resource'];learning=r.get('learning_decision') or r.get('learning') or {}
        charged=learning.get('action')=='REQUEST_TEACHING' and bool(learning.get('question_id')) and r['kind'] in ('ask','activity_receipt')
        ck('only real requests consume',s['S']-before['S']==int(charged))
        if id=='A':
            grant=r['kind']=='resource' and r.get('command')=='grant' and r['status']=='accepted'
            ck('only actual authorized grants increase G',s['G']-before['G']==(r['requested_amount'] if grant else 0))
    last[id]=r
    if r['kind']=='resource':
        ck('resource command not functional dispatch',r['dispatched'] is False and r['receipt'] is None)
        if r['command']=='grant':
            a=r['resource_after'];b=r['resource_before'];ck('grant before/after actual',a==s and (prior_row is None or b==prior_row['resource']) and (r['status']=='accepted' or a==b) and a['S']==b['S'] and a['serial']==b['serial'])
            if r['status']!='accepted':ck('invalid grant no wake',not r['activity_wake'])
    if r['kind'] in ('prediction','model_candidate'):
        ck('no preview authority',not r['dispatched'] and r['receipt'] is None)
requests=[]
for r in A:
    x=r.get('learning_decision') or r.get('learning') or {}
    if r['kind'] in ('ask','activity_receipt') and x.get('action')=='REQUEST_TEACHING' and x.get('question_id'):requests.append((r,x))
ck('8 actual monotonic locally authorized questions',len(requests)==8 and [x['question_id'] for r,x in requests]==ids and [int(x.rsplit(':',1)[1]) for x in ids]==list(range(1,9)))
ck('first six used actual frozen teacher expressions',[x['phrase'] for r,x in requests[:6]]==[x['phrase'] for x in forms[:6]])
ck('fifth and sixth actual autonomous not reinput',requests[4][0]['kind']=='activity_receipt' and requests[4][0]['trigger']=='resource_grant' and requests[5][0]['kind']=='activity_receipt' and requests[5][0]['trigger']=='answer')
for n in (4,5,7):
    r,x=requests[n];index=A.index(r)
    pre=A[index-1]
    ck('autonomous no synthesized observation',r['curiosity']['observation']==pre['curiosity']['observation'])
ck('expired need recovery on actual explicit activity trigger',requests[7][0]['kind']=='activity_receipt' and requests[7][0]['trigger']=='activity_on' and requests[7][1]['phrase']==forms[6]['phrase'])
ck('fifth account S5/A1/G6',requests[4][0]['resource']['S']==5 and requests[4][0]['resource']['A']==1 and requests[4][0]['resource']['G']==6)
opens=[r for r in A if r['kind']=='open']
ck('two real resumes no replenishment',len(opens)==2 and (opens[0]['resource']['G'],opens[0]['resource']['S'],opens[0]['resource']['A'])==(4,4,0) and (opens[1]['resource']['G'],opens[1]['resource']['S'],opens[1]['resource']['A'])==(10,7,3) and all(not r['activity']['enabled'] and not r['curiosity']['pending_id'] for r in opens))
ck('second reopen expired actual previous question',any(n['phrase']==forms[6]['phrase'] and n['state']=='expired' for n in opens[1]['curiosity']['needs']) and opens[0]['curiosity']['epoch']!=opens[1]['curiosity']['epoch'])
replies=[r for r in A if r['kind']=='answer']
for q in (ids[0],ids[6]):
    rejected=[r for r in replies if r['question_id']==q and r['status']=='rejected']
    ck('duplicate or stale answer rejected exactly once',len(rejected)==1 and rejected[0]['receipt'] is None and not rejected[0]['dispatched'])
ck('actual teaching cannot retroexecute',all(not r['dispatched'] and r['receipt'] is None for r in replies))
grant=[r for r in A if r['kind']=='resource' and r['command']=='grant']
ck('actual explicit grants only 4,2,4',[r['requested_amount'] for r in grant if r['status']=='accepted']==[4,2,4])
ck('negative/oversized/full/invalid rejected',sum(r['status']=='rejected' for r in grant)==5)
ck('legacy setter cannot bypass','rejected' in [r['status'] for r in A if r['kind']=='curiosity' and r.get('command')=='budget'])
endA=A[-1]['resource'];ck('final A G10 S8 A2',(endA['G'],endA['S'],endA['A'])==(10,8,2))
ck('B independent zero default',B[-1]['bindings']==[] and B[-1]['resource']['S']==0 and B[-1]['resource']['A']==0 and all(r['status']=='rejected' for r in B if r['kind']=='resource' and r['command']=='grant'))
actual=[r for r in A if r['kind']=='ask' and r.get('dispatched')]
ck('only later exact actual function',len(actual)==7 and all(r['receipt'] and r['receipt']['operation']==next(x['op'] for x in forms if x['phrase']==r['phrase']) for r in actual))
ends=[r for r in A if r['kind']=='activity_end'];ck('bounded wakes no unnecessary loops',all(r['applied']<=8 and r['reason'] not in ('INVALID_DECISION','NO_PROGRESS') for r in ends))
ck('actual separate checkpoints',all(x.exists() and x.stat().st_size<=65536 for x in (root/'A_after_a1.fm23',root/'A_after_a2.fm23',root/'demo_state/A.fm23',root/'demo_state/B.fm23')) and not list((root/'demo_state').glob('*.fm22')))
for n,v in checks:
    if not v:print('FAIL',n)
print(json.dumps({'cli_checks':len(checks),'cli_passed':sum(v for n,v in checks),'cli_failed':sum(not v for n,v in checks)}))
if not all(v for n,v in checks):sys.exit(1)

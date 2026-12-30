"""Independent raw CLI order and state audit, no native reexecution."""
import csv,json,sys,hashlib
from pathlib import Path
root=Path(sys.argv[1])
forms={r['id']:r for r in csv.DictReader(open('forms.tsv',encoding='utf-8'),delimiter='\t')}
p=lambda i:forms[i]['phrase']
a=[json.loads(s) for s in (root/'a1.stdout').read_text().splitlines()]
b=[json.loads(s) for s in (root/'a2b.stdout').read_text().splitlines()]
d=json.loads((root/'demo.json').read_text());checks=[]
def ck(n,y):checks.append((n,bool(y)))
def mapping(r):return {x['phrase']:x for x in r['bindings']}
for r in a+b:
    if not r.get('open'):continue
    m=r['memory'];ck('capacity and metadata bound',m['capacity']==12 and m['count']==len(r['bindings'])<=12 and m['metadata_field_bytes']<=1024 and r['logical_bytes']<=32768 and r['curiosity']['spent']<=4)
    ck('memory order field legitimate',len(mapping(r))==len(r['bindings']) and all(x['admission_index']==i+1 and x['last_used']<=m['clock'] for i,x in enumerate(r['bindings'])))
    if r['kind'] in ('memory','model','model_candidate','predict','prediction'):
        ck('readonly/non-executing report',r.get('dispatched') is False and r.get('receipt') is None and not r.get('activity_wake'))
    if r['kind'] in ('model','model_candidate') and r['model']['available']:
        ck('current model samples only',all(mapping(r).get(x['phrase'],{}).get('op')==x['op'] for x in r['model']['training_features']) and r['model']['state_plus_model_bytes']<=32768 and not r['model']['persisted'])
asks=[r for r in a if r['kind']=='ask'];responses=[r for r in a if r['kind'] in ('answer','decline','cancel')]
ck('actual fixed demand order',[r['phrase'] for r in asks]==[p(i) for i in ['F13','F13','F13','F14','F15','F15','F02','F15','F02']])
ck('K0 full guard',asks[0]['memory']['policy']=='K0' and asks[0]['curiosity']['spent']==0 and not asks[0]['dispatched'] and asks[0]['learning_decision']['action']!='REQUEST_TEACHING')
ck('full protected guard',asks[1]['memory']['policy']=='K1' and all(x['protected_binding'] for x in asks[1]['bindings']) and asks[1]['curiosity']['spent']==0 and not asks[1]['dispatched'] and asks[1]['learning_decision']['action']!='REQUEST_TEACHING')
for i,r in enumerate(asks[2:5],1):
    ck('actual paid request '+str(i),r['curiosity']['spent']==i and r['learning_decision']['action']=='REQUEST_TEACHING' and r['learning_decision']['question_id']==d['q'+str(i)] and not r['dispatched'])
for i,r in enumerate(responses):
    ck('actual response no retroexecution',r['status']=='accepted' and r['question_id']==d['q'+str(i+1)] and not r['dispatched'] and r['receipt'] is None)
    if i<2:
        ck('decline/cancel preserve entire binding state',mapping(r)==mapping(asks[2+i]) and r['memory_change']['evicted_count']==0 and r['memory_change']['admitted_count']==0)
changed=responses[2]['memory_change']
ck('valid paid replacement only expected victim',changed['evicted']['phrase']==p('F02') and changed['admitted']['phrase']==p('F15') and changed['admitted_count']==changed['evicted_count']==1 and p('F02') not in mapping(responses[2]))
ck('actual later exact new operation',asks[5]['dispatched'] and asks[5]['receipt']['operation']==forms['F15']['op'])
ck('forgotten exact cannot execute',not asks[6]['dispatched'] and p('F02') not in mapping(asks[6]))
reteach=[r for r in a if r['kind']=='teach' and r['phrase']==p('F02')][-1]
ck('explicit relearning',reteach['status']=='accepted' and reteach['memory_change']['evicted']['phrase']==p('F15') and reteach['memory_change']['admitted']['phrase']==p('F02') and not asks[7]['dispatched'] and asks[8]['dispatched'] and asks[8]['receipt']['operation']==forms['F02']['op'])
m1=[r for r in a if r['kind']=='model'];m2=[r for r in b if r['kind']=='model']
ck('actual model rebuilt after relearn and correction',all(r['model']['available'] for r in m1+m2) and m1[-1]['model']['training_features']==m2[0]['model']['training_features'] and m1[-1]['model']['after_sha']==m2[0]['model']['after_sha'])
ma=[r for r in a if r['kind']=='memory' and r['command']=='status'][-1];mb=[r for r in b if r['kind']=='memory' and r['command']=='status']
ck('new process same memory and binding metadata',ma['bindings']==mb[0]['bindings'] and ma['memory']==mb[0]['memory'])
ck('B blank K0 isolated',mb[1]['identity']=='B' and mb[1]['bindings']==[] and mb[1]['memory']['policy']=='K0' and m2[1]['model']['sample_count']==0)
ck('isolated checkpoint filename and bounds',len(list((root/'demo_state').glob('*.fm22')))==2 and not list((root/'demo_state').glob('*.fm17')) and all(x.stat().st_size<=65536 for x in (root/'demo_state').glob('*.fm22')))
for n,v in checks:
    if not v: print('FAIL',n)
print(json.dumps({'checks':len(checks),'passed':sum(v for n,v in checks),'failed':sum(not v for n,v in checks)}))
if not all(v for n,v in checks):sys.exit(1)

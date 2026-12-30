"""Convert blind teacher's fixed compact data to evaluator wire. No new rows, no tuning."""
import json,sys,csv
from pathlib import Path
C={'STATUS','RECALL','EXPLAIN'}
data=json.loads(Path(sys.argv[1]).read_text())
forms=data['forms']
ids=[f'F{i:02d}' for i in range(1,19)]
assert len(forms)==18 and [r['id'] for r in forms]==ids
assert len({r['phrase'] for r in forms})==18
assert all(r['op'] in C and 0<len(r['phrase'].encode())<=256 and not any(x in r['phrase'] for x in ('\t','\n','\r','"')) for r in forms)
original={r['id']:r['op'] for r in forms}
events=[]
def add(stage,action,id,op='-'):events.append((stage,action,id,op))
def use(stage,key,count,allowed):
    seq=data[key];assert len(seq)==count and set(seq)<=set(allowed)
    for id in seq:add(stage,'use',id)
for id in ids[:8]:add('T1','teach',id,original[id])
use('T2','T2_use',20,ids[:8])
for id in ids[8:12]:add('T3','teach',id,original[id])
use('T3','T3_use',12,ids[:12])
for id in ids[12:]:add('T4','teach',id,original[id])
use('T4','T4_use',16,ids)
cor=data['T5_correct'];assert len(cor)==2 and len({r['id'] for r in cor})==2
for r in cor:
    assert r['id'] in ids and r['op'] in C-{original[r['id']]}
    add('T5','correct',r['id'],r['op'])
use('T5','T5_use',8,ids)
relearn=data['T8_relearn'];assert len(relearn)==2 and len(set(relearn))==2 and set(relearn)<=set(ids[:8])
for id in relearn:add('T8','relearn',id)
use('T8','T8_use',4,ids)
with open('forms.tsv','x',encoding='utf-8',newline='') as f:
    w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(['id','phrase','op']);w.writerows((r['id'],r['phrase'],r['op']) for r in forms)
with open('events.tsv','x',encoding='utf-8',newline='') as f:
    w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(['phase','action','id','op']);w.writerows(events)

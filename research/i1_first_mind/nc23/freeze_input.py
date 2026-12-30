"""Frozen compact teacher JSON conversion; no data alteration or synthetic events."""
import json,sys,csv
from pathlib import Path
data=json.loads(Path(sys.argv[1]).read_text())
forms=data['forms'];demands=data['demands'];ids=[f'F{i:02d}' for i in range(1,15)]
assert [x['id'] for x in forms]==ids and len({r['phrase'] for r in forms})==14
assert all(x['op'] in ('STATUS','RECALL','EXPLAIN') and x['response'] in ('answer','decline') and type(x['delay']) is int and 0<=x['delay']<=3 and 0<len(x['phrase'].encode())<=256 and not any(c in x['phrase'] for c in ('\t','\n','\r','"')) for x in forms)
assert sum(x['response']=='answer' for x in forms)==11
assert len(demands)==72 and set(demands)<=set(ids)
with open('forms.tsv','x',encoding='utf-8',newline='') as f:
    w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(['id','phrase','op','response','delay']);w.writerows((r['id'],r['phrase'],r['op'],r['response'],r['delay']) for r in forms)
with open('demands.tsv','x',encoding='utf-8',newline='') as f:
    w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(['id']);w.writerows((i,) for i in demands)

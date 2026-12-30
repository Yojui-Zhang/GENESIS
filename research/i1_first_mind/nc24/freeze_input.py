"""Frozen independent teacher schema conversion, never adjusts phrases/answers."""
import csv,json,sys,unicodedata
from pathlib import Path
data=json.loads(Path(sys.argv[1]).read_text());held=data['held'];pairs=data['contrast'];C={'STATUS','RECALL','EXPLAIN'}
assert [r['id'] for r in held]==[f'H{i:02d}' for i in range(1,39)]
assert [r['id'] for r in pairs]==[f'P{i:02d}' for i in range(1,7)]
from collections import Counter
assert Counter((r['label'],r['category']) for r in held)=={('STATUS','positive'):8,('RECALL','positive'):8,('EXPLAIN','positive'):8,('REJECT','denial'):6,('REJECT','ambiguous'):4,('REJECT','out_of_scope'):4}
assert all(r['op_a'] in C and r['op_b'] in C and r['op_a']!=r['op_b'] for r in pairs)
phrases=[r['phrase'] for r in held]+[r[k] for r in pairs for k in ('private_phrase','paraphrase')]
assert all(0<len(p.encode())<=256 and not any(c in p for c in ('\t','\n','\r','"','\0')) for p in phrases)
canon=lambda s:''.join(c for c in s if not c.isspace() and not unicodedata.category(c).startswith('P'))
assert len(set(map(canon,phrases)))==50 and all(canon(p) for p in phrases)
def tsv(path,fields,rows):
    with open(path,'x',encoding='utf-8',newline='') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(fields);w.writerows(tuple(r[k] for k in fields) for r in rows)
tsv('held.tsv',['id','phrase','label','category'],held)
tsv('queries.tsv',['id','phrase'],held)
tsv('contrast.tsv',['id','private_phrase','op_a','op_b','paraphrase'],pairs)

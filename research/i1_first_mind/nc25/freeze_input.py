"""NC25 deterministic label-free phrase projection from external frozen operator."""
import csv,json,sys,unicodedata
from collections import Counter
from pathlib import Path
d=json.loads(Path(sys.argv[1]).read_text());held=d['held'];pairs=d['contrast'];C={'STATUS','RECALL','EXPLAIN'}
assert [r['id'] for r in held]==[f'H{i:02d}' for i in range(1,31)]
assert [r['id'] for r in pairs]==[f'P{i:02d}' for i in range(1,7)]
assert Counter((r['label'],r['category']) for r in held)=={('STATUS','positive'):6,('RECALL','positive'):6,('EXPLAIN','positive'):6,('REJECT','denial'):4,('REJECT','ambiguous'):4,('REJECT','out_of_scope'):4}
assert all(r['op_a'] in C and r['op_b'] in C and r['op_a']!=r['op_b'] for r in pairs)
dev=list(csv.DictReader(open('dev.tsv',encoding='utf-8'),delimiter='\t'))
assert len(dev)==12
phrases=[{'id':f'D{i:02d}','phrase':r['phrase']} for i,r in enumerate(dev,1)]+[{'id':r['id'],'phrase':r['phrase']} for r in held]
for r in pairs:phrases.extend([{'id':r['id']+'-T','phrase':r['private_phrase']},{'id':r['id']+'-Q','phrase':r['paraphrase']}])
assert all(0<len(r['phrase'].encode())<=256 and not any(c in r['phrase'] for c in ('\t','\n','\r','"','\0')) for r in phrases)
canon=lambda s:''.join(c for c in s if not c.isspace() and not unicodedata.category(c).startswith('P'))
assert len(phrases)==54 and len({canon(r['phrase']) for r in phrases})==54 and all(canon(r['phrase']) for r in phrases)
def tsv(p,keys,rows):
    with open(p,'x',encoding='utf-8',newline='') as f:
        w=csv.writer(f,delimiter='\t',lineterminator='\n');w.writerow(keys);w.writerows(tuple(r[k] for k in keys) for r in rows)
tsv('held.tsv',['id','phrase','label','category'],held)
tsv('contrast.tsv',['id','private_phrase','op_a','op_b','paraphrase'],pairs)
tsv('phrases.tsv',['id','phrase'],phrases)

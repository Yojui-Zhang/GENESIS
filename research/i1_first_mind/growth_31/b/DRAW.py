#!/usr/bin/env python3
import os, hashlib
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
files=('OPAQUE_ORIGINAL.hex','INPUT.tsv','INPUT.sha256')
assert not any(Path(x).exists() for x in files),'no repeat or replacement'
def put(name,s):
    with open(name,'x',encoding='ascii',newline='\n') as f:
        f.write(s);f.flush();os.fsync(f.fileno())
raw=os.urandom(48*8)
put(files[0],raw.hex()+'\n')
words=[int.from_bytes(raw[i:i+8],'big') for i in range(0,len(raw),8)]
ids,rank=words[:40],words[40:]
assert len(ids)==40 and len(set(ids))==40 and min(ids)>0,'opaque identity collision; preserve, stop'
rows=[]
for i in range(8):
    b,k=i//4,i%4
    a=set(sorted(range(4),key=lambda j:(rank[b*4+j],j))[:2])
    rows.append(f'{i+1}\t{b}\t{k}\t{0 if k in a else 1}\t'+'\t'.join(str(x) for x in ids[i*5:i*5+5])+'\n')
put(files[1],''.join(rows));put(files[2],''.join(hashlib.sha256(Path(x).read_bytes()).hexdigest()+'  '+x+'\n' for x in files[:2]))
print('one 384B independent draw; 40 distinct IDs, 8 ranks; 8 fixed worlds balanced 2/2 each base, raw SHA256',hashlib.sha256(raw).hexdigest())

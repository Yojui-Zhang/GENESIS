#!/usr/bin/env python3
"""One opaque identity input for 8 unchanged formal worlds, 3 fixed control worlds."""
import os, hashlib
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
files=('OPAQUE_ORIGINAL.hex','INPUT.tsv','INPUT.sha256')
assert not any(Path(x).exists() for x in files),'no repeat/replacement'
def put(name,s):
    with open(name,'x',encoding='ascii',newline='\n') as f:
        f.write(s);f.flush();os.fsync(f.fileno())
raw=os.urandom((55+8)*8)
put(files[0],raw.hex()+'\n')
words=[int.from_bytes(raw[i:i+8],'big') for i in range(0,len(raw),8)]
ids,rank=words[:55],words[55:]
assert len(ids)==55 and len(set(ids))==55 and min(ids)>0,'opaque identity collision, retain, no replacement'
rows=[]
for i in range(11):
    if i<8:
        base,rot=i//4,i%4
        a=set(sorted(range(4),key=lambda j:(rank[base*4+j],j))[:2])
        first=0 if rot in a else 1
    else: base,rot,first=(2 if i<10 else 3),0,0
    rows.append(f'{i+1}\t{base}\t{rot}\t{first}\t'+'\t'.join(str(x) for x in ids[i*5:i*5+5])+'\n')
put(files[1],''.join(rows))
put(files[2],''.join(hashlib.sha256(Path(x).read_bytes()).hexdigest()+'  '+x+'\n' for x in files[:2]))
print('single 504B draw: 55 unique opaque IDs, 8 ranks; formal 4/4 first actor, each base 2/2, 3 dedicated controls')
print('raw SHA256',hashlib.sha256(raw).hexdigest())

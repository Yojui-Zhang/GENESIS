#!/usr/bin/env python3
"""One opaque identity draw for eight frozen symmetric worlds + one control."""
import os, hashlib
from pathlib import Path
root=Path(__file__).resolve().parent
os.chdir(root)
names=('OPAQUE_ORIGINAL.hex','INPUT.tsv','INPUT.sha256')
assert not any(Path(x).exists() for x in names),"no replay or replacement"
def put(name,txt):
    with open(name,'x',encoding='ascii',newline='\n') as f:
        f.write(txt);f.flush();os.fsync(f.fileno())
raw=os.urandom(9*5*8)
put(names[0],raw.hex()+'\n')
v=[int.from_bytes(raw[i:i+8],'big') for i in range(0,len(raw),8)]
assert len(v)==45 and len(set(v))==45 and min(v)>0,"one input collision; retain originals and stop"
rows=[]
for i in range(9):
    b,k=(i//4,i%4) if i<8 else (0,0)
    rows.append(f'{i+1}\t{b}\t{k}\t'+'\t'.join(str(x) for x in v[i*5:i*5+5])+'\n')
put(names[1],''.join(rows))
put(names[2],''.join(hashlib.sha256(Path(x).read_bytes()).hexdigest()+'  '+x+'\n' for x in names[:2]))
print('one 360-byte independent draw 45 distinct uint64 identity words; 8 formal fixed layouts + 1 fixed control; raw SHA256',hashlib.sha256(raw).hexdigest())

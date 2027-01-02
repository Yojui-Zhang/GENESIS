#!/usr/bin/env python3
"""One blind 96-byte input, no repeat; independent of source execution."""
import os,hashlib
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
files=('OPAQUE_ORIGINAL.hex','INPUT.tsv','INPUT.sha256')
assert not any(Path(p).exists() for p in files),'no repeat'
def put(name,s):
    with open(name,'x',encoding='ascii',newline='\n') as f:
        f.write(s); f.flush(); os.fsync(f.fileno())
raw=os.urandom(96);put(files[0],raw.hex()+'\n')
words=[int.from_bytes(raw[i:i+8],'big') for i in range(0,len(raw),8)]
ids=words[:10];assert min(ids)>0 and len(set(ids))==10,'collision; preserve and stop'
rot=words[10]%4;first=words[11]%2
put(files[1],''.join(f'{i+1}\t{i}\t{(rot+2*i)%4}\t{first^i}\t'+'\t'.join(map(str,ids[5*i:5*i+5]))+'\n' for i in range(2)))
put(files[2],''.join(hashlib.sha256(Path(p).read_bytes()).hexdigest()+'  '+p+'\n' for p in files[:2]))
print('one 96B draw; 2 fixed balanced bases, 10 nonzero distinct IDs; SHA256',hashlib.sha256(raw).hexdigest())

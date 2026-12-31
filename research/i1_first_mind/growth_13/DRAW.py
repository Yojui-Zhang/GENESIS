#!/usr/bin/env python3
"""Sole prospective GNLE11 draw, exact frozen decode; preserve original on failure."""
import os, hashlib
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
sources=(
 ("../growth_03/SEEDS.txt",24,-1),("../growth_04/NEW_SEEDS.txt",64,-1),
 ("../growth_05/NEW_SEEDS.txt",80,-1),("../growth_06/NEW_SEEDS.txt",80,-1),
 ("../growth_07/NEW_SEEDS.txt",160,-1),("../growth_08/NEW_SEEDS.txt",1152,-1),
 ("../growth_09/SEEDS.tsv",48,-1),("../embodied_preview_01/SMOKE_SEED.txt",1,-1),
 ("../growth_10/MAPS.tsv",60,3),("../growth_11/MAPS.tsv",100,3),
 ("../growth_12/MAPS.tsv",16,3),("../embodied_preview_02/SMOKE_MAPS.tsv",2,2))
# Preview02 is a separate branch; freeze an exact verified copy of its two reserved
# seeds and original pin in this research dir before draw, without merging release.
old=[]
for p,n,c in sources:
 if p.endswith("embodied_preview_02/SMOKE_MAPS.tsv"):
  p="PREVIEW02_RESERVED.tsv"
 rows=Path(p).read_text().splitlines()
 assert len(rows)==n
 old.extend(int(row.split()[c]) for row in rows)
assert len(old)==len(set(old))==1787
out=("SEED_ORIGINAL.hex","MAPS.tsv","SEEDS.sha256")
assert not any(Path(p).exists() for p in out)
b=os.urandom(560)
with open(out[0],"x") as f:
 f.write(b.hex()+"\n");f.flush();os.fsync(f.fileno())
words=lambda start,count:[int.from_bytes(b[i:i+8],"big") for i in range(start,start+count*8,8)]
seeds=words(0,16)
tokens=words(176,16)
selector=words(304,32)
assert len(set(seeds))==16 and not set(seeds)&set(old),"seed collision preserve draw"
assert all(tokens) and len(set(tokens))==16,"token collision preserve draw"
near=set(sorted(range(16),key=lambda i:(b[160+i],i))[:8])
with open(out[1],"x") as f:
 for i in range(16):
  print(i+1,seeds[i],1+b[128+i]%2,b[144+i]&1,tokens[i],int(i in near),selector[2*i],selector[2*i+1],sep="\t",file=f)
with open(out[2],"x") as f:
 for p in out[:2]:
  print(hashlib.sha256(Path(p).read_bytes()).hexdigest()," "+p,file=f)
print("one_draw_bytes",len(b),"original_sha256",hashlib.sha256(b).hexdigest(),"prior",len(old),"new",len(seeds),"tokens",len(tokens))

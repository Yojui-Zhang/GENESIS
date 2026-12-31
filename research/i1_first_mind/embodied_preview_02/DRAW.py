#!/usr/bin/env python3
"""One prospective release smoke draw; preserve raw on failure, no retry."""
from pathlib import Path
import os,hashlib
os.chdir(Path(__file__).resolve().parent)
sources=(
 ("../growth_03/SEEDS.txt",24,-1),("../growth_04/NEW_SEEDS.txt",64,-1),
 ("../growth_05/NEW_SEEDS.txt",80,-1),("../growth_06/NEW_SEEDS.txt",80,-1),
 ("../growth_07/NEW_SEEDS.txt",160,-1),("../growth_08/NEW_SEEDS.txt",1152,-1),
 ("../growth_09/SEEDS.tsv",48,-1),("../embodied_preview_01/SMOKE_SEED.txt",1,-1),
 ("../growth_10/MAPS.tsv",60,3),("../growth_11/MAPS.tsv",100,3),("../growth_12/MAPS.tsv",16,3))
old=[]
for name,count,col in sources:
 rows=Path(name).read_text().splitlines()
 assert len(rows)==count
 old.extend(int(row.split()[col]) for row in rows)
assert len(old)==len(set(old))==1785
outputs=("SEED_ORIGINAL.hex","SMOKE_MAPS.tsv","SEEDS.sha256")
assert not any(Path(x).exists() for x in outputs)
b=os.urandom(20)
with open(outputs[0],"x") as f:
 f.write(b.hex()+"\n");f.flush();os.fsync(f.fileno())
seeds=[int.from_bytes(b[i:i+8],"big") for i in (0,8)]
assert len(set(seeds))==2 and not set(seeds)&set(old),"collision; preserve draw"
with open(outputs[1],"x") as f:
 for i,(owner,word) in enumerate(((3,"B"),(1,"A"))):
  print(owner,word,seeds[i],1+b[16+i]%2,b[18+i]&1,sep="\t",file=f)
with open(outputs[2],"x") as f:
 for name in outputs[:2]:
  print(hashlib.sha256(Path(name).read_bytes()).hexdigest()," "+name,file=f)
print("one_draw_bytes",len(b),"original_sha256",hashlib.sha256(b).hexdigest(),"prior",len(old),"new",len(seeds))

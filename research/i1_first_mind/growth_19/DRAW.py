#!/usr/bin/env python3
"""One prospective GNLE17 draw. Any collision is preserved, never replaced."""
import hashlib
import os
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
sources=(
 ("../growth_03/SEEDS.txt",24,-1),("../growth_04/NEW_SEEDS.txt",64,-1),
 ("../growth_05/NEW_SEEDS.txt",80,-1),("../growth_06/NEW_SEEDS.txt",80,-1),
 ("../growth_07/NEW_SEEDS.txt",160,-1),("../growth_08/NEW_SEEDS.txt",1152,-1),
 ("../growth_09/SEEDS.tsv",48,-1),("../embodied_preview_01/SMOKE_SEED.txt",1,-1),
 ("../growth_10/MAPS.tsv",60,3),("../growth_11/MAPS.tsv",100,3),
 ("../growth_12/MAPS.tsv",16,3),("../growth_13/PREVIEW02_RESERVED.tsv",2,2),
 ("../growth_13/MAPS.tsv",16,1),("../growth_14/MAPS.tsv",16,1),
 ("../growth_15/PREVIEW03_RESERVED.tsv",2,2),("../growth_15/MAPS.tsv",24,1),
 ("../growth_16/MAPS.tsv",16,1),("../growth_17/MAPS.tsv",24,1),("../growth_18/MAPS.tsv",24,1))
prior=[]
for name,n,col in sources:
 rows=Path(name).read_text().splitlines()
 if len(rows)!=n: raise ValueError(name)
 prior.extend(int(s.split()[col]) for s in rows)
if len(set(prior))!=1909 or len(prior)!=1909: raise ValueError("prior seed register")
for name,sha in (("../growth_15/PREVIEW03_RESERVED.tsv","ed242ac2819683312fa201ac1e78719b9de2b8b28eaa118f531ad1a023427040"),("../growth_16/MAPS.tsv","607ae22f20d5252841b92fd43f761b802f90106b64b9a0d21e0ba5e541f591ba"),("../growth_17/MAPS.tsv","012ef99b79e3a64931213ac5a565d7d9fff2952653baba48cba96def32e4d62e"),("../growth_18/MAPS.tsv","1710e2b68672be93f27c835cc199f6721b148a4192829cf605bd204ea73dd35a")):
 if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=sha: raise ValueError("previous seed provenance")
outputs=["SEED_ORIGINAL.hex","MAPS.tsv","SEEDS.sha256"]
if any(Path(p).exists() for p in outputs): raise FileExistsError("no repeat draw")
def save(name,s):
 with open(name,"x",encoding="ascii",newline="\n") as f:
  f.write(s); f.flush(); os.fsync(f.fileno())
raw=os.urandom(1120)
save(outputs[0],raw.hex()+"\n")
def words(off,n,width):return [int.from_bytes(raw[off+width*i:off+width*i+width],"big") for i in range(n)]
seeds=words(0,16,8); ref=raw[128:144]; swap=raw[144:160]; first_ranks=words(160,16,8); formal_ranks=words(288,16,8); sites=words(416,48,8); cold=raw[800:864]; names=words(864,32,4); teacher_ranks=words(992,16,8)
if set(seeds)&set(prior) or len(set(seeds))!=16 or 0 in names or len(set(names))!=32 or any(len(set(x))!=16 for x in (first_ranks,formal_ranks,teacher_ranks)): raise ValueError("collision/tie retained; NO replacement")
first1=set(sorted(range(16),key=first_ranks.__getitem__)[:8]); first2=set(range(16))-first1
formal1=set(sorted(first1,key=formal_ranks.__getitem__)[:4]+sorted(first2,key=formal_ranks.__getitem__)[:4])
teacher_order={idx:n for n,idx in enumerate(sorted(range(16),key=teacher_ranks.__getitem__))}
# id seed ref swap first first_site cold1..4 siteA siteB nameA nameB teacher_rank formal_name
save(outputs[1],"".join("\t".join(map(str,[i+1,seeds[i],1+(ref[i]&1),swap[i]&1,1 if i in first1 else 2,sites[3*i],*(3+(v&1) for v in cold[4*i:4*i+4]),*sites[3*i+1:3*i+3],*names[2*i:2*i+2],teacher_order[i],int(i in formal1)]))+"\n" for i in range(16)))
save(outputs[2],"".join(hashlib.sha256(Path(n).read_bytes()).hexdigest()+"  "+n+"\n" for n in outputs[:2]))
print("native-GNLE17",len(raw),"draw bytes; 16 blank map seeds; previous",len(prior),"original SHA256",hashlib.sha256(raw).hexdigest())

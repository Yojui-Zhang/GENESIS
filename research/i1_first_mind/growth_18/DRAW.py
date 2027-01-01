#!/usr/bin/env python3
"""One prospective GNLE16 draw. All bytes, including an unusable draw, are immutable."""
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
 ("../growth_16/MAPS.tsv",16,1),("../growth_17/MAPS.tsv",24,1))
prior=[]
for name,n,col in sources:
 rows=Path(name).read_text().splitlines()
 if len(rows)!=n: raise ValueError(name)
 prior.extend(int(s.split()[col]) for s in rows)
if len(set(prior))!=1885 or len(prior)!=1885: raise ValueError("prior seed register")
for name,sha in (("../growth_15/PREVIEW03_RESERVED.tsv","ed242ac2819683312fa201ac1e78719b9de2b8b28eaa118f531ad1a023427040"),("../growth_16/MAPS.tsv","607ae22f20d5252841b92fd43f761b802f90106b64b9a0d21e0ba5e541f591ba"),("../growth_17/MAPS.tsv","012ef99b79e3a64931213ac5a565d7d9fff2952653baba48cba96def32e4d62e")):
 if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=sha: raise ValueError("previous seed provenance")
outputs=["SEED_ORIGINAL.hex","MAPS.tsv","SEEDS.sha256"]
if any(Path(p).exists() for p in outputs): raise FileExistsError("no repeat draw")
def save(name,s):
 with open(name,"x",encoding="ascii",newline="\n") as f:
  f.write(s); f.flush(); os.fsync(f.fileno())
raw=os.urandom(1104)
save(outputs[0],raw.hex()+"\n")
def u64(off,n):return [int.from_bytes(raw[off+8*i:off+8*i+8],"big") for i in range(n)]
seeds=u64(0,24); ref=raw[192:216]; swap=raw[216:240]; ranks=u64(240,24)
sites=u64(432,48); cold=raw[816:912]; probe_ranks=u64(912,24)
if set(seeds)&set(prior) or len(set(seeds))!=24 or len(set(ranks))!=24 or len(set(probe_ranks))!=24: raise ValueError("collision/tie retained; NO replacement")
first1=set(sorted(range(24),key=ranks.__getitem__)[:12])
probes={idx:1+n//8 for n,idx in enumerate(sorted(range(24),key=probe_ranks.__getitem__))}
save(outputs[1],"".join("\t".join(map(str,[i+1,seeds[i],1+(ref[i]&1),swap[i]&1,1 if i in first1 else 2,*sites[2*i:2*i+2],*(3+(v&1) for v in cold[4*i:4*i+4]),probes[i]]))+"\n" for i in range(24)))
save(outputs[2],"".join(hashlib.sha256(Path(n).read_bytes()).hexdigest()+"  "+n+"\n" for n in outputs[:2]))
print("native-GNLE16",len(raw),"draw bytes; 24 blank map seeds; previous",len(prior),"original SHA256",hashlib.sha256(raw).hexdigest())

#!/usr/bin/env python3
"""GNLE14: one prospective draw; preserve the original even on collision/stop."""
import hashlib, os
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
 ("../growth_15/PREVIEW03_RESERVED.tsv",2,2),("../growth_15/MAPS.tsv",24,1))
if hashlib.sha256(Path("../growth_15/PREVIEW03_RESERVED.tsv").read_bytes()).hexdigest()!="ed242ac2819683312fa201ac1e78719b9de2b8b28eaa118f531ad1a023427040": raise ValueError("preview registry provenance")
old=[]
for path,n,k in sources:
 rows=Path(path).read_text().splitlines()
 if len(rows)!=n: raise ValueError(path)
 old.extend(int(line.split()[k]) for line in rows)
if len(old)!=len(set(old)) or len(old)!=1845: raise ValueError("prior registry")
outputs=["SEED_ORIGINAL.hex","MAPS.tsv","SEEDS.sha256"]
if any(Path(p).exists() for p in outputs): raise FileExistsError("do not redraw")
raw=os.urandom(672)
def save(path,s):
 with open(path,"x",encoding="ascii",newline="\n") as f:
  f.write(s); f.flush(); os.fsync(f.fileno())
save(outputs[0],raw.hex()+"\n")
def words(off,n): return [int.from_bytes(raw[off+8*i:off+8*i+8],"big") for i in range(n)]
seeds=words(0,16); ref=raw[128:144]; perm=raw[144:160]; ranks=words(160,16); first=words(288,16); sites=words(416,32)
if len(set(seeds))!=16 or set(seeds)&set(old): raise ValueError("seed collision retained; no replacement")
if len(set(ranks))!=16 or len(set(first))!=16: raise ValueError("rank tie retained; no replacement")
rank=sorted(range(16),key=ranks.__getitem__); first_ids=set(sorted(range(16),key=first.__getitem__)[:8])
save(outputs[1],"".join("\t".join(map(str,[i+1,seeds[i],1+(ref[i]&1),perm[i]&1,0 if rank.index(i)<8 else 1 if rank.index(i)<12 else 2,1+int(i not in first_ids),*sites[2*i:2*i+2]]))+"\n" for i in range(16)))
save(outputs[2],"".join(hashlib.sha256(Path(p).read_bytes()).hexdigest()+"  "+p+"\n" for p in outputs[:2]))
print("bytes",len(raw),"raw_sha256",hashlib.sha256(raw).hexdigest(),"n_prior",len(old),"n_new",len(seeds),"scope","native-GNLE14")

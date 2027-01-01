#!/usr/bin/env python3
"""One prospective GNLE21 sample; separately sealed guide/site/task selectors never given to maintenance controller."""
import hashlib,os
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
 ("../growth_16/MAPS.tsv",16,1),("../growth_17/MAPS.tsv",24,1),("../growth_18/MAPS.tsv",24,1),
 ("../growth_19/MAPS.tsv",16,1),("../guided_preview_01/MAPS.tsv",4,1),("../growth_20/MAPS.tsv",24,1),("../growth_21/MAPS.tsv",24,1),("../growth_22/MAPS.tsv",24,1))
prior=[]
for name,n,col in sources:
 rows=Path(name).read_text().splitlines()
 if len(rows)!=n:raise ValueError(name)
 prior.extend(int(s.split()[col]) for s in rows)
if len(prior)!=2001 or len(set(prior))!=2001:raise ValueError('prior register')
for name,sha in (("../growth_19/MAPS.tsv","6eb4d918c6cb2af91ba25e3062f86b0e9e2db17e72cd4e09c74905ec666352e1"),("../guided_preview_01/MAPS.tsv","5ba0f6db2357fec00185c23eb315ca2841dfa51c200ea0358f2cb794d1c4f1b9"),("../growth_20/MAPS.tsv","9a8e3d5518ba45efb305009d971ea8d6b77a3bf588ad7292f973efa0763dc517"),("../growth_21/MAPS.tsv","2cf62ef8a26300a65ecf28d83b55348befaa7c8f5c63f32083d0bd9a55bbebbf"),("../growth_22/MAPS.tsv","d752224cab5ac9e05270b8895e541ce9cf14dc6f17ca3d11e4bd3ac2f8eb6a12")):
 if hashlib.sha256(Path(name).read_bytes()).hexdigest()!=sha:raise ValueError('previous seed provenance')
files=['SEED_ORIGINAL.hex','MAPS.tsv','PUBLIC_MAPS.tsv','RANKS.tsv','SEEDS.sha256']
if any(Path(p).exists() for p in files):raise FileExistsError('no repeat draw')
def save(p,s):
 with open(p,'x',encoding='ascii',newline='\n') as f:f.write(s);f.flush();os.fsync(f.fileno())
raw=os.urandom(992);save(files[0],raw.hex()+'\n')
def words(off,n,w):return [int.from_bytes(raw[off+i*w:off+(i+1)*w],'big') for i in range(n)]
seeds=words(0,16,8);ref=raw[128:144];swap=raw[144:160]
first_rank=words(160,16,8);formal_rank=words(288,16,8);sites=words(416,48,8);cold=raw[800:864];teacher_rank=words(864,16,8)
if set(seeds)&set(prior) or len(set(seeds))!=16 or any(len(set(q))!=16 for q in (first_rank,formal_rank,teacher_rank)):raise ValueError('single draw collision/tie, retained, NO replacement')
first1=set(sorted(range(16),key=first_rank.__getitem__)[:8]);first2=set(range(16))-first1
formal1=set(sorted(first1,key=formal_rank.__getitem__)[:4]+sorted(first2,key=formal_rank.__getitem__)[:4]);teacher_order={idx:n for n,idx in enumerate(sorted(range(16),key=teacher_rank.__getitem__))}
public=[[i+1,seeds[i],1+(ref[i]&1),swap[i]&1] for i in range(16)]
rank=[[1 if i in first1 else 2,sites[3*i],*(3+(v&1) for v in cold[4*i:4*i+4]),*sites[3*i+1:3*i+3],1 if i in formal1 else 2,teacher_order[i]] for i in range(16)]
def tsv(rows):return ''.join('\t'.join(map(str,r))+'\n' for r in rows)
save(files[1],tsv([p+q for p,q in zip(public,rank)]));save(files[2],tsv(public));save(files[3],tsv([[i+1]+q for i,q in enumerate(rank)]))
save(files[4],''.join(hashlib.sha256(Path(n).read_bytes()).hexdigest()+'  '+n+'\n' for n in files[:4]))
print('native-GNLE21',len(raw),'draw bytes; new 16 independent worlds; prior',len(prior),'raw SHA256',hashlib.sha256(raw).hexdigest())

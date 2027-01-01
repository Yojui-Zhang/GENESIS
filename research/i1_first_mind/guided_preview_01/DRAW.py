#!/usr/bin/env python3
"""One independent 4-world acceptance draw, no resampling or hidden task answers."""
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
 ("../growth_16/MAPS.tsv",16,1),("../growth_17/MAPS.tsv",24,1),
 ("../growth_18/MAPS.tsv",24,1),("../growth_19/MAPS.tsv",16,1))
prior=[]
for name,n,col in sources:
 rows=Path(name).read_text().splitlines()
 if len(rows)!=n:raise ValueError(name)
 prior.extend(int(s.split()[col]) for s in rows)
if len(prior)!=1925 or len(set(prior))!=1925:raise ValueError('prior register')
if hashlib.sha256(Path('../growth_19/MAPS.tsv').read_bytes()).hexdigest()!='6eb4d918c6cb2af91ba25e3062f86b0e9e2db17e72cd4e09c74905ec666352e1':raise ValueError('previous seed provenance')
files=['SEED_ORIGINAL.hex','MAPS.tsv','SEEDS.sha256']
if any(Path(p).exists() for p in files):raise FileExistsError('no repeat draw')
def save(p,s):
 with open(p,'x',encoding='ascii',newline='\n') as f:f.write(s);f.flush();os.fsync(f.fileno())
raw=os.urandom(48);save(files[0],raw.hex()+'\n')
seeds=[int.from_bytes(raw[i:i+4],'big') for i in range(0,16,4)];rank=[int.from_bytes(raw[i:i+8],'big') for i in range(16,48,8)]
if 0 in seeds or len(set(seeds))!=4 or set(seeds)&set(prior) or len(set(rank))!=4:raise ValueError('single draw collision/tie, retained, NO replacement')
first1=set(sorted(range(4),key=rank.__getitem__)[:2]);save(files[1],''.join(f'{i+1}\t{seeds[i]}\t{1 if i in first1 else 2}\n' for i in range(4)))
save(files[2],''.join(hashlib.sha256(Path(n).read_bytes()).hexdigest()+'  '+n+'\n' for n in files[:2]))
print('guided-preview-01',len(raw),'draw bytes; new 4 worlds; prior',len(prior),'raw SHA256',hashlib.sha256(raw).hexdigest())

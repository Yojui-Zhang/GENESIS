#!/usr/bin/env python3
"""One prospective two-world release smoke draw. Never bundled in the release."""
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
 ("../growth_13/MAPS.tsv",16,1),("../growth_14/MAPS.tsv",16,1))
old=[]
for f,n,col in sources:
 lines=Path(f).read_text().splitlines()
 if len(lines)!=n: raise ValueError(f)
 old.extend(int(l.split()[col]) for l in lines)
if len(old)!=len(set(old)) or len(old)!=1819:raise ValueError('prior registry')
names=('SEED_ORIGINAL.hex','SMOKE_MAPS.tsv','SEEDS.sha256')
if any(Path(f).exists() for f in names):raise FileExistsError('no redraw')
def save(f,b):
 with open(f,'xb') as w:
  w.write(b);w.flush();os.fsync(w.fileno())
b=os.urandom(74)
save(names[0],b.hex().encode()+b'\n')
seeds=[]; rows=[]
for j in range(2):
 z=b[j*37:(j+1)*37]; seed=int.from_bytes(z[:8],'big');seeds.append(seed)
 fields=[95101+j,9510001+j,seed,1+(z[8]&1),z[9]&1,z[10]&3,1+(z[11]&1),1+(z[12]&1)]
 fields.extend(int.from_bytes(z[k:k+8],'big') for k in (13,21,29))
 rows.append('\t'.join(map(str,fields)))
if len(set(seeds))!=2 or set(seeds)&set(old):raise ValueError('frozen draw collision, do not replace')
save(names[1],('\n'.join(rows)+'\n').encode())
save(names[2],''.join(hashlib.sha256(Path(f).read_bytes()).hexdigest()+'  '+f+'\n' for f in names[:2]).encode())
print('one draw: 74 bytes; 2 new maps, excluding',len(old),'prior; raw sha256',hashlib.sha256(b).hexdigest())

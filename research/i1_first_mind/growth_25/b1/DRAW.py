#!/usr/bin/env python3
"""One blind eight-world engineering draw, after source and case freeze."""
import hashlib, os, ast
from pathlib import Path
a=Path(__file__).resolve().parent
os.chdir(a)
preview=a/'../../guided_life_preview_01'
old=preview/'DRAW.py'
assert hashlib.sha256(old.read_bytes()).hexdigest()=='1697b18ac7b8036287145bd1ba5397c9b78e22c889271ef01fe8c965dd8150fa'
tree=ast.parse(old.read_text())
sources=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='sources' for t in n.targets))
prior=[]
for name,n,col in sources:
    rows=(preview/name).read_text().splitlines()
    assert len(rows)==n,name
    prior.extend(int(s.split()[col]) for s in rows)
for p,n,sha in ((preview/'MAPS.tsv',8,'d9120ff6021cb88e2589b60f2efb6895f98eb918f01c89bb17e1b6fd0f9eba57'),(a/'../../growth_24/a2/MAPS.tsv',16,'0376004de4909a1b24e36a57ef2f41769e110985987b6f92e77318cfaba54f0e'),(a/'../../growth_24/b/MAPS.tsv',24,'0c4642b77881c769cac4c1bb1013eb4be08ca96c7bcea9cf558f1409cbb24431')):
    data=p.read_bytes();assert hashlib.sha256(data).hexdigest()==sha
    rows=data.decode('ascii').splitlines();assert len(rows)==n
    prior.extend(int(s.split()[1]) for s in rows)
assert len(prior)==len(set(prior))==2065
files=('SEED_ORIGINAL.hex','MAPS.tsv','SEEDS.sha256')
assert not any(Path(n).exists() for n in files),'no repeat'
def save(p,s):
    with open(p,'x',encoding='ascii',newline='\n') as f:
        f.write(s);f.flush();os.fsync(f.fileno())
raw=os.urandom(32);save(files[0],raw.hex()+'\n')
seeds=[int.from_bytes(raw[i:i+4],'big') for i in range(0,32,4)]
assert 0 not in seeds and len(set(seeds))==8 and not set(seeds)&set(prior),'single draw collision; retain, no replacement'
save(files[1],''.join(f'{i+1}\t{s}\t{1+(i%2)}\n' for i,s in enumerate(seeds)))
save(files[2],''.join(hashlib.sha256(Path(n).read_bytes()).hexdigest()+'  '+n+'\n' for n in files[:2]))
print('8 independent blind worlds; 2065 excluded; raw SHA256',hashlib.sha256(raw).hexdigest())

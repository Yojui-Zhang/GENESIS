#!/usr/bin/env python3
"""One independent blind draw, no redraw. Prior accepted register from Preview plus its 8."""
import hashlib, os, ast
from pathlib import Path
here=Path(__file__).resolve().parent
os.chdir(here)
preview=here/'../../guided_life_preview_01'
old=preview/'DRAW.py'
assert hashlib.sha256(old.read_bytes()).hexdigest()=='1697b18ac7b8036287145bd1ba5397c9b78e22c889271ef01fe8c965dd8150fa'
tree=ast.parse(old.read_text())
sources=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='sources' for t in n.targets))
prior=[]
for name,n,col in sources:
    rows=(preview/name).read_text().splitlines()
    assert len(rows)==n, name
    prior.extend(int(s.split()[col]) for s in rows)
p=preview/'MAPS.tsv'
assert hashlib.sha256(p.read_bytes()).hexdigest()=='d9120ff6021cb88e2589b60f2efb6895f98eb918f01c89bb17e1b6fd0f9eba57'
prior.extend(int(s.split()[1]) for s in p.read_text().splitlines())
assert len(prior)==len(set(prior))==2025
files=('SEED_ORIGINAL.hex','MAPS.tsv','SEEDS.sha256')
assert not any(Path(n).exists() for n in files),'no repeat'
def save(p,s):
    with open(p,'x',encoding='ascii',newline='\n') as f:
        f.write(s);f.flush();os.fsync(f.fileno())
raw=os.urandom(64)
save(files[0],raw.hex()+'\n')
seeds=[int.from_bytes(raw[i:i+4],'big') for i in range(0,64,4)]
assert 0 not in seeds and len(set(seeds))==16 and not set(seeds)&set(prior),'single draw collision; retain, no replacement'
save(files[1],''.join(f'{i+1}\t{s}\t{1+(i%2)}\n' for i,s in enumerate(seeds)))
save(files[2],''.join(hashlib.sha256(Path(n).read_bytes()).hexdigest()+'  '+n+'\n' for n in files[:2]))
print('16 independent blind seeds; 2025 excluded; raw SHA256',hashlib.sha256(raw).hexdigest())

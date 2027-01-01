#!/usr/bin/env python3
"""Conditional package only. Never executes or builds the tested ELF."""
import hashlib,os,stat,sys,tarfile,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
if len(sys.argv)!=4: raise SystemExit("PACKAGE.py RAW VERIFIED_GATE_RECEIPT OUTPUT.tar.gz")
raw,receipt,out=map(lambda x:Path(x).resolve(),sys.argv[1:])
if out.exists(): raise FileExistsError('no overwrite')
receipt_text=receipt.read_text()
if not receipt_text.startswith('ALL_HARD_GATES_AND_THREE_RAW_AUDITS_PASS\n'):raise ValueError('missing gate approval')
exe=raw/'genesis_guided_life'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
expected=(raw/'binary.sha256').read_text().split()[0]
if sha(exe)!=expected or expected not in receipt_text:raise ValueError('not exact tested ELF')
if exe.read_bytes()[:4]!=b'\x7fELF':raise ValueError('not ELF')
docs=['README_ZH_TW.md','QUICK_START_ZH_TW.md','CAPABILITIES_AND_LIMITS.md','BUILD.sh']
actual=raw/'ACTUAL_SESSION_ZH_TW.md'
if not actual.is_file() or actual.stat().st_size==0: raise ValueError('missing actual anonymized transcript')
sources=[line.strip() for line in (here/'PACKAGE_ALLOWLIST.txt').read_text().splitlines() if line.strip()]
if len(sources)!=len(set(sources)):raise ValueError('duplicate source whitelist')
name='Genesis-Guided-Life-Preview-v0.1-linux-x86_64'
with tempfile.TemporaryDirectory(prefix='genesis-guided-life-pack-') as root:
    dist=Path(root)/name;dist.mkdir()
    def copy(src,dst,mode):
        if not src.is_file() or src.is_symlink():raise ValueError('nonregular package source')
        dst.parent.mkdir(parents=True,exist_ok=True)
        with dst.open('xb') as f:f.write(src.read_bytes())
        dst.chmod(mode)
    copy(exe,dist/'genesis_guided_life',0o755)
    for p in docs:copy(here/p,dist/p,0o755 if p.endswith('.sh') else 0o644)
    copy(actual,dist/'ACTUAL_SESSION_ZH_TW.md',0o644)
    for p in sources:
        if not all(x not in ('','.','..') for x in p.split('/')) or not p.endswith(('.cpp','.hpp','.patch','.sha256','.sh','.py')):raise ValueError('unsafe source whitelist')
        copy(here.parent/p,dist/'source/research/i1_first_mind'/p,0o755 if p.endswith('.sh') else 0o644)
    payload=sorted(p for p in dist.rglob('*') if p.is_file())
    manifest=dist/'MANIFEST.sha256'
    with manifest.open('x') as f:
        for p in payload:f.write(sha(p)+'  '+str(p.relative_to(dist))+'\n')
    dest=out.with_suffix(out.suffix+'.partial')
    if dest.exists():raise FileExistsError('partial package exists')
    with tarfile.open(dest,'x:gz') as tar:
        for p in payload+[manifest]:tar.add(p,arcname=name+'/'+str(p.relative_to(dist)),recursive=False)
    if dest.stat().st_size>8*1024**2:raise ValueError('package exceeds 8MiB')
    with tarfile.open(dest,'r:gz') as tar:
        members=tar.getmembers()
        wanted={name+'/'+str(p.relative_to(dist)):p for p in payload+[manifest]}
        if len(members)!=len(wanted) or set(m.name for m in members)!=set(wanted):raise ValueError('unexpected members')
        for m in members:
            if not m.isreg() or tar.extractfile(m).read()!=wanted[m.name].read_bytes():raise ValueError('package hash drift')
    os.rename(dest,out)
print('Exact tested ELF SHA',expected,'package bytes',out.stat().st_size,'SHA256',sha(out))

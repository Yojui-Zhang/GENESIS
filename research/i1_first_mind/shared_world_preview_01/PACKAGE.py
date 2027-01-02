#!/usr/bin/env python3
"""Closed four-member package; never builds, executes, or adds research data."""
import hashlib,os,struct,sys,tarfile,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
NAME='Genesis-Shared-World-Preview-v0.1-linux-x86_64'
ELF='genesis_shared_world';DOC='README.zh-TW.md';TRANSCRIPT='ACTUAL_SESSION_ZH_TW.md';MANIFEST='MANIFEST.sha256'
ALLOW=(ELF,DOC,TRANSCRIPT,MANIFEST)
def sha(b):return hashlib.sha256(b).hexdigest()
def read(p):
    if not p.is_file() or p.is_symlink():raise ValueError('nonregular source: '+p.name)
    return p.read_bytes()
def main():
    if len(sys.argv)!=4:raise SystemExit('usage PACKAGE.py RAW VERIFIED_GATE_RECEIPT OUTPUT.tar.gz')
    raw,receipt,out=map(lambda p:Path(p).resolve(),sys.argv[1:])
    if out.exists():raise FileExistsError('no overwrite')
    approval=read(receipt).decode()
    if not approval.startswith('ALL_HARD_GATES_AND_THREE_RAW_AUDITS_PASS\n'):
        raise ValueError('missing explicit A–E and three independent audit approval')
    elf=read(raw/ELF);expected=(raw/'binary.sha256').read_text().split()[0]
    if sha(elf)!=expected or expected not in approval:raise ValueError('not exact tested ELF')
    if len(elf)<64 or elf[:6]!=b'\x7fELF\x02\x01' or struct.unpack_from('<H',elf,18)[0]!=62:
        raise ValueError('not Linux-target x86-64 little-endian ELF64')
    sources={ELF:elf,DOC:read(HERE/DOC),TRANSCRIPT:read(raw/TRANSCRIPT)}
    if not sources[TRANSCRIPT].strip():raise ValueError('missing independently reviewed actual anonymized transcript')
    sources[MANIFEST]=''.join(sha(sources[x])+'  '+x+'\n' for x in sorted(sources)).encode()
    if set(sources)!=set(ALLOW):raise ValueError('closed allowlist')
    partial=out.with_suffix(out.suffix+'.partial')
    if partial.exists():raise FileExistsError('partial output exists')
    with tempfile.TemporaryDirectory(prefix='genesis-shared-world-pack-') as tmp:
        root=Path(tmp)
        for x,data in sources.items():
            p=root/x
            with p.open('xb') as f:f.write(data)
            p.chmod(0o755 if x==ELF else 0o644)
        with tarfile.open(partial,'x:gz') as t:
            for x in ALLOW:t.add(root/x,arcname=NAME+'/'+x,recursive=False)
        if partial.stat().st_size>8*1024**2:raise ValueError('package exceeds 8MiB')
        with tarfile.open(partial,'r:gz') as t:
            mm=t.getmembers()
            if len(mm)!=len(ALLOW) or set(m.name for m in mm)!={NAME+'/'+x for x in ALLOW}:raise ValueError('member closure')
            for m in mm:
                x=m.name.split('/')[-1]
                if not m.isreg() or t.extractfile(m).read()!=sources[x]:raise ValueError('archive bytes changed')
        # Atomic publication without overwriting an existing final file.
        os.link(partial,out);partial.unlink()
    print('Exact tested ELF SHA',expected,'package bytes',out.stat().st_size,'SHA256',sha(out.read_bytes()))
if __name__=='__main__':main()

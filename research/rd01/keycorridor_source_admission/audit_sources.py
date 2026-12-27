"""E53-A archive and ELF metadata audit ONLY; never import downloaded packages."""
from pathlib import Path, PurePosixPath
from hashlib import sha256
from base64 import urlsafe_b64decode
import csv
import io
import json
import os
import re
import stat
import subprocess
import sys
import zipfile

MAX_MEMBER=16*1024*1024
MAX_EXPANDED=64*1024*1024
MAX_ENTRIES=5000
NAMES={
    "minigrid-3.3.0-py3-none-any.whl":(142199,"02f9d74717fd7977783196d23fb7bfec3765650f22a75d81be818ff620bdbb66",True),
    "pygame_ce-2.5.9-cp312-cp312-manylinux2014_x86_64.manylinux_2_17_x86_64.whl":(12375507,"ec2841856f7025633d34b075e35de1cad4488884f14adefb4e6bfeb0af50280a",True),
    "gymnasium-1.2.3-py3-none-any.whl":(952113,"e6314bba8f549c7fdcc8677f7cd786b64908af6e79b57ddaa5ce1825bffb5373",False),
    "cloudpickle-3.1.2-py3-none-any.whl":(22228,"9acb47f6afd73f60dc1df93bb801b472f05ff42fa6c84167d25cb206be1fbf4a",False),
    "Farama_Notifications-0.0.4-py3-none-any.whl":(2511,"14de931035a41961f7c056361dc7f980762a143d05791ef5794a751a2caf05ae",False),
}
def h(b):return sha256(b).hexdigest()
def verify_path(n):
    p=PurePosixPath(n)
    assert not p.is_absolute() and n and not any(x in ("..",".","") for x in n.rstrip("/").split("/"))
    assert "\\" not in n and "\0" not in n and not p.name.endswith(".pth"), n
    return p

def runtime_member(n, wheel):
    # No examples, test assets, documentation media, sample audio/video or data
    # are extracted or mounted for the requested headless task. Whole archive
    # and RECORD data verified as integrity hashes, not consumed as media.
    if n.lower().endswith((".mp3",".wav",".ogg",".flac",".m4a",".mid",".midi",".mp4",".avi",".webm")):
        return False
    if wheel.startswith("pygame_ce"):
        if n.startswith(("pygame/examples/","pygame/tests/","pygame/docs/")):return False
        return n.startswith(("pygame/","pygame_ce.libs/","pygame_ce-2.5.9.dist-info/"))
    return n.startswith(("minigrid/","minigrid-3.3.0.dist-info/"))

def inspect(f, new, extract, manifest):
    size,expected,is_new=NAMES[f.name]
    assert f.stat().st_size==size and h(f.read_bytes())==expected
    with zipfile.ZipFile(f) as z:
        infos=z.infolist(); assert len(infos)<=MAX_ENTRIES
        seen=set(); files={}
        for info in infos:
            n=info.filename; verify_path(n)
            assert n not in seen and not info.flag_bits&1 and not stat.S_ISLNK(info.external_attr>>16)
            seen.add(n)
            if not info.is_dir():
                assert info.file_size<=MAX_MEMBER;files[n]=info
        expanded=sum(i.file_size for i in files.values())
        assert expanded<=MAX_EXPANDED
        record,=tuple(n for n in files if n.endswith(".dist-info/RECORD"))
        entries={}
        for row in csv.reader(io.StringIO(z.read(record).decode("utf-8"))):
            assert len(row)==3 and row[0] not in entries
            entries[row[0]]=row[1:]
        assert set(entries)==set(files)
        dest=extract/("pygame" if f.name.startswith("pygame_ce") else "minigrid")
        if is_new:dest.mkdir(mode=0o700)
        meta={}
        for n,i in files.items():
            b=z.read(i); assert len(b)==i.file_size
            q,sz=entries[n]; digest=h(b)
            if n==record:assert q==sz==""
            else:
                assert q.startswith("sha256=") and int(sz)==len(b)
                raw=q.split("=",1)[1];assert urlsafe_b64decode(raw+"="*((-len(raw))%4)).hex()==digest
            use=is_new and runtime_member(n,f.name)
            # No extraction of unneeded package media/doc/tests, no code execution.
            if use:
                target=dest/verify_path(n);target.parent.mkdir(parents=True,exist_ok=True)
                with target.open("xb") as fp:fp.write(b)
                target.chmod(0o444)
            manifest.append(dict(wheel=f.name,path=n,bytes=len(b),sha256=digest,extracted=bool(use)))
            if n.endswith(("/METADATA","/WHEEL")):
                meta[n]=[x for x in b.decode("utf-8",errors="strict").splitlines()
                         if x.startswith(("Name:","Version:","License:","License-File:","Requires-Python:","Requires-Dist:","Tag:","Root-Is-Purelib:"))]
        return dict(name=f.name,sha256=expected,bytes=size,members=len(files),expanded=expanded,
                    extracted=sum(x["extracted"] for x in manifest if x["wheel"]==f.name),metadata=meta,
                    notices=[x for x in manifest if x["wheel"]==f.name and any(y in x["path"].lower() for y in ("license","lgpl.txt","copying","copyright","notice"))])

def main():
    assert len(sys.argv)==5
    new,pure,extract,out=(Path(s).resolve() for s in sys.argv[1:])
    assert not extract.exists() and not out.exists()
    expanded_bound=0
    for name,(size,expected,is_new) in NAMES.items():
        f=(new if is_new else pure)/name
        assert f.stat().st_size==size and h(f.read_bytes())==expected
        if is_new:
            with zipfile.ZipFile(f) as z:
                expanded_bound+=sum(i.file_size for i in z.infolist())
    assert expanded_bound<=MAX_EXPANDED
    extract.mkdir(mode=0o700);out.mkdir(mode=0o700)
    manifest=[];results=[]
    for n,(_,_,is_new) in NAMES.items():
        f=(new if is_new else pure)/n
        results.append(inspect(f,new,extract,manifest))
    assert sum(x["expanded"] for x in results[:2])<=MAX_EXPANDED
    with (out/"MEMBERS.jsonl").open("x") as fp:
        for row in sorted(manifest,key=lambda r:(r["wheel"],r["path"])):
            fp.write(json.dumps(row,sort_keys=True,separators=(",",":"))+"\n")
    # Static ELF inspection only, never ldd or import; no invocation of native binaries.
    system={}
    for line in subprocess.run(["/usr/sbin/ldconfig","-p"],capture_output=True,text=True,check=True,timeout=4).stdout.splitlines():
        if " => " in line:
            a,b=line.strip().split(" => ",1)
            if "(libc6,x86-64)" in a or "x86-64" in a:
                system.setdefault(a.split()[0],[]).append(b)
    elf=[];bundled={}
    for f in sorted(extract.rglob("*")):
        if not f.is_file():continue
        with f.open("rb") as fp:magic=fp.read(4)
        if magic!=b"\x7fELF":continue
        raw=subprocess.run(["/usr/bin/readelf","-h","-d",str(f)],check=True,capture_output=True,text=True,timeout=5).stdout
        assert "ELF64" in raw and "Advanced Micro Devices X86-64" in raw and "DYN (Shared object file)" in raw
        needed=re.findall(r"\(NEEDED\).*?\[(.*?)\]",raw)
        rp=re.findall(r"\((?:RPATH|RUNPATH)\).*?\[(.*?)\]",raw)
        soname=re.findall(r"\(SONAME\).*?\[(.*?)\]",raw)
        for name in (f.name,*soname):bundled[name]=str(f.relative_to(extract))
        for term in rp:
            for part in term.split(":"):
                assert part.startswith("$ORIGIN"),(f,part)
                resolved=Path(part.replace("$ORIGIN",str(f.parent))).resolve()
                assert resolved!=extract and extract in resolved.parents,(f,part)
        elf.append(dict(path=str(f.relative_to(extract)),needed=needed,rpath=rp,soname=soname,sha256=h(f.read_bytes())))
    missing={}
    for x in elf:
        resolved={}
        for n in x["needed"]:
            if n in bundled:resolved[n]={"bundled":bundled[n]}
            elif n in system:resolved[n]={"system":system[n]}
            else:missing.setdefault(n,[]).append(x["path"])
        x["resolved"]=resolved
    report=dict(wheels=results,elf_count=len(elf),elf=elf,unresolved_static_needed=missing,
                note="Static availability only; runtime resolution, import, and isolation not executed.",
                total_members=len(manifest),total_new_expanded=sum(x["expanded"] for x in results[:2]))
    (out/"AUDIT.json").write_text(json.dumps(report,sort_keys=True,indent=2)+"\n")
    print("WHEELS",[(x["name"],x["members"],x["expanded"],x["extracted"]) for x in results])
    print("ELF",len(elf),"UNRESOLVED",missing)
    print("MEMBER_MANIFEST",h((out/"MEMBERS.jsonl").read_bytes()),"AUDIT",h((out/"AUDIT.json").read_bytes()))
    if missing:sys.exit(2)
if __name__=="__main__":main()

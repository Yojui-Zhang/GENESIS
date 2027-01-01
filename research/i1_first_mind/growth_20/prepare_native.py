#!/usr/bin/env python3
"""Materialize the one pinned, isolated translation-unit set. Never run physics."""
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys

HERE = Path(__file__).resolve().parent
FILES = tuple(f"{folder}/{name}" for folder,names in (
    ("growth_09","world.hpp world.cpp terrain.hpp terrain.cpp codec.hpp learner.hpp learner.cpp"),
    ("growth_10","adapter.hpp adapter.cpp meaning.hpp meaning.cpp"),
    ("growth_13","carry.hpp carry.cpp"),
) for name in names.split())

def insist(b, msg):
    if not b:
        raise ValueError(msg)

def load_pins(name):
    rows=(HERE/name).read_text("ascii").splitlines()
    decoded=[]
    for row in rows:
        m=re.fullmatch(r"([a-f0-9]{64})  (growth_[0-9]{2}/[a-z]+\.(?:c|h)pp)",row)
        insist(m is not None,"invalid source manifest entry")
        decoded.append((m[2],m[1]))
    insist(tuple(x[0] for x in decoded)==FILES,"manifest not exact fixed file list/order")
    return dict(decoded)

def main():
    insist(len(sys.argv)==2,"expected single new output root")
    dest=Path(sys.argv[1]).resolve()
    repo=HERE.parents[2]
    insist(dest!=repo and repo not in dest.parents,"no materialization inside repository")
    dest.mkdir(exist_ok=True)
    tree=dest/"native20"
    tree.mkdir(exist_ok=False)
    srcpins=load_pins("native_inputs.sha256")
    dstpins=load_pins("native_outputs.sha256")
    for filename in FILES:
        f=HERE.parent/filename
        insist(not f.is_symlink() and f.is_file(),"nonregular source")
        data=f.read_bytes()
        insist(sha256(data).hexdigest()==srcpins[filename],"base source mismatch "+filename)
        target=tree/filename
        target.parent.mkdir(exist_ok=True)
        with target.open("xb") as out: out.write(data)
    patch=(HERE/"native_overlay.patch").read_bytes()
    # No shell. Only 6 whitelisted existing files, no creation/deletion or path escapes.
    changed=tuple(f for f in FILES if srcpins[f]!=dstpins[f])
    refs=re.findall(rb"(?m)^--- a/(\S+)\n\+\+\+ b/(\S+)\n",patch)
    insist(tuple((a.decode("ascii"),b.decode("ascii")) for a,b in refs)==tuple((f,f) for f in changed)
           and patch.count(b"--- ")==len(changed) and patch.count(b"+++ ")==len(changed),
           "unexpected patch destinations")
    subprocess.run(["/usr/bin/patch","--batch","--forward","--fuzz=0","--no-backup-if-mismatch","-p1"],
                   input=patch,cwd=tree,check=True)
    insist(set(str(p.relative_to(tree)) for p in tree.rglob("*") if not p.is_dir())==set(FILES),
           "unexpected generated artifacts")
    for filename in FILES:
        digest=sha256((tree/filename).read_bytes()).hexdigest()
        insist(digest==dstpins[filename],"materialized source mismatch "+filename)
        print(digest," native20/"+filename)
if __name__=="__main__":
    main()

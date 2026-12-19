"""E2d synthetic paired solids. No production world or checkpoint writes."""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import subprocess

import numpy as np
import trimesh

from genesis_lite.gre.data import ShapeDataset, ShapeRecord, digest, write_records
from genesis_lite.gre.field import save_field, signed_distance
from genesis_lite.io import atomic_bytes

BIN = Path("build/runtime/bin")
SEED = 20261220
SPLITS = ["train"]*9 + ["val"]*3 + ["test"]*3
VARIANTS = ("tall-solid", "flat-solid", "tall-bored", "flat-bored")
TEMPLATES = {
    "train": ("a {height} {body}", "make the {body} {height}", "{height} profile for the {body}"),
    "val": ("show a {height} {body}", "the {body} should be {height}"),
    "test": ("build one {body} with a {height} profile", "give me a {height} {body}"),
}


def prompts(split, variant):
    height, bore = variant.split("-")
    body = "solid elliptical cylinder" if bore == "solid" else "elliptical cylinder with a central through hole"
    return [t.format(height=height, body=body) for t in TEMPLATES[split]]


def fingerprint(mask):
    return hashlib.sha256(min(np.packbits(np.rot90(m,k)).tobytes()
                              for k in range(4) for m in (mask, mask[::-1]))).hexdigest()


def footprints():
    rng = np.random.default_rng(SEED)
    x,y = np.mgrid[:24,:24] - 11.5
    seen = set()
    for _ in range(500):
        a,b = rng.uniform(4.1,6),rng.uniform(3.6,5.2)
        angle = rng.uniform(0,np.pi)
        c,s = np.cos(angle),np.sin(angle)
        mask = ((c*x+s*y)/a)**2 + ((c*y-s*x)/b)**2 <= 1
        key = fingerprint(mask)
        if key in seen or not 8 <= max(np.ptp(np.argwhere(mask),axis=0)+1) <= 12:
            continue
        seen.add(key)
        yield mask,key
        if len(seen)==len(SPLITS):
            return
    raise ValueError("footprint budget exhausted")


def make_field(mask, variant):
    x,y,z = np.mgrid[:24,:24,:24] - 11.5
    inside = mask[:,:,None] & (abs(z) < (10 if variant.startswith("tall") else 2))
    if variant.endswith("bored"):
        inside &= x*x+y*y > 1.6**2
    return signed_distance(inside)


def inspect(folder, field, variant):
    # Preserve failures without granting them a world revision.
    raw = folder.parent/(folder.name+".f32")
    field.astype("<f4").tofile(raw)
    def call(tool, *args):
        return subprocess.run([BIN/tool,*args],timeout=20,text=True,capture_output=True)
    try:
        extract = call("genesis-inspect","field",raw,folder,"24")
        if extract.returncode:
            return dict(status="reject" if extract.returncode==1 else "unknown",reason=extract.stderr)
        check = call("genesis-check",folder)
    except subprocess.TimeoutExpired:
        return dict(status="unknown",reason="timeout")
    if check.returncode:
        return dict(status="reject" if check.returncode==2 else "unknown",reason=check.stdout or check.stderr)
    audit = json.loads(check.stdout)
    if audit["status"] != "PASS":
        raise ValueError("audit status mismatch")
    atomic_bytes(folder/"audit.json",check.stdout.encode())
    mesh = trimesh.load_mesh(folder/"mesh.obj",process=False)
    x,y,z = map(float,mesh.extents)
    ratio = z/max(x,y)
    topology = bool(mesh.is_volume and mesh.body_count==1 and
                    mesh.euler_number==(0 if variant.endswith("bored") else 2))
    height = ratio >= 1.5 if variant.startswith("tall") else ratio <= .5
    return dict(status="static_pass", mesh=digest(folder/"mesh.obj"), xyz=[x,y,z], ratio=ratio,
                euler=int(mesh.euler_number), pieces=int(mesh.body_count), topology=topology,
                height=height, hit=height and topology)


def check_groups(rows):
    expected = {f"base-{i:02}":split for i,split in enumerate(SPLITS)}
    owners = {}
    bases = {}
    fingerprints = {}
    groups = defaultdict(set)
    hashes = set()
    for row in rows:
        split, variant = row["split"], row["variant"]
        group, key = row["base"], row["footprint"]
        if (expected.get(group) != split or variant not in VARIANTS or
                bases.setdefault(group,key) != key or fingerprints.setdefault(key,group) != group):
            raise ValueError("mispaired or repeated footprint")
        if row["prompts"] != prompts(split,variant) or not row.get("hit"):
            raise ValueError("unverified pair or incorrect captions")
        if row["sha256"] in hashes:
            raise ValueError("duplicate geometry")
        hashes.add(row["sha256"])
        if variant in groups[group]:
            raise ValueError("duplicate variant")
        groups[group].add(variant)
        for item in [group,row["footprint"],*row["prompts"],*TEMPLATES[split]]:
            if owners.setdefault(item,split)!=split:
                raise ValueError("split leakage")
    if len(groups)!=len(SPLITS) or any(v!=set(VARIANTS) for v in groups.values()):
        raise ValueError("incomplete group")


def build(out):
    out.mkdir(parents=True)
    rows = []
    for i,(mask,key) in enumerate(footprints()):
        split, base = SPLITS[i], f"base-{i:02}"
        folder = out/base
        folder.mkdir()
        for variant in VARIANTS:
            field = make_field(mask, variant)
            file = folder/(variant+".npy")
            save_field(file,field)
            result = inspect(folder/variant,field,variant)
            rows.append(dict(base=base,footprint=key,split=split,variant=variant,
                             prompts=prompts(split,variant),sha256=digest(file),**result))
    atomic_bytes(out/"audit.json",json.dumps(rows,indent=2).encode())
    check_groups(rows)
    hashes = {}
    for arm in ("single","multi"):
        root = out/arm
        root.mkdir()
        records = []
        for r in rows:
            ident = r["base"]+"-"+r["variant"]
            target = root/(ident+".npy")
            target.hardlink_to(out/r["base"]/(r["variant"]+".npy"))
            for j,p in enumerate(r["prompts"]):
                if arm=="single" and r["split"]=="train":
                    p = r["prompts"][0]
                records.append(ShapeRecord(id=f"{ident}-{j}",prompt=p,field=target.name,
                    sha256=r["sha256"],split=r["split"],source="GENESIS synthetic E2d",
                    license="project-generated",revision=f"seed:{SEED}",family="elliptical-cylinder"))
        write_records(root,records)
        for split in TEMPLATES:
            ds = ShapeDataset(root,split,24)
            for j in range(len(ds)):
                ds[j]
        hashes[arm]=digest(root/"manifest.jsonl")
    scores = dict(format="paired-solids-v1", seed=SEED, manifests=hashes, rows=rows,
                  binaries={name:digest(BIN/name) for name in ("genesis-inspect","genesis-check")})
    atomic_bytes(out/"scores.json",json.dumps(scores,indent=2,allow_nan=False).encode())
    print(len(rows),hashes)


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("out",type=Path)
    build(parser.parse_args().out)

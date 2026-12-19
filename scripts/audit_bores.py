"""E2h: replay frozen validation fields and localize paired occupancy errors."""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
from bore_metrics import regions, measure
import torch

from genesis_lite.io import atomic_bytes
from study_pairs import (SEEDS, VARIANTS, GeometryConfig, SpatialPrior, attribute_features,
                         digest, fourier_coords, prompts)

REPORTS = {
    "e2d": "a3dd91c47fd3627bf215ae6d2b04f1858e9497b20f69974a61526f556c868cb7",
    "e2e": "14085eadbdd74be80c06a41019ce4de9f6085c36a415ef0fd7c850843d7d1c75",
    "e2f": "d50aa0a61fd2f1fd1f70654b0ee276b6e46cb2a5bbddb239b6603affc4bc82e9",
    "e2g": "ad24eeade4383c0601532882758a69a30a97dc57f409da19ffd3c5739c1da981",
}
ARMS = {"attributes":"e2e", "delta":"e2f", "fourier":"e2g"}


def checked(path, expected):
    if digest(path) != expected:
        raise ValueError(f"changed artifact: {path}")
    return path


@torch.no_grad()
def replay(folder, run, arm):
    checkpoint = checked(folder/"prior.pt",run["checkpoint"])
    payload = torch.load(checkpoint,map_location="cpu",weights_only=True)
    model = SpatialPrior(GeometryConfig(**payload["config"]))
    if arm=="fourier":
        model.register_buffer("coords",fourier_coords(model.coords),persistent=True)
    model.load_state_dict(payload["state"])
    model.eval()
    fields, meta = {}, {}
    for variant in VARIANTS:
        x = attribute_features(prompts("val",variant)[:1],128,"cpu")
        field = model(x)[0,0].numpy()
        if not np.isfinite(field).all():
            raise ValueError("nonfinite field")
        statuses = set()
        for group,prefix,split in ((run,"","val"),(run["seen"],"seen-","train")):
            for i,text in enumerate(prompts(split,variant)):
                row, = [r for r in group["rows"] if r["prompt"]==text]
                statuses.add(row["status"])
                path = folder/f"{prefix}{variant}-{i}.f32"
                if path.stat().st_size != field.nbytes or path.read_bytes()!=field.astype("<f4").tobytes():
                    raise ValueError(f"field replay mismatch: {path}")
        status, = statuses
        fields[variant] = field
        meta[variant] = dict(status=status, sha256=digest(folder/f"{variant}-0.f32"))
    return fields,meta


def decide(rows):
    delta = [r for r in rows if r["arm"]=="delta"]
    spill = []
    for height in ("tall","flat"):
        group = [r for r in delta if r["height"]==height]
        if sorted(r["seed"] for r in group)!=list(SEEDS):
            raise ValueError("incomplete delta group")
        if all(r["spill"]>r["opened"] for r in group):
            spill.append(height)
    blocked = all(2*r["fully_blocked"]>len(r["target_layers"]) for r in delta if r["height"]=="tall")
    return dict(spill=spill, blocked=blocked, priority="axis" if blocked else "local" if spill else "hold")


def audit(root):
    data = {k:json.loads(checked(root/k/"scores.json",v).read_bytes()) for k,v in REPORTS.items()}
    targets = {}
    for r in data["e2d"]["rows"]:
        if r["split"]=="val":
            path = root/"e2d"/r["base"]/(r["variant"]+".npy")
            targets.setdefault(r["base"],{})[r["variant"]] = np.load(checked(path,r["sha256"]))<0
    rows, sources = [], {}
    counts = Counter()
    for arm,study in ARMS.items():
        for seed in SEEDS:
            run = data[study]["runs"][str(seed)][arm]
            key = f"{arm}-{seed}"
            fields,meta = replay(root/study/key,run,arm)
            sources[key] = dict(checkpoint=run["checkpoint"],fields=meta)
            counts.update(v["status"] for v in meta.values())
            for height in ("tall","flat"):
                s,b = height+"-solid",height+"-bored"
                by_base = {base:measure(t[s],t[b],fields[s],fields[b]) for base,t in targets.items()}
                # The hole is identical across the three targets. Count each prediction once.
                common = dict(next(iter(by_base.values())))
                for name in ("solid","bored","flipped"):
                    del common[name]
                for result in by_base.values():
                    if {k:result.pop(k) for k in common}!=common:
                        raise ValueError("target hole disagreement")
                rows.append(dict(arm=arm,seed=seed,height=height,status=meta[b]["status"],
                                 **common,by_base=by_base))
    return dict(format="paired-regions-v1",reports=REPORTS,sources=sources,counts=counts,
                rows=rows,decision=decide(rows))


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("out",type=Path)
    args = parser.parse_args()
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    report = audit(args.root)
    content = json.dumps(report,indent=2,allow_nan=False).encode()
    if len(content)>8*2**20:
        raise RuntimeError("report exceeds budget")
    args.out.mkdir(parents=True)
    atomic_bytes(args.out/"scores.json",content)
    print(report["counts"],report["decision"])

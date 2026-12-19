"""Equal-budget, training-only spatial prior comparison on development captions."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
from statistics import mean
import time

import numpy as np
import torch

from genesis_lite.gre.model import GeometryConfig, text_features
from genesis_lite.gre.ranking import SpatialPrior, field_loss
from genesis_lite.io import atomic_bytes, save_checkpoint
from prepare_pairs import BIN, VARIANTS, ShapeDataset, check_groups, digest, inspect, prompts

SEEDS = (17,29,43)
ARMS = ("single","multi")


def datasets(root, source):
    if source["format"]!="paired-solids-v1":
        raise ValueError("wrong source")
    check_groups(source["rows"])
    for name in ("genesis-inspect","genesis-check"):
        if digest(BIN/name)!=source["binaries"][name]:
            raise ValueError("native binary changed")
    groups = {}
    for arm in ARMS:
        if digest(root/arm/"manifest.jsonl")!=source["manifests"][arm]:
            raise ValueError("manifest changed")
        for split in ("train","val"):
            ds = ShapeDataset(root/arm,split,24)
            expected = []
            for row in source["rows"]:
                if row["split"]==split:
                    for text in row["prompts"]:
                        if arm=="single" and split=="train":
                            text = row["prompts"][0]
                        expected.append((row["sha256"],text))
            if expected != [(r.sha256,r.prompt) for r in ds.rows]:
                raise ValueError("unpaired or mislabeled records")
            groups[arm,split] = ds
    return groups


def fit(folder, ds, seed, val):
    folder.mkdir()
    cfg = GeometryConfig(channels=8,conditioning="spatial_anchor")
    torch.manual_seed(seed)
    model = SpatialPrior(cfg)
    init = hashlib.sha256(b"".join(p.detach().numpy().tobytes() for p in model.parameters())).hexdigest()
    opt = torch.optim.AdamW(model.parameters(),lr=.002)
    features = text_features([r.prompt for r in ds.rows],cfg.text_dim,torch.device("cpu"))
    fields = torch.from_numpy(np.stack([ds[i][1] for i in range(len(ds))]))[:,None]
    rng = torch.Generator().manual_seed(seed)
    order = hashlib.sha256()
    steps = 0
    start = time.monotonic()
    for _ in range(8):
        for ids in torch.randperm(len(ds),generator=rng).split(6):
            order.update(ids.numpy().tobytes())
            opt.zero_grad(set_to_none=True)
            loss = field_loss(model(features[ids]),fields[ids],cfg.truncation)
            if not torch.isfinite(loss):
                raise ValueError("nonfinite training loss")
            loss.backward()
            opt.step()
            steps += 1
    seconds = time.monotonic()-start
    checkpoint = folder/"prior.pt"
    save_checkpoint(dict(config=cfg.model_dump(),state=model.state_dict(),seed=seed,
                         source=digest(ds.root/"manifest.jsonl"),steps=steps),checkpoint)
    model.eval()
    rows = []
    with torch.no_grad():
        for variant in VARIANTS:
            for j,prompt in enumerate(prompts("val",variant)):
                x = text_features([prompt],cfg.text_dim,torch.device("cpu"))
                field = model(x)[0,0].numpy()
                if not np.isfinite(field).all():
                    raise ValueError("nonfinite field")
                measured = inspect(folder/f"{variant}-{j}",field,variant)
                target = [val[i][1] < 0 for i,r in enumerate(val.rows) if r.prompt==prompt]
                if len(target)!=3:
                    raise ValueError("missing validation geometry")
                iou = [float(np.logical_and(field<0,t).sum()/np.logical_or(field<0,t).sum()) for t in target]
                rows.append(dict(variant=variant,template=j,prompt=prompt,iou=iou,**measured))
    return dict(seed=seed,init=init,order=order.hexdigest(),steps=steps,seconds=seconds,
                parameters=sum(p.numel() for p in model.parameters()),checkpoint=digest(checkpoint),
                rows=rows,counts=dict(Counter(r["status"] for r in rows)),
                field_iou=mean(v for r in rows for v in r["iou"]),
                **{key:sum(r.get(key,False) for r in rows) for key in ("height","topology","hit")})


def compare(a,b):
    if any(a[k]!=b[k] for k in ("init","order","steps","parameters","seed")):
        raise ValueError("unpaired runs")
    lost, unsafe = [], []
    for old,new in zip(a["rows"],b["rows"],strict=True):
        if old["prompt"]!=new["prompt"]:
            raise ValueError("unpaired evaluation")
        if old.get("hit") and not new.get("hit"):
            lost.append(old["prompt"])
        if old["status"]=="static_pass" and new["status"]!="static_pass":
            unsafe.append(old["prompt"])
    return dict(lost=lost,unsafe=unsafe,improved=b["hit"]>a["hit"] and not lost and not unsafe)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("data",type=Path)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    source = a.data/"scores.json"
    results = dict(format="paired-prior-v1",source=digest(source),runs={})
    groups = datasets(a.data,json.loads(source.read_text()))
    a.out.mkdir(parents=True)
    for seed in SEEDS:
        runs = {}
        for arm in ARMS:
            folder = a.out/f"{arm}-{seed}"
            runs[arm] = fit(folder,groups[arm,"train"],seed,groups[arm,"val"])
            atomic_bytes(folder/"run.json",json.dumps(runs[arm],allow_nan=False,indent=2).encode())
            print(seed,arm,{k:v for k,v in runs[arm].items() if k not in ("rows","init","order","checkpoint")},flush=True)
            if sum(f.stat().st_size for f in a.out.rglob("*") if f.is_file())>256*2**20:
                raise RuntimeError("disk limit")
        runs["comparison"] = compare(runs["single"],runs["multi"])
        results["runs"][seed]=runs
    results["advance"]=all(r["comparison"]["improved"] for r in results["runs"].values())
    if digest(source)!=results["source"]:
        raise ValueError("source changed")
    atomic_bytes(a.out/"scores.json",json.dumps(results,allow_nan=False,indent=2).encode())


if __name__=="__main__":
    main()

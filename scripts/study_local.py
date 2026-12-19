"""E2j offline diagnostic: learned straight-through edit on a frozen solid."""
import argparse
import json
from pathlib import Path
import time

import numpy as np
import torch
from torch import nn

from audit_bores import REPORTS, checked, replay
from genesis_lite.io import atomic_bytes, save_checkpoint
from prepare_pairs import digest, inspect
from study_pairs import SEEDS, axial_metrics, bore_checks, compare_axis, datasets, evaluate_fields

WIDTH = 24
DX = 2/(WIDTH-1)


def paired_fields(ds, split):
    groups = {}
    for i,row in enumerate(ds.rows):
        if row.split!=split:
            raise ValueError("unexpected split")
        key,kind,template = row.id.rsplit("-",2)
        if template=="0":
            groups.setdefault(key,{})[kind] = ds[i][1]
    return groups


def projection(solid, bored):
    changed = (solid<0) & (bored>=0)
    if not changed.any() or ((solid>=0) & (bored<0)).any():
        raise ValueError("expected subtractive edit")
    count = changed.sum(-1)
    target = (changed*bored).sum(-1)/np.maximum(count,1)/DX
    return count>0,target.astype(np.float32)


def network():
    return nn.Sequential(nn.Linear(2,32),nn.SiLU(),nn.Linear(32,32),nn.SiLU(),nn.Linear(32,2))


def grid(offset):
    q = torch.arange(WIDTH,dtype=torch.float32)-(WIDTH-1)/2
    return torch.stack(torch.meshgrid(q-offset,q,indexing="ij"),-1)


def train(ds, seed, folder):
    pairs = paired_fields(ds,"train")
    if len(pairs)!=18:
        raise ValueError("incomplete train pairs")
    masks,values = zip(*(projection(p["solid"],p["bored"]) for p in pairs.values()))
    mask = torch.from_numpy(np.stack(masks))
    target = torch.from_numpy(np.stack(values))
    torch.manual_seed(seed)
    model = network()
    opt = torch.optim.AdamW(model.parameters(),lr=.01)
    xy = grid(0)
    start = time.monotonic()
    for _ in range(300):
        logits,field = model(xy).unbind(-1)
        loss = nn.functional.binary_cross_entropy_with_logits(logits.expand_as(target),mask.float())
        loss = loss + (field-target).square()[mask].mean()
        if not torch.isfinite(loss):
            raise ValueError("nonfinite loss")
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
    seconds = time.monotonic()-start
    path = folder/"edit.pt"
    save_checkpoint(dict(state=model.state_dict(),seed=seed,steps=300,
                         source=digest(ds.root/"manifest.jsonl"),format="local-xy-v1"),path)
    loaded = network()
    loaded.load_state_dict(torch.load(path,map_location="cpu",weights_only=True)["state"])
    return loaded.eval(),dict(steps=300,seconds=seconds,parameters=sum(p.numel() for p in model.parameters()),
                              unique_projections=len({m.tobytes() for m in masks}),checkpoint=digest(path))


@torch.no_grad()
def edit(model, solid, offset=0):
    logits,values = model(grid(offset)).unbind(-1)
    if not torch.isfinite(logits).all() or not torch.isfinite(values).all():
        raise ValueError("nonfinite prediction")
    support = (logits>0).numpy()
    active = support[:,:,None] & (solid<0)
    result = solid.copy()
    result[active] += (values.numpy()[:,:,None]*DX-solid)[active]
    if result[~active].tobytes()!=solid[~active].tobytes():
        raise ValueError("edit outside learned support")
    return result,support


def score(folder, fields, val, frozen):
    def predict(variant,prompt):
        return fields[variant]
    run = {k:frozen[k] for k in ("seed","init","order","steps","parameters","checkpoint")}
    run.update(evaluate_fields(folder,predict,val,"val",""))
    run["seen"] = evaluate_fields(folder,predict,val,"train","seen-")
    bore_checks(folder,run)
    run["regions"] = axial_metrics(folder,val)
    return run


def shifted_probe(folder, model, solids, val):
    pairs = paired_fields(val,"val")
    rows = {}
    for height in ("tall","flat"):
        solid = solids[height+"-solid"]
        field,support = edit(model,solid,1)
        result = inspect(folder/("shift-"+height),field,height+"-bored")
        # Validation projection is used only after prediction.
        masks = [projection(p["solid"],p["bored"])[0] for k,p in pairs.items() if k.endswith(height)]
        if len(masks)!=3 or not all(np.array_equal(m,masks[0]) for m in masks):
            raise ValueError("inconsistent validation cross-section")
        expected = np.zeros_like(masks[0])
        expected[1:] = masks[0][:-1]
        outside = int(np.count_nonzero(field[~expected]!=solid[~expected]))
        clear = bool((field[12:14,11:13,:]>0).all())
        result.update(clear=clear,outside=outside,support_errors=int((expected!=support).sum()),
                      hit=bool(result.get("hit") and clear and outside==0))
        rows[height] = result
    return rows


def study(root, out):
    source = json.loads(checked(root/"e2d/scores.json",REPORTS["e2d"]).read_bytes())
    ref = json.loads(checked(root/"e2f/scores.json",REPORTS["e2f"]).read_bytes())
    groups = datasets(root/"e2d",source)
    val = groups["multi","val"]
    out.mkdir(parents=True)
    runs = {}
    for seed in SEEDS:
        frozen = ref["runs"][str(seed)]["delta"]
        name = f"delta-{seed}"
        fields,_ = replay(root/"e2f"/name,frozen,"delta")
        (out/name).mkdir()
        base = score(out/name,fields,val,frozen)
        if any(base[k]!=frozen[k] for k in ("rows","seen")):
            raise ValueError("delta replay mismatch")
        folder = out/f"local-{seed}"
        folder.mkdir()
        model,info = train(groups["multi","train"],seed,folder)
        solids = {k:v for k,v in fields.items() if k.endswith("-solid")}
        candidate = dict(solids)
        for h in ("tall","flat"):
            candidate[h+"-bored"],support = edit(model,solids[h+"-solid"])
        info["support_columns"] = int(support.sum())
        local = score(folder,candidate,val,frozen)
        local["editor"] = info
        for k in solids:
            if (folder/(k+"-0.f32")).read_bytes()!=(out/name/(k+"-0.f32")).read_bytes():
                raise ValueError("solid changed")
        shifted = shifted_probe(folder,model,solids,val)
        comparison = compare_axis(base,local)
        runs[seed] = dict(delta=base,local=local,shifted=shifted,comparison=comparison)
        atomic_bytes(folder/"run.json",json.dumps(runs[seed],allow_nan=False,indent=2).encode())
        print(seed,info,comparison,flush=True)
        if sum(p.stat().st_size for p in out.rglob("*") if p.is_file())>127*2**20:
            raise RuntimeError("disk limit")
    report = dict(format="paired-local-v1",baseline=REPORTS["e2f"],source=REPORTS["e2d"],
                  runs=runs,advance=all(r["comparison"]["improved"] for r in runs.values()))
    atomic_bytes(out/"scores.json",json.dumps(report,allow_nan=False,indent=2).encode())


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("out",type=Path)
    args = parser.parse_args()
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    study(args.root,args.out)

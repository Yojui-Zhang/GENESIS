"""E2k offline paired comparison. No optimizer, deployment or world writes."""
import argparse
import json
from pathlib import Path
from statistics import median

import numpy as np
import torch

from audit_bores import REPORTS, checked
from genesis_lite.io import atomic_bytes
from prepare_pairs import VARIANTS, prompts
from study_local import edit, network, paired_fields, score, shifted_probe
from study_pairs import (SEEDS, GeometryConfig, SpatialPrior, attribute_features,
                         compare, datasets)

BASELINE = "66a23447b2171ca3f0041e1864637a0aac6e65c22c36d3d2c6755aebc1c07b9f"
HEIGHTS = ("flat","tall")


def span(field):
    z = field.min(axis=(0,1)).astype(np.float64)
    active = np.flatnonzero(z<0)
    if not np.isfinite(z).all() or not active.size or active[0]==0 or active[-1]==len(z)-1:
        raise ValueError("expected bounded nonempty field")
    i,j = active[0],active[-1]
    return float(j-i + z[i]/(z[i]-z[i-1]) + z[j]/(z[j]-z[j+1]))


def calibrate(train, predictions):
    groups = paired_fields(train,"train")
    targets = [span(pair["solid"]) for key,pair in groups.items() if key.endswith("-flat")]
    if len(targets)!=9 or set(predictions)!=set(SEEDS):
        raise ValueError("incomplete training calibration")
    spans = [span(predictions[seed]["flat-solid"]) for seed in SEEDS]
    if min(targets+spans)<=1:
        raise ValueError("insufficient height")
    return dict(targets=targets,predicted=spans,scale=(median(targets)-1)/(median(spans)-1))


def resample(field, scale):
    n = field.shape[-1]
    if n%2 or not np.isfinite(scale) or not 0<scale<=1:
        raise ValueError("expected even grid and compression factor in (0,1]")
    center = (n-1)/2
    z = np.arange(n)-center
    src = center + np.sign(z)*(.5+(np.abs(z)-.5)/scale)
    src = src.clip(0,n-1)
    lo = src.astype(int)
    hi = np.minimum(lo+1,n-1)
    t = src-lo
    return ((1-t)*field[...,lo]+t*field[...,hi]).astype(field.dtype)


@torch.no_grad()
def predict_solids(root, seed, ref):
    path = checked(root/"e2f"/f"delta-{seed}"/"prior.pt",ref["checkpoint"])
    payload = torch.load(path,map_location="cpu",weights_only=True)
    model = SpatialPrior(GeometryConfig(**payload["config"]))
    model.load_state_dict(payload["state"])
    model.eval()
    fields = {}
    for height in HEIGHTS:
        key = height+"-solid"
        features = attribute_features(prompts("train",key)[:1],128,"cpu")
        fields[key] = model(features)[0,0].numpy()
    return fields


def compare_height(base, candidate, projections):
    check = compare(base,candidate)
    failures = []
    for group in (candidate,candidate["seen"]):
        if any(r["status"]!="static_pass" for r in group["rows"]):
            failures.append("static")
    for old,new in zip(base["rows"],candidate["rows"],strict=True):
        for k in ("topology","height","clear"):
            if old.get(k) and not new.get(k):
                failures.append(old["variant"]+"/"+k)
    for h in HEIGHTS:
        for k in ("wall_missing","spill"):
            if candidate["regions"][h][k]>base["regions"][h][k]:
                failures.append(h+"/"+k)
        old,new = base["shifted"][h],candidate["shifted"][h]
        if (new["status"]!="static_pass" or new["outside"] or
                any(old.get(k) and not new.get(k) for k in ("hit","height","topology","clear"))):
            failures.append(h+"/shift")
    for variant,diff in projections.items():
        if diff["xy"]:
            failures.append(variant+"/xy")
    if candidate["field_iou"]<base["field_iou"]:
        failures.append("IoU")
    check.update(projections=projections,failures=sorted(set(failures)),
                 protected=not failures and not check["lost"] and not check["unsafe"])
    return check


def study(root,out):
    source = json.loads(checked(root/"e2d/scores.json",REPORTS["e2d"]).read_bytes())
    report = json.loads(checked(root/"e2j/scores.json",BASELINE).read_bytes())
    if report["source"]!=REPORTS["e2d"] or report["baseline"]!=REPORTS["e2f"]:
        raise ValueError("unexpected E2j lineage")
    groups = datasets(root/"e2d",source)
    refs = {s:report["runs"][str(s)]["local"] for s in SEEDS}
    solids = {s:predict_solids(root,s,refs[s]) for s in SEEDS}
    calibration = calibrate(groups["multi","train"],solids)
    val = groups["multi","val"]
    out.mkdir(parents=True)
    runs = {}
    for seed in SEEDS:
        ref = refs[seed]
        original = root/"e2j"/f"local-{seed}"
        path = checked(original/"edit.pt",ref["editor"]["checkpoint"])
        model = network()
        model.load_state_dict(torch.load(path,map_location="cpu",weights_only=True)["state"])
        model.eval()
        runs[seed] = pair = {}
        snapshots = {}
        for arm in ("local","calibrated"):
            folder = out/f"{arm}-{seed}"
            folder.mkdir()
            current = dict(solids[seed])
            if arm=="calibrated":
                current["flat-solid"] = resample(current["flat-solid"],calibration["scale"])
            fields = dict(current)
            for h in HEIGHTS:
                fields[h+"-bored"],_ = edit(model,current[h+"-solid"])
            snapshots[arm] = fields
            run = score(folder,fields,val,ref)
            run["editor"] = ref["editor"]
            run["shifted"] = shifted_probe(folder,model,current,val)
            if arm=="local":
                if any(run[k]!=ref[k] for k in ref) or run["shifted"]!=report["runs"][str(seed)]["shifted"]:
                    raise ValueError("E2j score replay mismatch")
                for raw in folder.glob("*.f32"):
                    if raw.read_bytes()!=(original/raw.name).read_bytes():
                        raise ValueError("E2j field replay mismatch")
            pair[arm] = run
        projections = {}
        for v in VARIANTS:
            a,b = snapshots["local"][v],snapshots["calibrated"][v]
            if v.startswith("tall") and a.tobytes()!=b.tobytes():
                raise ValueError("high cylinder changed")
            projections[v] = {name:int(((a<0).any(axis)^(b<0).any(axis)).sum())
                              for axis,name in enumerate(("yz","xz","xy"))}
        pair["comparison"] = compare_height(pair["local"],pair["calibrated"],projections)
        atomic_bytes(out/f"run-{seed}.json",json.dumps(pair,allow_nan=False,indent=2).encode())
        if sum(p.stat().st_size for p in out.rglob("*") if p.is_file())>127*2**20:
            raise RuntimeError("disk limit")
        print(seed,pair["comparison"],flush=True)
    advance = (all(p["comparison"]["protected"] for p in runs.values()) and
               sum(p["calibrated"]["hit"]-p["local"]["hit"] for p in runs.values())>0)
    result = dict(format="paired-height-v1",baseline=BASELINE,source=REPORTS["e2d"],
                  calibration=calibration,runs=runs,advance=advance)
    atomic_bytes(out/"scores.json",json.dumps(result,allow_nan=False,indent=2).encode())


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("out",type=Path)
    args = parser.parse_args()
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    study(args.root,args.out)

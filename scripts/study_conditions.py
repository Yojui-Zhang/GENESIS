"""E2c: audit the deployed training lineage and probe wording sensitivity."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path

import numpy as np
import torch

from genesis_lite.gre.data import ShapeDataset, digest, records_at
from genesis_lite.gre.model import text_features
from genesis_lite.io import atomic_bytes
from study_refinement import E2A, EXPECTED, PROBE, SEEDS
from study_shape import MODEL, PROMPTS, run, shape_checks

TRAIN = MODEL.parent/"train"
VARIANTS = dict(original=PROMPTS, rewrite=dict(
    ring="circular hoop with a hole in the middle", sphere="perfectly round solid ball",
    column="upright elongated cylinder", disk="thin flat circular disc"),
    short=dict(ring="torus", sphere="sphere", column="tall cylinder", disk="flat cylinder"))
TARGETS = ("coarse", "fine", "critic")


def verify(paths):
    for path, expected in paths.items():
        if digest(Path(path)) != expected:
            raise ValueError(f"input changed: {path}")


def training():
    deploy = json.loads((MODEL/"manifest.json").read_text())
    hashes = {str(TRAIN/(k+".pt")):deploy[k+"_sha256"] for k in ("production","base","expected")}
    verify(hashes)
    bundle = torch.load(TRAIN/"production.pt", map_location="cpu", weights_only=True)
    root = TRAIN/"geometry"
    manifest = str(root/"manifest.jsonl")
    hashes[manifest] = bundle["data"][manifest]
    verify(hashes)
    for name in ("base", "expected"):
        path = TRAIN/(name+".pt")
        if hashlib.sha256(bundle[name]).hexdigest() != hashes[str(path)]:
            raise ValueError("embedded checkpoint mismatch")
        report = torch.load(path, map_location="cpu", weights_only=True)["report"]
        if report["manifest_sha256"] != hashes[manifest]:
            raise ValueError("training manifest mismatch")
        if name == "expected" and report["base_sha256"] != deploy["base_sha256"]:
            raise ValueError("wrong base")
    dataset = ShapeDataset(root, "train", deploy["config"]["resolution"])
    families = defaultdict(list)
    for i, record in enumerate(dataset.rows):
        prompt, field = dataset[i]
        x,y,z = np.ptp(np.argwhere(field < 0), axis=0)+1
        families[record.family].append((prompt, float(z/max(x,y))))
    coverage = {k:dict(n=len(v), prompts=sorted(set(p for p,_ in v)),
                       height_range=[min(h for _,h in v), max(h for _,h in v)]) for k,v in families.items()}
    return dict(hashes=hashes, splits=dict(Counter(r.split for r in records_at(root))),
                families=coverage, dim=deploy["config"]["text_dim"])


def similarities(coverage):
    known = sorted({p for family in coverage["families"].values() for p in family["prompts"]})
    queries = [p for group in VARIANTS.values() for p in group.values()]
    features = text_features(known+queries, coverage["dim"], torch.device("cpu"))
    cos = (features[len(known):] @ features.T).tolist()
    result = {}
    for text, scores in zip(queries, cos):
        i = int(np.argmax(scores[:len(known)]))
        result[text] = dict(seen=text in known, nearest=known[i], cosine=scores[i],
                            queries=dict(zip(queries, scores[len(known):])))
    return result


def target_checks(kind, targets):
    result = {}
    for name in TARGETS:
        obj = targets[name]
        if "rejected" in obj:
            result[name] = dict(hit=False, reason=obj["rejected"])
        else:
            e = obj["euler"]
            result[name] = shape_checks(kind, obj["xyz"], len(e)==1, sum(e))
    return result


def summarize(rows):
    lookup = {(r["variant"],r["kind"],r["seed"],r["budget"]):r for r in rows}
    if len(lookup) != len(rows) or len(rows) != 72:
        raise ValueError("incomplete or duplicate trials")
    result = {}
    for budget in (0,8):
        def sample(v,k,s):
            return lookup[v,k,s,budget]
        hits = {v:{k:sum(sample(v,k,s)["hit"] for s in SEEDS) for k in PROMPTS} for v in VARIANTS}
        stable = sum(all(sample(v,k,s)["hit"] for v in VARIANTS) for k in PROMPTS for s in SEEDS)
        pairs = [(sample("short","column",s),sample("short","disk",s)) for s in SEEDS]
        directional = sum(a["ratio"] > b["ratio"] for a,b in pairs
                          if a["status"] == b["status"] == "static_pass")
        result[budget] = dict(hits=hits, stable=stable, directional=directional,
                              both=sum(a["hit"] and b["hit"] for a,b in pairs))
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    out = parser.parse_args().out
    verify({str(E2A):EXPECTED})
    frozen = json.loads(E2A.read_text())
    controls = {(r["kind"],r["seed"],r["budget"]):r for r in frozen["rows"]}
    hashes = {**frozen["hashes"], str(PROBE):digest(PROBE), str(E2A):EXPECTED}
    verify(hashes)
    coverage = training()
    features = similarities(coverage)
    out.mkdir(parents=True)
    rows, targets = [], {}
    for variant, group in VARIANTS.items():
        for budget in (0,8):
            folder = out/f"{variant}-{budget}"
            folder.mkdir()
            for kind, prompt in group.items():
                for seed in SEEDS:
                    row = run(folder,kind,seed,budget,binary=PROBE,probe="baseline",prompt=prompt)
                    row.update(variant=variant, prompt=prompt)
                    rows.append(row)
                    if variant=="original" and row.get("mesh") != controls[kind,seed,budget]["mesh"]:
                        raise ValueError(f"failed E2a replay {kind} {seed} {budget}")
                    if row["status"]=="static_pass":
                        report = json.loads((folder/f"{kind}-{seed}-{budget}"/"report.json").read_text())
                        if report["prompt"]!=prompt or report["seed"]!=seed or report["iterations"]!=budget:
                            raise ValueError("wrong request")
                        measured = target_checks(kind, report["targets"])
                        if targets.setdefault(prompt,measured)!=measured:
                            raise ValueError("condition fields varied across seeds or budgets")
                    if sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) > 256*2**20:
                        raise RuntimeError("disk limit")
            print(variant, budget, len(rows), flush=True)
    verify({**hashes, **coverage["hashes"]})
    summary = summarize(rows)
    scores = dict(format="condition-probe-v1", hashes=hashes, training=coverage, features=features,
                  targets=targets, rows=rows, summary=summary, counts=dict(Counter(r["status"] for r in rows)))
    atomic_bytes(out/"scores.json", json.dumps(scores,allow_nan=False,indent=2).encode())
    print(summary, scores["counts"])


if __name__=="__main__":
    main()

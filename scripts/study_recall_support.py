"""C2. Freeze C1 readout, calibrate support on independent visible experiences."""
import argparse
import json
from pathlib import Path
import resource
import time

import numpy as np
import torch

from genesis_lite.io import digest
from genesis_lite.world.recall import EpisodicReadout
from scripts.r1b.data import publish, verify
from scripts.study_recall import GROUPS, SEEDS, episodes, interval


def distance(h, q, scale):
    return ((h[:, :, :16] - q.unsqueeze(1)) * scale).square().sum(-1).amin(1)


def assess(p, y, mask):
    hit = ((p >= .5) == y.bool()) & mask
    return dict(n=len(y), accepted=int(mask.sum()), correct=int(hit.sum()),
                wrong=int((mask & ~hit).sum()), rejected=int((~mask).sum()))


@torch.no_grad()
def study(root, out):
    torch.set_num_threads(2)
    start = time.monotonic()
    parent = json.loads((root/"result.json").read_bytes())
    if parent["protocol"] != "16355b1" or parent["seeds"] != list(SEEDS):
        raise ValueError("C1 parent required")
    rng = torch.Generator().manual_seed(72000)
    cal = [episodes(rng, 4096, g) for g in GROUPS[:2]]
    tests = {g: episodes(torch.Generator().manual_seed(73000+j), 1024, g)
             for j, g in enumerate(GROUPS)}
    out.mkdir(parents=True)
    raw, metrics, thresholds = {}, {}, {}
    for seed in SEEDS:
        name = f"episodic{seed}.pt"
        verify(root/name, root, parent["files"][name], 1 << 20)
        model = EpisodicReadout()
        model.load_state_dict(torch.load(root/name, weights_only=True, map_location="cpu"))
        scale = model.log_scale.exp()
        scales = {"raw": torch.ones_like(scale), "learned": scale}
        limits = {k: torch.quantile(torch.cat([distance(h, q, s) for h, q, _ in cal]), .95)
                  for k, s in scales.items()}
        thresholds[seed] = {k: float(v) for k, v in limits.items()}
        for g, (h, q, y) in tests.items():
            p = model(h, q).sigmoid()
            if g == "hidden":
                same, cue, opposite = episodes(torch.Generator().manual_seed(73004), 1024, "ordinary")
                if not (torch.equal(same, h) and torch.equal(cue, q) and
                        torch.equal(opposite, 1-y) and torch.equal(p, model(same, cue).sigmoid())):
                    raise ValueError("unobservable intervention affected prediction")
            high = (p >= .9) | (p <= .1)
            masks = {k: high & (distance(h, q, s) <= limits[k]) for k, s in scales.items()}
            raw[f"{g}/y"] = y.numpy()
            raw.setdefault(f"{g}/p", []).append(p.numpy())
            for k, m in dict(confidence=high, **masks).items():
                key = f"{g}/{k}"
                metrics.setdefault(key, []).append(assess(p, y, m))
                raw.setdefault(key, []).append(m.numpy())
    summary = {}
    for key, values in metrics.items():
        g = key.split("/")[0]
        correct = (np.array(raw[g+"/p"]) >= .5) == raw[g+"/y"]
        hits = np.array(raw[key]) & correct
        summary[key] = dict(hit=interval(hits.astype(float)),
                            coverage=interval(np.array(raw[key], float)),
                            delta_raw=interval(hits.astype(float) - (np.array(raw[g+"/raw"]) & correct)))
        print(key, [(v["accepted"], v["correct"]) for v in values])
    np.savez(out/"cases.npz", **raw)
    publish(out/"result.json", dict(protocol="0a17b57", parent=digest(root/"result.json"),
            cases=digest(out/"cases.npz"), script=digest(Path(__file__)), thresholds=thresholds,
            metrics=metrics, summary=summary, seconds=time.monotonic()-start,
            peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    study(args.root, args.out)

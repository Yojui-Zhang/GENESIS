"""C4 matched synthetic repeat reliability study. No updates to C1 or C2."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import resource
from time import perf_counter

import torch

from genesis_lite.io import digest, publish
from genesis_lite.world.recall_binding import Context, verified_batch
from genesis_lite.world.repeated import aggregate
from scripts.study_recall import GROUPS, episodes, interval
from scripts.study_recall_binding import C1, C2, encode, models, read
from scripts.study_recall_support import assess

CONDITIONS = {"independent": 0., "partial": .75, "copy": 1.}


def observations(seed, group, n=1024):
    rng = torch.Generator().manual_seed(seed)
    h, q, y = episodes(rng, n, group)
    stable = torch.cat((h[:, :, :8], q[:, None, :8]), dim=1)
    # Keep event-level noise. Vary only the new sensor noise, pairing all arms.
    noise = torch.randn(n, 4, 5, 16, generator=rng)
    noise[..., :8] *= .1
    noise[..., 8:] *= 3 if group == "shift" else 1
    for condition, rho in CONDITIONS.items():
        x = noise.clone()
        x[:, 1:] = rho*noise[:, :1]+math.sqrt(1-rho**2)*noise[:, 1:]
        x[..., :8] += stable[:, None]
        yield condition, x, h[:, :, 16:], y


def snapshot(contexts, cues, outcomes):
    h = torch.cat((cues[:, :4], outcomes), dim=2)
    packets, pins = encode(contexts, h, cues[:, 4])
    indices, history, query = verified_batch(packets, contexts, pins)
    if indices != list(range(len(contexts))):
        raise ValueError("lost C3 observation")
    return history, query


def evaluate(weights, contexts, group, condition, readings, outcomes, y):
    metrics, hits, first = {}, {}, {}
    for arm, cues in aggregate(readings).items():
        h, q = snapshot(contexts, cues, outcomes)
        results, correct = {}, []
        for seed, (net, limit) in weights.items():
            logits, mask = read(net, limit, h, q)
            if arm == "first":
                first[seed] = logits, mask
            elif condition == "copy" and not all(torch.equal(a, b) for a, b in
                                                 zip(first[seed], (logits, mask))):
                raise ValueError("copied observations changed output")
            if group == "ordinary":
                # The truth switches after acquisition. Nothing new is visible.
                other, accepted = read(net, limit, h, q)
                if not torch.equal(logits, other) or not torch.equal(mask, accepted):
                    raise ValueError("identical visible inputs changed prediction")
            if group == "novel":
                results[seed] = dict(n=len(y), accepted=int(mask.sum()), rejected=int((~mask).sum()))
            else:
                p = logits.sigmoid()
                results[seed] = assess(p, y, mask)
                correct.append(((p >= .5) == y.bool()) & mask)
                if group == "ordinary":
                    results[seed]["opposite_correct"] = assess(other.sigmoid(), 1-y, accepted)["correct"]
        metrics[arm] = results
        if correct:
            hits[arm] = torch.stack(correct).numpy().astype(float)
    paired = {arm: interval(hits["scaled"]-hits[arm]) for arm in ("first", "mean")} if hits else {}
    return dict(metrics=metrics, paired=paired)


def verdict(rows):
    def passes(condition):
        return all(10*r["correct"] >= 9*r["n"] for g in ("ordinary", "reversal", "shift")
                   for r in rows[g][condition]["metrics"]["scaled"].values())
    shift = rows["shift"]["independent"]
    delta = shift["paired"]["mean"]
    gains = all(20*(r["correct"]-shift["metrics"]["mean"][k]["correct"]) >= r["n"]
                for k, r in shift["metrics"]["scaled"].items())
    unseen = all(r["accepted"] == 0 for row in rows["novel"].values()
                 for r in row["metrics"]["scaled"].values())
    quality = {c: passes(c) for c in CONDITIONS}
    eligible = quality["independent"] and gains and delta[1] > 0 and unseen
    return dict(quality=quality, gain=bool(gains and delta[1] > 0), unseen=unseen,
                independent_eligible=bool(eligible), unknown_correlation=bool(eligible and all(quality.values())))


@torch.no_grad()
def run(root, out):
    torch.set_num_threads(2)
    start = perf_counter()
    out.mkdir(parents=True)
    weights = models(root)
    rows = {}
    for i, group in enumerate(GROUPS):
        contexts = [Context(1+i*1024+j, 1, 2, 5, 4, 5, 6) for j in range(1024)]
        rows[group] = {}
        for condition, x, outcomes, y in observations(75001+i, group):
            rows[group][condition] = evaluate(weights, contexts, group, condition, x, outcomes, y)
    sources = {p: digest(Path(p)) for p in ("genesis_lite/io.py", "genesis_lite/world/recall.py",
               "genesis_lite/world/recall_binding.py", "genesis_lite/world/repeated.py",
               "scripts/study_recall.py", "scripts/study_recall_support.py",
               "scripts/study_recall_binding.py", "scripts/study_repeated.py")}
    counts = {g: {c: r["metrics"] for c, r in conditions.items()} for g, conditions in rows.items()}
    fingerprint = sha256(json.dumps([sources, counts], sort_keys=True).encode()).hexdigest()
    report = dict(protocol="da3e138", c1=C1, c2=C2, sources=sources, rows=rows,
                  seeds=dict(zip(GROUPS, range(75001, 75006))), verdict=verdict(rows),
                  fingerprint=fingerprint, torch=str(torch.__version__), seconds=perf_counter()-start,
                  rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    publish(out/"result.json", report)
    print(fingerprint, report["verdict"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.root, args.out)

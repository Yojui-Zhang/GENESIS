"""C6. Synthetic private histories with interleaved updates and unseen queries."""
import argparse
from hashlib import sha256
import json
import math
from pathlib import Path
import resource
from time import perf_counter

import torch

from genesis_lite.io import digest, publish
from genesis_lite.world.recall_binding import Context
from genesis_lite.world.repeated import aggregate
from scripts.study_recall import interval, nearest
from scripts.study_recall_binding import C1, C2, models, read
from scripts.study_repeated import snapshot

SEEDS = {"ordinary": 77001, "shift": 77002}


def fixture(group, n=3072):
    known, other, *rest = paired_queries(group, n, SEEDS[group], (0.,))
    return known, other[0.], *rest


def paired_queries(group, n, seed, correlations):
    rng = torch.Generator().manual_seed(seed)
    keys = torch.randn(n, 4, 8, generator=rng)
    order = torch.rand(n, 4, generator=rng).argsort(1)
    ids = torch.tensor([0, 0, 1, 2])[order]
    query = torch.randint(3, (n,), generator=rng)
    outcomes = torch.randint(2, (n, 4), generator=rng).float()*2-1
    rows = torch.arange(n)
    first = (ids == 0).long().argmax(1)
    last = 3-(ids == 0).long().flip(1).argmax(1)
    outcomes[rows, last] = -outcomes[rows, first]
    target = 3-(ids == query[:, None]).long().flip(1).argmax(1)
    event_noise = .1*torch.randn(n, 5, 8, generator=rng)
    noise = torch.randn(n, 4, 5, 16, generator=rng)
    noise[..., :8] *= .1
    noise[..., 8:] *= 3 if group == "shift" else 1

    def observe(key):
        stable = torch.cat((keys[rows[:, None], ids], key[:, None]), dim=1)
        x = noise.clone()
        x[..., :8] += (stable+event_noise)[:, None]
        return aggregate(x)["scaled"]

    original = keys[rows, query]
    known = observe(original)
    others = {}
    for rho in correlations:
        if not 0 <= rho <= 1:
            raise ValueError("invalid key correlation")
        other = observe(rho*original+math.sqrt(1-rho**2)*keys[:, 3])
        other[:, :4] = known[:, :4]
        others[rho] = other
    return known, others, outcomes, ids, query, target


def predict(net, limit, h, q):
    """No event index, group or ground truth enters the readouts."""
    d = ((h[:, :, :16]-q[:, None])*net.log_scale.exp()).square().sum(-1)
    compatible = d <= limit
    nearest_id = 3-d.flip(1).argmin(1)
    last_id = 3-compatible.long().flip(1).argmax(1)
    rows = torch.arange(len(q))
    supported = compatible.any(1)
    logits, mask = read(net, limit, h, q)
    return {"last": h[:, -1, 16], "cosine": nearest(h, q)*2-1,
            "minimum": torch.where(supported, h[rows, nearest_id, 16], 0.),
            "recent": torch.where(supported, h[rows, last_id, 16], 0.),
            "learned": torch.where(mask, logits.sign(), 0.)}


def interventions(outcomes, target):
    changed = outcomes.clone()
    changed[torch.arange(len(target)), target] *= -1
    tail = outcomes.clone()
    tail[:, -1] *= -1
    return changed, tail


def measure(predictions, answer, masks):
    known, novel, changed, tail = predictions
    result = {"novel": dict(n=len(answer), accepted=int((novel != 0).sum()))}
    correct = known == answer
    for name, take in masks.items():
        row = dict(n=int(take.sum()), correct=int((take & correct).sum()),
                   wrong=int((take & (known == -answer)).sum()),
                   rejected=int((take & (known == 0)).sum()),
                   relevant_pair=int((take & correct & (changed == -answer)).sum()))
        if name != "last_related":
            row["irrelevant_pair"] = int((take & correct & (tail == answer)).sum())
        result[name] = row
    return result


def trial(group, weights):
    cues, novel, outcomes, _, query, target = fixture(group)
    n = len(query)
    answer = outcomes[torch.arange(n), target]
    changed, tail = interventions(outcomes, target)
    unrelated = target != 3
    masks = {"last_related": ~unrelated, "other_repeat": unrelated & (query == 0),
             "other_single": unrelated & (query != 0), "unrelated": unrelated}
    batches = []
    for branch, (x, y) in enumerate(((cues, outcomes), (novel, outcomes),
                                      (cues, changed), (cues, tail)), 1):
        contexts = [Context(SEEDS[group]*n+i, branch, 2, 5, 4, 5, 6) for i in range(n)]
        batches.append(snapshot(contexts, x, y[:, :, None]))
    counts, hits = {}, {}
    for seed, (net, limit) in weights.items():
        variants = [predict(net, limit, *batch) for batch in batches]
        counts[seed] = {}
        for arm, prediction in variants[0].items():
            counts[seed][arm] = measure([p[arm] for p in variants], answer, masks)
            hits.setdefault(arm, []).append((prediction[unrelated] == answer[unrelated]).float())
    hit = {k: torch.stack(v).numpy() for k, v in hits.items()}
    gains = {k: interval(hit["learned"]-v) for k, v in hit.items() if k != "learned"}
    return counts, gains


def verdict(counts, gains):
    quality, selective, unseen, beats_last = True, True, True, True
    for arms in counts.values():
        learned = arms["learned"]
        unseen &= learned["novel"]["accepted"] == 0
        for k, r in learned.items():
            if k == "novel":
                continue
            n = r["n"]
            quality &= n >= 300 and 10*r["correct"] >= 9*n and 100*r["wrong"] <= n
            selective &= 10*r["relevant_pair"] >= 9*n
            if k != "last_related":
                selective &= 10*r["irrelevant_pair"] >= 9*n
        row = learned["unrelated"]
        beats_last &= 5*(row["correct"]-arms["last"]["unrelated"]["correct"]) >= row["n"]
    necessary = all(gains[k][0] >= .02 and gains[k][1] > 0 for k in ("minimum", "recent"))
    return dict(quality=quality, selective=selective, unseen=unseen, beats_last=beats_last,
                neural_gain=bool(necessary), eligible=bool(quality and selective and unseen
                                                          and beats_last and necessary))


@torch.no_grad()
def run(root, out, *, study=trial, decide=verdict, seeds=SEEDS, protocol="88d4248", extra=()):
    torch.set_num_threads(2)
    start = perf_counter()
    out.mkdir(parents=True)
    weights = models(root)
    counts, gains = {}, {}
    for group in seeds:
        counts[group], gains[group] = study(group, weights)
    decisions = {g: decide(counts[g], gains[g]) for g in seeds}
    sources = {p: digest(Path(p)) for p in ("genesis_lite/io.py", "genesis_lite/world/recall.py",
               "genesis_lite/world/recall_binding.py", "genesis_lite/world/repeated.py",
               "scripts/study_recall.py", "scripts/study_recall_support.py",
               "scripts/study_recall_binding.py", "scripts/study_repeated.py", "scripts/study_interleaved.py", *extra)}
    fingerprint = sha256(json.dumps([sources, counts], sort_keys=True).encode()).hexdigest()
    report = dict(protocol=protocol, c1=C1, c2=C2, sources=sources, counts=counts,
                  seeds=seeds, gains=gains, verdict=decisions, fingerprint=fingerprint,
                  torch=str(torch.__version__), seconds=perf_counter()-start,
                  rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    publish(out/"result.json", report)
    print(fingerprint, decisions, report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.root, args.out)

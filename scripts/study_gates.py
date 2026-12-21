"""C7. Separate the cost of rejecting an event from the choice of readout."""
import argparse
from pathlib import Path

import torch

from genesis_lite.world.recall_binding import Context
from scripts.study_interleaved import paired_queries, run
from scripts.study_recall import interval
from scripts.study_repeated import snapshot

SEEDS = {"ordinary": 78001, "shift": 78002}
CORRELATIONS = (0., .8, .95, .99, 1.)


def matched(net, limit, h, q):
    logits, weights = net.with_attention(h, q)
    d = ((h[:, :, :16]-q[:, None])*net.log_scale.exp()).square().sum(-1)
    compatible = d <= limit
    support = compatible.any(1)
    p = logits.sigmoid()
    gates = {"D": support, "DC": support & ((p >= .9) | (p <= .1))}
    recent = 3-compatible.long().flip(1).argmax(1)
    selected = {"R": recent, "N": weights.argmax(1)}
    signs = {"R": h[torch.arange(len(h)), recent, 16], "N": logits.sign()}
    return gates, selected, signs


def score(result, target, answer, masks):
    gates, selected, signs = result
    hits, counts = {}, {}
    for name, mask in masks.items():
        counts[name] = {}
        for gate, accepted in gates.items():
            active = mask & accepted
            for reader, choice in selected.items():
                arm = reader+"_"+gate
                correct = active & (signs[reader] == answer)
                counts[name][arm] = dict(n=int(mask.sum()), answered=int(active.sum()),
                                         correct=int(correct.sum()), wrong=int((active & ~correct).sum()),
                                         index_hits=int((active & (choice == target)).sum()))
                if name == "unrelated":
                    hits[arm] = correct[mask].float()
    return counts, hits


def decompose(hits):
    return dict(selection_dc=hits["N_DC"]-hits["R_DC"],
                selection_d=hits["N_D"]-hits["R_D"],
                gate=hits["R_DC"]-hits["R_D"],
                combined=hits["N_DC"]-hits["R_D"])


def trial(group, weights):
    seed = SEEDS[group]
    x, other, outcomes, _, query, target = paired_queries(group, 3072, seed, CORRELATIONS)
    if not torch.equal(x, other[1.]):
        raise ValueError("alias differs from known input")
    n = len(query)
    unrelated = target != 3
    masks = dict(all=torch.ones_like(unrelated), last_related=~unrelated, unrelated=unrelated,
                 other_repeat=unrelated & (query == 0), other_single=unrelated & (query != 0))
    truth = outcomes[torch.arange(n), target]
    counts, paired, known = {}, {}, {}
    for branch, (rho, cues) in enumerate([(None, x), *other.items()], 1):
        contexts = [Context(seed*n+i, branch, 2, 5, 4, 5, 6) for i in range(n)]
        history, cue = snapshot(contexts, cues, outcomes[:, :, None])
        for key, (net, limit) in weights.items():
            result = matched(net, limit, history, cue)
            if rho is None:
                known[key] = result
                rows, hits = score(result, target, truth, masks)
                counts[key] = dict(known=rows, novel={})
                for k, delta in decompose(hits).items():
                    paired.setdefault(k, []).append(delta)
            else:
                if rho == 1. and not all(torch.equal(a[k], b[k])
                                         for a, b in zip(result, known[key], strict=True) for k in a):
                    raise ValueError("hidden identity affected prediction")
                counts[key]["novel"][str(rho)] = dict(n=n, **{
                    gate: int(active.sum()) for gate, active in result[0].items()})
    return counts, {k: interval(torch.stack(v).double().numpy()) for k, v in paired.items()}


def verdict(counts, gains):
    quality = unseen = True
    for row in counts.values():
        for group in row["known"].values():
            r = group["N_DC"]
            quality &= r["n"] >= 300 and 10*r["correct"] >= 9*r["n"] and 100*r["wrong"] <= r["n"]
        unseen &= all(v["DC"] == 0 for k, v in row["novel"].items() if k != "1.0")
    point, lower, _ = gains["selection_dc"]
    gain = bool(point >= .02 and lower > 0)
    return dict(quality=quality, unseen=unseen, gain=gain, eligible=quality and unseen and gain)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.root, args.out, study=trial, decide=verdict, seeds=SEEDS,
        protocol="0c068c4", extra=("scripts/study_gates.py",))

"""C5. Paired private readouts under fresh, stale and correlated observations."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import resource
from time import perf_counter

import torch

from genesis_lite.io import digest, publish
from genesis_lite.world.recall_binding import Context
from genesis_lite.world.repeated import aggregate, corroborate
from scripts.study_recall import episodes, interval
from scripts.study_recall_binding import C1, C2, models, read
from scripts.study_repeated import snapshot

SEEDS = {"ordinary": 76001, "shift": 76002, "novel": 76003}


def fixture(group, n=1024):
    rng = torch.Generator().manual_seed(SEEDS[group])
    # Use only C1's paired cue geometry and first three results.
    h, query, _ = episodes(rng, n, "reversal")
    if group == "novel":
        query = torch.randn(n, 16, generator=rng)
    stable = torch.cat((h[:, :, :8], query[:, None, :8]), dim=1)
    x = torch.randn(n, 4, 5, 16, generator=rng)
    x[..., :8] = stable[:, None]+.1*x[..., :8]
    if group == "shift":
        x[..., 8:] *= 3
    errors = torch.where(torch.rand(n, 4, generator=rng) < .1, -1., 1.)
    return x, h[:, :3, 16], errors


def majority(values):
    total = values.sum(1)
    return torch.where(total.abs() >= 2, total.sign(), 0.)


def predict(weights, contexts, cues, prior, votes):
    """Render only supported rows as C3 snapshots. Never insert a tie as a result."""
    ids = votes.nonzero().flatten()
    outputs = {seed: torch.zeros_like(votes) for seed in weights}
    if len(ids):
        outcomes = torch.cat((prior[ids], votes[ids, None]), dim=1)
        history, query = snapshot([contexts[i] for i in ids.tolist()], cues[ids], outcomes[:, :, None])
        for seed, (net, limit) in weights.items():
            logits, supported = read(net, limit, history, query)
            outputs[seed][ids] = torch.where(supported, logits.sign(), 0.)
    return outputs


def metrics(prediction, truth):
    accepted = prediction != 0
    row = dict(n=len(prediction), accepted=int(accepted.sum()), rejected=int((~accepted).sum()))
    if truth is not None:
        row.update(correct=int((prediction == truth).sum()),
                   wrong=int((accepted & (prediction != truth)).sum()),
                   hidden_flip_correct=int((prediction == -truth).sum()))
    return row


def compare(weights, contexts, cues, prior, old, fresh, roots, truth):
    votes = dict(old=majority(old), first=fresh[:, 0], majority=majority(fresh),
                 rooted=corroborate(fresh, roots))
    predictions = {}
    for key, vote in votes.items():
        # Exact same visible snapshot and same weights within this one comparison.
        match = next((k for k in predictions if torch.equal(votes[k], vote)), None)
        predictions[key] = (predictions[match] if match else
                            predict(weights, contexts, cues, prior, vote))
    rows = {arm: {s: metrics(p, truth) for s, p in outputs.items()}
            for arm, outputs in predictions.items()}
    rows["shortcut"] = metrics(votes["majority"], truth)
    if truth is not None:
        delta = torch.stack([(predictions["rooted"][s] == truth).float()
                             -(predictions["old"][s] == truth).float() for s in weights])
        rows["paired_gain"] = interval(delta.numpy())
    return rows


def trial(group, weights):
    x, prior, errors = fixture(group)
    n = len(x)
    distinct = torch.arange(1, 5).expand(n, -1)
    shared = torch.ones_like(distinct)
    common = errors[:, :1].expand_as(errors)
    scaled = aggregate(x)["scaled"]
    copied = aggregate(x[:, :1].expand_as(x))["scaled"]
    rows = {}
    for branch, sign in enumerate((1., -1.), 1):
        contexts = [Context(SEEDS[group]*n+i, branch, 2, 5, 4, 5, 6) for i in range(n)]
        current = sign*prior[:, 0]
        truth = None if group == "novel" else current
        arms = {}
        for name, cues, noise, roots in (
                ("same", scaled, common, shared), ("renamed", scaled, common, shared+100),
                ("independent", scaled, errors, distinct), ("hidden_common", scaled, common, distinct),
                ("copied_cues", copied, errors, distinct), ("missing", scaled, errors, None)):
            old = prior[:, :1]*noise
            fresh = current[:, None]*noise
            arms[name] = compare(weights, contexts, cues, prior, old, fresh, roots, truth)
        if arms["same"] != arms["renamed"]:
            raise ValueError("renaming changed decisions")
        rows["stable" if sign == 1 else "reversal"] = arms
    return rows


def verdict(rows):
    quality = gain = unseen = reject = True
    for group, branches in rows.items():
        for branch, arms in branches.items():
            for name in ("same", "renamed", "missing"):
                reject &= all(r["accepted"] == 0 for r in arms[name]["rooted"].values())
            arm = arms["independent"]
            for seed, r in arm["rooted"].items():
                if group == "novel":
                    unseen &= all(a["rooted"][seed]["accepted"] == 0 for a in arms.values())
                else:
                    quality &= 10*r["correct"] >= 9*r["n"] and 100*r["wrong"] <= r["n"]
                    if branch == "reversal":
                        gain &= (2*(r["correct"]-arm["old"][seed]["correct"]) >= r["n"]
                                 and arm["paired_gain"][1] > 0)
    return dict(quality=quality, gain=bool(gain), unseen=unseen, reject=reject,
                eligible=bool(quality and gain and unseen and reject))


@torch.no_grad()
def run(root, out):
    torch.set_num_threads(2)
    start = perf_counter()
    out.mkdir(parents=True)
    weights = models(root)
    rows = {g: trial(g, weights) for g in SEEDS}
    sources = {p: digest(Path(p)) for p in ("genesis_lite/io.py", "genesis_lite/world/recall.py",
               "genesis_lite/world/recall_binding.py", "genesis_lite/world/repeated.py",
               "scripts/study_recall.py", "scripts/study_recall_support.py",
               "scripts/study_recall_binding.py", "scripts/study_repeated.py", "scripts/study_sources.py")}
    counts = {g: {b: {a: {k: v for k, v in arm.items() if k != "paired_gain"}
                      for a, arm in arms.items()} for b, arms in branches.items()}
              for g, branches in rows.items()}
    fingerprint = sha256(json.dumps([sources, counts], sort_keys=True).encode()).hexdigest()
    report = dict(protocol="3441149", c1=C1, c2=C2, sources=sources, rows=rows,
                  seeds=SEEDS, verdict=verdict(rows), fingerprint=fingerprint,
                  torch=str(torch.__version__), seconds=perf_counter()-start,
                  rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    publish(out/"result.json", report)
    print(fingerprint, report["verdict"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    run(args.root, args.out)

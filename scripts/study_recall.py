"""C1 controlled private-history association, no policy or world side effects."""
import argparse
import json
from pathlib import Path
import resource
import time

import numpy as np
import torch
from torch.nn import functional as F

from genesis_lite.io import digest, save_checkpoint
from genesis_lite.world.recall import EpisodicReadout, RecurrentReadout
from scripts.r1b.data import publish

GROUPS = ("ordinary", "reversal", "shift", "novel", "hidden")
SEEDS = (17, 29, 43)


def episodes(rng, n, group):
    if group not in (*GROUPS, "train"):
        raise ValueError("unknown group")
    cues = torch.randn(n, 5, 16, generator=rng)
    outcomes = torch.randint(2, (n, 4), generator=rng).float() * 2 - 1
    i = torch.arange(n)
    pick = torch.randint(4, (n,), generator=rng)
    reverse = torch.rand(n, generator=rng) < (.5 if group == "train" else float(group == "reversal"))
    # Observe a second, opposite outcome for the first cue at the fourth event.
    cues[reverse, 3, :8] = cues[reverse, 0, :8]
    outcomes[reverse, 3] = -outcomes[reverse, 0]
    pick[reverse] = 3
    label = outcomes[i, pick].clone()
    if group == "hidden":
        label.neg_()
    if group == "novel":
        label = 2 * torch.randint(2, (n,), generator=rng).float() - 1
    else:
        cues[:, 4, :8] = cues[i, pick, :8]
    cues[:, :, :8] += .1 * torch.randn(n, 5, 8, generator=rng)
    if group == "shift":
        cues[:, :, 8:] *= 3
    return torch.cat([cues[:, :4], outcomes.unsqueeze(-1)], 2), cues[:, 4], (label + 1) / 2


def train(model, seed):
    rng = torch.Generator().manual_seed(seed)
    opt = torch.optim.Adam(model.parameters(), lr=.01)
    for _ in range(800):
        h, q, y = episodes(rng, 64, "train")
        opt.zero_grad()
        loss = F.binary_cross_entropy_with_logits(model(h, q), y)
        if not torch.isfinite(loss):
            raise ValueError("invalid training loss")
        loss.backward()
        opt.step()
    return model.eval()


def nearest(h, q, projection=None):
    def encode(x):
        if projection is None:
            return F.normalize(x, dim=-1)
        idx = (x @ projection).topk(8, dim=-1).indices
        return F.one_hot(idx, 128).sum(-2).float()
    score = (encode(h[:, :, :16]) * encode(q).unsqueeze(1)).sum(-1)
    # Latest wins ties.
    index = 3 - score.flip(1).argmax(1)
    return (h[torch.arange(len(h)), index, 16] + 1) / 2


def evaluate(p, y):
    high = (p >= .9) | (p <= .1)
    correct = (p >= .5) == (y > .5)
    return dict(n=len(p), correct=int(correct.sum()), accepted=int(high.sum()),
                wrong_accepted=int((high & ~correct).sum()), brier=float((p-y).square().mean()))


def interval(x):
    rng = np.random.default_rng(915)
    mean = np.mean(x, axis=0)
    draws = rng.choice(mean, size=(2000, len(mean))).mean(axis=1)
    return [float(mean.mean()), *np.quantile(draws, [.025, .975]).tolist()]


def main(out):
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    out.mkdir(parents=True)
    start = time.monotonic()
    test = {g: episodes(torch.Generator().manual_seed(61000 + j), 1024, g)
            for j, g in enumerate(GROUPS)}
    details, raw, costs = {}, {}, {}
    for seed in SEEDS:
        projection = torch.randn(16, 128, generator=torch.Generator().manual_seed(seed))
        models = {}
        for name, cls in (("episodic", EpisodicReadout), ("gru", RecurrentReadout)):
            torch.manual_seed(seed)
            tick = time.monotonic()
            model = train(cls(), seed)
            models[name] = model
            costs[f"{name}{seed}"] = dict(seconds=time.monotonic()-tick,
                                          parameters=sum(x.numel() for x in model.parameters()))
            save_checkpoint(model.state_dict(), out / f"{name}{seed}.pt")
        with torch.no_grad():
            for group, (h, q, y) in test.items():
                probs = dict(constant=torch.full_like(y, .5), cosine=nearest(h, q),
                             sparse=nearest(h, q, projection))
                for name, model in models.items():
                    probs[name] = model(h, q).sigmoid()
                for name, p in probs.items():
                    key = f"{group}/{name}"
                    details.setdefault(key, []).append(evaluate(p, y))
                    raw.setdefault(key, []).append(p.numpy())
                raw[group] = y.numpy()
                if group == "ordinary" and seed == 17:
                    model = models["episodic"]
                    torch.onnx.export(model, (h[:1], q[:1]), out/"recall.onnx", dynamo=False,
                                      input_names=["history", "query"], output_names=["logit"], opset_version=17)
                    torch.cat([h.flatten(1), q, model(h, q)[:, None]], 1).numpy().astype("<f4").tofile(out/"probe.f32")
    ci = {}
    for group, (_, _, y) in test.items():
        def scores(name):
            return ((np.array(raw[f"{group}/{name}"]) >= .5) == y.numpy()).astype(float)
        for name in probs:
            ci[f"{group}/{name}"] = dict(accuracy=interval(scores(name)),
                                        delta_cosine=interval(scores(name)-scores("cosine")))
    np.savez(out/"cases.npz", **raw)
    report = dict(protocol="16355b1", seeds=SEEDS, results=details, paired=ci, training=costs,
                  torch=str(torch.__version__), seconds=time.monotonic()-start,
                  peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
                  files={p.name: digest(p) for p in out.iterdir()},
                  code={str(p): digest(p) for p in (Path(__file__).relative_to(Path.cwd()),
                        Path("genesis_lite/world/recall.py"))})
    publish(out/"result.json", report)
    for k, v in ci.items():
        print(k, np.round(v["accuracy"], 4), "accepted", [r["accepted"] for r in details[k]])


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    main(parser.parse_args().out)

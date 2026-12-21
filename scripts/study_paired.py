"""R3b: same-asset semantic and masked geometry development controls."""
import argparse
from copy import deepcopy
from io import BytesIO
import json
from pathlib import Path
import resource
import time

import numpy as np
import torch
from torch import nn
from torch.nn import functional as F

from scripts.audit_sharing import checked, require
from scripts.r1b.data import (AUDIT, DATA, PIN, components, near_edges, publish,
                              records, selection, verify)

ARMS = ("S0", "S1", "S2", "S3", "stop_class", "stop_shape", "mismatch")
INPUTS = "9a8e847653c29416b422e7d691a199efd7538a34a9b28664852d61957c54c252"


def masked(fields):
    occupancy = (.5 - fields * 15.5).clamp(0, 1)
    blocks = F.avg_pool3d(occupancy[:, None], 4)
    return torch.cat((blocks[..., :3], blocks[..., 5:]), -1).flatten(1), blocks[..., 3:5].flatten(1)


def dataset():
    pins = json.loads(checked(PIN, INPUTS))["sha256"]
    for path in (DATA/"manifest.json", AUDIT):
        verify(path, Path("."), pins[str(path)])
    train = records(DATA, "train")
    chosen = [train[i] for i in selection(DATA, AUDIT, "clean")]
    dev = records(DATA, "val")
    require((len(chosen), len(dev)) == (241, 36), "split")
    rows, fields = [], []
    for row in chosen + dev:
        src = row["source"]
        data = checked(DATA/src["id"]/"field.npy", row["hashes"]["field.npy"], 1 << 20)
        field = np.load(BytesIO(data), allow_pickle=False)
        require(field.shape == (32,)*3 and field.dtype == np.float32 and np.isfinite(field).all(), "field")
        fields.append(field)
        rows.append(src)
    fields = np.stack(fields)
    groups = components(rows, near_edges(fields))
    excluded = {r["id"] for group in groups if any(s["split"] == "train" for s in group)
                for r in group if r["split"] == "val"}
    labels = sorted({r["source"]["object"] for r in chosen})
    require(len(labels) == 18, "class count")
    x, y = masked(torch.from_numpy(fields))
    classes = torch.tensor([labels.index(r["object"]) for r in rows])
    keep = [i for i, r in enumerate(rows) if r["split"] == "val" and r["id"] not in excluded]
    require(keep, "empty development set")
    return ((x[:241], classes[:241], y[:241]), (x[keep], classes[keep], y[keep]),
            [rows[i]["id"] for i in keep], sorted(excluded))


class Paired(nn.Module):
    def __init__(self, arm):
        super().__init__()
        require(arm in ARMS, "arm")
        self.arm = arm
        self.shared = arm not in ("S0", "S1")
        self.first = nn.Sequential(nn.Linear(384, 64), nn.SiLU())
        self.second = nn.Sequential(nn.Linear(64, 64), nn.SiLU())
        self.other_first = self.first if self.shared else deepcopy(self.first)
        self.other_second = self.second if arm == "S3" else deepcopy(self.second)
        self.label = nn.Linear(64, 18)
        self.shape = nn.Linear(64, 128)

    def forward(self, x, reuse=True):
        a = self.first(x)
        b = a if reuse and self.shared else self.other_first(x)
        u = self.second(a.detach() if self.arm == "stop_class" else a)
        v = u if reuse and self.arm == "S3" else self.other_second(
            b.detach() if self.arm == "stop_shape" else b)
        return self.label(u), self.shape(v).sigmoid(), a, b


def gradient_norm(loss, params):
    gradients = torch.autograd.grad(loss, params, retain_graph=True, allow_unused=True)
    return sum(g.square().sum().item() for g in gradients if g is not None)**.5


@torch.no_grad()
def evaluate(model, dev, ids):
    x, labels, target = dev
    calls = []
    hooks = [layer.register_forward_hook(lambda *args: calls.append(1))
             for layer in {model.first, model.other_first}]
    try:
        logits, pred, *_ = model(x)
        count = len(calls)
        calls.clear()
        raw, fresh, *_ = model(x, reuse=False)
        require(count == (1 if model.shared else 2) and len(calls) == 2, "forward calls")
        require(torch.equal(logits, raw) and torch.equal(pred, fresh), "recompute")
    finally:
        for hook in hooks:
            hook.remove()
    mse = (pred-target).square().mean(1)
    ce = F.cross_entropy(logits, labels, reduction="none")
    require(torch.isfinite(mse).all() and torch.isfinite(ce).all(), "evaluation")
    return dict(first_calls=[count, len(calls)], correct=int((logits.argmax(1) == labels).sum()),
                mse=mse.mean().item(), worst_shape=[ids[int(mse.argmax())], mse.max().item()],
                worst_class=[ids[int(ce.argmax())], ce.max().item()])


def mismatch_all(labels):
    order = labels.argsort(stable=True)
    shift = int(labels.bincount().max())
    wrong = torch.empty_like(labels)
    wrong[order] = labels[order].roll(shift)
    require((wrong != labels).all() and torch.equal(labels.bincount(), wrong.bincount()), "mismatch")
    return wrong


def trial(arm, seed, train, dev, ids):
    start = time.monotonic()
    torch.manual_seed(seed)
    model = Paired(arm)
    opt = torch.optim.AdamW(model.parameters(), lr=.003, weight_decay=.01)
    x, labels, target = train
    if arm == "mismatch":
        labels = labels.roll(1)
    batches = torch.randint(len(x), (120, 32), generator=torch.Generator().manual_seed(seed))
    norms = {}
    for step, idx in enumerate(batches):
        opt.zero_grad(set_to_none=True)
        logits, pred, a, b = model(x[idx])
        cls, geo = F.cross_entropy(logits, labels[idx]), 10*F.mse_loss(pred, target[idx])
        if step == 0:
            for name, layer in model.named_children():
                if layer in (model.label, model.shape):
                    continue
                values = [gradient_norm(loss, list(layer.parameters())) for loss in (cls, geo)]
                active = [v > 0 for v in values]
                expected = [not name.startswith("other"), name.startswith("other")]
                if name == "first" and model.shared:
                    expected = [arm != "stop_class", arm != "stop_shape"]
                if name == "second" and arm == "S3":
                    expected = [True, True]
                require(active == expected, "gradient path")
                norms[name] = values
        loss = cls + geo
        if arm == "S1":
            loss = loss + .1*F.mse_loss(a, b)
        require(torch.isfinite(loss), "nonfinite loss")
        loss.backward()
        opt.step()
    metrics = evaluate(model.eval(), dev, ids)
    return dict(**metrics, norms=norms, seconds=time.monotonic()-start,
                trainable=sum(p.numel() for p in model.parameters()))


def supplement(runs, train, dev, ids, excluded):
    old = json.loads(checked(Path("docs/results_reuse/r3b.json"),
                             "23dac533bd465d0ff1c6be945619b443f5ae8edd3587f171701aa10198a47f84"))
    require(old["dev"] == ids and old["excluded"] == excluded and old["pins"] == INPUTS
            and old["torch"] == torch.__version__, "reference")
    wrong = mismatch_all(train[1])
    require(old["changed_labels"] == int((train[1] != train[1].roll(1)).sum()), "labels")
    for seed, arms in runs.items():
        for arm, metrics in arms.items():
            prior = old["runs"][str(seed)][arm]
            require(metrics == dict(prior, seconds=metrics["seconds"]), "replay")
    return dict(replayed=True, changed=len(wrong), runs={
        seed: trial("S2", seed, (train[0], wrong, train[2]), dev, ids) for seed in runs})


def study(out, extra=False):
    start = time.monotonic()
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    train, dev, ids, excluded = dataset()
    runs = {seed: {arm: trial(arm, seed, train, dev, ids) for arm in ARMS} for seed in (17, 29, 43)}
    control = supplement(runs, train, dev, ids, excluded) if extra else None
    result = dict(pins=INPUTS, torch=torch.__version__, dev=ids, excluded=excluded, runs=runs,
                  changed_labels=int((train[1] != train[1].roll(1)).sum()),
                  seconds=time.monotonic()-start, peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    if extra:
        result["supplement"] = control
    require(result["seconds"] <= 180 and result["peak_kib"] <= 2*1024**2
            and len(json.dumps(result, indent=2))+1 <= 32 << 20, "budget")
    publish(out, result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--supplement", action="store_true")
    args = parser.parse_args()
    study(args.out, args.supplement)

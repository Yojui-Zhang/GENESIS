"""Frozen R1c/d development replay. No updates or held-out assets."""
import argparse
import json
from pathlib import Path
import resource
import time

import torch

from genesis_lite.gre.layers.forms import FormFlow, learning_batch
from genesis_lite.gre.layers.global_forms import fine_batch, load_shape_codec
from genesis_lite.io import digest
from scripts.r1b.data import CODEC, DATA, FINE, pinned, publish, verify
from scripts.train_forms import encoded

BASELINE = Path("docs/results_reuse/r1b.json")
SEEDS = (17, 29, 43)


def paired_inputs():
    cpu = torch.device("cpu")
    val = learning_batch(DATA, "val", cpu)
    if len(val.objects) != 36 or any(obj == val.objects[i-2] for i, obj in enumerate(val.objects)):
        raise ValueError("invalid mismatch")
    z = encoded(load_shape_codec(CODEC), fine_batch(DATA, FINE, "val", cpu))
    noise = torch.randn((4, *z.shape), generator=torch.Generator().manual_seed(20261216))
    return z, val.words, noise


def compare(model, batch, ckpt, ablate):
    latent, words, noises = batch
    z = (latent - ckpt["mean"]) / ckpt["std"]
    trials = ["matched", "wrong", "empty"]
    if ablate:
        trials.append("bypass")
    losses = {k: [] for k in trials}
    changes = {k: [] for k in trials}
    power = []
    for i, t in enumerate((.1, .4, .7, .9)):
        c = words[:, i]
        x = torch.lerp(noises[i], z, torch.full((len(z), 1, 1, 1, 1), t))
        phase = torch.full((len(z),), t)
        target = z - noises[i]
        y = model(x, phase, c)
        power.append(y.square().flatten(1).mean(1))
        outputs = dict(matched=y, wrong=model(x, phase, c.roll(2, 0)),
                       empty=model(x, phase, torch.zeros_like(c)))
        if ablate:
            layer = getattr(model.exchange, "ff", None) or model.exchange
            handle = layer.register_forward_hook(lambda _, args, output: args[0])
            try:
                outputs["bypass"] = model(x, phase, c)
            finally:
                handle.remove()
        for key, pred in outputs.items():
            losses[key].append((pred-target).square().flatten(1).mean(1))
            changes[key].append((pred-y).square().flatten(1).mean(1))
    energy = torch.stack(power).mean()
    if not torch.isfinite(energy) or energy <= 0:
        raise ValueError("invalid output")
    base = torch.stack(losses["matched"]).mean(0)
    report = {"loss": float(base.mean())}
    for k in trials[1:]:
        delta = torch.stack(losses[k]).mean(0)-base
        report[k] = dict(delta=float(delta.mean()), increased=int((delta > 0).sum()),
                         rms=float((torch.stack(changes[k]).mean()/energy).sqrt()),
                         per_case=delta.tolist())
    return report


@torch.no_grad()
def run(root, out):
    start = time.monotonic()
    pinned()
    batch = paired_inputs()
    old = json.loads(BASELINE.read_bytes())["results"]
    report = {}
    for key, meta in old.items():
        path = root/key
        verify(path/"best.pt", root, meta["model"])
        verify(path/"last.pt", root, meta["last"])
        item = torch.load(path/"best.pt", map_location="cpu", weights_only=True)
        last = torch.load(path/"last.pt", map_location="cpu", weights_only=True)
        net = FormFlow.from_checkpoint(item).eval()
        row = {}
        for name, state in (("ema", item["state"]), ("last", last["net"])):
            net.load_state_dict(state)
            row[name] = compare(net, batch, item, True)
        if abs(row["ema"]["loss"] - meta["val"]) > 1e-5:
            raise ValueError(f"failed replay {key}")
        report[key] = row
        print(key, *(round(row["ema"][k]["rms"], 7) for k in ("wrong","empty","bypass")),
              row["ema"]["wrong"]["delta"], flush=True)
    publish(out, dict(protocol="682c30a", baseline=digest(BASELINE), results=report,
                      seconds=time.monotonic()-start, peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    run(args.root, args.out)

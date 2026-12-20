"""Check short-run pairing, restart state and the frozen seed-17 deployment probes."""
import argparse
import json
from pathlib import Path
import re

import torch

from genesis_lite.io import digest
from scripts.r1b.data import publish, pinned, CODEC, DATA, FINE, PROMPTS


def same(a, b):
    if type(a) is not type(b):
        return False
    if isinstance(a, torch.Tensor):
        return a.dtype == b.dtype and torch.equal(a, b)
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[k], b[k]) for k in a)
    if isinstance(a, (list, tuple)):
        return len(a) == len(b) and all(same(i, j) for i, j in zip(a, b))
    return a == b


def summarize(root, native):
    pinned()
    split = root/"split.json"
    if digest(split) != "404dca5f527bb47a977fb903bc51ad91b8386c15294987126c7d8ccbf9266db1":
        raise ValueError("different split")
    cfg = dict(format="patch-flow-v1", width=32, batch=16, epochs=320, device="cpu",
               data=digest(DATA/"manifest.json"), fine=digest(FINE/"manifest.json"), subset="clean",
               codec=digest(CODEC), prompts=digest(PROMPTS), region_attention=True,
               indices=json.loads(split.read_bytes())["train_indices"])
    arms = dict(base={}, swiglu=dict(region_swiglu=True), plain=dict(region_variant="plain"),
                modulated=dict(region_variant="modulated"))
    results = {}
    for seed in (17, 29, 43):
        rng = None
        for arm, opts in arms.items():
            name = arm+str(seed)
            path = root/name
            def read(p):
                return torch.load(p, weights_only=True, map_location="cpu")
            last, best = read(path/"last.pt"), read(path/"best.pt")
            if not (last["config"] == best["config"] == dict(cfg, seed=seed, **opts)
                    and last["steps"] == 80 and last["epoch"] == best["epoch"] == 5
                    and same(last["average"], best["state"])):
                raise ValueError(name+" changed training")
            if rng is not None and not same(rng, last["cpu_rng"]):
                raise ValueError("unpaired draws")
            rng = last["cpu_rng"]
            if name == "swiglu17" and not same(last, read(root/"resume17/last.pt")):
                raise ValueError("restart drift")
            usage = (root/(name+"-5.time")).read_text()
            log = (root/(name+"-5.log")).read_text().splitlines()
            if len(log) != 6 or json.loads(log[-1])["val"] != best["score"]:
                raise ValueError("incomplete run")
            row = dict(parameters=int(log[0].split()[-1]), val=best["score"],
                       seconds=json.loads(log[-1])["seconds"],
                       rss_kib=int(re.search(r"resident set size \(kbytes\): (\d+)", usage)[1]),
                       model=digest(path/"best.pt"), last=digest(path/"last.pt"))
            if seed == 17:
                deployed = native/arm/"deploy"
                manifest = json.loads((deployed/"manifest.json").read_bytes())
                check = [json.loads(s) for s in (native/arm/"verify.log").read_text().splitlines()
                         if s.startswith("{")]
                if (manifest["source"]["flow"] != row["model"] or
                        manifest["production_sha256"] != digest(native/arm/"production.pt") or
                        [r["seed"] for r in check] != [42, 43] or
                        any(r["field_max"] > 1e-5 or r["sign_changes"] for r in check)):
                    raise ValueError("native parity failure")
                row.update(native=check, deploy=digest(deployed/"manifest.json"))
            results[name] = row
    return dict(protocol="16355b1", split=digest(split), binary=digest(Path("build/runtime/bin/genesis-run")),
                restart=True, paired_rng=True, torch=str(torch.__version__), results=results)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    args = parser.parse_args()
    report = summarize(args.root/"pilot", args.root/"native")
    publish(args.root/"report.json", report)
    for k, v in report["results"].items():
        print(k, v["parameters"], v["val"], v["seconds"], v["rss_kib"])

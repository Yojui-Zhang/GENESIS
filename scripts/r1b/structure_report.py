"""Compare fixed-endpoint R1d to the R1b development reference."""
import argparse
import json
from pathlib import Path
import re

import torch

from genesis_lite.gre.layers.forms import FormFlow
from genesis_lite.gre.layers.structure_flow import CHANNELS, VERSION
from genesis_lite.io import digest
from scripts.r1b.data import publish, pinned, verify
from scripts.r1b.diagnose import BASELINE, SEEDS, compare, paired_inputs
from scripts.r1b.report import same


def check_pair(reference, state, item):
    cfg = dict(reference["config"])
    del cfg["region_attention"]
    cfg.update(backbone=VERSION, width=CHANNELS)
    if not (cfg == state["config"] == item["config"] and state["epoch"] == item["epoch"] == 5
            and reference["steps"] == state["steps"] == 80
            and same(state["average"], item["state"]) and same(reference["cpu_rng"], state["cpu_rng"])):
        raise ValueError("unpaired structure flow")


@torch.no_grad()
def report(base, root):
    pinned()
    batch = paired_inputs()
    original = json.loads(BASELINE.read_bytes())
    binary = Path("build/runtime/bin/genesis-run")
    verify(binary, Path("build"), original["binary"])
    rows = {}
    for seed in SEEDS:
        old = original["results"][f"base{seed}"]
        ref = base/f"base{seed}"/"last.pt"
        verify(ref, base, old["last"])
        def read(path):
            return torch.load(path, weights_only=True, map_location="cpu")
        model = root/str(seed)/"best.pt"
        item = read(model)
        check_pair(read(ref), read(model.with_name("last.pt")), item)
        net = FormFlow.from_checkpoint(item).eval()
        net.load_state_dict(item["state"])
        scores = compare(net, batch, item, False)
        usage = (root/f"{seed}.time").read_text()
        rss = int(re.search(r"resident set size \(kbytes\): (\d+)", usage)[1])
        n = sum(p.numel() for p in net.parameters())
        if abs(scores["loss"]-item["score"]) > 1e-5 or abs(n/old["parameters"]-1) > .1:
            raise ValueError("invalid replay or size")
        rows[seed] = dict(model=digest(model), reference=old["val"], parameters=n, rss_kib=rss,
                          seconds=json.loads((root/f"{seed}.log").read_text().splitlines()[-1])["seconds"],
                          **scores)
    path = root/"deploy"/"manifest.json"
    deployed = json.loads(path.read_bytes())
    if (deployed["source"]["flow"] != rows[17]["model"]
            or deployed["production_sha256"] != digest(root/"production.pt")):
        raise ValueError("unpaired native model")
    for key, sha in deployed["files"].items():
        verify(path.parent/key, path.parent, sha)
    log = (root/"verify.log").read_text().splitlines()
    cases = [json.loads(line) for line in log if line.startswith('{"seed":')]
    parity = ([x["seed"] for x in cases] == [42, 43] and len(log) == 6 and
              all(x["field_max"] <= 1e-5 and x["sign_changes"] == 0 for x in cases))
    improvement = 1 - sum(r["loss"] for r in rows.values())/sum(r["reference"] for r in rows.values())
    passed = (parity and improvement >= .01 and
              all(r["rss_kib"] < 6*1024**2 and r["loss"] < r["reference"] and r["wrong"]["delta"] > 0
                  for r in rows.values()))
    return dict(protocol="682c30a", results=rows, improvement=improvement, parity=parity,
                native=cases, passed=passed, manifest=digest(path), binary=digest(binary),
                baseline=digest(BASELINE), log=digest(root/"verify.log"))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("base", type=Path)
    p.add_argument("root", type=Path)
    args = p.parse_args()
    result = report(args.base, args.root)
    publish(args.root/"report.json", result)
    for seed, r in result["results"].items():
        print(seed, r["loss"], r["wrong"]["delta"], r["wrong"]["rms"], r["rss_kib"])
    print(result["improvement"], result["parity"], result["passed"])

"""WP-D/R5a: isolated CPU epoch-boundary restart of the unmodified GENESIS trainer."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import subprocess
import sys
import time

import numpy as np
import torch

from genesis_lite.io import digest, publish

PROTOCOL = "5aced2b5c026d276e7e7821053ab1d93f39c75c556e7646b31ccd102aa04fb02"
SEEDS, UNITS = (17, 29, 43), (4096, 65536)
CAP = 128 << 20
KEYS = {"config", "epoch", "steps", "net", "best", "average", "opt", "lr", "rng", "cpu_rng", "gpu_rng"}


def fixture(folder):
    """All bytes are generated here. The ID prefix and labels are legacy loader requirements."""
    folder.mkdir()
    t = np.linspace(-1., 1., 32, dtype=np.float32)
    x, y, z = np.meshgrid(t, t, t, indexing="ij")
    rows = []
    for i, key in enumerate(("bar stool", "step stool", "folding chair")):
        ident = f"njc-household-{i:05d}"
        item = folder/ident
        item.mkdir()
        v = np.sqrt((x-.12*i)**2 + ((1+.13*i)*y)**2 + ((.75+.17*i)*z)**2)-(.33+.07*i)
        np.save(item/"field.npy", v.astype("float32"), allow_pickle=False)
        recipe = f"R5a private synthetic fixture {i}; not external household data"
        src = dict(id=ident, split="train" if i < 2 else "val", object=key, caption=recipe,
                   origin="GENESIS synthetic restart fixture", sha256=hashlib.sha256(recipe.encode()).hexdigest())
        rows.append(dict(source=src, hashes={"field.npy":digest(item/"field.npy")}))
    value = dict(format="household-tsdf-v1", side=32, axis="x,-z,y", records=rows,
                 purpose="synthetic checkpoint engineering only; legacy label and ID namespace")
    publish(folder/"manifest.json", value)
    return digest(folder/"manifest.json")


def truth(value, message):
    if not value:
        raise ValueError(message)


def compare(a, b):
    """Exact typed state; return a diagnostic max over numeric leaves, no tolerance."""
    if type(a) is not type(b):
        return False, None
    if isinstance(a, torch.Tensor):
        if (a.shape != b.shape or a.dtype != b.dtype or not torch.isfinite(a).all()
                or not torch.isfinite(b).all()):
            return False, None
        err = (a.double()-b.double()).abs().max().item() if a.numel() else 0.
        return torch.equal(a, b), err
    if isinstance(a, (dict, tuple, list)):
        if isinstance(a, dict):
            if set(a) != set(b):
                return False, None
            pairs = ((a[k], b[k]) for k in a)
        else:
            if len(a) != len(b):
                return False, None
            pairs = zip(a, b)
        result = [compare(v, w) for v, w in pairs]
        return all(r[0] for r in result), max((r[1] for r in result if r[1] is not None), default=0.)
    if isinstance(a, (int, float)) and not isinstance(a, bool):
        if not math.isfinite(a) or not math.isfinite(b):
            return False, None
        return a == b, float(abs(a-b))
    return a == b, None


def exact_files(a, b):
    with Path(a).open("rb") as x, Path(b).open("rb") as y:
        while True:
            u, v = x.read(1 << 20), y.read(1 << 20)
            if u != v:
                return False
            if not u:
                return True


def checked_manifest(bundle, original, unit, trusted):
    m = json.loads((bundle/"manifest.json").read_text())
    total = original.stat().st_size
    truth((m["size"], m["shard_bytes"], m["sha256"]) == (total, unit, trusted), "bundle header")
    truth(len(m["parts"]) == (total+unit-1)//unit, "shard count")
    with original.open("rb") as stream:
        for i, entry in enumerate(m["parts"]):
            chunk = stream.read(unit)
            name = f"part-{i:05d}.bin"
            truth(chunk and entry == dict(name=name, size=len(chunk), sha256=hashlib.sha256(chunk).hexdigest())
                  and chunk == (bundle/name).read_bytes(), "nonmatching shard")
        truth(not stream.read(1), "source was not exhausted")
    return len(m["parts"])


def train(call, dataset, folder, seed, log, *extra):
    output = call("scripts.train_forms", dataset, folder, "--device", "cpu", "--width", 16,
                  "--batch", 2, "--epochs", 2, "--seed", seed, *extra)
    with log.open("x") as f:
        f.write(output)
    record = [json.loads(line) for line in output.splitlines() if line.startswith("{")]
    truth(record, "trainer produced no epoch metrics")
    return [{k:s[k] for k in ("epoch", "train", "val", "metrics")} for s in record]


def state(path, epoch, seed, data_sha):
    """This loader is used ONLY on our own generated training checkpoints."""
    v = torch.load(path, map_location="cpu", weights_only=True)
    cfg = v["config"]
    truth(set(v) == KEYS and v["steps"] == v["epoch"] == epoch, "restart fields or cursor")
    truth((cfg["seed"], cfg["width"], cfg["epochs"], cfg["batch"], cfg["device"], cfg["data"],
           cfg["format"]) == (seed, 16, 2, 2, "cpu", data_sha, "metric-field-codec-v1"), "configuration")
    truth(v["net"] and v["opt"]["state"] and v["lr"] and v["rng"] and v["cpu_rng"].numel()
          and v["average"] is None and v["gpu_rng"] is None, "inactive/active state contract")
    return v


def trial(out, dataset, data_sha, seed, call):
    folder = out/f"seed-{seed}"
    folder.mkdir()
    base, stopped = folder/"continuous", folder/"stopped"
    uninterrupted = train(call, dataset, base, seed, folder/"continuous.log")
    prefix = train(call, dataset, stopped, seed, folder/"stopped.log", "--stop-after", 1)
    first = stopped/"last.pt"
    truth([s["epoch"] for s in uninterrupted] == [1, 2] and prefix == uninterrupted[:1], "prefix")
    state(first, 1, seed, data_sha)
    final = state(base/"last.pt", 2, seed, data_sha)
    trusted = digest(first)
    rows = []
    for unit in UNITS:
        bundle, replay = folder/f"pack-{unit}", folder/f"resume-{unit}"
        replay.mkdir()
        target = replay/"last.pt"
        produced = call("genesis_lite.checkpoint_shards", "pack", first, bundle, "--shard-bytes", unit).strip()
        n = checked_manifest(bundle, first, unit, trusted)
        recovered = call("genesis_lite.checkpoint_shards", "restore", bundle, target,
                         "--expected-sha256", trusted).strip()
        restored_sha = digest(target)
        truth(produced == recovered == trusted == restored_sha and exact_files(target, first), "restore bytes")
        log = train(call, dataset, replay, seed, folder/f"resume-{unit}.log", "--resume")
        actual = state(target, 2, seed, data_sha)
        fields = {k:compare(actual[k], final[k]) for k in sorted(KEYS)}
        metrics = compare(log, uninterrupted[1:])
        rows.append(dict(shard_bytes=unit, shards=n, restored_bytes=first.stat().st_size,
                         restored_sha256=restored_sha, original_bytes_equal=True,
                         fields={k:{"exact":v[0], "max_abs":v[1]} for k,v in fields.items()},
                         next_update=dict(train=log[-1]["train"], val=log[-1]["val"],
                                          metrics=log[-1]["metrics"], exact=metrics[0], max_abs=metrics[1]),
                         passed=all(v[0] for v in fields.values()) and metrics[0]))
    truth(digest(first) == trusted, "stopped input changed")
    return dict(seed=seed, data_sha256=data_sha, stopped_sha256=trusted, steps=[1, 2],
                prefix_exact=True, rows=rows, passed=all(r["passed"] for r in rows))


def run(out):
    protocol = Path("docs/R5A_PROTOCOL.md")
    truth(digest(protocol) == PROTOCOL, "unrecognized frozen protocol")
    sources = ("genesis_lite/checkpoint_shards.py", "genesis_lite/io.py", "scripts/study_checkpoint_shards.py",
               "scripts/train_forms.py", "genesis_lite/gre/layers/forms.py", "genesis_lite/gre/data.py",
               "genesis_lite/gre/model.py", "configs/household_prompts.json")
    source_sha = {n:digest(Path(n)) for n in sources}
    out.mkdir(mode=0o700)   # only a new generation; never overwrite research results
    start = time.monotonic()
    os.sched_setaffinity(0, sorted(os.sched_getaffinity(0))[:2])
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    env = dict(os.environ, OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
               NUMEXPR_NUM_THREADS="1", CUDA_VISIBLE_DEVICES="", USE_TF="0", HF_HUB_OFFLINE="1",
               PYTHONDONTWRITEBYTECODE="1")
    env.pop("PYTHONPATH", None)
    def size():
        return sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    def call(module, *args):
        budget = 180-(time.monotonic()-start)
        truth(budget > 0 and size() < CAP, "budget exceeded")
        cmd = [sys.executable, "-B", "-m", module, *map(str, args)]
        return subprocess.run(cmd, env=env, timeout=budget, capture_output=True, text=True, check=True).stdout
    dataset = out/"synthetic"
    data_sha = fixture(dataset)
    rows = []
    issues = []
    for seed in SEEDS:
        try:
            rows.append(trial(out, dataset, data_sha, seed, call))
        except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as e:
            # Keep completed rows, local state and logs. No reruns or protocol changes.
            issue = e.stderr[-800:] if isinstance(e, subprocess.CalledProcessError) and e.stderr else str(e)
            issues.append({"seed":seed, "error":issue})
            break
    self_peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    child_peak = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    secs = time.monotonic()-start
    files = size()
    checks = dict(time=secs <= 180, rss=self_peak+child_peak <= 4*1024**2, output=files < CAP,
                  sources=all(digest(Path(n)) == h for n,h in source_sha.items()),
                  protocol=digest(protocol) == PROTOCOL)
    result = dict(protocol_sha256=PROTOCOL, sources=source_sha, data_sha256=data_sha,
                  torch=str(torch.__version__), numpy=np.__version__, python=sys.version.split()[0],
                  cpu_affinity_count=len(os.sched_getaffinity(0)), subprocess_threads=1,
                  wall_seconds=secs, max_rss_parent_kib=self_peak, max_rss_child_kib=child_peak,
                  combined_rss_upper_bound_kib=self_peak+child_peak, bytes_before_report=files,
                  checks=checks, rows=rows, issues=issues,
                  passed=len(rows)==len(SEEDS) and all(r["passed"] for r in rows) and all(checks.values()) and not issues,
                  scope="offline CPU byte storage; epoch boundaries only; EMA, CUDA, multi-host and native deployment untested")
    encoded_size = len((json.dumps(result, sort_keys=True, indent=2)+"\n").encode())
    if files + encoded_size > CAP:
        result["checks"]["output"] = False
        result["passed"] = False
    publish(out/"report.json", result)
    print(result["passed"], len(rows), f"{secs:.2f}s", self_peak+child_peak, size(), flush=True)
    return result["passed"]


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    raise SystemExit(0 if run(p.parse_args().out) else 1)

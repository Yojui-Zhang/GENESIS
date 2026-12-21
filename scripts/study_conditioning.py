"""R3a. Split only the prompt-dependent branches of the pinned P5 velocity graph."""
import argparse
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import resource
import subprocess
import time

import onnx

from genesis_lite.io import digest
from scripts.audit_sharing import audit, checked, graph_counts, graph_inputs, require
from scripts.r1b.data import publish
from scripts.study_surface_identity import MODEL

BIN = Path("build/r2/runtime/genesis-sharing-probe")
REFERENCE = "bf630beb0154fbe60ba8c46b10bc1313c3f675a284dff46e4ea33a5607b2c2ba"
BOUNDARY = ["/text/text.2/Gemm_output_0", "/spatial/Gemm_output_0"]
ARMS = {"original": 0, "recompute": 0, "reuse": 9216, "fallback": 1}


def check_partition(original, pieces):
    def weights(model):
        return {t.name: t.SerializeToString() for t in model.graph.initializer}

    seen = {}
    for part in pieces:
        onnx.checker.check_model(part)
        subset = weights(part)
        require(not seen.keys() & subset.keys(), "duplicated initializer")
        seen.update(subset)
    require(seen == weights(original), "lost or altered initializer")


def split(model):
    inferred = onnx.shape_inference.infer_shapes(model)
    projection = onnx.utils.Extractor(inferred).extract_model(["c"], BOUNDARY)
    dynamic = onnx.utils.Extractor(inferred).extract_model(["z", "t", *BOUNDARY], ["v"])
    check_partition(inferred, (projection, dynamic))
    require([n.op_type for n in projection.graph.node if n.op_type != "Constant"]
            == ["Mul", "Gemm", "Sigmoid", "Mul", "Gemm", "Gemm"], "projection changed")
    return {"projection.onnx": projection, "dynamic.onnx": dynamic}


def export(folder, manifest, pieces):
    folder.mkdir()
    config = deepcopy(manifest)
    files = config["files"]
    del files["velocity.onnx"]
    for name, pin in files.items():
        with (folder/name).open("xb") as f:
            f.write(checked(MODEL/name, pin))
    for name, model in pieces.items():
        with (folder/name).open("xb") as f:
            f.write(model.SerializeToString())
        files[name] = digest(folder/name)
    publish(folder/"manifest.json", config)
    return {name: dict(**graph_counts(model), sha=files[name]) for name, model in pieces.items()}


def command(model, dest, prompt, seed):
    return [BIN, model, prompt, dest, "--threads", "1", "--steps", "16", "--seed", str(seed),
            "--material", "oak", "--views", "1", "--size", "128", "--coarse-only",
            "--guidance", "1.5", "--slope-offset"]


def environment(budget):
    env = dict(os.environ, GENESIS_ORT_THREADS="1", GENESIS_SHARED_BYTES=str(budget))
    env.pop("GENESIS_PROBE_SWAP", None)
    return env


def run(model, dest, arm, case):
    start = time.monotonic()
    proc = subprocess.run(command(model, dest, case["prompt"], case["seed"]),
                          env=environment(ARMS[arm]), timeout=30, capture_output=True, text=True)
    elapsed = time.monotonic()-start
    if proc.returncode:
        return dict(passed=False, code=proc.returncode, error=proc.stderr[:160])
    report = json.loads((dest/"report.json").read_bytes())
    trace = report["conditioning"]
    ref = case["runs"][0]
    files = {"mesh": "mesh.obj", "maps": "material.f32", "field": "field.f32", "first": "view_0000.png"}
    same = {key: digest(dest/file) == ref[key] for key, file in files.items()}
    steps = trace["steps"]
    ok = (elapsed <= 30 and 0 < report["peak_rss_kib"] <= 1024**2 and all(same.values())
          and report["diagnostic_only"] is True and report["collision"]["status"] == "PASS" and len(steps) == 32
          and trace["split"] == (arm != "original") and trace["reserved"] == (9216 if arm == "reuse" else 0)
          and trace["projections"] == (2 if arm == "reuse" else 32))
    return dict(passed=ok, outputs=same, steps=steps, calls=len(steps), projections=trace["projections"],
                retained=trace["reserved"], ms=elapsed*1000, native_ms=report["total_ms"],
                inference_ms=report["inference_ms"], peak_kib=report["peak_rss_kib"])


def negatives(out, model):
    bad = out/"bad-model"
    bad.mkdir()
    for name in ("manifest.json", "dynamic.onnx", "projection.onnx"):
        (bad/name).write_bytes((model/name).read_bytes())
    with (bad/"projection.onnx").open("ab") as f:
        f.write(b"x")
    results = {}
    for key, reason in (("digest", "asset digest mismatch"), ("swap", "conditioning mismatch"),
                        ("budget", "GENESIS_SHARED_BYTES")):
        dest = out/key
        env = environment("-1" if key == "budget" else 9216)
        if key == "swap":
            env["GENESIS_PROBE_SWAP"] = "1"
        proc = subprocess.run(command(bad if key == "digest" else model, dest, "bar stool", 42),
                              env=env, timeout=30, capture_output=True, text=True)
        results[key] = (proc.returncode == 1 and reason in proc.stderr and not dest.exists()
                        and not list(out.glob(key+".stage-*")))
    return results


def study(out):
    start = time.monotonic()
    out.mkdir()
    manifest, graphs = graph_inputs()
    inventory = audit(manifest, graphs)
    pieces = split(graphs["velocity.onnx"])
    folder = out/"split"
    inventory["extracted"] = export(folder, manifest, pieces)
    refs = json.loads(checked(Path("docs/results_reuse/r2a.json"), REFERENCE))["cases"]
    require([(r["prompt"], r["seed"]) for r in refs]
            == [(p, s) for p in ("bar stool", "table vase", "folding chair") for s in (42, 43, 44)], "matrix")
    cases = []
    for i, ref in enumerate(refs):
        order = list(ARMS)
        order = order[i%4:]+order[:i%4]
        runs = {}
        for arm in order:
            try:
                runs[arm] = run(MODEL if arm == "original" else folder, out/f"{i}-{arm}", arm, ref)
            except subprocess.TimeoutExpired:
                runs[arm] = dict(passed=False, unknown="timeout")
        baseline = runs["original"].get("steps")
        for r in runs.values():
            steps = r.pop("steps", None)
            r["same_steps"] = steps is not None and steps == baseline
            if steps:
                r["trace_sha"] = sha256("".join(steps).encode()).hexdigest()
        cases.append(dict(prompt=ref["prompt"], seed=ref["seed"], order=order, runs=runs,
                          passed=all(r["passed"] and r["same_steps"] for r in runs.values())))
    rejected = negatives(out, folder)
    elapsed = time.monotonic()-start
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    passed = (all(c["passed"] for c in cases) and all(rejected.values()) and elapsed <= 240
              and size <= (512 << 20) and peak <= 4*1024**2)
    publish(out/"results.json", dict(inventory=inventory, binary=digest(BIN), onnx=onnx.__version__,
                                     cases=cases, rejected=rejected, seconds=elapsed, peak_kib=peak,
                                     bytes_before_summary=size, passed=passed))
    return passed


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    raise SystemExit(0 if study(parser.parse_args().out) else 1)

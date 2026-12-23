"""R14 N offline runner. Neither the plan nor an asset supplies a pathname or a command."""
import argparse
from collections import Counter
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
PINS = json.loads((ROOT / "docs/R14/N/FROZEN.json").read_bytes())
SEEDS = (17, 29, 43)
ENGINE = ROOT / "build/r14-n/runtime/genesis-sections"
CONVERTER = ROOT / "build/r14-n/r14-n-plan"
MAX_BYTES = 512 * 1024**2
NATIVE_STATUS = {0: "PASS", 2: "FAIL", 3: "UNVERIFIED"}


class EvidenceError(ValueError):
    """An unexpected condition must never turn into a valid asset."""


def check(cond, code):
    if not cond:
        raise EvidenceError(code)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def sha(path):
    check(path.is_file() and not path.is_symlink(), "missing_or_linked_artifact")
    return digest(path.read_bytes())


def encoded(obj):
    return (json.dumps(obj, ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False)
            + "\n").encode()


def new(path, data):
    with path.open("xb") as f:
        f.write(data)


def parse(s):
    def unique(pairs):
        out = {}
        for k, v in pairs:
            check(k not in out, "duplicate_key")
            out[k] = v
        return out
    def nonfinite(_):
        raise EvidenceError("nonfinite")
    return json.loads(s, object_pairs_hook=unique, parse_constant=nonfinite)


def assets():
    common = subprocess.check_output(["git", "-C", ROOT, "rev-parse", "--git-common-dir"], text=True).strip()
    return (ROOT / common).resolve().parent


def check_tools():
    model = assets() / "workspace/ed/section-model"
    for file, key in ((ENGINE, "engine"), (CONVERTER, "converter"), (model/"manifest.json", "model_manifest")):
        check(sha(file) == PINS[key], "frozen_" + key + "_mismatch")
    manifest = parse((model/"manifest.json").read_bytes())
    for name, expect in manifest["files"].items():
        check(name == Path(name).name and sha(model/name) == expect, "model_file_mismatch")
    return model


def transport(raw, seed):
    """Preserve input order/IDs only; all geometric values come from the native converter."""
    check(seed in SEEDS, "unsupported_seed")
    check(len(raw) <= 2**22, "input_limit")
    lines = raw.splitlines()
    check(0 < len(lines) <= 48 and all(len(x) <= 65536 for x in lines), "batch_limit")
    # Raw bytes to the converter, not re-serialized Python objects: duplicate/numeric types survive.
    conv = subprocess.run([CONVERTER, str(seed)], input=b"\n".join(lines)+b"\n",
                          capture_output=True, timeout=10, check=True)
    converted = [parse(x) for x in conv.stdout.splitlines()]
    check(len(converted) == len(lines), "converter_count")
    rows = []
    for line, c in zip(lines, converted):
        try:
            obj = parse(line.decode("utf-8"))
        except (ValueError, UnicodeError, RecursionError):
            obj = None
        ident = obj.get("id") if isinstance(obj, dict) and isinstance(obj.get("id"), str) else None
        good = obj is not None and c["id"] == ident and isinstance(ident, str) and bool(ident)
        # JsonCpp 1.7 removes the decimal point on exact real numbers; preserve the
        # section-request-v1 distance types for byte-stable direct/adapted seals.
        if good and c["status"] == "REQUEST":
            req = c["request"]
            for key in ("center","axes"):
                req[key] = [float(x) for x in req[key]]
            for group, fields in (("pin",("radius","gap","growth")),("wall",("minimum","allowance","half_depth"))):
                for key in fields:
                    req[group][key] = float(req[group][key])
        rows.append((line, obj, ident, c if good else {"status": "NO_CALL", "reason": "invalid_json_or_id"}))
    counts = Counter(x[2] for x in rows if x[2] is not None)
    return [(line, obj, ident, {"status": "NO_CALL", "reason": "duplicate_id"} if counts[ident] > 1 else c)
            for line, obj, ident, c in rows]


def measure(folder, r, req, plan):
    import numpy as np
    import trimesh
    from study_mouth import trace
    from study_refit import capacity
    for name, key in (("mesh.obj", "mesh"), ("gauge/mesh.obj", "gauge"), ("coarse.f32", "field")):
        check(sha(folder/name) == r[key + "_sha256"], "artifact_digest_mismatch")
    pitch = r["grid_pitch"]
    check(pitch == 2/23 and r["world_commit"] is False and r["meters_per_unit"] is None, "scope_or_scale")
    check(r["topology"] is True and r["components"] == [0] and r["pin_check"]["status"] == "PASS"
          and r["static"]["status"] == "PASS", "native_checks_missing")
    mesh = trimesh.load_mesh(folder/"mesh.obj", process=False)
    check(mesh.is_watertight and np.isfinite(mesh.vertices).all(), "mesh_invalid")
    center, axes = np.asarray(req["center"]), req["axes"]
    d = plan["half_depth"]/1000
    n = math.ceil(8*d)
    levels = np.arange(-n, n+1) * d / n
    rays, counts, _ = trace(mesh.vertices/pitch - [*center, 0], mesh.faces, levels)
    check(counts.shape == (2*n+1, 128) and (counts > 0).all() and not (counts % 2).any()
          and np.isfinite(rays).all(), "incomplete_independent_section")
    widths = np.diff(rays, axis=2)
    wall = float(widths.min())
    dep = r["depth_check"]
    delta = abs(wall - dep["min_wall"])
    # Account for offset exactly once, even though section-request-v1 folds it into pin.gap.
    free = capacity(mesh, center, pitch)
    margin = free - (plan["radius"] + plan["gap"] + plan["offset"])/1000*pitch
    support = r["support"]["max_shift"]
    check(dep["planes"] == len(levels) and dep["rays"] == 128 and
          delta <= 1e-6 and abs(free-r["channel_radius"]) <= 1e-10, "native_metric_disagreement")
    check(wall >= plan["wall"]/1000 and margin > 1e-10 and 0 <= support <= 1, "unsafe_native_pass")
    theta = np.arange(128)*math.pi/64
    def mae(uv):
        ideal = 1/np.hypot(np.cos(theta)/uv[0], np.sin(theta)/uv[1])
        return float(abs(rays[n, :, 0] - ideal).mean())
    err_original, err_effective = mae(axes), mae(r["effective_axes"])
    return dict(planes=len(levels), azimuths=128, min_wall_grid=wall, native_wall_delta_grid=delta,
                margin_m_research=margin, original_mae_grid=err_original, effective_mae_grid=err_effective,
                original_mae_mm_research=err_original*pitch*1000, effective_mae_mm_research=err_effective*pitch*1000,
                volume_research=float(mesh.volume), support_displacement_grid=support, physical_properties=None)


def witness(slot, req, plan):
    rpath = slot/"native/report.json"
    invocation = parse((slot/"exit.json").read_bytes())
    check(invocation["returncode"] in NATIVE_STATUS, "engine_execution_failed")
    parts = invocation["stdout"].split()
    seal = sha(rpath)
    check(len(parts) == 2 and parts[0] == seal, "receipt_digest_mismatch")
    r = parse(rpath.read_bytes())
    check(r["request"] == req and r["manifest_sha256"] == PINS["model_manifest"] and
          r["world_commit"] is False and parts[1] == r["status"] == NATIVE_STATUS[invocation["returncode"]],
          "receipt_binding_mismatch")
    val = dict(status=r["status"], reason=r.get("reason"), report_sha256=seal,
               native_ms=r["elapsed_ms"], native_peak_kib=r["peak_kib"],
               product_bytes=sum(p.stat().st_size for p in (slot/"native").rglob("*") if p.is_file()))
    if r["status"] == "PASS":
        val["metrics"] = measure(slot/"native", r, req, plan)
        val["mesh_sha256"] = r["mesh_sha256"]
    else:
        folder = slot/"native"
        check(not any(folder.rglob("*.obj")) and not any(k in r for k in ("mesh_sha256","gauge_sha256")),
              "rejected_mesh_exposed")
        if (folder/"coarse.f32").exists():
            check(sha(folder/"coarse.f32") == r["field_sha256"], "field_digest_mismatch")
    return val


def base_receipt(index, ident, line, seed):
    return dict(id=ident, seed=seed, row_index=index, input_row_sha256=digest(line),
                status="NO_CALL", reason=None, request_sha256=None, report_sha256=None, mesh_sha256=None,
                metrics=None, invoked=False, material="unknown", engine_sha256=PINS["engine"],
                converter_sha256=PINS["converter"], manifest_sha256=PINS["model_manifest"])


def inv(slot, model, req):
    p = subprocess.run([ENGINE, model, PINS["model_manifest"], slot/"request.json", slot/"native","--receipt"],
                       capture_output=True, text=True, timeout=30)
    new(slot/"exit.json", encoded(dict(returncode=p.returncode,stdout=p.stdout.strip())))
    if p.stderr:
        new(slot/"stderr.txt", p.stderr.encode())


def tool_sources():
    return {str(f):sha(ROOT/f) for f in ("native/runtime/r14_n_plan.cpp","scripts/r14_n_run.py",
                                     "scripts/study_mouth.py","scripts/study_refit.py")}


def process(plans, seed, out, verify=False):
    source = plans.read_bytes()
    model = check_tools()
    rows = transport(source, seed)
    if verify:
        meta = parse((out/"run.json").read_bytes())
        check(meta["pins"] == PINS and meta["source_code"] == tool_sources() and meta["source_sha256"] == digest(source) and meta["seed"] == seed
              and meta["receipts_sha256"] == sha(out/"receipts.jsonl"), "run_binding_mismatch")
    else:
        out.mkdir(mode=0o700, parents=False, exist_ok=False)
    receipts, stop, native_calls = [], None, 0
    start = time.monotonic()
    for index, (line, obj, ident, c) in enumerate(rows):
        row = base_receipt(index, ident, line, seed)
        slot = out/f"row-{index:03}"
        if c["status"] == "NO_CALL":
            check(not slot.exists(), "unexpected_noncreate_artifact")
            row["reason"] = c["reason"]
        elif stop:
            row.update(status="UNVERIFIED", reason="not_executed_after_stop")
        else:
            req, plan = c["request"], obj["plan"]
            row.update(request_sha256=digest(encoded(req)), nominal_gap_milli=plan["gap"], offset_milli=plan["offset"])
            try:
                if not verify:
                    slot.mkdir(); new(slot/"request.json", encoded(req))
                check(sha(slot/"request.json") == row["request_sha256"], "request_digest_mismatch")
                row["invoked"] = True
                native_calls += 1
                if not verify:
                    inv(slot, model, req)
                row.update(witness(slot, req, plan))
            except (EvidenceError, KeyError, OSError, ValueError, subprocess.SubprocessError, ArithmeticError) as exc:
                if verify:
                    raise
                reason = str(exc) if isinstance(exc, EvidenceError) else type(exc).__name__
                row.update(status="UNVERIFIED", reason="evidence_stop:" + reason)
                stop = reason
        receipts.append(row)
    data = b"".join(encoded(r) for r in receipts)
    if verify:
        check(data == (out/"receipts.jsonl").read_bytes() and meta["native_calls"] == native_calls
              and not meta["evidence_stop"], "frozen_receipts_changed")
        return meta
    new(out/"receipts.jsonl", data)
    total = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    if total > MAX_BYTES:
        stop = "disk_budget"
    meta = dict(source_sha256=digest(source), receipts_sha256=digest(data), pins=PINS, seed=seed, records=len(rows),
                native_calls=native_calls, source_code=tool_sources(), counts=dict(Counter(r["status"] for r in receipts)), evidence_stop=stop,
                product_bytes_excluding_meta=total, elapsed_s=time.monotonic()-start,
                worker_peak_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
    new(out/"run.json", encoded(meta))
    return meta


def main():
    p = argparse.ArgumentParser(__doc__)
    p.add_argument("--plans", type=Path, required=True); p.add_argument("--seed", type=int, choices=SEEDS, required=True)
    p.add_argument("--out", type=Path, required=True); p.add_argument("--verify", action="store_true")
    a = p.parse_args()
    plans, out = a.plans.resolve(strict=True), a.out.absolute()
    os.chdir(ROOT)
    # No input-controlled shell, no change to host-wide CPU settings.
    if hasattr(os, "sched_getaffinity"):
        os.sched_setaffinity(0, sorted(os.sched_getaffinity(0))[:2])
    cap = 4*1024**3
    _, hard = resource.getrlimit(resource.RLIMIT_AS)
    resource.setrlimit(resource.RLIMIT_AS, (cap if hard<0 else min(cap, hard), hard))
    for k in ("OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","BLIS_NUM_THREADS","NUMEXPR_NUM_THREADS"):
        os.environ[k] = "1"
    os.environ.update(OMP_NUM_THREADS="2", GENESIS_ORT_THREADS="2", GENESIS_SHARED_BYTES="65536", PYTHONDONTWRITEBYTECODE="1")
    meta = process(plans, a.seed, out, a.verify)
    print(json.dumps(meta, ensure_ascii=False))
    return int(bool(meta["evidence_stop"]))


if __name__ == "__main__":
    sys.exit(main())

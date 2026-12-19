"""Verify E2n field and topology parity. Reusable request runner for E3–E5 studies."""
import argparse
from collections import Counter
import json
from pathlib import Path
import subprocess

import numpy as np

from audit_bores import checked
from export_sections import HEIGHT_REPORT
from prepare_pairs import digest
from study_sections import BASE, SEEDS, write
from study_span import SOURCE

BIN = Path("build/ed/runtime/genesis-sections")
BUNDLE = Path("workspace/ed/section-model")
PIN = Path("configs/studio_sections.sha256")
CODES = {"PASS": 0, "FAIL": 2, "UNVERIFIED": 3}


def bundle():
    checksum, name = PIN.read_text().split()
    if checked(BUNDLE/"manifest.json", checksum) != Path(name):
        raise ValueError("unexpected section bundle")
    return checksum


def request(seed, height, axes=None, center=(0, 0), fixed=False, **options):
    payload = dict(format="section-request-v1", seed=seed, height=height,
                   profile="fixed" if fixed else "solid" if axes is None else "scaled", **options)
    if fixed or axes is not None:
        payload["center"] = list(center)
    if not fixed and axes is not None:
        payload["axes"] = list(axes)
    return payload


def run(folder, req):
    folder.mkdir()
    write(folder/"request.json", req)
    dest = folder/"candidate"
    checksum = bundle()
    proc = subprocess.run([BIN, BUNDLE, checksum, folder/"request.json", dest],
                          timeout=20, text=True, capture_output=True)
    if proc.returncode not in CODES.values():
        raise RuntimeError(f"{folder} section runner failed: {proc.stderr}")
    r = json.loads((dest/"report.json").read_bytes())
    if (r["request"] != req or r["world_commit"] is not False or r["manifest_sha256"] != checksum
            or proc.returncode != CODES[r["status"]] or proc.stdout.strip() != r["status"]):
        raise ValueError("native receipt mismatch")
    checked(dest/"coarse.f32", r["field_sha256"])
    if proc.returncode == 0:
        checked(dest/"mesh.obj", r["mesh_sha256"])
        if "pin" in req:
            checked(dest/"gauge/mesh.obj", r["gauge_sha256"])
    elif any(dest.rglob("*.obj")) or "mesh_sha256" in r:
        raise ValueError("failed mesh escaped isolation")
    return r


def cases(root):
    legacy = json.loads(checked(root/"e2k/scores.json", BASE).read_bytes())
    sections = json.loads(checked(root/"e2l/scores.json", SOURCE).read_bytes())
    spans = json.loads(checked(root/"e2m/scores.json", HEIGHT_REPORT).read_bytes())
    for seed in SEEDS:
        s = str(seed)
        for row in legacy["runs"][s]["calibrated"]["rows"]:
            h, kind = row["variant"].split("-")
            if kind == "solid" and row["template"] == 0:
                f = root/"e2k"/f"calibrated-{seed}"/f"{h}-solid-0.f32"
                yield request(seed, h), f, row
        for row in sections["runs"][s]["rows"]:
            for arm in ("fixed", "scaled"):
                f = root/"e2l"/s/(row["id"]+"-"+arm+".f32")
                yield request(seed, row["height"], row["axes"], row["center"], arm == "fixed"), f, row[arm]
        for row in spans["runs"][s]["rows"]:
            f = root/"e2m"/s/(row["id"]+"-requested.f32")
            yield request(seed, row["height"], row["axes"], row["center"]), f, row["requested"]


def parity(root, out):
    out.mkdir(parents=True)
    rows = []
    for i, (req, path, ref) in enumerate(cases(root)):
        if "field" in ref:
            checked(path, ref["field"])
        name = f"case-{i:03}"
        r = run(out/name, req)
        before = np.fromfile(path, "<f4")
        after = np.fromfile(out/name/"candidate/coarse.f32", "<f4")
        error = float(np.abs(after-before).max())
        signs = int(((after < 0) != (before < 0)).sum())
        ok = (error <= 1e-5 and signs == 0 and ref["status"] == "static_pass"
              and r.get("static", {}).get("status") == "PASS" and r["components"] == [ref["euler"]]
              and r["status"] == ("PASS" if ref["topology"] else "FAIL"))
        rows.append(dict(id=name, request=req, source=str(path.relative_to(root)), status=r["status"],
                         source_sha256=digest(path), error=error, flips=signs, match=ok,
                         report=digest(out/name/"candidate/report.json"), mesh=r.get("mesh_sha256"),
                         field=r["field_sha256"], peak_kib=r["peak_kib"], ms=r["elapsed_ms"]))
    summary = dict(n=len(rows), counts=dict(Counter(r["status"] for r in rows)),
                   mismatches=[r["id"] for r in rows if not r["match"]],
                   error=max(r["error"] for r in rows), flips=sum(r["flips"] for r in rows),
                   peak_kib=max(r["peak_kib"] for r in rows), mean_ms=np.mean([r["ms"] for r in rows]))
    advance = (summary["n"] == 282 and not summary["mismatches"]
               and summary["counts"] == {"PASS": 279, "FAIL": 3})
    write(out/"scores.json", dict(format="section-parity-v1", manifest=bundle(), binary=digest(BIN),
                                  rows=rows, summary=summary, advance=advance))
    print(summary)
    if not advance:
        raise SystemExit("parity failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    parity(args.root, args.out)

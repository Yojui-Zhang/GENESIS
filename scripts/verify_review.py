"""E5 integration replay. Compare all saved diagnostics, without fitting or selecting results."""
import argparse
from collections import Counter
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
import time

from check_sections import BIN, bundle, run
from genesis_lite.io import digest
from study_sections import write

ARMS = {"e2n": ("",), "e3a": ("uniform", "residual"),
        "e3b-shared": ("coarse", "uniform", "adaptive"),
        "e4a": ("verify", "guide"), "e4b": ("verify", "locked", "support")}
TOTALS = dict(zip(ARMS, (282, 120, 459, 288, 162), strict=True))


def bound(file, checksum):
    if file.is_symlink() or not file.is_file() or digest(file) != checksum:
        raise ValueError(f"invalid frozen diagnostic: {file}")
    return file


def records():
    sources = Path("configs/studio_review.sha256").read_text().splitlines()
    for stage, line in zip(ARMS, sources, strict=True):
        sha, file = line.split()
        root = Path("workspace/ed")/stage
        path = root/"scores.json"
        if str(path) != file:
            raise ValueError("unexpected evidence location")
        data = json.loads(bound(path, sha).read_bytes())
        if not data["advance"]:
            raise ValueError("unqualified reference")
        for row in data["rows"]:
            for arm in ARMS[stage]:
                key = f'{row["seed"]}-{row["id"]}' if stage == "e3a" else row["id"]
                folder = root/key/arm
                name = str(folder.relative_to(root.parent))
                ref = row[arm] if arm else row
                if stage == "e3a":
                    bound(folder/"measured.obj", ref["mesh"])
                    bound(folder/"mesh.obj", row["mesh"])
                    bound(folder/"report.json", ref["receipt"])
                    yield stage, name, None
                    continue
                folder = folder/"candidate" if (folder/"candidate").is_dir() else folder
                old = json.loads(bound(folder/"report.json", ref["report"]).read_bytes())
                if old["manifest_sha256"] != bundle() or old["world_commit"] is not False:
                    raise ValueError("model or scope mismatch")
                for file, attr in [("coarse.f32", "field_sha256"), ("mesh.obj", "mesh_sha256"),
                                   ("gauge/mesh.obj", "gauge_sha256")]:
                    if attr in old:
                        bound(folder/file, old[attr])
                yield stage, name, old


def verify(out):
    start = time.monotonic()
    binary = digest(BIN)
    out.mkdir()
    counts, results, errors = {k: Counter() for k in ARMS}, [], []
    for stage, name, old in records():
        if old is None:
            counts[stage]["OFFLINE"] += 1
            continue
        with TemporaryDirectory(dir=out) as tmp:
            work = Path(tmp)/"run"
            try:
                r = run(work, old["request"])
                attrs = ["status", "reason", "field_sha256", "mesh_sha256", "gauge_sha256",
                         "components", "topology", "coarse_queries", "detail_queries"]
                # E2n predates the explicit query counters. Its contract has one 24²
                # edit for each bore, no edit for a solid, and no fine queries.
                if stage == "e2n":
                    old = old | {"coarse_queries": 0 if old["request"]["profile"] == "solid" else 576,
                                 "detail_queries": 0}
                diff = [k for k in attrs if r.get(k) != old.get(k)]
                for k in ("static", "pin_check"):
                    def audit(obj):
                        return {item: v for item, v in obj.get(k, {}).items() if item != "elapsed_ms"}
                    if audit(r) != audit(old):
                        diff.append(k)
                if r["peak_kib"] > 256*1024:
                    diff.append("peak_kib")
                row = dict(name=name, status=r["status"], field=r["field_sha256"],
                           mesh=r.get("mesh_sha256"), gauge=r.get("gauge_sha256"),
                           ms=r["elapsed_ms"], peak_kib=r["peak_kib"], mismatch=diff)
            except (ValueError, RuntimeError, OSError, subprocess.TimeoutExpired) as exc:
                row = dict(name=name, status="ERROR", mismatch=[str(exc)])
            if row["mismatch"]:
                errors.append(name)
                if len(errors) <= 8 and work.is_dir():
                    shutil.copytree(work, out/f"mismatch-{len(errors)}")
            counts[stage][row["status"]] += 1
            results.append(row)
        if len(results) % 100 == 0:
            print(len(results), "of 1191", len(errors), "mismatches", flush=True)
    passed = not errors and binary == digest(BIN) and all(sum(counts[k].values()) == n for k, n in TOTALS.items())
    write(out/"scores.json", dict(format="studio-replay-v1", binary=binary, manifest=bundle(), counts=counts,
                                  rows=results, errors=errors, seconds=time.monotonic()-start, passed=passed))
    print(counts, "verified", passed)
    if not passed:
        raise SystemExit("integration replay failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    verify(parser.parse_args().out)

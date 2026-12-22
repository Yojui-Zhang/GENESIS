"""R13: native immutable asset selection, separate from fresh creation."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import time

import study_selective as previous
import study_support as support

base = support.base
BIN = Path("build/r13/runtime/genesis-sections")
SETS = {"east": ([.62, .31], [2.8, 1.2]), "west": ([-.23, -.93], [1.2, 2.95])}


def request(seed, radius, arm):
    group, mode = arm.split("-")
    req = previous.request(seed, radius, "known-"+mode)
    req["center"], req["axes"] = SETS[group]
    return req


def generate(root):
    if base.digest(base.MODEL/"manifest.json") != base.R6["manifest"]:
        raise ValueError("model changed")
    root.mkdir()
    rows = []
    for name in SETS:
        for seed in (17, 29, 43):
            for radius in (.82, 1.25):
                a, c = [support.run(root, seed, radius, name+"-"+mode,
                                    make_request=request, binary=BIN) for mode in "AC"]
                rows.append(dict(group=name, A=a[0], C=c[0], delta=support.compare(a[0], c[0], a[1], c[1])))
    (root/"fresh.json").write_text(json.dumps(dict(binary=base.digest(BIN), rows=rows), allow_nan=False))


def asset(root, x):
    return [root/f"{x['seed']}-{x['radius']}-{x['arm']}", x["seal"]]


def select(source, candidate=(), limit=80000000, reject=None):
    start = time.monotonic()
    p = subprocess.run([BIN, "--repair", base.R6["manifest"], "1", str(limit), *source, *candidate],
                       capture_output=True, text=True, timeout=20)
    if reject:
        if p.returncode != 1 or p.stdout or p.stderr.strip() != reject:
            raise ValueError((p.returncode, p.stderr))
        return reject
    if p.returncode not in (0, 3):
        raise ValueError((source, p.stderr))
    r = json.loads(p.stdout)
    selected = r.get("selected")
    expected = {"KEEP": source[1], "REPLACE": candidate[1] if candidate else None}
    if (r["world_commit"] or r["source"] != source[1] or selected != expected.get(r["decision"])
            or (p.returncode == 0) != bool(selected) or not 0 <= r["triangle_tests"] <= limit):
        raise ValueError("invalid decision")
    return dict(decision=r["decision"], selected=selected, tests=r["triangle_tests"],
                depth=r.get("candidate", r["original"]).get("depth_check", {}),
                volume_delta=r.get("volume_delta"), error_delta_mm=r.get("error_delta_mm"),
                ms=1000*(time.monotonic()-start))


def controls(root, old, rows):
    thin = rows[0]
    keep = next(x for x in rows if x["group"] == "south" and x["A"]["seed"] == 29 and x["A"]["radius"] == 1.26)
    a = asset(old, thin["A"])
    damaged = root/"damaged"
    shutil.copytree(a[0], damaged)
    with (damaged/"mesh.obj").open("ab") as f:
        f.write(b"x")
    return dict(wrong_seal=select([a[0], "0"*64], reject="asset digest mismatch"),
                mismatch=select(a, asset(old, rows[1]["C"]), reject="repair condition mismatch"),
                missing=select(a)["decision"],
                damaged=select([damaged, a[1]], reject="asset digest mismatch"),
                exhausted=select(a, asset(old, thin["C"]), limit=1)["decision"],
                no_read=select(asset(old, keep["A"]), [root/"absent", "0"*64])["decision"])


def accepted(x):
    return support.admissible(x) and x["deep"]


def verify(row, decision):
    a, c = row["A"], row["C"]
    mode = decision["decision"]
    if accepted(a) and mode != "KEEP":
        return False
    if mode == "REPLACE":
        if not previous.verified(c) or not row["delta"]["quality"]:
            return False
        if (abs(abs(decision["volume_delta"])-row["delta"]["volume_delta"]) > 1e-8 or
                abs(decision["error_delta_mm"]-row["delta"]["error_delta_mm"]) > 1e-4):
            return False
    chosen = {"KEEP": a, "REPLACE": c}.get(mode)
    return chosen is None or (accepted(chosen) and decision["selected"] == chosen["seal"]
                               and abs(decision["depth"]["min_wall"]-chosen["least"]) <= 1e-6)


def study(root, old):
    archive = json.loads(Path("docs/results_reuse/r12_selective.json").read_bytes())
    fresh = json.loads((root/"fresh.json").read_bytes())
    if archive["manifest"] != base.R6["manifest"] or fresh["binary"] != base.digest(BIN):
        raise ValueError("baseline mismatch")
    tests = controls(root, old, archive["rows"])
    results = []
    for origin, batch in ((old, archive), (root, fresh)):
        for row in batch["rows"]:
            a, c = row["A"], row["C"]
            decision = select(asset(origin, a), asset(origin, c) if c["status"] == "PASS" else ())
            results.append(dict(group=row["group"], seed=a["seed"], radius=a["radius"],
                                source=a["seal"], candidate=c["seal"], valid=verify(row, decision),
                                fresh_ok=previous.verified(c), fresh_delta=row["delta"], **decision))
    new = results[24:]
    checks = dict(agreement=all(x["valid"] for x in results),
                  regression=len(results[:24]) == 24 and all(x["selected"] for x in results[:24]),
                  confirmation=len(new) == 12 and all(sum(bool(x["selected"]) for x in new
                                                         if x["group"] == k) >= 5 for k in SETS),
                  mixed={"KEEP", "REPLACE"} <= {x["decision"] for x in new},
                  controls=tests["missing"] == "NEEDS_REPAIR" and tests["exhausted"] == "UNVERIFIED"
                  and tests["no_read"] == "KEEP")
    report = dict(binary=fresh["binary"], manifest=archive["manifest"], checks=checks,
                  controls=tests, decisions=results, fresh=fresh["rows"])
    with (root/"result.json").open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(checks)
    if not all(checks.values()) or sum(p.stat().st_size for p in root.rglob("*") if p.is_file()) > 256*2**20:
        raise SystemExit(1)


if __name__ == "__main__":
    root, old = map(Path, sys.argv[1:])
    generate(root)
    study(root, old)

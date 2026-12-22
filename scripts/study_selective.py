"""R12. Fixed comparisons and directed Y stress tests, no world admission."""
import json
import math
from pathlib import Path
import tempfile

import study_support as support

BIN = Path("build/r12/runtime/genesis-sections")
SETS = {k: support.SETS[k] for k in ("known", "negative")}
SETS.update(north=([.1, .98], [1.2, 3.], (.83, 1.26)),
            south=([-.1, -.98], [1.2, 3.], (.83, 1.26)))


def request(seed, radius, arm):
    group, mode = arm.split("-")
    req = support.request(seed, radius, "known-"+mode)
    req["center"], req["axes"], _ = SETS[group]
    if mode in ("C", "locked", "limited"):
        req["wall"]["measure_first"] = True
    return req


def run(root, seed, radius, arm):
    row, outer = support.run(root, seed, radius, arm, make_request=request, binary=BIN)
    report = json.loads((root/f"{seed}-{radius}-{arm}"/"report.json").read_bytes())
    row["execution"] = report["execution"]
    row["tests"] = report["total_triangle_tests"]
    row["probes"] = []
    for stage in ([report["original_attempt"]] if "original_attempt" in report else [])+[report]:
        probe = stage.get("before_support")
        if probe:
            depth = probe.get("depth_check", {})
            row["probes"].append(dict(status=probe["status"], z=depth.get("failed_z", 0),
                                      wall=depth.get("failed_wall", probe["section"].get("min_wall")),
                                      axes_same=probe["effective_axes"] == stage["effective_axes"],
                                      shift=probe["support"]["max_shift"]))
    return row, outer


def verified(row):
    return support.admissible(row) and row["deep"] and row["agree"]


def assess(rows, controls, old):
    checks = {}
    for name in SETS:
        cases = [x for x in rows if x["group"] == name]
        count = sum(verified(x["C"]) for x in cases)
        if name in ("known", "negative"):
            checks[name] = len(cases) == count == 6 and all(
                x[k].get("mesh") == old[x[k]["arm"], x[k]["seed"], x[k]["radius"]]
                for x in cases for k in "AB")
        else:
            checks[name] = len(cases) == 6 and count >= 5
            checks[name+"_repair"] = any(
                support.admissible(x["A"]) and x["A"]["least"] is not None and not x["A"]["deep"]
                and abs(math.sin(math.radians(x["A"]["least_deg"]))) >= .9
                and verified(x["C"]) for x in cases)
    retained = [x for x in rows if support.admissible(x["A"]) and x["A"]["deep"]]
    checks["retention"] = (all(x["A"]["mesh"] == x["C"].get("mesh") for x in retained)
                           and sum(x["A"]["mesh"] != x["B"].get("mesh") and verified(x["B"])
                                   for x in retained) >= 2)
    checks["coverage"] = sum(verified(x["C"]) for x in rows) >= sum(verified(x["B"]) for x in rows)
    checks["safe"] = all(verified(x["C"]) for x in rows if x["C"]["status"] == "PASS")
    checks["quality"] = all(x["delta"] is None or x["delta"]["quality"] for x in rows)
    checks["evidence"] = all(
        (not c["support"] or not c["support"]["columns"] or c["probes"])
        and all(p["status"] == "FAIL" and 0 < p["wall"] < .75 and p["axes_same"] and p["shift"] == 0
                for p in c["probes"])
        and c["execution"]["prior_runs"]+c["execution"]["prior_reuses"] ==
        1+int(c["refit"])+len(c["probes"]) and 0 <= c["tests"] <= 80000000
        for c in [x["C"] for x in rows]+controls)
    checks["controls"] = ([x["status"] for x in controls] == ["FAIL", "UNVERIFIED"]
                          and not any(x["probes"] for x in controls))
    return checks


def baseline():
    source = json.loads(Path("docs/results_reuse/r11_support.json").read_bytes())
    return {(x["arm"], x["seed"], x["radius"]): x["mesh"]
            for pair in source["pairs"] for x in (pair["a"], pair["b"])}


def main():
    base = support.base
    if base.digest(base.MODEL/"manifest.json") != base.R6["manifest"]:
        raise ValueError("model mismatch")
    root = Path(tempfile.mkdtemp(prefix="selective-", dir="workspace/phase3"))
    print(root, flush=True)
    rows = []
    for name, (_, _, radii) in SETS.items():
        for seed in (17, 29, 43):
            for radius in radii:
                a, b, c = [run(root, seed, radius, name+"-"+mode) for mode in "ABC"]
                delta = support.compare(a[0], c[0], a[1], c[1])
                rows.append(dict(group=name, A=a[0], B=b[0], C=c[0], delta=delta))
    controls = [run(root, 17, .81, "known-"+mode)[0] for mode in ("locked", "limited")]
    checks = assess(rows, controls, baseline())
    result = dict(binary=base.digest(BIN), manifest=base.R6["manifest"], checks=checks,
                  rows=rows, controls=controls)
    (root/"result.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    print(checks)
    if not all(checks.values()) or sum(p.stat().st_size for p in root.rglob("*") if p.is_file()) > 256*2**20:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

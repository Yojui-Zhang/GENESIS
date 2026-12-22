"""R11. Compare legacy and depth-guided sections using independent vertical cuts."""
import json
from pathlib import Path
import tempfile

import numpy as np
import trimesh

import study_growth as base
from study_mouth import PITCH, trace
from study_offset import request as offset_request, offset

BIN = Path("build/r11/runtime/genesis-sections")
SETS = {
    "known": ([.7, -.15], [2.75, 1.2], (.81, 1.31)),
    "negative": ([-.65, .2], [2.7, 1.2], (.84, 1.27)),
    "vertical": ([.15, .65], [1.2, 2.7], (.84, 1.27)),
}


def request(seed, radius, arm):
    group, mode = arm.split("-")
    req = offset_request(seed, radius, "C")
    req["center"], req["axes"], _ = SETS[group]
    if mode != "A":
        req["wall"]["half_depth"] = .5 if mode == "short" else 1.
    if mode == "locked":
        req["wall"]["allowance"] = 0.
    if mode == "limited":
        req["max_tests"] = 1
    return req


def run(root, seed, radius, arm, *, make_request=request, binary=BIN):
    row = base.evaluate(root, seed, radius, arm, make_request=make_request, binary=binary)
    folder = root/f"{seed}-{radius}-{arm}"
    r = json.loads((folder/"report.json").read_bytes())
    row.update(support=r.get("support"), check=r.get("depth_check"))
    if row["status"] != "PASS":
        return row, None
    mesh = trimesh.load_mesh(folder/"mesh.obj", process=False)
    req = r["request"]
    center = req["center"]
    row.update(offset(mesh, center, radius, PITCH))
    depth = req["wall"].get("half_depth", 1.)
    levels = np.arange(-8*depth, 8*depth+1)/8
    pairs, counts, _ = trace(mesh.vertices/PITCH-[*center, 0], mesh.faces, levels)
    valid = (counts > 0) & (counts % 2 == 0)
    wall = float(np.diff(pairs, axis=2).min()) if valid.all() else None
    if wall is not None:
        i, j = np.unravel_index(np.diff(pairs, axis=2).argmin(), counts.shape)
        row.update(least_z=float(levels[i]), least_deg=float(j*360/128))
    row.update(least=wall, deep=wall is not None and wall >= .75, volume=float(mesh.volume))
    if "half_depth" in req["wall"]:
        row["agree"] = wall is not None and abs(row["check"]["min_wall"]-wall) <= 1e-6
    return row, pairs[len(levels)//2, :, 1]


def admissible(x):
    return (x["status"] == "PASS" and x["valid"] and x["safe"] and x["bound_ok"]
            and x["support"]["max_shift"] <= 1 and (not x["refit"] or x["conflict"]))


def compare(a, b, before, after):
    if a["status"] != "PASS" or b["status"] != "PASS":
        return None
    volume = abs(b["volume"]/a["volume"]-1)
    error = b["effective_mm"]-a["effective_mm"]
    shift = float(abs(after-before).max())
    return dict(volume_delta=volume, error_delta_mm=error, max_outer_delta=shift,
                quality=a["axes"] == b["axes"] and volume <= .05 and error <= .10 and np.isfinite(shift).item())


def assess(rows, controls, old):
    checks = {}
    gains = 0
    for group in SETS:
        pairs = [x for x in rows if x["group"] == group]
        count = sum(admissible(x["b"]) and x["b"]["deep"] for x in pairs)
        checks[group] = len(pairs) == 6 and count >= (6 if group == "known" else 5)
        if group == "known":
            checks["baseline"] = all(x["a"]["mesh"] == old[x["a"]["seed"], x["a"]["radius"]] for x in pairs)
        else:
            gains += count - sum(admissible(x["a"]) and x["a"]["deep"] for x in pairs)
    checks["gain"] = gains > 0
    checks["published"] = all(admissible(x["b"]) and x["b"]["deep"] and x["b"]["agree"]
                              for x in rows if x["b"]["status"] == "PASS")
    checks["quality"] = all(x["delta"] is None or x["delta"]["quality"] for x in rows)
    checks["controls"] = ([x["status"] for x in controls] == ["FAIL", "UNVERIFIED", "PASS"]
                          and admissible(controls[2]) and controls[2]["deep"] and controls[2]["agree"])
    return checks


def main():
    if base.digest(base.MODEL/"manifest.json") != base.R6["manifest"]:
        raise ValueError("model mismatch")
    source = json.loads(Path("docs/results_reuse/r8_offset.json").read_bytes())
    old = {(c["seed"], c["radius"]): c["mesh"] for _, _, c in source["groups"]}
    root = Path(tempfile.mkdtemp(prefix="support-", dir="workspace/phase3"))
    print(root, flush=True)
    rows = []
    for group, (_, _, radii) in SETS.items():
        for seed in (17, 29, 43):
            for radius in radii:
                a, before = run(root, seed, radius, group+"-A")
                b, after = run(root, seed, radius, group+"-B")
                rows.append(dict(group=group, a=a, b=b, delta=compare(a, b, before, after)))
    controls = [run(root, 17, .81, "known-"+mode)[0] for mode in ("locked", "limited", "short")]
    checks = assess(rows, controls, old)
    result = dict(binary=base.digest(BIN), manifest=source["manifest"], checks=checks, pairs=rows, controls=controls)
    (root/"result.json").write_text(json.dumps(result, indent=2, allow_nan=False)+"\n")
    print(checks)
    if not all(checks.values()) or sum(p.stat().st_size for p in root.rglob("*") if p.is_file()) > 256*2**20:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

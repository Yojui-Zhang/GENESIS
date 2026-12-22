"""R8 offline comparison of nominal and offset-aware native requests."""
import json
import math
from pathlib import Path
import tempfile

import numpy as np
import trimesh

import study_growth as base
from study_refit import capacity, radial, section_radii

DELTA = .03
LEVELS = (-1.5, -.75, 0., .75, 1.5)
EPS = 1e-10


def request(seed, radius, arm):
    req = base.request(seed, radius, arm)
    req.update(center=[.7, -.15], axes=[2.75, 1.2])
    if arm in ("C", "locked", "limited"):
        pin = req["pin"]
        pin["gap"] += DELTA
        outer = (radius + pin["gap"]) / math.cos(math.pi / 48)
        pin["growth"] = min(pin["growth"], max(0., outer - req["axes"][1]))
    return req


def profile(mesh, req, axes, pitch):
    levels = []
    z = mesh.vertices[:, 2].copy()
    try:
        for level in LEVELS:
            mesh.vertices[:, 2] = z - level*pitch
            rays = section_radii(mesh, req["center"], 64)
            if rays is None or not np.isfinite(rays).all():
                levels.append(None)
            else:
                levels.append([1000*pitch*radial(rays, a) for a in (req["axes"], axes)])
    finally:
        mesh.vertices[:, 2] = z
    return levels


def offset(mesh, center, radius, pitch):
    required = (radius + .06)*pitch
    lower = max(0., capacity(mesh, center, pitch) - DELTA*pitch) - required
    angles = np.arange(8)*math.pi/4
    shifts = DELTA*np.stack((np.cos(angles), np.sin(angles)), axis=1)
    sampled = min(capacity(mesh, center+d, pitch) for d in shifts) - required
    return dict(lower_mm=lower*1000, sampled_mm=sampled*1000,
                bound_ok=bool(sampled >= lower-EPS), safe=bool(lower > EPS))


def measure(folder, req, row):
    if row["status"] != "PASS":
        return
    mesh = trimesh.load_mesh(folder/"mesh.obj", process=False)
    pitch = json.loads((folder/"report.json").read_bytes())["grid_pitch"]
    if pitch != 2/23:
        raise ValueError("section units changed")
    row.update(offset(mesh, req["center"], row["radius"], pitch))
    levels = row["levels_mm"] = profile(mesh, req, row["axes"], pitch)
    if None not in levels[1:4]:
        row["q_mm"], row["d_mm"] = np.mean(levels[1:4], axis=0).tolist()


def checks(groups, controls):
    rows = [x for group in groups for x in group]
    expected = [[(seed, radius, arm) for arm in "ABC"]
                for seed in (17, 29, 43) for radius in (.81, 1.135, 1.21, 1.31)]
    keys = [[(x["seed"], x["radius"], x["arm"]) for x in group] for group in groups]
    result = dict(native=keys == expected and all(
        x["status"] == "PASS" and x["valid"] and x["bound_ok"] and "q_mm" in x
        and (not x["refit"] or x["conflict"]) for x in rows),
        controls=[x["status"] for x in controls] == ["FAIL", "UNVERIFIED"])
    if not result["native"]:
        return result
    large = [(a, c) for a, b, c in groups if a["radius"] >= 1.21]
    result.update(
        safety=all(c["safe"] for a, b, c in groups) and any(not b["safe"] for a, b, c in groups),
        retained=all(len({x["mesh"] for x in group}) == 1 and not any(x["refit"] for x in group)
                     for group in groups if group[0]["radius"] == .81),
        shape=len(large) == 6 and all(c["q_mm"] <= .85*a["q_mm"] for a, c in large),
        detail=sum(c["d_mm"]-a["d_mm"] for a, c in large) <= .6)
    return result


def main():
    if (base.digest(base.BIN) != base.R6["binary"] or
            base.digest(base.MODEL/"manifest.json") != base.R6["manifest"]):
        raise ValueError("R6 baseline changed")
    root = Path(tempfile.mkdtemp(prefix="offset-", dir="workspace/phase3"))
    print(root, flush=True)
    groups = []
    for seed in (17, 29, 43):
        for radius in (.81, 1.135, 1.21, 1.31):
            group = []
            for arm in "ABC":
                row = base.evaluate(root, seed, radius, arm, make_request=request)
                req = request(seed, radius, arm)
                row["gap"] = req["pin"]["gap"]
                measure(root/f"{seed}-{radius}-{arm}", req, row)
                group.append(row)
            groups.append(group)
    controls = [base.evaluate(root, 17, 1.21, arm, make_request=request) for arm in ("locked", "limited")]
    verdict = checks(groups, controls)
    report = dict(binary=base.R6["binary"], manifest=base.R6["manifest"], checks=verdict,
                  levels=LEVELS, groups=groups, controls=controls)
    (root/"result.json").write_text(json.dumps(report, allow_nan=False, indent=2)+"\n")
    print(verdict)
    if not all(verdict.values()) or sum(p.stat().st_size for p in root.rglob("*") if p.is_file()) > 256*2**20:
        raise SystemExit(1)


if __name__ == "__main__":
    main()

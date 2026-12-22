"""R10 offline comparison S/E/M. All lengths in grid pitches."""
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from scipy.ndimage import map_coordinates
import trimesh

from check_sections import request as solid_request
from study_growth import BIN, MODEL, R6, digest
from study_mouth import PITCH, trace
from study_offset import request

Z = np.arange(-12, 13)/8
THETA = np.arange(128)*np.pi/64
UNIT = np.stack((np.cos(THETA), np.sin(THETA)))
WALL = .75


def load_field(folder, seal, req):
    path = folder/"report.json"
    r = json.loads(path.read_bytes())
    if (digest(path) != seal or r["request"] != req or r["status"] != "PASS"
            or r["manifest_sha256"] != R6["manifest"] or r["grid_pitch"] != PITCH
            or digest(folder/"coarse.f32") != r["field_sha256"]):
        raise ValueError(f"invalid field receipt: {folder}")
    field = np.fromfile(folder/"coarse.f32", dtype="<f4").reshape(24, 24, 24)
    if not np.isfinite(field).all():
        raise ValueError("nonfinite field")
    return field, r


def solids(out):
    if digest(BIN) != R6["binary"] or digest(MODEL/"manifest.json") != R6["manifest"]:
        raise ValueError("baseline changed")
    out.mkdir()
    seals = {}
    for seed in (17, 29, 43):
        req = solid_request(seed, "flat")
        path = out/f"{seed}.json"
        path.write_text(json.dumps(req))
        p = subprocess.run([BIN, MODEL, R6["manifest"], path, out/str(seed), "--receipt"],
                           check=True, capture_output=True, text=True, timeout=20)
        seal, status = p.stdout.split()
        _, r = load_field(out/str(seed), seal, req)
        if status != "PASS":
            raise ValueError(status)
        seals[str(seed)] = [seal, r["field_sha256"]]
    (out/"seals.json").write_text(json.dumps(seals))


def first_width(values, step):
    """First negative interval, zero for absent material and NaN for open endpoints."""
    inside = values < 0
    i, j = np.nonzero(inside[:, 1:] != inside[:, :-1])
    hits = step*(j + values[i, j]/(values[i, j]-values[i, j+1]))
    counts = np.bincount(i, minlength=len(values))
    valid = (counts >= 2) & (counts % 2 == 0)
    start = np.cumsum(counts)[valid]-counts[valid]
    width = np.zeros(len(values))
    width[valid] = hits[start+1]-hits[start]
    width[inside[:, 0] | inside[:, -1]] = np.nan
    return width


def field_widths(field, center, axes=None):
    radius = np.arange(18*256+1)/256
    xy = (11.5+np.asarray(center))[:, None, None]+UNIT[:, :, None]*radius
    planes = np.stack([map_coordinates(field[:, :, i], xy, order=1, output=float,
                                       mode="constant", cval=1.) for i in range(10, 14)])
    if axes is not None:
        ideal = 1/np.linalg.norm(UNIT/np.asarray(axes)[:, None], axis=0)
        hole = (ideal[:, None]-radius)*PITCH
    result = []
    for z in Z:
        j = min(2, int(z+1.5))
        t = z+1.5-j
        v = (1-t)*planes[j]+t*planes[j+1]
        if axes is not None:
            v = np.maximum(v, hole)
        result.append([first_width(v[:, ::2], 1/128), first_width(v, 1/256)])
    return np.stack(result, axis=1)


def depths(widths):
    good = (widths >= WALL).all(axis=1)
    if not good[12]:
        return None
    left, right = [int(np.cumprod(good[12::sign]).sum()-1)/8 for sign in (-1, 1)]
    return [left, right, 2*min(left, right)]


def compare(s, e, m):
    if not all(np.isfinite(v).all() for v in (s, e, m)):
        return {"unknown": "unpaired or blocked"}
    witnesses = []
    for sign in (-1, 1):
        for i in range(12, 25 if sign > 0 else -1, sign):
            j = int(m[i].argmin())
            if m[i, j] >= WALL:
                continue
            values = [v[:, i, j] for v in (s, e)]
            label = "S" if values[0][0] < WALL else "E" if values[1][0] < WALL else "M"
            if any((x[0] >= WALL) != (x[1] >= WALL) for x in values):
                label = "unknown"
            witnesses.append(dict(z=Z[i], deg=j*360/128, source=label,
                                  widths=[*map(list, values), m[i, j]]))
            break
    flips = [int(np.count_nonzero((v[0] >= WALL) != (v[1] >= WALL))) for v in (s, e)]
    return dict(depths=[depths(v) for v in (s[0], e[0], m)], dense=[depths(s[1]), depths(e[1])],
                flips=flips, witnesses=witnesses, mesh_min=m.min(axis=1).tolist())


def analyze(root, out, result):
    seals = json.loads((out/"seals.json").read_bytes())
    prior = {int(k): load_field(out/k, v[0], solid_request(int(k), "flat"))[0] for k, v in seals.items()}
    old = json.loads(Path("docs/results_reuse/r9_mouth.json").read_bytes())
    groups = json.loads(Path("docs/results_reuse/r8_offset.json").read_bytes())["groups"]
    records, cases, inputs = {}, [], {}
    for group in groups:
        for row in group:
            seed, key = row["seed"], row["mesh"]
            name = f"{seed}-{row['radius']}-{row['arm']}"
            folder = root/name
            req = request(seed, row["radius"], row["arm"])
            field, r = load_field(folder, row["seal"], req)
            solid = prior[seed]
            if (r["support"]["max_shift"] != 0 or r["mesh_sha256"] != key or digest(folder/"mesh.obj") != key
                    or np.any(field < solid) or np.any(field[solid >= 0] != solid[solid >= 0])):
                raise ValueError(name)
            signature = [seed, r["field_sha256"], r["effective_axes"], req["center"]]
            if inputs.setdefault(key, signature) != signature:
                raise ValueError("mesh shared across different fields")
            cases.append([name, key])
            if key in records:
                continue
            mesh = trimesh.load_mesh(folder/"mesh.obj", process=False)
            vertices = mesh.vertices/PITCH-[*req["center"], 0]
            pairs, counts, _ = trace(vertices, mesh.faces, Z)
            for index, ref in zip(range(0, 25, 6), old["meshes"][key]):
                width = np.nanmin(np.diff(pairs[index], axis=1))
                n = counts[index]
                if (abs(width-ref["min_wall"]) > 1e-9 or (n[::2] == 0).sum() != ref["missing"]
                        or (n[1::2] == 0).sum() != ref["shifted_missing"]):
                    raise ValueError("R9 mismatch")
            widths = pairs[:, :, 1]-pairs[:, :, 0]
            widths[counts == 0] = 0.
            records[key] = compare(field_widths(solid, req["center"], r["effective_axes"]),
                                   field_widths(field, req["center"]), widths)
    if cases != old["cases"]:
        raise ValueError("case mismatch")
    with result.open("x") as stream:
        json.dump(dict(seals=seals, cases=cases, meshes=records), stream, allow_nan=False, indent=2)
        stream.write("\n")


if __name__ == "__main__":
    root, out = map(Path, sys.argv[1:])
    solids(out)
    analyze(root, out, out/"result.json")

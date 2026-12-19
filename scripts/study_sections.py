"""E2l. Train on four canonical footprints, edit a frozen neural solid, score real sections."""
import argparse
from collections import Counter
import json
from pathlib import Path
from statistics import mean
import time

import numpy as np
from scipy.ndimage import binary_dilation
import torch
from torch import nn
import trimesh

from audit_bores import checked
from genesis_lite.io import atomic_bytes, save_checkpoint
from prepare_pairs import BIN, digest, fingerprint, inspect
from study_height import HEIGHTS, predict_solids, resample
from study_local import DX, grid, network
from study_pairs import SEEDS

BASE = "627ca01172865a1233c4ba3b1d921da96b46284d911fc3bc064c6a8d8994e695"
TRAIN = ((1.2, 1.2), (1.6, 1.6), (2.8, 1.8), (3., 2.6))
DEV = ((2., 1.1), (1.1, 2.), (2.3, 2.3), (2.9, 1.2), (1.2, 2.9))
LEGACY = (1.6, 1.6)
OFFSETS = ((0, 0), (1, 0), (0, 1))


def write(path, value):
    atomic_bytes(path, (json.dumps(value, allow_nan=False, indent=2) + "\n").encode())


def footprint(size, center=(0, 0)):
    """Only for grouping and scoring. The editor sees no masks."""
    xy = grid(0).numpy()
    return (((xy-center)/size)**2).sum(-1) <= 1


def splits():
    groups = {k: [dict(axes=axes, group=fingerprint(footprint(axes))) for axes in sizes]
              for k, sizes in (("train", TRAIN), ("dev", DEV))}
    train, dev = ({r["group"] for r in groups[k]} for k in ("train", "dev"))
    if len(train) != 4 or len(dev) != 3 or train & dev:
        raise ValueError("footprint overlap or missing group")
    return groups


class Section(nn.Module):
    """Signed transverse residual, invariant to simultaneous exchange of axes and lengths."""
    def __init__(self):
        super().__init__()
        self.net = nn.Sequential(nn.Linear(2, 32), nn.SiLU(), nn.Linear(32, 32), nn.SiLU(), nn.Linear(32, 1))

    def forward(self, uv):
        v = uv.abs().clamp(max=2)
        return .5 * (self.net(v) + self.net(v.flip(-1)))


def train(seed, folder):
    torch.manual_seed(seed)
    model = Section()
    opt = torch.optim.AdamW(model.parameters(), lr=.008)
    sizes = torch.tensor(TRAIN)
    centered = grid(0).reshape(-1, 2)
    # All continuous points are sampled on the same four training shapes.
    rng = torch.Generator().manual_seed(seed+1000)
    start = time.monotonic()
    for step in range(600):
        if step == 500:
            opt.param_groups[0]["lr"] = .001
        xy = torch.cat((centered[(centered.abs() < 4).all(1)], torch.rand(192, 2, generator=rng)*8-4))
        uv = (xy[None]/sizes[:, None]).flatten(0, 1).clamp(-2, 2)
        target = 1-torch.linalg.vector_norm(uv, dim=-1)
        error = model(uv)[:, 0]-target
        loss = (error.square() * (1+5*(target.abs() < .25))).mean()
        if not torch.isfinite(loss):
            raise ValueError("nonfinite loss")
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
    seconds = time.monotonic()-start
    path = folder/"section.pt"
    save_checkpoint(dict(format="section-v1", state=model.state_dict(), seed=seed, steps=600,
                         train=splits()["train"]), path)
    loaded = Section()
    loaded.load_state_dict(torch.load(path, map_location="cpu", weights_only=True)["state"])
    return loaded.eval(), dict(steps=600, seconds=seconds, checkpoint=digest(path),
                               parameters=sum(p.numel() for p in loaded.parameters()), loss=float(loss.detach()))


def base(root, seed, report):
    ref = report["runs"][str(seed)]["calibrated"]
    fields = predict_solids(root, seed, ref)
    fields["flat-solid"] = resample(fields["flat-solid"], report["calibration"]["scale"])
    p = checked(root/"e2j"/f"local-{seed}"/"edit.pt", ref["editor"]["checkpoint"])
    editor = network()
    editor.load_state_dict(torch.load(p, map_location="cpu", weights_only=True)["state"])
    return {h: fields[h+"-solid"] for h in HEIGHTS}, editor.eval()


@torch.no_grad()
def edit(model, solid, size, center, fixed=False):
    xy = grid(0)-torch.tensor(center, dtype=torch.float32)
    result = solid.copy()
    if fixed:
        logits, values = model(xy).unbind(-1)
        active = (logits > 0).numpy()[:, :, None] & (solid < 0)
        result[active] += (values.numpy()[:, :, None]*DX-solid)[active]
    else:
        axes = torch.tensor(size, dtype=torch.float32)
        signed = model(xy/axes).numpy() * (min(size)*DX)
        box = (xy.abs() <= axes+1).all(-1).numpy()
        active = box[:, :, None] & (solid < 0)
        result[active] = np.maximum(signed, solid)[active]
    if not np.isfinite(result).all() or result[~active].tobytes() != solid[~active].tobytes():
        raise ValueError("nonfinite prediction or edit outside the permitted region")
    return result


def section_radii(mesh, center, count=4):
    """Measure the first wall and its thickness from actual triangles at Z=0, in pitches."""
    # Always interpolate from nonpositive Z to positive Z on a shared edge. Opposite
    # triangle winding must give bit-identical endpoints even when a ray hits a vertex.
    positive = mesh.vertices[:, 2] > 0
    signs = positive[mesh.faces]
    faces = mesh.faces[signs.any(1) & ~signs.all(1)]
    if not len(faces):
        return None
    signs = positive[faces]
    i, j = np.nonzero(signs != np.roll(signs, 1, axis=1))
    lo = mesh.vertices[faces[i, np.where(signs[i, j], j-1, j)]]
    hi = mesh.vertices[faces[i, np.where(signs[i, j], j, j-1)]]
    points = (lo[:, :2]*hi[:, 2:]-hi[:, :2]*lo[:, 2:])/(hi[:, 2:]-lo[:, 2:])
    segments = points.reshape(-1, 2, 2)/DX-center
    angles = np.arange(count)*2*np.pi/count
    rays = np.stack((np.cos(angles), np.sin(angles)))
    along = segments @ rays
    side = segments @ np.stack((-rays[1], rays[0]))
    hits = (side[:, 0] > 0) != (side[:, 1] > 0)
    i, j = np.nonzero(hits)
    t = side[i, 0, j]/(side[i, 0, j]-side[i, 1, j])
    r = along[i, 0, j]*(1-t)+along[i, 1, j]*t
    pairs = [np.unique(np.round(r[(j == k) & (r > 0)], 7)) for k in range(count)]
    if any(len(p) < 2 or len(p) % 2 for p in pairs):
        return None
    return np.asarray([p[:2] for p in pairs])


def score(folder, solid, field, height, size, center):
    result = inspect(folder, field, height+"-bored")
    target = footprint(size, center)
    wall = binary_dilation(target) & ~target
    clear = field.min(-1) > 0
    middle = (field[:, :, 11:13] < 0).all(-1)
    changes = (solid < 0) != (field < 0)
    result.update(clear=bool(clear[target].all()), wall_missing=int((~middle & wall).sum()),
                  spill=int(changes[~target].sum()), halo=int((field[~target] != solid[~target]).sum()),
                  columns=int(target.sum()), field=digest(folder.with_suffix(".f32")))
    if result["status"] == "static_pass":
        mesh = trimesh.load_mesh(folder/"mesh.obj", process=False)
        rays = section_radii(mesh, center)
        if rays is not None:
            diam = rays[:2, 0]+rays[2:, 0]
            result.update(diameter=diam.tolist(), error=float(np.abs(diam-2*np.array(size)).mean()),
                          thickness=float(np.diff(rays, axis=1).min()))
    result["hit"] = bool(result.get("hit") and result["clear"] and not result["wall_missing"]
                         and not result["spill"] and "error" in result)
    return result


def summary(rows):
    paired = [r for r in rows if all("error" in r[a] for a in ("fixed", "scaled"))]
    result = dict(n=len(rows), measured=len(paired),
                  lost=[r["id"] for r in rows if r["fixed"]["hit"] and not r["scaled"]["hit"]],
                  unsafe=[r["id"] for r in rows if r["scaled"]["status"] != "static_pass"
                          and r["fixed"]["status"] == "static_pass"])
    for arm in ("fixed", "scaled"):
        result[arm] = dict(hits=sum(r[arm]["hit"] for r in rows),
                           status=dict(Counter(r[arm]["status"] for r in rows)),
                           error=mean(r[arm]["error"] for r in paired) if paired else None)
    return result


def compare(rows):
    dev = [r for r in rows if r["split"] == "dev"]
    d = summary(dev)
    old = summary([r for r in rows if r["split"] == "legacy"])
    passed = (d["measured"] > 0 and d["scaled"]["error"] < d["fixed"]["error"]
              and d["scaled"]["hits"] > d["fixed"]["hits"] and not d["unsafe"] and not d["lost"]
              and old["scaled"]["hits"] == old["n"])
    return dict(dev=d, legacy=old, advance=passed,
                centered=summary([r for r in dev if not any(r["center"])]),
                shifted=summary([r for r in dev if any(r["center"])]))


def study(root, out):
    report = json.loads(checked(root/"e2k/scores.json", BASE).read_bytes())
    result = dict(format="sections-v1", baseline=BASE, groups=splits(), runs={},
                  binaries={n: digest(BIN/n) for n in ("genesis-inspect", "genesis-check")},
                  torch=str(torch.__version__), threads=torch.get_num_threads())
    out.mkdir(parents=True)
    for seed in SEEDS:
        folder = out/str(seed)
        folder.mkdir()
        solids, fixed = base(root, seed, report)
        original = root/"e2k"/f"calibrated-{seed}"
        for h in HEIGHTS:
            if (original/f"{h}-solid-0.f32").read_bytes() != solids[h].tobytes():
                raise ValueError("solid replay mismatch")
        model, info = train(seed, folder)
        rows = []
        for i, size in enumerate((LEGACY, *DEV)):
            for center in OFFSETS:
                for h, solid in solids.items():
                    name = f"{h}-{i}-{center[0]}{center[1]}"
                    row = dict(id=name, height=h, axes=size, center=center, split="dev" if i else "legacy")
                    for arm, net in (("fixed", fixed), ("scaled", model)):
                        field = edit(net, solid, size, center, arm == "fixed")
                        if i == 0 and center[1] == 0 and arm == "fixed":
                            old = f"shift-{h}" if center[0] else f"{h}-bored-0"
                            if (original/(old+".f32")).read_bytes() != field.tobytes():
                                raise ValueError("fixed field replay mismatch")
                        row[arm] = score(folder/(name+"-"+arm), solid, field, h, size, center)
                    rows.append(row)
        if len(rows) != 36 or len({r["id"] for r in rows}) != 36:
            raise ValueError("incomplete section matrix")
        run = dict(rows=rows, comparison=compare(rows), editor=info)
        write(folder/"run.json", run)
        result["runs"][seed] = run
        print(seed, run["comparison"]["advance"], run["comparison"]["dev"], flush=True)
        if sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) > 510*2**20:
            raise RuntimeError("disk limit")
    result["advance"] = all(r["comparison"]["advance"] for r in result["runs"].values())
    write(out/"scores.json", result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    study(args.root, args.out)

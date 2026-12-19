"""E2m: isolate requested height from the frozen section and class controls."""
import argparse
from pathlib import Path
import json
from statistics import mean

import numpy as np
import torch

from audit_bores import checked
from prepare_pairs import BIN, digest, inspect
from study_height import resample, span
from study_sections import BASE, DX, LEGACY, SEEDS, Section, base, edit, score, write

SOURCE = "f0001c08eb7b56895f84ccfc8ea99cde154a780a4e6952f8ede8b76e88e54ea9"
REQUESTS = (6, 9, 12, 15, 18)
PROFILES = ((None, (0, 0)), (LEGACY, (0, 0)), ((2., 1.1), (0, 0)), ((1.1, 2.), (0, 1)))


def section_model(root, seed, ref):
    path = checked(root/"e2l"/str(seed)/"section.pt", ref["editor"]["checkpoint"])
    payload = torch.load(path, map_location="cpu", weights_only=True)
    if payload["format"] != "section-v1" or payload["seed"] != seed:
        raise ValueError("wrong section model")
    model = Section()
    model.load_state_dict(payload["state"])
    return model.eval()


def resize(tall, height):
    if not 6 <= height <= 18:
        raise ValueError("outside height range")
    resized = resample(tall, (height-1)/(span(tall)-1))
    if resized[:, :, 11:13].tobytes() != tall[:, :, 11:13].tobytes():
        raise ValueError("core changed")
    return resized


def evaluate(path, height, size, center, model, solid):
    if size is None:
        result = inspect(path, solid, "tall-solid")
        result["field"] = digest(path.with_suffix(".f32"))
        shape = True
    else:
        result = score(path, solid, edit(model, solid, size, center), "tall", size, center)
        shape = result["clear"] and not result["spill"] and not result["wall_missing"] and "error" in result
    result.pop("height", None)  # Explicit dimensions take the place of categorical aspect.
    if "xyz" in result:
        result["span"] = result["xyz"][2]/DX
        result["height_error"] = abs(height-result["span"])
    result["hit"] = bool(result.get("topology") and shape and result["height_error"] <= .5)
    return result


def compare(rows):
    paired = [r for r in rows if all("span" in r[k] for k in ("nearest", "requested"))]
    bores = [r for r in paired if all("error" in r[k] for k in ("nearest", "requested"))]
    result = dict(n=len(rows), paired=len(paired), measured_bores=len(bores),
                  lost=[r["id"] for r in rows if r["nearest"]["hit"] and not r["requested"]["hit"]])
    for k in ("nearest", "requested"):
        result[k] = dict(hits=sum(r[k]["hit"] for r in rows),
                         rejects=sum(r[k]["status"] == "reject" for r in rows),
                         unknown=sum(r[k]["status"] == "unknown" for r in rows),
                         height_mae=mean(r[k]["height_error"] for r in paired) if paired else None,
                         bore_mae=mean(r[k]["error"] for r in bores) if bores else None)
    a, b = result["nearest"], result["requested"]
    result["advance"] = (bool(paired) and b["height_mae"] < a["height_mae"] and b["hits"] > a["hits"]
                         and not (b["rejects"] or b["unknown"] or result["lost"]))
    return result


def study(root, out):
    prior = json.loads(checked(root/"e2k/scores.json", BASE).read_bytes())
    sections = json.loads(checked(root/"e2l/scores.json", SOURCE).read_bytes())
    if not sections["advance"] or any(digest(BIN/n) != h for n, h in sections["binaries"].items()):
        raise ValueError("invalid baseline")
    out.mkdir(parents=True)
    runs = {}
    for seed in SEEDS:
        work = out/str(seed)
        work.mkdir()
        solids, _ = base(root, seed, prior)
        model = section_model(root, seed, sections["runs"][str(seed)])
        for h, solid in solids.items():
            before = root/"e2k"/f"calibrated-{seed}"/f"{h}-solid-0.f32"
            edited = root/"e2l"/str(seed)/f"{h}-0-00-scaled.f32"
            if before.read_bytes() != solid.tobytes() or edited.read_bytes() != edit(model, solid, LEGACY, (0, 0)).tobytes():
                raise ValueError("class replay mismatch")
        rows = []
        for height in REQUESTS:
            nearest = "flat" if height < 12 else "tall"
            for i, (axes, origin) in enumerate(PROFILES):
                name = f"h{height}-p{i}"
                row = dict(id=name, height=height, axes=axes, center=origin, category=nearest)
                for arm, solid in (("nearest", solids[nearest]), ("requested", resize(solids["tall"], height))):
                    row[arm] = evaluate(work/(name+"-"+arm), height, axes, origin, model, solid)
                rows.append(row)
        runs[seed] = dict(rows=rows, comparison=compare(rows))
        print(seed, runs[seed]["comparison"], flush=True)
        if sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) > 254*2**20:
            raise RuntimeError("disk limit")
    write(out/"scores.json", dict(format="requested-span-v1", baseline=BASE, source=SOURCE, runs=runs,
                                  advance=all(r["comparison"]["advance"] for r in runs.values())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    study(args.root, args.out)

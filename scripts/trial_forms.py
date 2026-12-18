"""Run the native prompt trial, recording rejected cases without any retry or reranking."""
from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from itertools import product
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import trimesh

from form_quality import BIN, inspect_mesh, projection
from genesis_lite.gre.data import PROMPTS as OLD_PROMPTS, digest
from genesis_lite.gre.layers.forms import PROMPTS
from genesis_lite.io import atomic_bytes

SUITES = {
    "dev": (("zh",), (13, 27)),
    "test": (("en", "zh", "en_edit", "zh_edit"), (42, 43, 44)),
    "steps": (("zh",), (42, 43)),
    "base": (("en", "zh"), (42, 43, 44)),
    "old": (("en",), (42, 43, 44)),
}
NOVEL = {"console table", "lidded ginger jar"}


def experiments(a: argparse.Namespace) -> list[dict]:
    prompts = json.loads(PROMPTS.read_text())
    variants, seeds = SUITES[a.suite]
    if a.suite == "old":
        prompts = {key: [] for key in OLD_PROMPTS}
    if a.suite == "steps":
        prompts = {k: prompts[k] for k in ("folding chair", "table vase", "decorative pitcher", "pouf ottoman")}
    results = []
    for i, (key, terms) in enumerate(prompts.items()):
        if a.suite == "dev" and key in NOVEL:
            continue
        by_name = dict(en=OLD_PROMPTS[key] if a.suite == "old" else key)
        if terms:
            by_name.update(zh=terms[0], en_edit=terms[2], zh_edit=terms[3])
        for mode, seed, steps, it, guidance, offset in product(variants, seeds, a.steps, a.iterations, a.guidance, a.offset):
            name = f"{i:02}_{mode}_{seed}_s{steps}_i{it}_g{guidance:g}_o{offset:g}"
            results.append(dict(id=name, label=key, prompt=by_name[mode], split="unseen" if key in NOVEL else "known",
                                wording=mode, seed=seed, steps=steps, iterations=it, guidance=guidance, offset=offset))
    if len({r["id"] for r in results}) != len(results) or not 0 < len(results) <= 3000:
        raise ValueError("invalid or repeated trial")
    return results


def run(row: dict, *, a: argparse.Namespace) -> dict:
    final = a.out / row["id"]
    if a.resume and final.is_dir():
        saved = json.loads((final/"record.json").read_text())
        result = saved["case"]
        if saved["trial"] != a.frozen or any(result[k] != v for k, v in row.items()):
            raise ValueError("case protocol mismatch")
        if "rejected" not in result and digest(final/"projection.npy") != result["projection"]:
            raise ValueError("projection changed")
        return result
    with TemporaryDirectory(dir=a.out) as staging:
        directory = Path(staging)/"result"
        result = generate(row, a, directory)
        directory.mkdir(exist_ok=True)
        atomic_bytes(directory/"record.json", json.dumps(
            dict(trial=a.frozen, case=result), ensure_ascii=False, allow_nan=False).encode())
        directory.rename(final)
    return result


def generate(row: dict, a: argparse.Namespace, directory: Path) -> dict:
    with TemporaryDirectory(dir=a.out) as scratch:
        dest = Path(scratch) / "sample" if a.compact else directory
        cmd = [a.bin / "genesis-run", a.model, row["prompt"], dest, "--gray", "--size", str(a.size),
               "--views", "4", "--threads", "1", "--steps", str(row["steps"]), "--seed", str(row["seed"])]
        if a.heun:
            cmd.append("--heun")
        if a.slope_offset:
            cmd.append("--slope-offset")
        if a.suite == "old":
            cmd += ["--iterations", str(row["iterations"])]
            if a.restore:
                cmd += ["--restore", "--cell-iterations", "2"]
        else:
            cmd += ["--guidance", str(row["guidance"]), "--iso-offset", str(row["offset"])]
            if a.mode == "coarse":
                cmd.append("--coarse-only")
            else:
                cmd += ["--iterations", str(row["iterations"])]
                if a.mode == "free":
                    cmd.append("--allow-cell-topology")
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode:
            error = proc.stderr.strip()
            if proc.returncode != 1 or not any(word in error for word in
                    ("empty mesh", "surface", "manifold", "triangle", "cell budget", "face budget",
                     "negative", "invalid volume", "open boundary")):
                raise RuntimeError(f"{row['id']} error: {error}")
            print("rejected", row["id"], error, flush=True)
            return dict(**row, valid=False, rejected=error, dominant=False, one_body=False)
        report = json.loads((dest / "report.json").read_text())
        if a.compact:
            directory.mkdir()
            for p in [dest / "report.json", *dest.glob("view_*.png")]:
                p.rename(directory / p.name)
        if len(list(directory.glob("view_*.png"))) != 4 or (dest / "material.f32").exists():
            raise ValueError("missing gray preview")
        mesh = trimesh.load(dest / "mesh.obj", process=False)
        audit = inspect_mesh(mesh)
        np.save(directory / "projection.npy", projection(mesh))
        log = report.get("cells", {})
        return dict(**row, **audit, obj_sha256=digest(dest / "mesh.obj"), field_sha256=digest(dest / "field.f32"),
                    source=report.get("mesh_source", "v1"), fallback=log.get("fallback"),
                    iterations_run=len(log.get("history", [])) if log else max(0,len(report.get("history", []))-1),
                    ms=report["inference_ms"], total_ms=report["total_ms"], peak_kib=report["peak_rss_kib"],
                    projection=digest(directory / "projection.npy"))


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("model", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--suite", choices=list(SUITES), default="dev")
    p.add_argument("--bin", type=Path, default=BIN)
    p.add_argument("--steps", nargs="+", type=int, default=[16])
    p.add_argument("--iterations", nargs="+", type=int)
    p.add_argument("--guidance", nargs="+", type=float, default=[1.])
    p.add_argument("--offset", nargs="+", type=float, default=[0.])
    p.add_argument("--heun", action="store_true")
    p.add_argument("--slope-offset", action="store_true")
    p.add_argument("--compact", action="store_true", help="Discard meshes after independent scoring, retain all images")
    p.add_argument("--resume", action="store_true", help="Only with an identical, incomplete trial")
    p.add_argument("--mode", choices=("coarse", "guard", "free"), default="coarse")
    p.add_argument("--size", type=int, default=224)
    p.add_argument("--restore", action="store_true")
    p.add_argument("--workers", type=int, default=2, choices=range(1, 6))
    a = p.parse_args()
    if a.suite == "old":
        if a.mode != "coarse" or a.guidance != [1.] or a.offset != [0.]:
            p.error("use only v1 options")
        a.iterations = a.iterations or [4]
    else:
        if a.restore or (a.mode == "coarse" and a.iterations is not None):
            p.error("incompatible model or refinement options")
        a.iterations = a.iterations or ([0] if a.mode == "coarse" else [2])
    if a.slope_offset and (a.suite == "old" or a.offset != [0.]):
        p.error("slope adjustment needs patch flow without a uniform offset")
    rows = experiments(a)
    a.out.mkdir(parents=True, exist_ok=a.resume)
    config = dict(format="native-form-trial-v1", suite=a.suite, binary=digest(a.bin / "genesis-run"),
                  model=digest(a.model / "manifest.json"), mode=a.mode, heun=a.heun,
                  restore=a.restore, compact=a.compact, size=a.size, prompts=digest(PROMPTS))
    if a.slope_offset:
        config["slope_offset"] = True
    trial = a.out / "trial.json"
    if a.resume:
        if (a.out/"results.json").exists() or json.loads(trial.read_text()) != dict(**config, cases=rows):
            p.error("expected an identical, incomplete trial")
    else:
        atomic_bytes(trial, json.dumps(dict(**config, cases=rows), indent=2).encode())
    a.frozen = digest(trial)
    cases = []
    with ProcessPoolExecutor(a.workers) as pool:
        for i, rec in enumerate(pool.map(partial(run, a=a), rows), 1):
            cases.append(rec)
            if i % 12 == 0 or i == len(rows):
                print(i, len(rows), "valid", sum(r["valid"] for r in cases),
                      "one body", sum(r["one_body"] for r in cases), flush=True)
    if (a.frozen, config["binary"], config["model"]) != (
            digest(trial), digest(a.bin/"genesis-run"), digest(a.model/"manifest.json")):
        raise ValueError("trial protocol changed during execution")
    atomic_bytes(a.out / "results.json", json.dumps(dict(**config, cases=cases),
                 ensure_ascii=False, allow_nan=False, indent=2).encode())


if __name__ == "__main__":
    main()

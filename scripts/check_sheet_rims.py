"""Check a native sheet energy on separated rims without reference links."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import trimesh

from genesis_lite.gre.data import digest
from prepare_links import EXE


def check(model: Path, rim_model: Path | None = None) -> dict:
    report = json.loads(model.with_name("report.json").read_text())
    sha = digest(model)
    if sha != report["native"] or report["format"] not in ("GLE2", "GLE3"):
        raise ValueError("invalid energy export")
    extra = []
    if rim_model:
        meta = json.loads(rim_model.with_name("report.json").read_text())
        if (report["format"] != "GLE2" or meta["format"] != "GRM1" or meta["seed"] != report["seed"]
                or digest(rim_model) != meta["native"]):
            raise ValueError("invalid rim model or seed")
        extra = ["--rim-model", rim_model, "--rim-model-sha", meta["native"]]
    low = np.array([[-.7, -.7, 0], [.7, -.7, 0], [.7, .7, 0], [-.7, .7, 0]], "<f4")
    faces = [[0, 1, 2], [0, 2, 3], [4, 6, 5], [4, 7, 6]]
    cases = []
    for slope in (0., .02, .049, .06, .1, .2, .3):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            v = np.vstack((low, low))
            v[4:, 2] = .005+slope*(.7-v[4:, 0])
            v[faces].tofile(root/"raw")
            subprocess.run([EXE, "scan", root/"raw", root/"scan", "--side", "16", "--directed"],
                           check=True, timeout=30)
            payload = root/"scan/crossings.bin"
            subprocess.run([EXE, "decode", payload, root/"out", "--directed", "--sheet", "--no-preview",
                            "--fan-guard", "--rim-tips", "--link-model", model, "--link-sha", sha, *extra],
                           check=True, timeout=30)
            mesh = trimesh.load_mesh(root/"out/mesh.obj", process=False)
            cases.append(dict(slope=slope, pieces=int(mesh.body_count), payload=digest(payload)))
    return dict(model=sha, rim_model=extra[-1] if extra else None,
                cases=cases, passed=all(row["pieces"] == 2 for row in cases))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("models", type=Path, nargs="+")
    parser.add_argument("--rim-model", type=Path)
    args = parser.parse_args()
    results = [check(model, args.rim_model) for model in args.models]
    print(json.dumps(results, indent=2))
    if not all(r["passed"] for r in results):
        raise SystemExit("disconnected sheets changed component count")

"""Exercise the deployed C++ wardrobe, not the training implementation. No network or camera inputs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from igl.copyleft.cgal import remesh_self_intersections
import numpy as np
from PIL import Image
import trimesh

from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes

TOOLS = Path("build/runtime/bin")
PROMPT = "穿藍色短袖洋裝、戴金色眼鏡與黑色帽子，加一條紅色腰帶與銀色手鐲。"
ITEMS = ("hat", "glasses", "bracelet", "belt", "brooch", "bag", "backpack", "necklace",
         "earrings", "scarf", "boots")


def run(*args, code=0):
    p = subprocess.run([TOOLS/"genesis-outfit", *args], capture_output=True, text=True)
    if p.returncode != code:
        raise RuntimeError(f"{args} returned {p.returncode}: {p.stderr[:2800]}")
    return p


def check(folder: Path, expected: set[str]) -> dict:
    report = json.loads((folder/"report.json").read_text())
    state = json.loads((folder/"state.json").read_text())
    assert report["format"] == "outfit-asset-v1" and state["format"] == "outfit-state-v1"
    assert set(state["items"]) == expected
    assert {r["item_id"] for r in report["links"] if "item_id" in r} == expected
    assert digest(folder/"report.json") == (folder/"revision.sha256").read_text()
    for key, sha in report["files"].items():
        assert digest(folder/key) == sha
    collision = report["collision"]
    assert collision["status"] == "PASS" and collision["verified_pairs"] == collision["pair_count"]
    mesh = trimesh.load(folder/"mesh.obj", process=False)
    assert mesh.is_volume and mesh.is_winding_consistent and np.isfinite(mesh.vertices).all()
    hits = remesh_self_intersections(np.asarray(mesh.vertices), np.asarray(mesh.faces), detect_only=True)[2]
    assert len(hits) == 0, (str(folder), len(hits))
    return dict(links=len(report["links"]), faces=report["faces"], pieces=int(mesh.body_count),
                pairs=collision["pair_count"], cgal_pairs=int(len(hits)), items=state["items"],
                sha256=report["files"]["mesh.obj"], kib=report["peak_kib"], ms=report["generation_and_check_ms"])


def spec(root: Path, name: str, items: list[dict]) -> Path:
    path = root/(name+".json")
    path.write_text(json.dumps(dict(format="outfit-plan-v1", items=items)))
    return path


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("model", type=Path)
    p.add_argument("--report", type=Path)
    a = p.parse_args()
    result = dict(format="native-outfit-probe-v1", cases={}, weights=digest(a.model/"manifest.json"),
                  binary=digest(TOOLS/"genesis-outfit"), rig=digest(Path("configs/outfit_rig.json")))
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for kind in ITEMS:
            plan = spec(root, kind, [dict(kind=kind)])
            run("create", a.model, root/kind, "--spec", plan)
            result["cases"][kind] = check(root/kind/"r000000", {kind})
        target = root/"hero"
        run("create", a.model, target, "--prompt", PROMPT)
        rec = check(target/"r000000", {"hat", "glasses", "bracelet", "belt", "dress"})
        assert rec["items"]["dress"]["styles"] == ["short_sleeve"]
        assert [rec["items"][k]["color"] for k in ("hat", "glasses", "bracelet", "belt", "dress")] == [
            "#222432", "#deb34f", "#c3cdda", "#cf3442", "#2e61b4"]
        result["cases"]["text"] = dict(rec, prompt=PROMPT)
        run("render", target/"r000000", root/"art.png", "--size", "256")
        with Image.open(root/"art.png") as im:
            assert im.size == (256, 256)
        invalid = [([dict(kind="hat", id="bad/path")], 1), ([dict(kind="hat", id="head")], 1),
                   ([dict(kind="hat"), dict(kind="hat")], 1), ([dict(kind="wheel")], 1),
                   ([dict(kind="glasses", offset_mm=[0, 34, 0])], 2),
                   ([dict(kind="hat", offset_mm=[0, 0, -42])], 2),
                   ([dict(kind="bracelet", scale=.15)], 1),
                   ([dict(kind="boots", color="blue")], 1)]
        for i, (items, code) in enumerate(invalid):
            plan = spec(root, "bad"+str(i), items)
            run("create", a.model, root/"rejected", "--spec", plan, code=code)
            assert not list(root.glob("rejected*"))
        before = digest(target/"r000000/report.json")
        run("create", a.model, target, "--prompt", "a red shirt", code=1)
        assert digest(target/"r000000/report.json") == before
        result["rejected"] = len(invalid)+1
    if a.report:
        atomic_bytes(a.report, json.dumps(result, ensure_ascii=False, allow_nan=False, indent=2).encode())
    print("Verified", len(result["cases"]), "native poses,", result["rejected"], "rejections")


if __name__ == "__main__":
    main()

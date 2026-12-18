"""Freeze a single native front view per object for offline image-teacher comparisons."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.forms import records
from genesis_lite.io import atomic_bytes


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("reference", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--root", type=Path, default=Path("workspace/p2/form_data"))
    parser.add_argument("--split", choices=["train", "val", "test", "unseen"], required=True)
    a = parser.parse_args()
    meta = json.loads((a.reference / "results.json").read_text())
    if meta["format"] != "form-reference-v1" or meta["data"] != digest(a.root / "manifest.json"):
        raise ValueError("unmatched reference data")
    available = {r["id"]: r["source"] for r in meta["cases"] if r["split"] == a.split}
    if a.out.exists():
        raise FileExistsError(a.out)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=a.out.parent) as folder:
        stage = Path(folder)
        items = {}
        for row in records(a.root, a.split):
            key = row["source"]["id"]
            source = a.reference / key / "view_0000.png"
            if available.get(key) != row["source"]["sha256"] or not source.resolve().is_relative_to(a.reference.resolve()):
                raise ValueError("invalid input provenance")
            target = stage / (key + ".png")
            shutil.copyfile(source, target)
            items[key] = digest(target)
        data = dict(format="front-views-v1", renderer=meta["binary"], sources=meta["data"],
                    split=a.split, gray_key=235, yaw=-.8, elevation=.42, hashes=items)
        atomic_bytes(stage / "inputs.json", json.dumps(data, indent=2).encode())
        stage.rename(a.out)
        print(a.split, len(items))


if __name__ == "__main__":
    main()

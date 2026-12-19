"""Verify the stored native E2b evidence and enumerate candidate proportions."""
import argparse
import json
from pathlib import Path

from study_refinement import ARMS, PROMPTS, SEEDS, digest


def proportion(kind, xyz):
    x, y, z = xyz
    return max(xyz)/min(xyz) if kind == "sphere" else z/max(x, y)


def audit(root):
    data = json.loads((root/"scores.json").read_text())
    if data["format"] != "refine-probe-v1":
        raise ValueError("unexpected report")
    ranges = {k:[] for k in PROMPTS}
    for probe, budget in ARMS:
        key = f"{probe}-{budget}"
        rows = data["results"][key]["rows"]
        if [(r["kind"],r["seed"]) for r in rows] != [(k,s) for k in PROMPTS for s in SEEDS]:
            raise ValueError("unexpected pairing")
        for row in rows:
            if row["status"] != "static_pass":
                continue
            kind, seed = row["kind"], row["seed"]
            folder = root/key/f"{kind}-{seed}-{budget}"
            for name, file in [("mesh","mesh.obj"),("field","field.f32"),("report","report.json")]:
                if digest(folder/file) != row[name]:
                    raise ValueError(f"changed {folder/file}")
            log = json.loads((folder/"report.json").read_text())
            if (log["probe"] != probe or log["iterations"] != budget or log["seed"] != seed
                    or log["prompt"] != PROMPTS[kind] or not log["diagnostic_only"]
                    or log["collision"]["status"] != "PASS"):
                raise ValueError(f"unexpected probe output {folder}")
            if key == "baseline-8":
                for step in log["history"][1:]:
                    for candidate in step["candidates"]:
                        surface = candidate["surface"]
                        if "xyz" in surface:
                            ranges[kind].append(proportion(kind, surface["xyz"]))
    for k, values in ranges.items():
        if values:
            print(k, len(values), min(values), max(values))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("root", type=Path)
    audit(p.parse_args().root)

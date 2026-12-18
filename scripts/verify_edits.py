"""Replay and contention probes on actual native assets. Training dependencies are offline only."""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes
from verify_outfit import PROMPT, TOOLS, check, run


def intent(rev: int, op: str, key: str, *, actor: str = "aster", **args) -> dict:
    return dict(format="outfit-intent-v1", actor=actor, expected_revision=rev, event_id=key, op=op, **args)


def write(path: Path, item: dict) -> Path:
    path.write_text(json.dumps(item))
    return path


def files(root: Path) -> dict:
    return {p.relative_to(root).as_posix(): digest(p) for p in root.rglob("*") if p.is_file()}


def links(folder: Path) -> dict:
    return {item["id"]: item for item in json.loads((folder/"report.json").read_text())["links"]}


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("model", type=Path)
    p.add_argument("--report", type=Path)
    a = p.parse_args()
    evidence = dict(format="wardrobe-events-probe-v1", model=digest(a.model/"manifest.json"),
                    binary=digest(TOOLS/"genesis-outfit"), revisions=[], rejections=[])
    with TemporaryDirectory() as tmp:
        base = Path(tmp)
        dest = base/"world"
        run("create", a.model, dest, "--prompt", PROMPT)
        original = {"dress", "hat", "belt", "bracelet", "glasses"}
        first = dest/"r000000"
        evidence["revisions"].append(check(first, original))
        original_files = files(dest)

        def attempt(item, code=0):
            before = files(dest)
            msg = write(base/"event.json", item)
            r = run("apply", a.model, dest, msg, code=code)
            after = files(dest)
            assert not list(dest.glob("*.stage-*"))
            if code:
                assert before == after and r.stderr
                reason = r.stderr.strip() if code==1 else json.loads(r.stderr)["status"]
                evidence["rejections"].append(dict(id=item["event_id"], code=code, reason=reason))
            else:
                assert all(after[k] == v for k, v in before.items())
                assert len(before) < len(after)

        for file in ("outfit_pose", "outfit_color", "outfit_pin"):
            event = json.loads((Path("configs")/(file+".json")).read_text())
            attempt(event)
            index = event["expected_revision"]+1
            folder = dest/f"r{index:06d}"
            evidence["revisions"].append(check(folder, original | ({"lapel"} if index == 3 else set())))
            if index == 1:
                assert links(first) == links(folder)
                assert digest(first/"mesh.obj") != digest(folder/"mesh.obj")
                assert digest(first/"color.f32") == digest(folder/"color.f32")
                report = json.loads((folder/"report.json").read_text())
                assert report["collision"]["motion"] == "linear-hinge-interval"
                evidence["pose_probes"] = report["collision"]["probes"]
            elif index == 2:
                last = dest/"r000001"
                assert digest(last/"mesh.obj") == digest(folder/"mesh.obj")
                assert digest(last/"color.f32") != digest(folder/"color.f32")
                for key, val in links(last).items():
                    other = links(folder)[key]
                    assert val["geometry_sha256"] == other["geometry_sha256"]
                    assert (val["color_sha256"] != other["color_sha256"]) == (key == "dress")
        attempt(intent(3, "unequip", "wear_rosette", id="lapel"), 1)
        attempt(intent(2, "unequip", "old", id="lapel"), 1)
        attempt(intent(3, "unequip", "wrong_owner", actor="other", id="lapel"), 1)
        attempt(intent(3, "adjust", "close", id="glasses", changes=dict(offset_mm=[0, 40, 0])), 2)
        attempt(intent(3, "adjust", "far", id="glasses", changes=dict(offset_mm=[0, -400, 0])), 1)
        attempt(intent(3, "pose", "blocked", angles={"left_arm": .65}), 2)
        attempt(intent(3, "pose", "sleeve", angles={"left_forearm": -.35}), 2)
        attempt(intent(3, "unequip", "missing", id="unknown"), 1)
        attempt(intent(3, "equip", "duplicate", item={"kind": "hat"}), 1)
        attempt(intent(3, "pose", "limit", angles={"head": 6.}), 1)
        attempt(intent(3, "adjust", "unsafe_field", id="dress", changes={"parent": "head"}), 1)
        attempt(intent(3, "adjust", "wrist", id="bracelet", changes=dict(color="#bd573a", scale=1.04)))
        assert links(dest/"r000004")["bracelet"]["geometry_sha256"] != links(dest/"r000003")["bracelet"]["geometry_sha256"]
        attempt(intent(4, "unequip", "remove_pin", id="lapel"))
        evidence["revisions"].append(check(dest/"r000005", original))
        assert all(v == files(dest)[k] for k, v in original_files.items())
        choices = [write(base/(s+".json"), intent(5, "adjust", s, id="belt", changes={"color": c}))
                   for s, c in (("ochre", "#efa045"), ("teal", "#0d7178"))]
        def compete(ev):
            return subprocess.run([TOOLS/"genesis-outfit", "apply", a.model, dest, ev],
                                  capture_output=True, text=True)
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(compete, choices))
        assert sorted(r.returncode for r in results) == [0, 1]
        assert any("stale revision" in r.stderr for r in results)
        assert len(list(dest.glob("r*"))) == 7
        evidence["competing_commits"] = 1
        run("verify", dest)
        damaged = base/"copy"
        shutil.copytree(dest, damaged)
        with (damaged/"r000006"/"rest.f64").open("r+b") as handle:
            handle.write(b"1234")
        run("verify", damaged, code=1)
        run("apply", a.model, damaged, write(base/"broken.json", intent(6, "unequip", "remove", id="belt")), code=1)
        assert not (damaged/"r000007").exists()
        with (dest/"r000001"/"report.json").open("ab") as handle:
            handle.write(b" ")
        run("verify", dest, code=1)
        run("apply", a.model, dest, base/"broken.json", code=1)
        evidence["tamper_rejections"] = 2
    if a.report:
        atomic_bytes(a.report, json.dumps(evidence, indent=2, allow_nan=False).encode())
    print("Verified pose, recolor, add, adjust, remove, contention, tampering and", len(evidence["rejections"]), "negative intents")


if __name__ == "__main__":
    main()

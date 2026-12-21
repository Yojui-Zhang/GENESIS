"""Shared atlas bytes never grant access to another node or release partial output."""
import json
import os
import subprocess

import numpy as np
import pytest

from genesis_lite.io import digest
from scripts.study_atlas_stream import BIN, store_atlas

pytestmark = pytest.mark.skipif(not BIN.is_file(), reason="build genesis-pbr-probe first")


def test_stream_node_binding_and_late_failure(tmp_path):
    scene = tmp_path/"scene.txt"
    source = "a"*64
    lines = [source]
    colour = store_atlas(tmp_path, np.zeros((1024, 1024, 5), dtype="u1"))
    normal = store_atlas(tmp_path, np.full((1024, 1024, 3), 255, dtype="u1"))
    for i in range(6):
        folder = tmp_path/str(i)
        folder.mkdir()
        obj, uv, basis, parts = [folder/name for name in ("mesh.obj", "uv.f64", "frames.f64", "parts.txt")]
        obj.write_text("v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
        np.zeros((3, 2), dtype="<f8").tofile(uv)
        np.tile(np.array([0, 0, 1, 1, 0, 0, 1], "<f8"), (3, 1)).tofile(basis)
        parts.write_text(f"FlightHelmet {source} {digest(obj)} {digest(uv)} {colour} 1\n"
                         f"node{i} 1\n{i+1} material{i} 1024 0\n{digest(basis)} {normal} 1 1 0 0 0\n")
        lines.append(f"node{i} material{i} 1024 0 {digest(parts)} {colour} {normal}")
    original = "\n".join(lines)+"\n"
    scene.write_text(original)
    pin = digest(scene)

    def run(sha, name, error=None):
        out = tmp_path/name
        result = subprocess.run([BIN, tmp_path, sha, out, "--stream"], text=True, capture_output=True,
                                env=dict(os.environ, GENESIS_SHARED_BYTES=str(9 << 20),
                                         GENESIS_ORT_THREADS="1"), timeout=15)
        if error:
            assert result.returncode == 1 and error in result.stderr
            assert not list(tmp_path.glob("*.stage-*"))
            if name != "ok":
                assert not out.exists()
        else:
            assert result.returncode == 0, result.stderr
        return out

    out = run(pin, "ok")
    receipt = digest(out/"report.json")
    report = json.loads((out/"report.json").read_bytes())
    assert report["loads"] == 3 and report["peak_reserved"] <= 9 << 20
    for i in range(6):
        rows = np.fromfile(out/str(i)/"samples.f64", "<f8").reshape(3, 25)
        assert (rows[:, 0] == i+1).all()
    run(pin, "ok", "output exists")
    scene.write_text(original.replace("node0", "temp").replace("node1", "node0").replace("temp", "node1"))
    run(pin, "tampered", "digest mismatch")
    run(digest(scene), "swap", "node binding")
    scene.write_text(original.replace("material1", "material0"))
    run(digest(scene), "material", "material binding")
    scene.write_text(original.replace(source, "b"*64))
    run(digest(scene), "stale", "node binding")
    scene.write_text(original)
    (tmp_path/"5/uv.f64").write_bytes(b"bad")
    run(pin, "late", "digest mismatch")
    assert receipt == digest(out/"report.json")

import json
import os
import struct
import subprocess

import numpy as np
import pytest

from genesis_lite.io import digest
from scripts.study_surface_pbr import BIN, unpack


def test_reject_external_reference():
    data = json.dumps({"buffers": [{}], "images": [{"uri": "../external.png"}]}).encode()
    header = struct.pack("<4sIII4s", b"glTF", 2, 28+len(data), len(data), b"JSON")
    with pytest.raises(ValueError, match="embedded only"):
        unpack(header+data+struct.pack("<I4s", 0, b"BIN\0"))


@pytest.mark.skipif(not BIN.is_file(), reason="build genesis-pbr-probe first")
def test_pbr_manifest_and_preserved_output(tmp_path):
    obj, uv, atlas = [tmp_path/p for p in ("mesh.obj", "uv.f64", "atlas.u8")]
    obj.write_text("v 0 0 0\nv 0 1 0\nv 0 1 1\nv 0 0 1\nf 1 2 3\nf 1 3 4\n")
    np.array([[0, 0], [.75, 0], [.75, .75], [0, .75]], "<f8").tofile(uv)
    with atlas.open("xb") as f:
        f.truncate(2048*2048*5)
        f.seek((512*2048+1024)*5)
        f.write(bytes([255, 0, 0, 0, 255]))
    manifest = tmp_path/"parts.txt"
    header = f"asset {'a'*64} {digest(obj)} {digest(uv)} {digest(atlas)} 2\n"
    manifest.write_text(header+"body 1\nchain 1\n")
    sha = digest(manifest)

    def run(dest, pin, error=None):
        proc = subprocess.run([BIN, tmp_path, pin, dest], capture_output=True, text=True,
                              env=dict(os.environ, GENESIS_ORT_THREADS="1"), timeout=15)
        if error:
            assert proc.returncode == 1 and error in proc.stderr and not dest.exists()
        else:
            assert proc.returncode == 0, proc.stderr

    out, bad = tmp_path/"ok", tmp_path/"bad"
    run(out, sha)
    samples = out/"samples.f64"
    old = digest(samples)
    rows = np.fromfile(samples, "<f8").reshape(3, 2, 19)
    np.testing.assert_array_equal(rows[0, :, 9:14], [[1, 0, 0, 0, 1], [0]*5])
    np.testing.assert_array_equal(rows[:, 0, 16], [1, 1, .2])
    manifest.write_text(header+"chain 1\nbody 1\n")
    run(bad, sha, "digest mismatch")
    manifest.write_text(header+"body 1\nbody 1\n")
    run(bad, digest(manifest), "bad part")
    manifest.write_text(header+"body 1\nchain 1\n")
    atlas.write_bytes(b"broken")
    run(bad, sha, "digest mismatch")
    run(bad, "0"*64, "digest mismatch")
    run_missing = subprocess.run([BIN, tmp_path/"absent", sha, bad], capture_output=True, timeout=15)
    assert run_missing.returncode == 1 and not bad.exists()
    assert digest(samples) == old

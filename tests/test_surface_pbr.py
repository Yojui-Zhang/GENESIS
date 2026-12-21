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


@pytest.mark.skipif(not BIN.is_file(), reason="build genesis-pbr-probe first")
def test_normal_mirror_repeat_and_rejection(tmp_path):
    # Shared edge split into two UV islands, with opposite tangent signs.
    obj, uv, atlas, frame, normal, manifest = [
        tmp_path/name for name in ("mesh.obj", "uv.f64", "atlas.u8",
                                    "frames.f64", "normal.u8", "parts.txt")]
    obj.write_text("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 0 0\nv 1 1 0\nv 0 1 0\nf 1 2 3\nf 4 5 6\n")
    np.repeat([[.25, .5], [.75, .5]], 3, axis=0).astype("<f8").tofile(uv)
    frames = np.tile(np.array([0, 0, 1, 1, 0, 0, 1], "<f8"), (6, 1))
    frames[3:, 6] = -1
    frames.tofile(frame)
    with atlas.open("xb") as f:
        f.truncate(2048*2048*5)
    with normal.open("xb") as f:
        f.truncate(2048*2048*3)
        # Rotation by pi/2 after doubling U and translation by (-.25, .125).
        # Both islands wrap to (.25, .625), preserving distinct orientations.
        f.seek((1280*2048+512)*3)
        f.write(bytes([128, 255, 255]))

    def pin():
        manifest.write_text(f"asset {'a'*64} {digest(obj)} {digest(uv)} {digest(atlas)} 1\n"
                            f"panel 2\n{digest(frame)} {digest(normal)} 2 1 {np.pi/2} -.25 .125\n")
        return digest(manifest)

    def run(sha, error=None, *, partial=False):
        dest = tmp_path/("bad" if error else ("partial" if partial else "ok"))
        mode = "--partial-normals" if partial else "--normals"
        proc = subprocess.run([BIN, tmp_path, sha, dest, mode], timeout=15,
                              capture_output=True, text=True)
        if error:
            assert proc.returncode == 1 and error in proc.stderr and not dest.exists()
            assert not list(tmp_path.glob("*.stage-*"))
        else:
            assert proc.returncode == 0, proc.stderr
            return np.fromfile(dest/"samples.f64", "<f8").reshape(3, 2, 25)

    sha = pin()
    data = run(sha)
    v = np.array([1, 255, 255])/np.linalg.norm([1, 255, 255])
    np.testing.assert_allclose(data[0, :, -3:], [v, v*[1, -1, 1]], atol=1e-12)
    frames[0, 6] = -1
    frames.tofile(frame)
    run(sha, "digest mismatch")
    run(sha, "digest mismatch", partial=True)
    run(pin(), "invalid handedness")
    isolated = run(pin(), partial=True)
    assert (tmp_path/"partial/normal_valid.u8").read_bytes() == bytes([0, 1])
    np.testing.assert_array_equal(isolated[:, :, :16], data[:, :, :16])
    np.testing.assert_array_equal(isolated[:, 1], data[:, 1])
    assert np.isnan(isolated[:, 0, 16:]).all()
    frames[0, 6] = 0
    frames.tofile(frame)
    run(pin(), "invalid handedness", partial=True)
    frames[0, 6] = -1
    for xyz in ([np.nan, 0, 0], [0, 0, 0], [0, 0, 1]):
        frames[0, 3:6] = xyz
        frames.tofile(frame)
        run(pin(), "degenerate normal frame", partial=True)
    frames[:3, 6] = 1
    frames[:3, 3:6] = 0
    frames.tofile(frame)
    run(pin(), "degenerate normal frame")
    frames[:3, 3] = 1
    frames.tofile(frame)
    sha = pin()
    normal.rename(tmp_path/"missing")
    run(sha, "regular file required")
    run(sha, "regular file required", partial=True)

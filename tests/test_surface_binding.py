import os
import subprocess

import pytest

from genesis_lite.io import digest
from scripts.study_surface_binding import BIN, fixture, run_case

pytestmark = pytest.mark.skipif(not BIN.is_file(), reason="build genesis-binding-probe first")


@pytest.mark.parametrize("profile", ["layers", "parts"])
def test_surface_sharing_and_isolation(tmp_path, profile):
    fixture(tmp_path)
    result = run_case(tmp_path, profile, profile, tmp_path, digest(tmp_path/"mesh.obj"),
                      digest(tmp_path/"material.f32"))
    assert result["passed"]
    assert [r["calls"] for r in result["runs"]] == [16, 4, 16]


def test_probe_rejects_bad_input_without_publication(tmp_path):
    fixture(tmp_path)
    obj, field, dest = tmp_path/"mesh.obj", tmp_path/"material.f32", tmp_path/"out"
    cmd = [BIN, "parts", "item", obj, digest(obj), field, digest(field), dest]

    def reject(args, reason, **env):
        run = subprocess.run(args, env=dict(os.environ, **env), capture_output=True,
                             timeout=10, text=True)
        assert run.returncode == 1 and reason in run.stderr
        assert not list(tmp_path.glob("out.stage-*"))

    reject([*cmd[:4], "0"*64, *cmd[5:]], "digest mismatch")
    reject(cmd, "GENESIS_SHARED_BYTES", GENESIS_SHARED_BYTES="-1")
    assert not dest.exists()
    subprocess.run(cmd, timeout=10, check=True)
    old = digest(dest/"samples.f64")
    reject(cmd, "output exists")
    assert digest(dest/"samples.f64") == old
    cmd[-1] = tmp_path/"invalid"
    field.write_bytes(b"bad")
    reject(cmd, "digest mismatch")
    cmd[6] = digest(field)
    reject(cmd, "map size")
    obj.write_text("v 0 0 0\nf 1 1 2\n")
    cmd[4] = digest(obj)
    reject(cmd, "vertex index")
    assert not cmd[-1].exists()

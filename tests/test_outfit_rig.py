"""Native slot-independent rig posing, exact transforms, safe output and per-node colors."""
import json
from pathlib import Path
import struct
import subprocess

import numpy as np
import pytest
from PIL import Image

BIN = Path("build/runtime/bin")
RIG = Path("configs/outfit_rig.json")
pytestmark = pytest.mark.skipif(not (BIN/"genesis-outfit").is_file(), reason="build native wardrobe first")


def run(command, *args, code=0):
    p = subprocess.run([BIN/command, *args], capture_output=True, text=True)
    assert p.returncode == code, p.stderr
    return p


def test_static_swept_parent_and_binary_color(tmp_path):
    a, b = tmp_path/"a", tmp_path/"b"
    pose = tmp_path/"pose.json"
    pose.write_text(json.dumps(dict(head=.55, left_forearm=-.38, right_forearm=-.24, right_arm=.13)))
    run("genesis-outfit", "rig", RIG, a)
    run("genesis-outfit", "rig", RIG, b, pose)
    run("genesis-check", b, "--sweep")
    neutral, current = (json.loads((f/"report.json").read_text()) for f in (a, b))
    assert neutral["collision"]["pair_count"] == 91
    assert current["collision"]["verified_pairs"] == 91
    assert current["collision"]["probes"] > 91
    assert neutral["links"] == current["links"]
    assert neutral["files"]["mesh.obj"] != current["files"]["mesh.obj"]
    assert neutral["files"]["color.f32"] == current["files"]["color.f32"]
    glb = tmp_path/"bundle.glb"
    run("genesis-glb", b, glb)
    raw = glb.read_bytes()
    n = struct.unpack_from("<I", raw, 12)[0]
    doc = json.loads(raw[20:n+20])
    assert len(doc["nodes"]) == len(current["links"])
    buffer = memoryview(raw)[28+n:]
    srgb = np.fromfile(b/"color.f32", dtype="<f4").reshape(-1, 3)
    for i, link in enumerate(current["links"]):
        node = doc["nodes"][i]
        prim = doc["meshes"][node["mesh"]]["primitives"][0]
        assert node["name"] == link["id"] and node["extras"]["role"] == "body"
        assert doc["materials"][prim["material"]]["pbrMetallicRoughness"]["metallicFactor"] == link["metallic"]
        accessor = doc["accessors"][prim["attributes"]["COLOR_0"]]
        view = doc["bufferViews"][accessor["bufferView"]]
        first, count = link["first_vertex"], link["vertices"]
        colors = np.frombuffer(buffer, count=count*3, offset=view["byteOffset"], dtype="<f4").reshape(-1, 3)
        c = srgb[first:first+count]
        linear = np.where(c <= .04045, c/12.92, ((c+.055)/1.055)**2.4)
        np.testing.assert_allclose(colors, linear, atol=2.e-7, rtol=0.)
    with (b/"color.f32").open("r+b") as handle:
        handle.write(b"xxxx")
    run("genesis-glb", b, tmp_path/"unsafe.glb", code=1)
    assert not (tmp_path/"unsafe.glb").exists()


def test_collision_limits_and_registry_errors(tmp_path):
    output = tmp_path/"bad"
    arg = tmp_path/"data.json"
    for pose, code in [({"left_arm": .65}, 2), ({"head": 3}, 1), ({"torso": .01}, 1), ({"missing": 0}, 1)]:
        arg.write_text(json.dumps(pose))
        res = run("genesis-outfit", "rig", RIG, output, arg, code=code)
        assert not output.exists()
        if code == 2:
            row = json.loads(res.stderr)["pairs"][0]
            assert {"left_arm", "torso"} == {row["a"], row["b"]}
    for bad in [dict(id="../gear"), dict(parent="later"), dict(axis=[0, 0, 0]), dict(unknown=True)]:
        data = json.loads(RIG.read_text())
        data["links"][0].update(bad)
        arg.write_text(json.dumps(data))
        run("genesis-outfit", "rig", arg, output, code=1)
        assert not output.exists() and not list(tmp_path.glob("bad.stage-*"))


def test_unseen_rig_does_not_require_retraining(tmp_path):
    rig = json.loads(RIG.read_text())
    rig["links"] = [{"id": "base", "origin": [0., 0., 0.], "axis": [0, 0, 1], "profile": "foot"},
                    {"id": "probe", "parent": "base", "origin": [0., 0., .2], "axis": [0, 0, 1],
                     "profile": "glove"}]
    rig["sockets"] = {}
    data = tmp_path/"two.json"
    data.write_text(json.dumps(rig))
    run("genesis-outfit", "rig", data, tmp_path/"two")
    assert json.loads((tmp_path/"two/report.json").read_text())["collision"]["verified_pairs"] == 1


def test_studio_preserves_assets_and_changes_only_observation(tmp_path):
    source = tmp_path/"source"
    run("genesis-outfit", "rig", RIG, source)
    before = {p.name: p.read_bytes() for p in source.iterdir()}
    def shot(name, *args, code=0):
        path = tmp_path/(name+".png")
        run("genesis-outfit", "render", source, path, "--size", "192", "--alpha", *args, code=code)
        if code:
            assert not path.exists()
            return
        with Image.open(path) as im:
            return np.asarray(im)
    a, b, c = shot("a"), shot("b", "--light-yaw", "125"), shot("c", "--yaw", "90")
    assert a.shape == (192, 192, 4) and 0 < (a[:, :, 3] > 0).sum() < 192*192/2
    assert np.array_equal(a[:, :, 3], b[:, :, 3]) and not np.array_equal(a, b)
    assert not np.array_equal(a[:, :, 3], c[:, :, 3])
    assert np.array_equal(a, shot("repeat"))
    shot("large", "--size", "9999", code=1)
    shot("oversample", "--aa", "128", code=1)
    shot("distance", "--span", "0", code=1)
    assert before == {p.name: p.read_bytes() for p in source.iterdir()}

"""R2c. Offline adapter for six pinned, single-atlas Khronos GLBs."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import struct
import subprocess
import time

import numpy as np
from PIL import Image
import trimesh
from trimesh.exchange import gltf

from genesis_lite.io import digest
from genesis_lite.materials import srgb_to_linear
from scripts.prepare_public_shapes import ASSETS, RAW, REV
from scripts.r1b.data import publish, verify

BIN = Path("build/r2/runtime/genesis-pbr-probe")
INDEX = RAW/"fields24/sources.json"
INDEX_SHA = "58aeb72fa41fc818e29a89d2491250643164c7808bb803f2b399fd1693fa305f"
LOADER = "2cb526d86179ab36d6b475ac6b9909935811661af4b920ff0f83b58c6c84b558"


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def inputs():
    verify(INDEX, RAW, INDEX_SHA, 16384)
    rows = json.loads(INDEX.read_bytes())
    require([r["name"] for r in rows] == list(ASSETS), "source order")
    for row in rows:
        name = row["name"]
        card, path = RAW/f"{name}.md", RAW/f"{name}.glb"
        require(row["url"].endswith(f"/{REV}/Models/{name}/glTF-Binary/{name}.glb"), "revision")
        verify(card, RAW, row["card_sha256"], 65536)
        verify(path, RAW, row["sha256"], 16 << 20)
        rights = [s for s in card.read_text().splitlines() if "&copy;" in s]
        require(rights and all("publicdomain/zero/1.0" in s for s in rights), "rights")
        yield row, path


def unpack(data):
    magic, version, total, length, tag = struct.unpack_from("<4sIII4s", data)
    require((magic, version, total, tag) == (b"glTF", 2, len(data), b"JSON")
            and length <= 1 << 20, "GLB header")
    doc = json.loads(data[20:20+length])
    size, kind = struct.unpack_from("<I4s", data, 20+length)
    require(kind == b"BIN\0" and size+28+length == total and len(doc["buffers"]) == 1
            and all("uri" not in item for item in doc["buffers"]+doc["images"]), "embedded only")
    return doc, memoryview(data)[28+length:]


def chunk(doc, blob, number):
    view = doc["bufferViews"][number]
    start, n = view.get("byteOffset", 0), view["byteLength"]
    require(view["buffer"] == 0 and "byteStride" not in view and
            0 <= start < start+n <= len(blob), "buffer view")
    return blob[start:start+n]


def accessor(doc, blob, number, width):
    a = doc["accessors"][number]
    dtype = {5123: "<u2", 5126: "<f4"}[a["componentType"]]
    view = chunk(doc, blob, a["bufferView"])
    return np.frombuffer(view, dtype, a["count"]*width, a.get("byteOffset", 0)).reshape(-1, width)


def lookup(doc, blob, key, uv):
    pbr = doc["materials"][0]["pbrMetallicRoughness"]
    image = doc["images"][doc["textures"][pbr[key]["index"]]["source"]]
    with Image.open(BytesIO(chunk(doc, blob, image["bufferView"]))) as im:
        require(im.size == (2048, 2048), "resolution")
        x, y = np.floor(uv.T*2048).astype(int) % 2048
        return np.asarray(im.convert("RGB"))[y, x].astype(float)/255


def prepare(data, row, doc, blob, root):
    # Trimesh builds the scene. The independent reference reads the original
    # indices and uses the known Y half-turn and translations in these six files.
    scene = trimesh.load_scene(BytesIO(data), file_type="glb", process=False)
    name = row["name"]
    require(len(doc["materials"]) == 1 and not doc.get("extensionsUsed"), "unsupported atlas")
    parts, coords, refs = [], [], []
    offset = 1
    atlas = None
    with (root/"mesh.obj").open("x") as obj:
        for node in doc["nodes"]:
            if "mesh" not in node:
                continue
            label = node["name"]
            transform, key = scene.graph[label]
            mesh = scene.geometry[key]
            primitives = doc["meshes"][node["mesh"]]["primitives"]
            require(len(primitives) == 1 and primitives[0]["material"] == 0, "primitive")
            prim = primitives[0]
            faces = accessor(doc, blob, prim["indices"], 1).reshape(-1, 3)
            attrs = prim["attributes"]
            vertices = accessor(doc, blob, attrs["POSITION"], 3).astype(float)
            uv = accessor(doc, blob, attrs["TEXCOORD_0"], 2).astype(float)
            require(np.array_equal(mesh.faces, faces) and np.array_equal(mesh.vertices, vertices),
                    "source ordering")
            converted = mesh.visual.uv.copy()
            converted[:, 1] = 1-converted[:, 1]
            require(np.max(np.abs(uv-converted)) <= 6e-8, "UV orientation")
            # Preserve original accessor precision at texel boundaries.
            coords.append(uv)
            points = trimesh.transform_points(mesh.vertices, transform)
            np.savetxt(obj, points, fmt="v %.17g %.17g %.17g")
            np.savetxt(obj, mesh.faces+offset, fmt="f %d %d %d")
            offset += len(vertices)
            parts.append((label, len(faces)))
            mat = mesh.visual.material
            if atlas is None:
                atlas = np.dstack((np.asarray(mat.baseColorTexture.convert("RGB")),
                                   np.asarray(mat.metallicRoughnessTexture.convert("RGB"))[:, :, 1:3]))
                atlas.tofile(root/"atlas.u8")
            tri = ((vertices + node.get("translation", [0, 0, 0]))*[-1, 1, -1])[faces]
            a, b, c = tri.transpose(1, 0, 2)
            n = np.cross(b-a, c-a)
            n /= np.linalg.norm(n, axis=1)[:, None]
            refs.append(np.column_stack((np.full(len(faces), len(parts)), tri.mean(1), n,
                                         uv[faces].mean(1))))
    np.vstack(coords).astype("<f8").tofile(root/"uv.f64")
    ref = np.vstack(refs)
    rgb = srgb_to_linear(lookup(doc, blob, "baseColorTexture", ref[:, 7:9]))
    mr = lookup(doc, blob, "metallicRoughnessTexture", ref[:, 7:9])[:, 1:3]
    expected = []
    for i in range(3):
        light = .2+.8*np.maximum(0, ref[:, 4:5]*(-1 if i == 2 else 1))
        expected.append(np.column_stack((ref, rgb, mr, ref[:, 1 if i == 1 else 2], ref[:, 3], rgb*light)))
    files = [digest(root/f) for f in ("mesh.obj", "uv.f64", "atlas.u8")]
    with (root/"parts.txt").open("x") as f:
        print(name, row["sha256"], *files, len(parts), file=f)
        for label, count in parts:
            print(label, count, file=f)
    return parts, np.stack(expected)


def replay(root, parts, expected):
    runs = []
    count = expected.shape[1]
    sha = digest(root/"parts.txt")
    for budget in (0, 4 << 20):
        dest = root/str(budget)
        env = dict(os.environ, GENESIS_ORT_THREADS="1", GENESIS_SHARED_BYTES=str(budget))
        start = time.monotonic()
        subprocess.run([BIN, root, sha, dest], env=env, check=True, timeout=15)
        elapsed = time.monotonic()-start
        log = json.loads((dest/"report.json").read_bytes())
        sample = dest/"samples.f64"
        values = np.fromfile(sample, "<f8").reshape(expected.shape)
        error = float(np.max(np.abs(values-expected)))
        passed = (error <= 1e-8 and elapsed <= 15 and 0 < log["peak_kib"] <= 256*1024
                  and log["checked"] == [p for p, _ in parts]
                  and log["calls"] == log["samples"] == count*(1 if budget else 3)
                  and (0 < log["bytes"] <= budget if budget else log["bytes"] == 0))
        runs.append(dict(budget=budget, error=error, ms=elapsed*1000, sha=digest(sample),
                         passed=passed, **log))
    passed = all(r["passed"] for r in runs) and runs[0]["sha"] == runs[1]["sha"]
    return dict(parts=parts, manifest=sha, runs=runs, passed=passed)


def study(out):
    start = time.monotonic()
    require(trimesh.__version__ == "4.12.2" and digest(Path(gltf.__file__)) == LOADER, "loader")
    out.mkdir()
    cases = []
    for row, path in inputs():
        name = row["name"]
        with path.open("rb") as f:
            data = f.read((16 << 20)+1)
        require(sha256(data).hexdigest() == row["sha256"], "changed GLB")
        doc, blob = unpack(data)
        case = dict(**row, split=ASSETS[name][0])
        if doc.get("extensionsUsed"):
            case.update(unknown=doc["extensionsUsed"])
        else:
            root = out/name
            root.mkdir()
            parts, expected = prepare(data, row, doc, blob, root)
            case.update(replay(root, parts, expected))
        cases.append(case)
    elapsed = time.monotonic()-start
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    ok = (elapsed <= 180 and size < (512 << 20)
          and [c["name"] for c in cases if "unknown" in c] == ["ToyCar"]
          and sum(len(c.get("parts", [])) for c in cases) == 8
          and all(c.get("passed") for c in cases if "unknown" not in c))
    publish(out/"results.json", dict(binary=digest(BIN), loader=LOADER, index=INDEX_SHA,
                                     cases=cases, passed=ok, seconds=elapsed, artifact_bytes=size))
    return ok


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    raise SystemExit(0 if study(parser.parse_args().out) else 1)

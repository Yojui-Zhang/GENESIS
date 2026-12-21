"""R2f: compare serial node replay and bounded atlas reuse on the pinned helmet."""
import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import subprocess
import time

import numpy as np
from PIL import Image
import trimesh
from trimesh.exchange import gltf

from genesis_lite.io import digest
from genesis_lite.materials import srgb_to_linear
from scripts.fetch_flighthelmet import CARD, DOC
from scripts.r1b.data import publish, verify
from scripts.study_surface_pbr import BIN, LOADER, require, unit

PINS = Path("configs/flighthelmet.json")
REVISION = "2ec56f4ebda7bcc0bd163d6c25bf8b4846777426b471525dda6bfb8f6f92d83e"
BUDGETS = (0, 4 << 20, 36 << 20, 1)


def source_files(root):
    verify(PINS, Path("configs"), REVISION)
    verify(root/"README.md", root, CARD, 65536)
    files = {}
    for name, pin in json.loads(PINS.read_bytes()).items():
        path = root/name
        verify(path, root, pin["sha256"], 8 << 20)
        with path.open("rb") as f:
            data = f.read(pin["size"]+1)
        require(len(data) == pin["size"] and sha256(data).hexdigest() == pin["sha256"], "source")
        files[name] = data
    require(sha256(files["FlightHelmet.gltf"]).hexdigest() == DOC, "description")
    return files


def raw(doc, files, idx, width):
    a = doc["accessors"][idx]
    view = doc["bufferViews"][a["bufferView"]]
    dtype = np.dtype({5123: "<u2", 5126: "<f4"}[a["componentType"]])
    stride = dtype.itemsize*width
    offset = a.get("byteOffset", 0)
    require(view["buffer"] == 0 and view.get("byteStride", stride) == stride
            and offset+a["count"]*stride <= view["byteLength"], "accessor")
    return np.frombuffer(files["FlightHelmet.bin"], dtype, a["count"]*width,
                         view.get("byteOffset", 0)+offset).reshape(-1, width)


def store_atlas(root, array):
    data = array.tobytes()
    key = sha256(data).hexdigest()
    path = root/(key+".u8")
    if path.exists():
        verify(path, root, key)
    else:
        with path.open("xb") as f:
            f.write(data)
    return key


def reference(doc, files, material, part, attributes, faces, width):
    tri = attributes["POSITION"][faces]
    a, b, c = tri.transpose(1, 0, 2)
    pos = tri.mean(1)
    geometric = unit(np.cross(b-a, c-a))
    uv = attributes["TEXCOORD_0"][faces].mean(1)
    x, y = np.floor(uv.T*width).astype(int) % width

    def pixels(info):
        image = doc["images"][doc["textures"][info["index"]]["source"]]
        with Image.open(BytesIO(files[image["uri"]])) as im:
            require(im.size == (width, width), "source resolution")
            return np.asarray(im.convert("RGB"))[y, x].astype(float)/255

    pbr = material["pbrMetallicRoughness"]
    rgb = srgb_to_linear(pixels(pbr["baseColorTexture"]))
    mr = pixels(pbr["metallicRoughnessTexture"])[:, 1:]
    normal = attributes["NORMAL"]
    tangent = attributes["TANGENT"]
    signs = tangent[faces, 3]
    valid = np.all(signs == signs[:, :1], axis=1)
    axes = np.stack((tangent[:, :3], np.cross(normal, tangent[:, :3])*tangent[:, 3:], normal), axis=1)
    basis = unit(axes[faces[valid]].mean(1))
    local = unit(pixels(material["normalTexture"])*2-1)
    local[~valid] = np.nan
    world = np.full_like(local, np.nan)
    world[valid] = unit(np.einsum("ni,nij->nj", local[valid], basis))
    rows = []
    for i in range(3):
        light = .2+.8*np.maximum(0, world[:, :1]*(-1 if i == 2 else 1))
        rows.append(np.column_stack((np.full(len(faces), part), pos, geometric, uv, rgb, mr,
                                     pos[:, 0 if i == 1 else 1], pos[:, 2], light*rgb, local, world)))
    return np.stack(rows), valid


def prepare(source, root):
    files = source_files(source)
    doc = json.loads(files["FlightHelmet.gltf"])
    require(trimesh.__version__ == "4.12.2" and digest(Path(gltf.__file__)) == LOADER, "loader")
    scene = trimesh.load_scene(BytesIO(files["FlightHelmet.gltf"]), file_type="gltf",
                               resolver=files, process=False)
    nodes, lines, refs = [], [REVISION], []
    for i, node in enumerate(doc["nodes"]):
        folder = root/str(i)
        folder.mkdir()
        label = node["name"]
        transform, key = scene.graph[label]
        mesh = scene.geometry[key]
        prim = doc["meshes"][node["mesh"]]["primitives"][0]
        material = doc["materials"][prim["material"]]
        mat = mesh.visual.material
        require(mat.name == material["name"] and np.array_equal(transform, np.eye(4)), "node")
        faces = raw(doc, files, prim["indices"], 1).reshape(-1, 3)
        attrs = {name: raw(doc, files, prim["attributes"][name], w).astype(float)
                 for name, w in (("POSITION", 3), ("NORMAL", 3), ("TANGENT", 4), ("TEXCOORD_0", 2))}
        uv = attrs["TEXCOORD_0"]
        require(np.array_equal(mesh.vertices, attrs["POSITION"]) and np.array_equal(mesh.faces, faces)
                and np.allclose(mesh.visual.uv, np.column_stack((uv[:, 0], 1-uv[:, 1])), atol=6e-8, rtol=0),
                "source ordering")
        with (folder/"mesh.obj").open("x") as f:
            np.savetxt(f, mesh.vertices, fmt="v %.17g %.17g %.17g")
            np.savetxt(f, mesh.faces+1, fmt="f %d %d %d")
        uv.astype("<f8").tofile(folder/"uv.f64")
        np.column_stack((attrs["NORMAL"], attrs["TANGENT"])).astype("<f8").tofile(folder/"frames.f64")
        width = mat.normalTexture.width
        colour = store_atlas(root, np.dstack((np.asarray(mat.baseColorTexture.convert("RGB")),
                                              np.asarray(mat.metallicRoughnessTexture.convert("RGB"))[:, :, 1:3])))
        normal = store_atlas(root, np.asarray(mat.normalTexture.convert("RGB")))
        transmission = int("KHR_materials_transmission" in material.get("extensions", {}))
        manifest = folder/"parts.txt"
        with manifest.open("x") as f:
            print("FlightHelmet", REVISION, digest(folder/"mesh.obj"), digest(folder/"uv.f64"), colour, 1, file=f)
            print(label, len(faces), file=f)
            print(i+1, mat.name, width, transmission, file=f)
            print(digest(folder/"frames.f64"), normal, 1, 1, 0, 0, 0, file=f)
        lines.append(f"{label} {mat.name} {width} {transmission} {digest(manifest)} {colour} {normal}")
        refs.append(reference(doc, files, material, i+1, attrs, faces, width))
        nodes.append(dict(label=label, material=mat.name, width=width, faces=len(faces),
                          transmission="unknown" if transmission else "absent",
                          unknown_faces=np.flatnonzero(~refs[-1][1]).tolist()))
    with (root/"scene.txt").open("x") as f:
        f.write("\n".join(lines)+"\n")
    return nodes, refs


def replay(root, budget, nodes, refs):
    out = root/f"run-{budget}"
    env = dict(os.environ, GENESIS_SHARED_BYTES=str(budget), GENESIS_ORT_THREADS="1")
    pin = digest(root/"scene.txt")
    start = time.monotonic()
    subprocess.run([BIN, root, pin, out, "--stream"], env=env, check=True, timeout=15)
    elapsed = time.monotonic()-start
    log = json.loads((out/"report.json").read_bytes())
    shared = budget == (36 << 20)
    factor = 1 if budget > 1 else 3
    passed = (elapsed <= 15 and 0 < log["peak_kib"] <= 256*1024 and log["scene"] == pin
              and log["loads"] == 6-int(shared) and log["peak_reserved"] <= budget
              and log["atlas_bytes"] == sum(n["width"]**2*8 for n in nodes)-int(shared)*(32 << 20))
    checks = []
    for i, (node, (expected, valid)) in enumerate(zip(nodes, refs)):
        folder = out/str(i)
        info = json.loads((folder/"report.json").read_bytes())
        sample, mask = folder/"samples.f64", folder/"normal_valid.u8"
        data = np.fromfile(sample, "<f8").reshape(expected.shape)
        known = np.isfinite(expected)
        require(np.isfinite(data[known]).all() and np.isnan(data[~known]).all(), "invalid values")
        error = float(np.max(np.abs(data[known]-expected[known])))
        unit_error = float(np.max(np.abs(np.linalg.norm(data[:, valid, -3:], axis=2)-1)))
        ok = (np.array_equal(np.fromfile(mask, "u1"), valid) and error <= 1e-8 and unit_error <= 1e-8
              and info["checked"] == [node["label"]] and info["part"] == i+1
              and all(info[k] == node[k] for k in ("transmission", "material", "width"))
              and info["atlas_reused"] == (shared and i == 1)
              and info["unknown"] == len(node["unknown_faces"])
              and info["normal_decodes"] == int(valid.sum())*factor
              and info["calls"] == info["samples"] == len(valid)*factor
              and (0 < info["bytes"] <= budget if factor == 1 else info["bytes"] == 0))
        checks.append(dict(**info, error=error, unit_error=unit_error, passed=ok,
                           sample=digest(sample), mask=digest(mask)))
        passed &= ok
    return dict(**log, budget=budget, ms=elapsed*1000, passed=passed, nodes=checks)


def study(source, out):
    start = time.monotonic()
    out.mkdir()
    nodes, refs = prepare(source, out)
    runs = []
    for budget in BUDGETS:
        try:
            runs.append(replay(out, budget, nodes, refs))
        except (ValueError, subprocess.SubprocessError) as e:
            runs.append(dict(budget=budget, passed=False, failure=str(e)[:200]))
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    elapsed = time.monotonic()-start
    ok = (elapsed <= 180 and size < (512 << 20) and len(nodes) == 6 and sum(n["faces"] for n in nodes) == 94722
          and all(r["passed"] for r in runs)
          and all(len({(r["nodes"][i]["sample"], r["nodes"][i]["mask"]) for r in runs}) == 1
                  for i in range(6)))
    publish(out/"results.json", dict(source=REVISION, binary=digest(BIN), loader=LOADER, nodes=nodes,
                                     runs=runs, seconds=elapsed, artifact_bytes=size, passed=ok))
    return ok


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    raise SystemExit(0 if study(args.source, args.out) else 1)

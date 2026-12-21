"""R2c–e. Offline adapter for six pinned, single-atlas Khronos GLBs."""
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


def unit(v):
    lengths = np.linalg.norm(v, axis=-1, keepdims=True)
    require(np.all(np.isfinite(lengths) & (lengths > 1e-12)), "degenerate frame")
    return v/lengths


def frame_data(doc, blob, attrs, transform, faces):
    normal = accessor(doc, blob, attrs["NORMAL"], 3).astype(float)
    tangent = accessor(doc, blob, attrs["TANGENT"], 4).astype(float)
    rotation = transform[:3, :3]
    require(np.allclose(rotation.T @ rotation, np.eye(3)) and np.linalg.det(rotation) > 0,
            "only rigid source nodes")
    frames = np.column_stack((normal @ rotation.T, tangent[:, :3] @ rotation.T, tangent[:, 3]))
    # Reference operates in original node coordinates, then applies the known half turn.
    axes = np.stack((tangent[:, :3], np.cross(normal, tangent[:, :3])*tangent[:, 3:], normal), 1)
    handed = tangent[faces, 3]
    require(np.all(np.abs(handed) == 1), "invalid handedness")
    valid = np.all(handed == handed[:, :1], axis=1)
    mixed = np.flatnonzero(~valid)
    basis = np.full((len(faces), 3, 3), np.nan)
    basis[valid] = unit(axes[faces[valid]].mean(1))
    return frames, basis, int(np.all(handed < 0, axis=1).sum()), mixed


def prepare(data, row, doc, blob, root, normals=False):
    # Trimesh builds the scene. The independent reference reads the original
    # indices and uses the known Y half-turn and translations in these six files.
    scene = trimesh.load_scene(BytesIO(data), file_type="glb", process=False)
    name = row["name"]
    require(len(doc["materials"]) == 1 and not doc.get("extensionsUsed"), "unsupported atlas")
    parts, coords, refs = [], [], []
    frames, bases, negative, mixed = [], [], 0, []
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
            if normals:
                frame, basis, minus, bad = frame_data(doc, blob, attrs, transform, faces)
                mixed.extend((bad + sum(n for _, n in parts)).tolist())
                frames.append(frame)
                bases.append(basis)
                negative += minus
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
                if normals:
                    require(mat.normalTexture.size == (2048, 2048), "normal resolution")
                    np.asarray(mat.normalTexture.convert("RGB")).tofile(root/"normal.u8")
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
    extra = []
    nx = ref[:, 4:5]
    if normals:
        tex = doc["materials"][0]["normalTexture"]
        require(set(tex) == {"index"}, "unsupported normal texture settings")
        image = doc["images"][doc["textures"][tex["index"]]["source"]]
        with Image.open(BytesIO(chunk(doc, blob, image["bufferView"]))) as im:
            x, y = np.floor(ref[:, 7:9].T*2048).astype(int) % 2048
            local = unit(np.asarray(im.convert("RGB"))[y, x].astype(float)*2-255)
        valid = np.ones(len(ref), dtype=bool)
        valid[mixed] = False
        local[~valid] = np.nan
        world = np.full_like(local, np.nan)
        world[valid] = unit(np.einsum("ni,nij->nj", local[valid], np.vstack(bases)[valid]))*[-1, 1, -1]
        extra = [local, world]
        nx = world[:, :1]
        np.vstack(frames).astype("<f8").tofile(root/"frames.f64")
    expected = []
    for i in range(3):
        light = .2+.8*np.maximum(0, nx*(-1 if i == 2 else 1))
        expected.append(np.column_stack((ref, rgb, mr, ref[:, 1 if i == 1 else 2], ref[:, 3], rgb*light, *extra)))
    files = [digest(root/f) for f in ("mesh.obj", "uv.f64", "atlas.u8")]
    with (root/"parts.txt").open("x") as f:
        print(name, row["sha256"], *files, len(parts), file=f)
        for label, count in parts:
            print(label, count, file=f)
        if normals:
            print(digest(root/"frames.f64"), digest(root/"normal.u8"), 1, 1, 0, 0, 0, file=f)
    return parts, np.stack(expected), negative, mixed


def check_mixed(root):
    runs = []
    for budget in (0, 4 << 20, 1):
        dest = root/str(budget)
        env = dict(os.environ, GENESIS_ORT_THREADS="1", GENESIS_SHARED_BYTES=str(budget))
        run = subprocess.run([BIN, root, digest(root/"parts.txt"), dest, "--normals"],
                             env=env, timeout=15, capture_output=True, text=True)
        rejected = (run.returncode == 1 and run.stderr.strip() == "invalid handedness"
                    and not dest.exists() and not list(root.glob("*.stage-*")))
        runs.append(dict(budget=budget, rejected=rejected, code=run.returncode))
    return runs


def replay(root, parts, expected, *, partial=False):
    runs = []
    count = expected.shape[1]
    sha = digest(root/"parts.txt")
    normals = expected.shape[-1] == 25
    flags = ["--partial-normals"] if partial else (["--normals"] if normals else [])
    valid = np.isfinite(expected[0, :, -1])
    known = np.isfinite(expected)
    for budget in ((0, 4 << 20, 1) if normals else (0, 4 << 20)):
        dest = root/(("partial-" if partial else "")+str(budget))
        env = dict(os.environ, GENESIS_ORT_THREADS="1", GENESIS_SHARED_BYTES=str(budget))
        start = time.monotonic()
        subprocess.run([BIN, root, sha, dest] + flags, env=env, check=True, timeout=15)
        elapsed = time.monotonic()-start
        log = json.loads((dest/"report.json").read_bytes())
        sample = dest/"samples.f64"
        values = np.fromfile(sample, "<f8").reshape(expected.shape)
        require(np.isfinite(values[known]).all() and np.isnan(values[~known]).all(), "invalid values")
        error = float(np.max(np.abs(values[known]-expected[known])))
        if partial:
            mask = dest/"normal_valid.u8"
            require(np.array_equal(np.fromfile(mask, "u1"), valid), "incorrect validity mask")
            require(log["unknown"] == int((~valid).sum()), "incorrect unknown count")
            require(log["normal_decodes"] == int(valid.sum())*(1 if budget > 1 else 3),
                    "incorrect normal decode count")
            log["mask_sha"] = digest(mask)
        if normals and valid.any():
            lengths = np.linalg.norm(values[:, valid, -3:], axis=2)
            log["unit_error"] = float(np.max(np.abs(lengths-1)))
        passed = (log.get("unit_error", 0) <= 1e-8 and error <= 1e-8 and elapsed <= 15 and 0 < log["peak_kib"] <= 256*1024
                  and log["checked"] == [p for p, _ in parts]
                  and log["calls"] == log["samples"] == count*(1 if budget > 1 else 3)
                  and (0 < log["bytes"] <= budget if budget > 1 else log["bytes"] == 0))
        runs.append(dict(budget=budget, error=error, ms=elapsed*1000, sha=digest(sample),
                         passed=passed, **log))
    passed = all(r["passed"] for r in runs) and len({r["sha"] for r in runs}) == 1
    return dict(parts=parts, manifest=sha, runs=runs, passed=passed)


def compare_partial(root, parts, expected, mixed, archived):
    require(mixed == archived.get("mixed_faces", []), "unknown set differs from R2d")
    result = replay(root, parts, expected, partial=True)
    result["mixed_faces"] = mixed
    result["known_faces"] = expected.shape[1]-len(mixed)
    if mixed:
        result["refusal_checks"] = check_mixed(root)
        result["passed"] &= all(r["rejected"] for r in result["refusal_checks"])
    else:
        strict = replay(root, parts, expected)
        original = [r["sha"] for r in archived["runs"]]
        result["strict_runs"] = strict["runs"]
        result["passed"] &= (strict["passed"] and [r["sha"] for r in strict["runs"]] == original
                             and [r["sha"] for r in result["runs"]] == original)
    return result


def study(out, normals=False, partial=False):
    start = time.monotonic()
    require(trimesh.__version__ == "4.12.2" and digest(Path(gltf.__file__)) == LOADER, "loader")
    out.mkdir()
    cases = []
    if partial:
        normals = True
        pin = Path("docs/results_reuse/r2d.json")
        verify(pin, Path("docs"), "30c96e8a70b135c69acc11a5034fe4771741a33f4adf8df9db38e94a10ed74d4")
        previous = {c["name"]: c for c in json.loads(pin.read_bytes())["cases"]}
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
            try:
                parts, expected, negative, mixed = prepare(data, row, doc, blob, root, normals)
                if partial:
                    case.update(compare_partial(root, parts, expected, mixed, previous[name]))
                    cases.append(case)
                    continue
                if mixed:
                    case.update(passed=False, failure="mixed handedness", mixed_faces=mixed,
                                parts=parts, refusal_checks=check_mixed(root))
                    cases.append(case)
                    continue
                case.update(replay(root, parts, expected))
                if normals:
                    delta = np.linalg.norm(expected[0, :, -3:]-expected[0, :, 4:7], axis=1)
                    case.update(negative_faces=negative, mean_normal_delta=float(delta.mean()),
                                max_normal_delta=float(delta.max()))
            except (ValueError, subprocess.SubprocessError) as exc:
                case.update(passed=False, failure=str(exc)[:200])
        cases.append(case)
    elapsed = time.monotonic()-start
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    ok = (elapsed <= 180 and size < (512 << 20)
          and [c["name"] for c in cases if "unknown" in c] == ["ToyCar"]
          and sum(len(c.get("parts", [])) for c in cases) == 8
          and all(c.get("passed") for c in cases if "unknown" not in c))
    if partial:
        ok = (ok and sum(c.get("known_faces", 0) for c in cases) == 38730
              and sum(len(c.get("mixed_faces", [])) for c in cases) == 80)
    publish(out/"results.json", dict(partial=partial, normals=normals, binary=digest(BIN), loader=LOADER, index=INDEX_SHA,
                                     cases=cases, passed=ok, seconds=elapsed, artifact_bytes=size))
    return ok


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("out", type=Path)
    parser.add_argument("--normals", action="store_true")
    parser.add_argument("--partial-normals", action="store_true")
    args = parser.parse_args()
    raise SystemExit(0 if study(args.out, args.normals, args.partial_normals) else 1)

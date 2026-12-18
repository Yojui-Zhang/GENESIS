"""Blender background import test. Runs after native asset generation, never in production."""
from __future__ import annotations

import json
from pathlib import Path
import sys

import bpy
import numpy as np
from mathutils import Matrix, Vector, kdtree


def check(source: Path, glb: Path, output: Path) -> None:
    report = json.loads((source / "report.json").read_text())
    with (source / "mesh.obj").open() as stream:
        points = np.asarray([[float(x) for x in line.split()[1:]] for line in stream if line.startswith("v ")])
    points *= report.get("meters_per_unit", 1.)
    if output.exists() or output.suffix != ".blend":
        raise FileExistsError("new .blend destination required")
    bpy.ops.wm.read_factory_settings(use_empty=True)
    status = bpy.ops.import_scene.gltf(filepath=str(glb.resolve()))
    assert "FINISHED" in status
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == "MESH"]
    links = report.get("links", [])
    assert len(meshes) == (len(links) or 1)
    assert sum(len(obj.data.polygons) for obj in meshes) == report["faces"]
    if links:
        by_id = {obj.name: obj for obj in meshes}
        transforms = {}
        for part in links:
            obj = by_id[part["id"]]
            assert len(obj.data.polygons) == part["faces"]
            frame = Matrix.Identity(4)
            if "parent" in part:
                assert obj.parent == by_id[part["parent"]]
                frame = transforms[part["parent"]]
            if "joint" in part:
                joint = part["joint"]
                pivot = Vector(joint["pivot"])*report.get("meters_per_unit", 1.)
                assert (obj.matrix_world.translation-frame@pivot).length < 1.e-5
                angle = report.get("pose", {}).get(part["id"], 0.)
                rotation = Matrix.Rotation(angle, 4, Vector(joint["axis"]))
                frame = frame @ Matrix.Translation(pivot) @ rotation @ Matrix.Translation(-pivot)
            transforms[part["id"]] = frame
    if (source / "material.f32").exists():
        assert len(meshes[0].data.uv_layers) == 1
        assert len(bpy.data.images) >= 3
        assert all(v.packed_file for v in bpy.data.images)
    if (source / "color.f32").exists():
        assert all(obj.data.color_attributes for obj in meshes)
        if report.get("format") == "outfit-asset-v1":
            for part in links:
                obj = by_id[part["id"]]
                assert obj.get("geometry_sha256") == part["geometry_sha256"]
                assert obj.get("color_sha256") == part["color_sha256"]
                assert obj.active_material is not None
    reference = kdtree.KDTree(len(points))
    for i, p in enumerate(points):
        reference.insert(p, i)
    reference.balance()
    nearest = set()
    max_error = 0.
    for obj in meshes:
        matrix = obj.matrix_world
        for v in obj.data.vertices:
            _, index, error = reference.find(matrix @ v.co)
            nearest.add(index)
            max_error = max(max_error, error)
    assert len(nearest) == len(points) and max_error < 2.e-6, (len(nearest), len(points), max_error)
    print("VERIFIED", source.name, len(points), report["faces"], len(meshes), "max error", max_error)
    bpy.ops.wm.save_as_mainfile(filepath=str(output.resolve()), check_existing=True, compress=True)
    bpy.ops.wm.open_mainfile(filepath=str(output.resolve()), load_ui=False)
    assert sum(len(o.data.polygons) for o in bpy.context.scene.objects if o.type == "MESH") == report["faces"]


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--")+1:]
    if not args or len(args) % 3:
        raise ValueError("expected one or more ASSET_DIRECTORY FILE.glb NEW_FILE.blend triples")
    for i in range(0, len(args), 3):
        check(*(Path(p) for p in args[i:i+3]))

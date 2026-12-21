"""R3a: count pinned checkpoint storage separately from exported graph initializers."""
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path

import onnx
from safetensors import safe_open
from safetensors.torch import load
import torch

from scripts.pack_forms import validate
from scripts.r1b.data import DATA, FINE, PRODUCTION, verify
from scripts.study_surface_identity import MODEL, MODEL_SHA

BUNDLE = "55a3a4963d1f91448720d184288347b7e3b17a70f43f522391c4ea96802f39c4"
PARENT = "90eff3ecd63116580c088d4eabefa96d6a6927a42a3baa64b2e794265ea073e6"
SNAPSHOT = "df461bb047b75fbbeeab4e5d27ca21f98cca8f052e081f11053f82df86f21583"
GRAPHS = {"velocity", "decode", "appearance", "timeline", "cells", "feedback"}


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def checked(path, expected, limit=64 << 20):
    verify(path, Path("."), expected, limit)
    with path.open("rb") as f:
        data = f.read(limit+1)
    require(sha256(data).hexdigest() == expected, "source changed")
    return data


def graph_inputs():
    manifest = json.loads(checked(MODEL/"manifest.json", MODEL_SHA))
    require(manifest["production_sha256"] == BUNDLE and not manifest["shared_training"]
            and set(manifest["files"]) == {name+".onnx" for name in GRAPHS}, "P5 manifest")
    graphs = {}
    for name, sha in manifest["files"].items():
        model = onnx.load_from_string(checked(MODEL/name, sha))
        onnx.checker.check_model(model)
        graphs[name] = model
    return manifest, graphs


def graph_counts(model):
    g = model.graph
    uses = Counter(key for node in g.node for key in node.input)
    return dict(nodes=len(g.node), inputs=[v.name for v in g.input], outputs=[v.name for v in g.output],
                initializers=len(g.initializer), elements=sum(math.prod(t.dims) for t in g.initializer),
                multi_use=sum(uses[t.name] > 1 for t in g.initializer))


def storage_counts(states):
    # Flattened GRU weights share an allocation, but occupy disjoint byte ranges.
    seen, groups, aliases = {}, {}, []
    ranges = {}
    for group, params in states.items():
        total = unique = 0
        by_module = Counter()
        for name, x in params.items():
            storage = x.untyped_storage()
            require(x.is_contiguous() and x.numel() > 0, "unexpected parameter view")
            allocation = (x.device, storage.data_ptr())
            start = x.storage_offset()*x.element_size()
            end = start+x.numel()*x.element_size()
            key = (allocation, start, end, x.dtype)
            total += x.numel()
            if key in seen:
                aliases.append((seen[key], group+"."+name))
            else:
                occupied = ranges.setdefault(allocation, [])
                require(all(end <= lo or start >= hi for lo, hi in occupied), "partial parameter overlap")
                occupied.append((start, end))
                seen[key] = group+"."+name
                unique += x.numel()
                by_module[name.split(".")[0]] += x.numel()
        groups[group] = dict(entries=len(params), logical=total, unique=unique, modules=dict(by_module))
    return dict(groups=groups, aliases=aliases, allocations=len(ranges), unique=sum(g["unique"] for g in groups.values()))


def partition(rows, key):
    sets = {}
    for row in rows:
        sets.setdefault(row["split"], set()).add(key(row))
    return dict(rows=dict(Counter(row["split"] for row in rows)),
                distinct={k: len(v) for k, v in sets.items()},
                overlap={a+"/"+b: len(sets[a] & sets[b]) for a in sorted(sets) for b in sorted(sets) if a < b})


def audit(manifest, graphs):
    bundle = torch.load(BytesIO(checked(MODEL.parent/"production.pt", BUNDLE)), weights_only=True, map_location="cpu")
    parent = torch.load(BytesIO(checked(PRODUCTION, PARENT, 256 << 20)), weights_only=True, map_location="cpu")
    metadata = validate(bundle)
    require(bundle["digests"] == manifest["source"] and bundle["parent"] == PARENT
            and not bundle["shared_training"] and bundle["experts"]["material"] == parent["material"]
            and bundle["semantic"] == parent["semantic"], "parent mismatch")
    states = {k: v["state"] for k, v in metadata.items()}
    states["material"] = torch.load(BytesIO(parent["material"]), weights_only=True, map_location="cpu")["state"]
    states["timeline"] = bundle["timeline"]["state"]
    semantic = bundle["semantic"]
    states["adapter"] = load(semantic["adapter"]["adapter_model.safetensors"])
    base = Path("models/qwen3-0.6b")
    require(Path(semantic["student"]) == base, "student")
    snap = json.loads(checked(base/"snapshot.json", SNAPSHOT))
    weight = base/"model.safetensors"
    pin = next(r["lfs"] for r in snap["siblings"] if r["rfilename"] == weight.name)
    verify(weight, base, pin["sha256"], pin["size"])
    with safe_open(weight, framework="pt", device="cpu") as f:
        external = sum(math.prod(f.get_slice(k).get_shape()) for k in f.keys())

    def rows(rel):
        path = PRODUCTION.parent/rel
        sha = semantic["mixed_sha256"] if rel == "mixed.jsonl" else parent["data"][str(path)]
        return [json.loads(line) for line in checked(path, sha).splitlines()]

    flow = metadata["flow"]["config"]
    require(flow == manifest["flow_config"] and flow["indices"] == metadata["codec"]["config"]["indices"],
            "flow config")
    forms = [r["source"] for r in json.loads(checked(DATA/"manifest.json", flow["data"]))["records"]]
    verify(FINE/"manifest.json", FINE, flow["fine"])
    cell = Path("workspace/p2/data/manifest.json")
    cells = [r["source"] for r in json.loads(checked(cell, metadata["cell"]["config"]["data"]))["records"]]
    train = [r for r in forms if r["split"] == "train"]
    indices = flow["indices"]
    require(len(set(indices)) == len(indices) and all(0 <= i < len(train) for i in indices), "training subset")
    mats, rank = rows("materials/materials.jsonl"), rows("materials/ranking.jsonl")
    mixed, tracks = rows("mixed.jsonl"), rows("tracks.jsonl")
    splits = dict(semantic_family=partition(mixed, lambda r: r["family"]),
                  semantic_prompt=partition(mixed, lambda r: r["prompt"]),
                  forms_source=partition(forms, lambda r: r["source"]),
                  selected_train_sources=len({train[i]["source"] for i in indices}),
                  cell_mesh=partition(cells, lambda r: r["mesh_sha256"]),
                  material_id=partition(mats, lambda r: r["asset_id"]),
                  material_condition=partition(mats, lambda r: (r["prompt"], r["geometry_summary"]["description"])),
                  material_license=dict(Counter(r["license"] for r in mats)),
                  ranking=partition(rank, lambda r: (r["prompt"], r["target"])),
                  timeline_family=partition(tracks, lambda r: r["family"]),
                  material_form_id_overlap=len({r["asset_id"] for r in mats} & {r["id"] for r in forms}))
    return dict(bundle=BUNDLE, parent=PARENT, manifest=MODEL_SHA, shared_training=False,
                student=dict(revision=snap["sha"], sha=pin["sha256"], external_elements=external),
                storage=storage_counts(states), graphs={k: graph_counts(v) for k, v in graphs.items()},
                splits=splits)

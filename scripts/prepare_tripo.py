"""Training-side conversion only. Native executables only read named tensor data."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import torch
from safetensors.torch import save_file
from safetensors import safe_open

from fetch_tripo import fetch, ROOT, NAMES
from genesis_lite.gre.data import digest


def inspect(path: Path) -> dict:
    with safe_open(path, framework="pt", device="cpu") as stream:
        keys = stream.keys()
        if not keys or len(keys) > 5000:
            raise ValueError("tensor count outside budget")
        for k in keys:
            block = stream.get_slice(k)
            if block.get_dtype() not in {"F32", "F16", "BF16"}:
                raise ValueError(f"unsupported storage for {k}")
    return dict(path=path.name, sha256=digest(path), tensors=len(keys), bytes=path.stat().st_size)


def prepare(key: str) -> None:
    source = fetch(key)
    folder = ROOT / key
    path = folder / "native.json"
    files = {}
    with TemporaryDirectory(dir=folder) as tmp:
        temp = Path(tmp)
        if key == "TripoSR":
            weights = torch.load(folder / "model.ckpt", map_location="cpu", weights_only=True)
            if len(weights) != 549 or not all(torch.is_tensor(v) and v.dtype == torch.float32 for v in weights.values()):
                raise ValueError("unexpected TripoSR tensor schema")
            native = temp / "model.safetensors"
            save_file(weights, native)
            files["sr"] = inspect(native)
            target = folder / native.name
            if target.exists():
                if files["sr"] != inspect(target):
                    raise ValueError("unexpected prior conversion")
            else:
                target.hardlink_to(native)
        else:
            for component, subpath in (("dino", "image_encoder_dinov2/model"),
                                       ("flow", "transformer/diffusion_pytorch_model"),
                                       ("decoder", "vae/diffusion_pytorch_model")):
                name = subpath + ".safetensors"
                files[component] = dict(inspect(folder / name), path=name)
        meta = dict(format="image-teacher-v1", name=key, repository=source["repository"],
                    revision=source["revision"], hashes=source["hashes"], weights=files)
        out = temp / path.name
        out.write_text(json.dumps(meta, indent=2) + "\n")
        if path.exists():
            if out.read_bytes() != path.read_bytes():
                raise ValueError("existing manifest is different")
        else:
            path.hardlink_to(out)
        print(key, digest(path), files)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", choices=NAMES)
    prepare(parser.parse_args().model)

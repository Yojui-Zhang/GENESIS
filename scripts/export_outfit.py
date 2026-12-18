"""Package label-aligned drape, garment prior and phrase heads without referencing training files."""
from __future__ import annotations

import argparse
import hashlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import torch

from genesis_lite.gre import wear, wear_flow, wear_text
from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes
from train_layers import save

FORMAT = "outfit-experts-v1"
NATIVE = "outfit-native-v1"


def load_bytes(payload):
    if not isinstance(payload, bytes) or not 0 < len(payload) <= 128*1024**2:
        raise ValueError("invalid expert size")
    return torch.load(io.BytesIO(payload), map_location="cpu", weights_only=True)


def validate(bundle):
    if bundle["format"] != FORMAT or bundle["version"] != 1:
        raise ValueError("unsupported outfit package")
    keys = {"field": wear.FORMAT, "outline": wear_flow.FORMAT, "text": wear_text.FORMAT}
    if set(bundle["experts"]) != set(keys) or set(bundle["digests"]) != set(keys):
        raise ValueError("outfit package incomplete")
    states = {}
    for k, fmt in keys.items():
        payload = bundle["experts"][k]
        if hashlib.sha256(payload).hexdigest() != bundle["digests"][k]:
            raise ValueError("outfit expert digest mismatch")
        record = load_bytes(payload)
        if record["format"] != fmt or record["config"]["format"] != fmt:
            raise ValueError("outfit expert version mismatch")
        states[k] = record
    f, p, t = (states[k]["config"] for k in keys)
    if (f["data"] != p["data"] or f["side"] != p["side"] or f["band"] != wear.BAND or
            tuple(f["labels"]) != wear.LABELS or tuple(p["labels"]) != wear.LABELS or
            tuple(t["attrs"]) != wear.STYLES or tuple(t["items"][:len(wear.CATEGORIES)]) != wear.CATEGORIES):
        raise ValueError("outfit training data, labels or frame mismatch")
    return states


def pack(field, outline, text):
    sources = dict(field=field, outline=outline, text=text)
    data = {k: p.read_bytes() for k, p in sources.items()}
    bundle = dict(format=FORMAT, version=1, experts=data, shared_training=False,
                  digests={k: hashlib.sha256(b).hexdigest() for k, b in data.items()})
    validate(bundle)
    return bundle


def export(root: Path, bundle: dict):
    """Export either the standalone directory or the wardrobe member of a production checkpoint."""
    states = validate(bundle)
    f, p, t = (states[k]["config"] for k in ("field", "outline", "text"))
    field = wear.WearField(f["side"], f["width"])
    field.load_state_dict(states["field"]["state"])
    prior = wear_flow.OutlineFlow(p["width"], p["dim"])
    prior.load_state_dict(states["outline"]["state"])
    decoder = wear_flow.OutlineDecoder(p["side"], states["outline"]["mean"], states["outline"]["basis"])
    parser = wear_text.Tagger(t)
    parser.load_state_dict(states["text"]["state"])
    z = torch.zeros(1, p["dim"])
    graphs = {
        "outfit_text": (parser, (torch.zeros(1, t["length"]),), ["chars"], ["tags"]),
        "outline_flow": (prior, (z, torch.zeros(1), torch.zeros(1, len(wear.LABELS))), ["z", "t", "labels"], ["velocity"]),
        "outline_decode": (decoder, (z,), ["z"], ["views"]),
        "wear": (field, (torch.zeros(1, 3, f["side"], f["side"]),), ["views"], ["field", "tags"]),
    }
    root.mkdir()
    files, sizes = {}, {}
    for key, (net, inputs, names, outputs) in graphs.items():
        file = root/(key+".onnx")
        torch.onnx.export(net.eval(), inputs, file, input_names=names, output_names=outputs, opset_version=17, dynamo=False)
        files[file.name] = digest(file)
        sizes[key] = dict(parameters=sum(v.numel() for v in net.parameters()),
                          buffers=sum(v.numel() for v in net.buffers()), bytes=file.stat().st_size)
    meta = dict(format=NATIVE, side=f["side"], dim=p["dim"], band=f["band"], categories=wear.CATEGORIES,
                tags=wear.LABELS, text=t, config=f, models=sizes, files=files, shared_training=False,
                epochs={k: v["epoch"] for k, v in states.items()}, source=bundle["digests"])
    atomic_bytes(root/"manifest.json", json.dumps(meta, indent=2, ensure_ascii=False, allow_nan=False).encode())
    return meta


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out", type=Path)
    for k in ("field", "outline", "text"):
        p.add_argument("--"+k, type=Path, required=True)
    a = p.parse_args()
    if a.out.exists():
        raise FileExistsError(a.out)
    a.out.parent.mkdir(exist_ok=True, parents=True)
    bundle = pack(a.field, a.outline, a.text)
    with TemporaryDirectory(dir=a.out.parent) as tmp:
        staging = Path(tmp)/"out"
        staging.mkdir()
        checkpoint = staging/"outfit.pt"
        save(bundle, checkpoint)
        info = export(staging/"deploy", torch.load(checkpoint, map_location="cpu", weights_only=True))
        print(digest(checkpoint), info["models"])
        staging.rename(a.out)


if __name__ == "__main__":
    main()

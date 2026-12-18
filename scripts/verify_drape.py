"""Native parity, analytic negatives, rollback and raw-reference collision probes on a validation case."""
from __future__ import annotations

import argparse
import copy
import io
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import torch
import trimesh

from export_outfit import validate
from genesis_lite.gre import wear, wear_flow
from genesis_lite.gre.data import digest
from score_wear import BIN, BODY, write_case
from wear_samples import CACHE


def run(net, dest, *args, fail=0):
    result = subprocess.run([BIN, net, dest, *args, "--no-preview", "--save-raw"],
                            text=True, capture_output=True)
    if result.returncode != fail:
        raise AssertionError(f"{dest.name} status {result.returncode}: {result.stderr[:600]}")
    if fail:
        assert not dest.exists() and not list(dest.parent.glob(dest.name+".stage-*"))
        return {}
    return json.loads((dest/"report.json").read_text())


def compare(reference, path, atol):
    expected = reference.cpu().numpy().ravel()
    native = np.fromfile(path, dtype=np.float32)
    np.testing.assert_allclose(native, expected, atol=atol, rtol=0.)
    return float(np.abs(native-expected).max())


@torch.inference_mode()
def main():
    p = argparse.ArgumentParser()
    p.add_argument("directory", type=Path)
    p.add_argument("--collider", type=Path, default=BODY)
    p.add_argument("--images", type=Path, default=CACHE)
    args = p.parse_args()
    deploy = args.directory/"deploy"
    n, rows = wear.records(args.images, "val")
    bundle = torch.load(args.directory/"outfit.pt", weights_only=True, map_location="cpu")
    validate(bundle)
    models = bundle["experts"]
    net = wear.load_model(io.BytesIO(models["field"]))
    flow, decode, meta = wear_flow.load(io.BytesIO(models["outline"]))
    assert n == net.side == meta["side"]
    invalid = copy.deepcopy(bundle)
    invalid["experts"]["text"] = models["text"]+b"!"
    try:
        validate(invalid)
    except ValueError:
        pass
    else:
        raise AssertionError("tampered expert accepted")
    checks = {}
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        for seed, steps, guidance in ((17, 12, 1.), (319, 20, 1.5)):
            item = root/f"z{seed}"
            report = run(deploy, item, "--kind", "dress", "--style", "long_sleeve", "--style", "midi",
                         "--seed", str(seed), "--steps", str(steps), "--guidance", str(guidance))
            z = torch.randn(1, meta["dim"], generator=torch.Generator().manual_seed(seed))
            tags = torch.tensor([wear.labels(dict(category="dress", styles=["long_sleeve", "midi"]))])
            x = decode(wear_flow.generate(flow, z, tags, steps, guidance))
            checks[f"outline_{seed}"] = compare(x, item/"views.f32", .00015)
            field, logits = net(x)
            checks[f"scores_{seed}"] = compare(field, item/"scores.f32", .00025)
            k = logits[0, :len(wear.CATEGORIES)].argmax().item()
            assert report["inferred"]["kind"] == wear.CATEGORIES[k]
        row = rows[0]
        observed = wear.read_plane(args.images/(row["id"]+".img"), row["hashes"]["img"], (3, n, n))
        write_case(root/"sheet.png", observed)
        files = []
        for i, name in enumerate(("front", "side", "back")):
            path = root/(name+".png")
            write_case(path, observed[i:i+1])
            files.extend(["--"+name, path])
        fit = ["--fit", "--collider", args.collider, "--strict"]
        reference = run(deploy, root/"panels", *files, *fit)
        sheet = run(deploy, root/"sheet", "--sheet", root/"sheet.png", *fit)
        assert digest(root/"panels"/"mesh.obj") == digest(root/"sheet"/"mesh.obj")
        field, _ = net(torch.tensor(observed[None], dtype=torch.float32)/255)
        checks["image"] = compare(field, root/"panels"/"scores.f32", .00008)
        checks["image_id"] = row["id"]
        checks["contact"] = reference["collision"]["status"]
        assert reference["body_checked"] and sheet["collision"]["status"] == "PASS"
        assert trimesh.load(root/"panels"/"mesh.obj", process=False).is_volume
        run(deploy, root/"denied", *files, "--collider", args.collider, "--strict", fail=2)
        for i, bad in enumerate((["--front", root/"front.png", "--back", root/"back.png"],
                                 ["--kind", "unknown"], ["--kind", "skirt", "--style", "not_a_tag"],
                                 ["--kind", "dress", "--steps", "0"], ["--kind", "pants", "--fit"],
                                 [*files, "--max-faces", "10"], ["--sheet", root/"front.png"])):
            run(deploy, root/("invalid"+str(i)), *bad, fail=1)
        corrupt = root/"corrupt"
        shutil.copytree(deploy, corrupt)
        with (corrupt/"wear.onnx").open("ab") as handle:
            handle.write(b"X")
        run(corrupt, root/"changed", *files, fail=1)
        with (root/"bad.png").open("wb") as file:
            file.write(b"not an image")
        run(deploy, root/"bad", "--front", root/"bad.png", fail=1)
    print(json.dumps(checks))


if __name__ == "__main__":
    main()

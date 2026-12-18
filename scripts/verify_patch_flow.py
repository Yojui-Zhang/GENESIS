"""Check the deployed 8³ patch flow against the training implementation on identical noise."""
import argparse
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import torch

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.forms import FormFlow, LATENT, TEXT
from genesis_lite.gre.layers.global_forms import BAND, PATCH_FLOW, PatchCodec
from genesis_lite.gre.model import text_features
from pack_forms import validate


@torch.inference_mode()
def main():
    p = argparse.ArgumentParser()
    p.add_argument("production", type=Path)
    p.add_argument("deploy", type=Path)
    p.add_argument("--binary", type=Path, default=Path("build/runtime/bin/genesis-run"))
    args = p.parse_args()
    manifest = json.loads((args.deploy/"manifest.json").read_text())
    if manifest["production_sha256"] != digest(args.production) or manifest["field_generator"] != PATCH_FLOW:
        raise ValueError("unpaired patch deployment")
    bundle = torch.load(args.production, weights_only=True, map_location="cpu")
    meta = validate(bundle)
    flow = meta["flow"]
    if flow["format"] != PATCH_FLOW:
        raise ValueError("patch flow required")
    net = FormFlow.from_checkpoint(flow).eval()
    net.load_state_dict(flow["state"])
    codec = PatchCodec(meta["codec"]["width"]).eval()
    codec.load_state_dict(meta["codec"]["state"])
    torch.set_num_threads(1)
    with TemporaryDirectory() as temp:
        for seed, prompt in [(42, "bar stool"), (43, "桌上花瓶")]:
            out = Path(temp)/str(seed)
            steps = 16
            subprocess.run([args.binary, args.deploy, prompt, out, "--gray", "--steps", str(steps),
                            "--coarse-only", "--seed", str(seed), "--guidance", "1.5", "--size", "128"], check=True)
            z = torch.randn((1, LATENT, 8, 8, 8), generator=torch.Generator().manual_seed(seed))
            c = text_features([prompt], TEXT, torch.device("cpu"))
            for i in range(steps):
                t = torch.tensor([i/steps])
                u = net(z, t, torch.zeros_like(c))
                z += (u + 1.5*(net(z, t, c)-u))/steps
            expected = codec.decode(flow["mean"]+flow["std"]*z).clamp(-BAND, BAND)[0, 0].numpy()
            for axis in range(3):
                expected.swapaxes(axis, 0)[[0, -1]] = BAND
            actual = np.fromfile(out/"field.f32", "<f4").reshape(expected.shape)
            delta = float(np.abs(expected-actual).max())
            flips = int(np.count_nonzero((expected < 0) != (actual < 0)))
            print(json.dumps(dict(seed=seed, field_max=delta, sign_changes=flips)))
            np.testing.assert_allclose(actual, expected, atol=2.e-5, rtol=0, equal_nan=False)
            adjusted = Path(temp)/f"adjusted-{seed}"
            cmd = [args.binary, args.deploy, prompt, adjusted, "--gray", "--steps", str(steps),
                   "--coarse-only", "--seed", str(seed), "--guidance", "1.5", "--size", "128", "--slope-offset"]
            if subprocess.run(cmd+["--iso-offset", "0.1"], capture_output=True).returncode == 0 or adjusted.exists():
                raise AssertionError("conflicting offsets accepted")
            subprocess.run(cmd, check=True)
            corrected = np.fromfile(adjusted/"field.f32", "<f4").reshape(actual.shape)
            dx = 2/(actual.shape[0]-1)
            slope = np.sqrt(sum(g*g for g in np.gradient(actual)))/dx
            # Use the raw decoder values at the neighbours of the sealed boundary.
            # The interior further than one cell from the boundary is unaffected by sealing.
            inner = (slice(2, -2),)*3
            reference = actual - .35*dx*np.clip((.95-slope)/.6, 0, 1)
            np.testing.assert_allclose(corrected[inner], reference[inner], atol=1.e-6, rtol=0)
            if not np.all((actual-corrected >= 0) & (actual-corrected <= .35*dx+1.e-6)):
                raise AssertionError("offset outside its bound")


if __name__ == "__main__":
    main()

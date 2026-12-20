"""Diagnose reduction differences on the frozen C1 checkpoint, without retraining."""
import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
import torch
from torch import nn

from genesis_lite.io import digest
from genesis_lite.world.recall import EpisodicReadout
from scripts.r1b.data import publish


def reduce_last(x):
    # Prescribe the pairwise addition tree in both the export and reference.
    while x.size(-1) > 1:
        x = x[..., ::2] + x[..., 1::2]
    return x.squeeze(-1)


class OrderedRecall(nn.Module):
    def __init__(self, model):
        super().__init__()
        self.register_buffer("scale", model.log_scale.detach().exp())
        self.register_buffer("temp", model.temperature.detach().exp())
        self.register_buffer("age", model.recency.detach() * model.position)
        self.register_buffer("margin", model.margin.detach().exp())

    def forward(self, history, query):
        def normalize(x):
            x = x * self.scale
            return x / reduce_last(x.square()).sqrt().clamp_min(1e-12).unsqueeze(-1)
        score = reduce_last(normalize(history[:, :, :16]) * normalize(query).unsqueeze(1))
        weight = (self.temp * score + self.age).softmax(1)
        return self.margin * reduce_last(weight * history[:, :, 16])


@torch.no_grad()
def check(root, out, binary):
    torch.set_num_threads(1)
    cfg = json.loads((root/"result.json").read_bytes())
    for key in ("probe.f32", "episodic17.pt"):
        if digest(root/key) != cfg["files"][key]:
            raise ValueError("unpaired checkpoint or probe")
    model = EpisodicReadout()
    model.load_state_dict(torch.load(root/"episodic17.pt", map_location="cpu", weights_only=True))
    ordered = OrderedRecall(model).eval()
    x = torch.from_numpy(np.fromfile(root/"probe.f32", "<f4").reshape(1024, 85))
    h, q = x[:, :68].reshape(-1, 4, 17), x[:, 68:84]
    y = ordered(h, q)
    out.mkdir(parents=True)
    path = out/"ordered.onnx"
    torch.onnx.export(ordered, (h[:1], q[:1]), path, dynamo=False, opset_version=17,
                      input_names=["history", "query"], output_names=["logit"])
    diff = float((y-x[:, -1]).abs().max())
    x[:, -1] = y
    x.numpy().tofile(out/"probe.f32")
    result = subprocess.run([binary, path, out/"probe.f32"], text=True, capture_output=True)
    print("change from original", diff, result.stdout, result.stderr)
    publish(out/"parity.json", dict(binary=digest(binary), model=digest(path), original_max=diff,
                                    status=result.returncode, native=result.stdout))
    result.check_returncode()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("root", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--binary", type=Path, default=Path("build/recall/runtime/genesis-recall-probe"))
    a = parser.parse_args()
    check(a.root, a.out, a.binary)

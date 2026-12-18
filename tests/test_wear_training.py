"""Tiny deterministic planes for streaming, interruption and rollback contracts."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import zlib

import numpy as np
import pytest
import torch


@pytest.fixture
def trainer(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    import train_wear
    return train_wear


@pytest.fixture
def maps(tmp_path):
    root = tmp_path/"maps"
    root.mkdir()
    rows = []
    for i, split in enumerate(["train"]*7 + ["val"]*2):
        row = dict(id=f"g{i}", source=f"source{i}", split=split, category="dress", styles=[], hashes={})
        for ext, c in (("img", 3), ("udf", 32)):
            raw = np.full((c, 64, 64), 255 if ext == "udf" else 0, np.uint8)
            raw[:, 10:44+i, 9:39] = 64+i
            body = zlib.compress(raw)
            (root/f"g{i}.{ext}").write_bytes(body)
            row["hashes"][ext] = hashlib.sha256(body).hexdigest()
        rows.append(row)
    doc = dict(format="wear-maps-v1", cases=rows, band_voxels=2.5, side=64, supervised=True,
               cameras=["front", "right", "back"], center=[0, 0, .86], extent=[1.92, .96, 1.92])
    (root/"index.json").write_text(json.dumps(doc))
    return root


def test_fetch_only_selected_order_and_recheck_integrity(trainer, maps):
    n, rows = trainer.records(maps, "train")
    (maps/"g0.udf").unlink()
    with ThreadPoolExecutor(2) as pool:
        source = trainer.Maps(maps, rows, n, torch.device("cpu"), pool)
        x, y, t = source[torch.tensor([3, 6, 2])]
        assert x[:, 0, 12, 12].tolist() == y[:, 9, 12, 12].tolist() == [67, 70, 66]
        assert t[:, 2].tolist() == [1., 1., 1.]
        with pytest.raises(ValueError, match="size"):
            source[torch.tensor([0])]
        (maps/"g3.img").write_bytes((maps/"g2.img").read_bytes())
        with pytest.raises(ValueError, match="digest"):
            source[torch.tensor([3])]


def run(trainer, maps, out, *options):
    trainer.main([str(out), "--data", str(maps), "--device", "cpu", "--width", "8", "--batch", "4",
                  "--epochs", "3", *options])
    return torch.load(out/"last.pt", map_location="cpu", weights_only=True)


def assert_equal(a, b):
    if isinstance(a, torch.Tensor):
        assert torch.equal(a, b)
    elif isinstance(a, dict):
        assert a.keys() == b.keys()
        for k, v in a.items():
            assert_equal(v, b[k])
    else:
        assert a == b


def test_mid_epoch_replay_odd_tail_and_bn_recompute(trainer, maps, tmp_path):
    base = run(trainer, maps, tmp_path/"gold", "--stop-after", "2", "--micro-batch", "2")
    args = ["--micro-batch", "2", "--checkpoint-blocks"]
    for stop, offset in [(1, 4), (2, 7)]:
        out = tmp_path/f"run{stop}"
        pause = run(trainer, maps, out, "--stop-after-steps", str(stop), *args)
        assert pause["offset"] == offset and pause["steps"] == stop
        with pytest.raises(ValueError, match="config"):
            run(trainer, maps, out, "--resume", "--seed", "18", *args)
        result = run(trainer, maps, out, "--resume", "--stop-after", "2", *args)
        for k in ("optimizer", "state", "val", "order", "cpu", "steps", "budget"):
            assert_equal(base[k], result[k])


def test_memory_retry_discards_partial_gradients_and_restores_buffers(trainer, maps, tmp_path, monkeypatch):
    target = run(trainer, maps, tmp_path/"control", "--stop-after", "1", "--micro-batch", "2")
    objective = trainer.loss
    attempts = []

    def temporary_error(scores, *rest):
        attempts.append(len(scores))
        if len(attempts) == 1:
            scores.mean().backward()
            raise torch.OutOfMemoryError("simulated after backward")
        return objective(scores, *rest)

    monkeypatch.setattr(trainer, "loss", temporary_error)
    recovered = run(trainer, maps, tmp_path/"recovered", "--stop-after", "1")
    assert attempts == [4, 2, 2, 2, 1]
    assert recovered["budget"]["retries"] == 1 and recovered["budget"]["micro"] == 2
    for k in ("optimizer", "state", "val", "cpu"):
        assert_equal(target[k], recovered[k])


def test_partial_optimizer_step_never_committed(trainer, maps, tmp_path, monkeypatch):
    run_dir = tmp_path/"run"
    prior = run(trainer, maps, run_dir, "--stop-after-steps", "1")

    def unsafe(self, *args, **kwargs):
        self.param_groups[0]["params"][0].detach().fill_(42)
        raise torch.OutOfMemoryError("simulated during AdamW update")

    monkeypatch.setattr(torch.optim.AdamW, "step", unsafe)
    with pytest.raises(torch.OutOfMemoryError, match="last.pt"):
        run(trainer, maps, run_dir, "--resume")
    assert_equal(prior, torch.load(run_dir/"last.pt", weights_only=True))


def test_bad_cursor_and_precision_are_rejected(trainer, maps, tmp_path):
    out = tmp_path/"run"
    with pytest.raises(ValueError, match="CUDA"):
        run(trainer, maps, out, "--precision", "bf16")
    broken = run(trainer, maps, out, "--stop-after-steps", "1")
    broken["permutation"].zero_()
    torch.save(broken, out/"last.pt")
    with pytest.raises(ValueError, match="cursor"):
        run(trainer, maps, out, "--resume")

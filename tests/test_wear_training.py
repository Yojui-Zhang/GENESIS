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

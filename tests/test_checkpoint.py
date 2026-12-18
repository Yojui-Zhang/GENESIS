import pytest
import torch

from genesis_lite.io import save_checkpoint


def test_write_error_keeps_complete_prior_checkpoint(tmp_path, monkeypatch):
    target = tmp_path/"run"/"last.pt"
    save_checkpoint({"step": torch.tensor(7)}, target)
    old = target.read_bytes()

    def full_disk(obj, stream):
        stream.write(b"incomplete")
        raise OSError("disk full")

    monkeypatch.setattr(torch, "save", full_disk)
    with pytest.raises(OSError, match="disk full"):
        save_checkpoint({"step": torch.tensor(8)}, target)
    assert list(target.parent.iterdir()) == [target]
    assert target.read_bytes() == old
    assert torch.load(target, weights_only=True)["step"].item() == 7

from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
import torch


@pytest.fixture
def local(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    import study_local
    return study_local


def test_projection_averages_changed_cells_only(local):
    solid = np.ones((3,3,4),dtype=np.float32)
    solid[1,2,1:3] = -1
    bored = solid.copy()
    bored[1,2,1:3] = [1,3]
    mask,target = local.projection(solid,bored)
    assert mask.sum()==1 and mask[1,2]
    assert target[1,2]==pytest.approx(2/local.DX)
    assert not target[~mask].any()
    with pytest.raises(ValueError):
        local.projection(bored,solid)
    with pytest.raises(ValueError):
        local.projection(solid,solid)


def test_reject_validation_before_loading(local):
    ds = SimpleNamespace(rows=[SimpleNamespace(split="val")])
    with pytest.raises(ValueError,match="split"):
        local.paired_fields(ds,"train")


def test_local_update_uses_gate_and_locks_empty_cells(local):
    def stub(xy):
        return torch.stack((xy[...,0]-.5,torch.ones_like(xy[...,1])),dim=-1)
    solid = np.full((24,24,24),-1,dtype=np.float32)
    solid[:,:,0] = .2
    before = solid.tobytes()
    result,support = local.edit(stub,solid)
    assert solid.tobytes()==before
    assert not support[:13].any() and support[13:].all()
    assert result[:13].tobytes()==solid[:13].tobytes()
    assert np.array_equal(result[:,:,0],solid[:,:,0])
    assert np.allclose(result[13:,:,1:],local.DX)
    shifted,_ = local.edit(stub,solid,1)
    assert np.array_equal(shifted[1:],result[:-1])
    with pytest.raises(ValueError,match="nonfinite"):
        local.edit(lambda xy:xy*torch.nan,solid)

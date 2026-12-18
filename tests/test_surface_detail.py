import pytest
import torch
from torch.nn import functional as F
from genesis_lite.gre.surface_detail import DX, SurfaceDetail, load_detail


@torch.no_grad()
def test_surface_anchors_context_and_limits(tmp_path):
    torch.manual_seed(39)
    model = SurfaceDetail()
    x = torch.randn(1, 1, 24, 24, 24) * DX * 2
    base = F.interpolate(x, size=(70,)*3, mode='trilinear', align_corners=True)
    assert torch.equal(model(x), base)
    model.features[-1].reset_parameters()
    y = model(x)
    torch.testing.assert_close(y[:,:,::3,::3,::3], x, rtol=0, atol=0)
    assert (y-base).abs().max() <= DX/2
    far = base.abs() >= DX*1.5
    assert torch.equal(y[far], base[far])
    assert not torch.allclose(model(x, 0), y)
    torch.testing.assert_close(model(x, 3), y, atol=1e-6, rtol=0)
    path = tmp_path/'test.pt'
    torch.save(dict(format='surface-detail-v1', state=model.state_dict()), path)
    assert torch.equal(load_detail(path)(x), y)
    torch.save(dict(format='unsupported'), path)
    with pytest.raises(ValueError):
        load_detail(path)

import pytest
import torch
from torch.nn import functional as F

from genesis_lite.gre.layers.forms import FormFlow
from genesis_lite.gre.layers.structure_flow import (CHANNELS, VERSION, StructureFlow, attend,
                                                      pack, unpack)


def test_patch_axes_and_attention():
    x = torch.arange(2*12*512).reshape(2, 12, 8, 8, 8)
    assert torch.equal(unpack(pack(x)), x)
    assert torch.equal(pack(x)[:, 27], x[:, :, 2:4, 4:6, 6:8].flatten(1))
    q, k, v = (torch.randn(2, n, CHANNELS) for n in (64, 4, 4))
    parts = [a.reshape(2, -1, 4, 28).transpose(1, 2) for a in (q, k, v)]
    expected = F.scaled_dot_product_attention(*parts).transpose(1, 2).reshape_as(q)
    torch.testing.assert_close(attend(q, k, v), expected)


def test_shared_cond_and_checkpoint():
    cfg = dict(format="patch-flow-v1", width=CHANNELS, config=dict(width=CHANNELS, backbone=VERSION))
    model = FormFlow.from_checkpoint(cfg)
    assert isinstance(model, StructureFlow)
    assert abs(sum(p.numel() for p in model.parameters()) / 1143260 - 1) < .1
    args = torch.randn(2, 12, 8, 8, 8), torch.rand(2), torch.randn(2, 512)
    assert not model(*args).count_nonzero()
    with torch.no_grad():
        model.head.weight.normal_(std=.02)
    seen = []
    handles = [b.register_forward_pre_hook(lambda _, a: seen.append((a[1], a[2]))) for b in model.blocks]
    pred = model(*args)
    for h in handles:
        h.remove()
    assert len(seen) == 4 and all(m is seen[0][0] and c is seen[0][1] for m, c in seen)
    pred.square().mean().backward()
    for p in [model.text.weight, model.mod[-1].weight, *(b.kv.weight for b in model.blocks)]:
        assert p.grad.isfinite().all() and p.grad.norm() > 0
    restored = FormFlow.from_checkpoint(cfg)
    restored.load_state_dict(model.state_dict())
    assert torch.equal(restored(*args), pred)
    for key, value in [("backbone", "unknown"), ("region_swiglu", True), ("width", 32)]:
        with pytest.raises(ValueError, match="incompatible"):
            FormFlow.from_checkpoint(dict(cfg, config={**cfg["config"], key: value}))

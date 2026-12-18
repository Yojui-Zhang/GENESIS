import pytest
import torch

from genesis_lite.gre.layers.global_forms import (
    DIM, GLOBAL_CODEC, REGION_CODEC, PATCH_CODEC, PatchCodec, ShapeCodec, field_loss, load_shape_codec,
)


@pytest.mark.parametrize("fmt", [GLOBAL_CODEC, REGION_CODEC, PATCH_CODEC])
def test_shape_codec_round_trip_and_gradient(fmt, tmp_path):
    torch.manual_seed(44)
    model = (PatchCodec(16) if fmt == PATCH_CODEC else ShapeCodec(16, regions=fmt == REGION_CODEC)).eval()
    volume = torch.rand(1, 1, 64, 64, 64)*.16-.08
    z = model.encode(volume)
    assert z.shape == ((1, 12, 8, 8, 8) if fmt == PATCH_CODEC else (1, DIM))
    decoded = model.decode(z)
    assert decoded.shape == volume.shape
    field_loss(decoded, volume).backward()
    for part in (model.encoder, model.decoder):
        assert next(part.parameters()).grad.norm() > 0
    path = tmp_path/"model.pt"
    state = dict(format=fmt, config=dict(format=fmt), width=16, state=model.state_dict())
    torch.save(state, path)
    assert torch.equal(load_shape_codec(path)(volume), decoded)
    torch.save(dict(state, config=dict(format="invalid")), path)
    with pytest.raises(ValueError, match="shape codec"):
        load_shape_codec(path)


def test_region_attention_preserves_initial_features_and_reaches_opposite_corner():
    from genesis_lite.gre.layers.forms import FormFlow

    legacy = FormFlow.from_checkpoint(dict(width=16, config={}))
    assert isinstance(legacy.exchange, torch.nn.Identity)
    net = FormFlow.from_checkpoint(dict(width=16, config={"region_attention": True}))
    x = torch.randn(2, 32, 4, 4, 4, requires_grad=True)
    assert torch.equal(net.exchange(x), x)
    with torch.no_grad():
        torch.nn.init.eye_(net.exchange.out.weight)
    net.exchange(x)[0, 0, 0, 0, 0].backward()
    assert x.grad[0, :, -1, -1, -1].norm() > 0
    assert x.grad[1].count_nonzero() == 0


def test_seam_loss_targets_reference_slopes_only_at_interfaces():
    from scripts.probe_seams import measure

    ref = torch.zeros(1, 1, 16, 16, 16)
    ref[..., 8:] = .01
    assert field_loss(ref, ref, seam=True) == field_loss(ref, ref)
    pred = ref.clone()
    pred[..., 8:] = 0
    assert field_loss(pred, ref, seam=True) > field_loss(pred, ref)
    edge, interior = measure(ref[0, 0].numpy(), pred[0, 0].numpy(), 8)
    assert edge > 0 and interior == 0
    pred = ref.clone()
    pred[..., 4] += .01
    assert field_loss(pred, ref, seam=True) == field_loss(pred, ref)

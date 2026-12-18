import pytest
import torch

from genesis_lite.gre.layers.global_forms import (
    DIM, GLOBAL_CODEC, REGION_CODEC, ShapeCodec, field_loss, load_shape_codec,
)


@pytest.mark.parametrize("fmt", [GLOBAL_CODEC, REGION_CODEC])
def test_shape_codec_round_trip_and_gradient(fmt, tmp_path):
    torch.manual_seed(44)
    model = ShapeCodec(16, regions=fmt == REGION_CODEC).eval()
    volume = torch.rand(1, 1, 64, 64, 64)*.16-.08
    z = model.encode(volume)
    assert z.shape == (1, DIM)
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

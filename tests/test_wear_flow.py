import numpy as np
import torch

from genesis_lite.gre.layers.global_forms import DIM, ShapeFlow, TEXT
from genesis_lite.gre.wear import LABELS
from genesis_lite.gre.wear_flow import encode_outline, generate, OutlineFlow, OutlineDecoder, match


def test_outline_decoding_and_no_reference_copy():
    im = np.zeros((3, 64, 64), dtype=np.uint8)
    im[0, 7:44, 5:55] = 255
    im[1, 8:43, 24:47] = 255
    mean = torch.from_numpy(encode_outline(im))
    decode = OutlineDecoder(64, mean, torch.zeros(32, 2*32*32))
    views = decode(torch.zeros(1, 32))
    assert views.shape == (1, 3, 64, 64)
    assert torch.equal(views[:, 0], views[:, 2].flip(-1))
    assert views[0, 0, 23, 35] > 0 and views[0, 1, 3, 35] == 0


def test_flow_condition_and_replay():
    torch.manual_seed(6)
    model = OutlineFlow(128, 32)
    model.final[-1].reset_parameters()
    c = torch.eye(len(LABELS))[:2]
    z = torch.randn(1, 32).expand(2, 32)
    errors = match(model, z, c, torch.Generator().manual_seed(9), True)
    errors.backward()
    assert model.text[0].weight.grad.abs().max() > 0
    y = generate(model, z, c, 8)
    assert torch.equal(y, generate(model, z, c, 8))
    assert not torch.equal(y[0], y[1])


def test_original_shape_flow_still_accepts_the_same_state():
    old = ShapeFlow(width=128)
    new = ShapeFlow(width=128, text=TEXT, dim=DIM)
    new.load_state_dict(old.state_dict())
    inputs = torch.randn(1, DIM), torch.tensor([.4]), torch.randn(1, TEXT)
    torch.testing.assert_close(old(*inputs), new(*inputs), rtol=0., atol=0.)

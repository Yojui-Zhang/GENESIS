import pytest
import torch

from genesis_lite.gre.layers.forms import FormFlow, LATENT, TEXT
from scripts.train_forms import objective


def test_swiglu_requires_attention():
    with pytest.raises(ValueError, match="requires region_attention"):
        FormFlow.from_checkpoint(dict(width=16, config={"region_swiglu": True}))


@pytest.mark.parametrize("seed", [17, 29, 43])
def test_region_residual(seed, tmp_path):
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(seed)
        base = FormFlow.from_checkpoint(dict(width=16, config={"region_attention": True}))
        next_draw = torch.rand(16)
        torch.manual_seed(seed)
        candidate = FormFlow(16, attention=True, region_swiglu=True)
        assert torch.equal(next_draw, torch.rand(16))
        for key, value in base.state_dict().items():
            assert torch.equal(value, candidate.state_dict()[key])
        with torch.no_grad():
            for layer in (base.head[-1], base.exchange.out):
                layer.weight.normal_(std=0.03)
        diff = candidate.load_state_dict(base.state_dict(), strict=False)
        ff = candidate.exchange.ff
        assert not diff.unexpected_keys
        assert set(diff.missing_keys) == {"exchange.ff."+k for k in ff.state_dict()}
        z = torch.randn(1, LATENT, 8, 8, 8)
        c, t = torch.randn(1, TEXT), torch.tensor([0.4])
        start = torch.randn_like(z)
        original = base(z, t, c).detach()
        assert original.norm() > 0
        assert torch.equal(original, candidate(z, t, c))
        objective(candidate, z, c, start, t).backward()
        assert torch.isfinite(ff.gain.grad).all() and ff.gain.grad.norm() > 0
        with torch.no_grad():
            ff.gain.fill_(0.1)
        candidate.zero_grad(set_to_none=True)
        objective(candidate, z, c, start, t).backward()
        for name, p in ff.named_parameters():
            assert torch.isfinite(p.grad).all() and p.grad.norm() > 0, name
        restored = FormFlow.from_checkpoint(dict(width=16, config={
            "region_attention": True, "region_swiglu": True}))
        restored.load_state_dict(candidate.state_dict())
        expected = candidate(z, t, c).detach()
        assert not torch.equal(expected, original)
        assert torch.equal(expected, restored(z, t, c))

        ort = pytest.importorskip("onnxruntime")
        pytest.importorskip("onnx")
        from scripts.export_native import export_onnx
        inputs = dict(z=z, t=t, c=c)
        export_onnx(tmp_path, "velocity", restored, inputs, ["v"])
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        session = ort.InferenceSession(str(tmp_path/"velocity.onnx"), opts,
                                       providers=["CPUExecutionProvider"])
        actual, = session.run(None, {k: v.numpy() for k, v in inputs.items()})
        torch.testing.assert_close(torch.from_numpy(actual), expected, atol=1e-5, rtol=1e-5)

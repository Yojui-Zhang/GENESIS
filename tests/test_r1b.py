import numpy as np
import pytest
import torch

from scripts.r1b.data import components, near_edges, partition, publish
from genesis_lite.gre.layers.forms import FormFlow


def test_overlap_chain_and_reserve(tmp_path):
    x = np.ones((3, 12, 12, 12), dtype="f4")
    x[0, 1:4, 2:9, 3:5] = -1
    x[1] = np.rot90(x[0])[::-1]
    x[2, 6:9, 6:9, 6:9] = -1
    pairs = near_edges(x)
    assert pairs == [(0, 1)]
    rows = [dict(id=str(i), source=str(i), sha256=str(i), image_seed=i,
                 caption=f"object {max(2,i) if i else 0}", object="chair",
                 split="train" if not i else "test") for i in range(7)]
    plan = partition(components(rows, pairs), {"0"}, set())
    assert set(plan["excluded"]) == {"1", "2"}
    assert len(plan["reserve"]) == 1 and len(plan["cases"]) == 3
    assert not set(plan["reserve"]).intersection(r["id"] for r in plan["cases"])
    publish(tmp_path/"split", plan)
    with pytest.raises(FileExistsError):
        publish(tmp_path/"split", {})


@pytest.mark.parametrize("variant", ["plain", "modulated"])
def test_control_pair(variant):
    with torch.random.fork_rng(devices=[]):
        torch.manual_seed(17)
        base = FormFlow(32, attention=True)
        draw = torch.rand(4)
        torch.manual_seed(17)
        cfg = dict(width=32, config=dict(region_attention=True, region_variant=variant))
        model = FormFlow.from_checkpoint(cfg)
        assert torch.equal(draw, torch.rand(4))
        restored = FormFlow.from_checkpoint(cfg)
        restored.load_state_dict(model.state_dict())
        x, h = torch.randn(2, 64, 4, 4, 4), torch.randn(2, 128)
        def run():
            return model.exchange(x, h) if variant == "modulated" else model.exchange(x)
        assert torch.equal(run(), base.exchange(x))
        run().square().mean().backward()
        if variant == "modulated":
            gate = model.exchange.mod[-1]
            assert gate.weight.grad.norm() > 0
            with torch.no_grad():
                gate.bias.fill_(.1)
            model.zero_grad()
            run().square().mean().backward()
            for p in model.exchange.parameters():
                assert p.grad.norm() > 0
        else:
            assert model.exchange.ff.gain.grad.norm() > 0
            assert model.exchange.ff.weights_in.out_features == 264
        with pytest.raises(ValueError):
            FormFlow(32, attention=True, region_swiglu=True, region_variant=variant)

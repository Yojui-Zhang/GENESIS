import pytest
import torch

from scripts.study_paired import ARMS, Paired, evaluate, masked, mismatch_all


def test_hidden_region_does_not_enter_input():
    fields = torch.ones(2, 32, 32, 32)
    fields[1, ..., 12:20] = -1
    x, y = masked(fields)
    assert x.shape == (2, 384) and y.shape == (2, 128)
    assert torch.equal(x[0], x[1])
    assert y[0].sum() == 0 and y[1].sum() == 128


def test_mismatch_unsorted_and_impossible():
    labels = torch.tensor([1, 0, 2, 0, 1, 0, 2])
    wrong = mismatch_all(labels)
    assert (wrong != labels).all()
    assert torch.equal(wrong.bincount(), labels.bincount())
    with pytest.raises(ValueError, match="mismatch"):
        mismatch_all(torch.tensor([0, 0, 0, 1]))


@pytest.mark.parametrize("arm", ARMS)
def test_routing_and_detach(arm):
    model = Paired(arm)
    x = torch.ones(2, 384)
    labels, shape, *_ = model(x)
    assert (model.other_second is model.second) == (arm == "S3")
    for output, layer, cut in [(labels, model.first, "stop_class"),
                               (shape, model.other_first, "stop_shape")]:
        grad, = torch.autograd.grad(output.sum(), layer[0].weight, allow_unused=True, retain_graph=True)
        assert (grad is None) == (arm == cut)
    metrics = evaluate(model, (x, torch.tensor([0, 1]), torch.zeros(2, 128)), ["a", "b"])
    assert metrics["first_calls"] == ([2, 2] if arm in ("S0", "S1") else [1, 2])

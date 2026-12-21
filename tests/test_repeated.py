import pytest
import torch

from genesis_lite.world.repeated import aggregate
from scripts.study_repeated import observations


def test_correlation_pairs_and_exact_copy():
    independent, partial, copy = observations(911, "shift", 64)
    for _, x, outcomes, labels in (partial, copy):
        assert torch.equal(independent[1][:, 0], x[:, 0])
        assert torch.equal(independent[2], outcomes)
        assert torch.equal(independent[3], labels)
    for x in aggregate(copy[1]).values():
        assert torch.equal(x, independent[1][:, 0])
    assert not torch.equal(independent[1], partial[1])
    assert not torch.equal(partial[1], copy[1])


def test_reliability_uses_repeat_axis_only():
    x = torch.ones(2, 4, 5, 16)
    x[0, :, 0, 2] = torch.tensor([-2., 0., 2., 4.])
    result = aggregate(x)
    torch.testing.assert_close(result["mean"], torch.ones_like(result["mean"]))
    expected = torch.ones_like(result["mean"])
    expected[0, :, 2] = (1 + 20/3/5)**-.5
    torch.testing.assert_close(result["scaled"], expected)
    x[1].mul_(100)
    torch.testing.assert_close(aggregate(x)["scaled"][0], expected[0])
    torch.testing.assert_close(aggregate(x.flip(1))["scaled"][0], expected[0])


def test_reject_missing_or_nonfinite_reads():
    x = torch.ones(2, 4, 5, 16)
    for bad in (x[:, :3], x[:, :, :4], x.double(), x*float("nan")):
        with pytest.raises(ValueError):
            aggregate(bad)


def test_unseen_reversal_does_not_change_input():
    for ordinary, hidden in zip(observations(931, "ordinary", 8),
                                observations(931, "hidden", 8), strict=True):
        assert torch.equal(ordinary[1], hidden[1])
        assert torch.equal(ordinary[2], hidden[2])
        assert torch.equal(ordinary[3], 1-hidden[3])

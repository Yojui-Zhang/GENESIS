import numpy as np
import pytest

from genesis_lite.world.receipt_stream import ReceiptMemory
from scripts.study_receipt_stream import BATCH, STEPS, summarize


@pytest.mark.parametrize("cumulative", [False, True])
def test_only_paid_receipts_change_private_memory(cumulative):
    m = ReceiptMemory(cumulative)
    a = np.full((2, 2), .25)
    b = np.full_like(a, .05)
    prior = np.zeros_like(a)
    m.settle(prior, a, b, [-1, -1], [99., np.nan])
    np.testing.assert_array_equal(m.factor, [1., 1.])
    assert (m.plan(a, b) == -1).all()
    result = m.settle(prior, a, b, [0, -1], [np.nan, 42.])
    np.testing.assert_array_equal(result, prior)
    np.testing.assert_allclose(m.factor, [8/9 if cumulative else .5, 1.])
    assert (m.plan(a, b) == 1).all()
    before = m.factor.copy()
    result = m.settle(prior, a, b, [1, 1], [.3, np.nan])
    np.testing.assert_allclose(result, [[0., .25], [0., 0.]])
    np.testing.assert_allclose(m.factor, [before[0], .83 if cumulative else .575])
    np.testing.assert_array_equal(prior, np.zeros_like(a))


def test_bad_packet_cannot_partially_change_memory():
    m = ReceiptMemory(True)
    a = np.ones((2, 2))
    with pytest.raises(ValueError):
        m.settle(a, a, a, [0, 1], [np.nan, np.inf])
    np.testing.assert_array_equal(m.factor, [1., 1.])
    np.testing.assert_array_equal(m.mass, [8., 8.])


def test_recovery_excludes_pre_restoration_and_charges_failures():
    error = np.zeros((STEPS, BATCH))
    paid = np.zeros(STEPS, int)
    paid[19:21] = 96
    received = np.zeros_like(paid)
    assert summarize(error, paid, received)["recovery"] is None
    paid[24:26] = 96
    row = summarize(error, paid, received)
    assert row["recovery"] == 26
    assert row["end"]["cost"] == pytest.approx(3*96*.10/(12*128))


def test_probe_budget_does_not_truncate_batch():
    from scripts.study_receipt_stream import simulate

    shape = (BATCH*STEPS, 2)
    var = np.ones(shape)
    values = np.zeros(shape)
    probes = np.tile(np.arange(8), (STEPS, 1))
    actions, _, received = simulate("probe_only", "absent", var, var, values, values,
                                    np.zeros(shape[0]), probes, None, None, None)
    assert actions.shape == (STEPS, BATCH)
    np.testing.assert_array_equal((actions >= 0).sum(axis=1), 8)
    np.testing.assert_array_equal(received[8:20], 0)
    np.testing.assert_array_equal(received[20:], 8)


@pytest.mark.parametrize("cumulative", [False, True])
def test_overflowing_paid_batch_is_atomic(cumulative):
    m = ReceiptMemory(cumulative)
    a = np.full((3, 2), .5)
    prior = np.zeros_like(a)
    actions = [0, 0, 1]
    valid = (prior, a, a, actions, [0., .1, np.nan])
    m.settle(*valid)
    before = {k: v.copy() for k, v in vars(m).items() if v is not None}
    # Each score fits float64; their channel sum does not.
    with pytest.raises(FloatingPointError):
        m.settle(prior, a, a, actions, [1e154, 1e154, .3])
    for k, value in before.items():
        np.testing.assert_array_equal(getattr(m, k), value)
    control = ReceiptMemory(cumulative)
    control.settle(*valid)
    np.testing.assert_array_equal(m.settle(*valid), control.settle(*valid))
    np.testing.assert_array_equal(m.factor, control.factor)


def test_overflowing_running_total_preserves_both_channels():
    m = ReceiptMemory(True)
    a = np.full((2, 2), .5)
    batch = (np.zeros_like(a), a, a, [0, 1], [.5, 1e154])
    m.settle(*batch)
    before = {k: v.copy() for k, v in vars(m).items()}
    with pytest.raises(FloatingPointError):
        m.settle(*batch)
    for k, value in before.items():
        np.testing.assert_array_equal(getattr(m, k), value)

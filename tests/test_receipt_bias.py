import numpy as np
import pytest

from genesis_lite.world.receipt_bias import estimate
from scripts.study_receipt_bias import BATCH, STEPS, inject, simulate


def test_identical_disagreement_different_sources():
    k = np.arange(8) % 2
    x = np.zeros((8, 2))
    y = np.ones(8)
    d, unknown = estimate(x, k, y)
    other, bias = estimate(x-1, k, y-1, np.zeros(8))
    assert unknown is None
    np.testing.assert_array_equal(d, other)
    np.testing.assert_array_equal(bias, [[-1, 0], [-1, 0]])
    np.testing.assert_array_equal(estimate(x, k, y, np.zeros(8))[1], [[0, 1], [0, 1]])


def test_hidden_readings_and_swapping():
    k = np.arange(8) % 2
    x = np.zeros((8, 2))
    y = k*.6
    ref = np.zeros(8)
    before = estimate(x, k, y, ref)
    x[np.arange(8), 1-k] = 99
    after = estimate(x[:, ::-1], 1-k, y, ref)
    for original, swapped in zip(before, after):
        np.testing.assert_array_equal(original, swapped[::-1])


@pytest.mark.parametrize("bad", [np.nan, np.inf])
def test_incomplete_audit_rejected(bad):
    with pytest.raises(ValueError):
        estimate(np.zeros((4, 2)), [0, 1, 1, 0], np.zeros(4), [bad, 0, 0, bad])


def test_same_evidence_replay_and_one_batch_lag():
    n = STEPS*BATCH
    var = np.ones((n, 2))
    k = np.arange(n) % 2
    raw = var, var, np.zeros_like(var), k, np.zeros(n), np.zeros(n)
    inputs = inject(raw, 0, (0, 1, 0))
    first, applied, _ = simulate(inputs)
    second, _, _ = simulate(inputs)
    for arm in first:
        np.testing.assert_array_equal(first[arm], second[arm])
    np.testing.assert_array_equal(applied[:10], 0)
    np.testing.assert_allclose(applied[10, 0], [0, .3])
    np.testing.assert_allclose(applied[20, 0], [0, .6])
    np.testing.assert_array_equal(applied[21:], 0)
    np.testing.assert_array_equal(first["calibrated"][21*BATCH:], 0)

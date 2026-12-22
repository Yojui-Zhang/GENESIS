import numpy as np
import pytest

from genesis_lite.world.self_assess import ErrorForecast
from scripts.study_self_assess import forecast, lag, measure


def test_private_window_missing_evidence_and_expiry():
    f, other = ErrorForecast(), ErrorForecast()
    a = np.array([True, False, True, False])
    g = np.array([False, False, True, True])
    f.receive(a, g, [1, -1, 0, 1])
    group, pool = f.forecast()
    np.testing.assert_array_equal(group, [0, 1])
    assert pool == pytest.approx((2/3-.05)/.9)
    np.testing.assert_array_equal(other.forecast()[0], [.05, .05])
    for _ in range(3):
        f.receive(a, g, [-1]*4)
    np.testing.assert_array_equal(f.forecast()[0], group)
    f.receive(a, g, [-1]*4)
    np.testing.assert_array_equal(f.forecast()[0], [.05, .05])
    assert f.forecast()[1] == .05


def test_two_batch_delay_and_no_future_information():
    a = np.ones((12, 4), bool)
    g = np.tile([True, False, True, False], (12, 1))
    v = np.ones(a.shape, int)
    before, count = forecast(a, g, ~g, v, [.1, .2])
    v[8:, 0::2] = 0
    after, _ = forecast(a, g, ~g, v, [.1, .2])
    assert count.tolist() == [0, 0]+[4]*10
    for k in before:
        np.testing.assert_array_equal(before[k][:10], after[k][:10])
    assert after["private"][10, 1] > 0
    assert after["private"][10, 0] == 0


def test_mae_uses_expected_mix_not_realized_mix():
    row = measure(np.array([[0., 1.]]), np.array([[True, True]]), np.array([[True, True]]))
    assert row["brier"] == 0 and row["mae"] == pytest.approx(.545)
    risk = np.zeros(32)
    risk[7:9] = 1
    assert lag(risk) is None
    risk[14:16] = .8
    assert lag(risk) == 16


@pytest.mark.parametrize("bad", [[1, 2], [1], [.5, 0], [-2, 0]])
def test_invalid_feedback_does_not_mutate(bad):
    f = ErrorForecast()
    with pytest.raises(ValueError):
        f.receive([True, False], [False, True], bad)
    assert f.forecast()[1] == .05

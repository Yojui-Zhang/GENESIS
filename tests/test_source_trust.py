import numpy as np
import pytest

from genesis_lite.world.source_trust import combine, estimate_history
from scripts.study_trust import recovery


def test_delayed_check_updates_original_event_only():
    x = np.array([[True, False], [False, True], [False, True], [True, True]])
    r = estimate_history(x, [-1, -1, 1, -1], delay=2, retention=1.)
    np.testing.assert_array_equal(r[:2], np.full((2, 2), .9))
    np.testing.assert_allclose(r[2], (np.array([9.6, 8.6])/11-.05)/.9)
    np.testing.assert_array_equal(r[3], r[2])
    changed = estimate_history(~x, [-1, -1, 1, -1], delay=2, retention=1.)
    np.testing.assert_array_equal(changed, r[:, ::-1])


def test_no_future_leakage_or_cross_history_memory():
    x = np.ones((20, 2), bool)
    feedback = np.r_[-1, np.zeros(19, int)]
    r = estimate_history(x, feedback, delay=1, retention=.99)
    alt = feedback.copy()
    alt[10:] = 1
    other = estimate_history(x, alt, delay=1, retention=.99)
    np.testing.assert_array_equal(r[:10], other[:10])
    assert np.all(other[-1] > r[-1])
    np.testing.assert_array_equal(estimate_history(x, [-1]*20, delay=1, retention=.99),
                                  np.full(x.shape, .9))


def test_combination_and_sustained_recovery():
    x = np.array([[True, False], [True, True]])
    np.testing.assert_allclose(combine(x, np.full(x.shape, .9)), [.5, 81/82])
    r = np.full((80, 3), .6)
    r[:, 0] = .9
    r[15, 2] = .99
    assert recovery(r[:-1], .6) is None
    assert recovery(r, .6) == 80
    with pytest.raises(ValueError):
        combine(x, np.full(x.shape, np.nan))


@pytest.mark.parametrize("arrivals, delay", [([1, -1], 1), ([-1, 2], 1), ([-1, -1], 0), ([-1], 1)])
def test_invalid_timeline(arrivals, delay):
    with pytest.raises(ValueError):
        estimate_history(np.ones((2, 1), bool), arrivals, delay=delay, retention=1.)

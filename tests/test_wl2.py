import numpy as np
import pytest

from genesis_lite.mechanisms import effects
from genesis_lite.wl2 import PREFIX, POOL, observe


def test_active_schedule_and_replay():
    t = np.arange(31)/60
    heights = effects(t)+1+t-5*t*t
    ticks, masks = observe(heights, .001)
    assert np.isin(ticks, POOL).all() and (ticks[:, 0] != ticks[:, 1]).all()
    np.testing.assert_array_equal(ticks[1:, 0], [22]*4)
    np.testing.assert_array_equal(masks[:, -1], np.eye(5, dtype=bool))
    assert not (masks[:, 1:] & ~masks[:, :-1]).any()
    # Changing the first additional reading cannot affect its own selection.
    altered = heights.copy()
    altered[:, 22] += 10
    new_ticks, new_masks = observe(altered, .001)
    np.testing.assert_array_equal(ticks[:, 0], new_ticks[:, 0])
    assert not new_masks[1:, 1:].any()
    fixed = observe(heights, .001, ticks)
    np.testing.assert_array_equal(fixed[1], masks)


def test_hidden_measurements_and_grouping():
    data = np.full((2, 31), np.nan)
    data[:, PREFIX] = 0
    data[:, [20, 25]] = 0
    schedule = np.array([[20, 25], [25, 20]])
    ticks, masks = observe(data, .001, schedule)
    np.testing.assert_array_equal(ticks, schedule)
    np.testing.assert_array_equal(masks[0, -1], masks[1, -1])
    with pytest.raises(ValueError):
        observe(data, .001, np.array([[20, 20], [25, 20]]))
    with pytest.raises(ValueError):
        observe(data, .001, np.array([[15, 25], [25, 20]]))

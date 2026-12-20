import numpy as np
import pytest

from genesis_lite.uncertainty import ballistic_map, endpoint_bounds, radius95
from scripts.study_noise import TIMES, batches, initial


def test_observation_clock():
    assert ballistic_map([0, .5]) is None
    for times in ([0, 0, .5], [0, .5, 1], [0, np.nan, .5], [0, .5, .1]):
        with pytest.raises(ValueError):
            ballistic_map(times)
    np.testing.assert_allclose(ballistic_map(TIMES) @ (3 + TIMES - 5*TIMES**2), [-10, -1])


def test_split_calibration():
    values = np.arange(40).reshape(20, 2)
    np.testing.assert_array_equal(radius95(values, np.zeros_like(values)), [38, 39])
    with pytest.raises(ValueError):
        radius95(values[:18], values[:18])


def test_material_range():
    assert endpoint_bounds([1], [0], 0) == ((1, np.inf), (0, np.inf))
    assert endpoint_bounds([3], [.5], 0) == ((0, 3), (0, 6))
    assert endpoint_bounds([3, 4], [.5, 1], 0) == ((2, 2), (2, 2))
    for residuals in ([.5, .1], [-.1, .5], [.5, np.nan]):
        with pytest.raises(ValueError):
            endpoint_bounds([3, 4], residuals, .01)


def test_native_alignment_and_masking():
    t = np.r_[TIMES, 1.]
    native = initial() @ np.stack([np.ones_like(t), t, t*t/2])
    groups, truth = batches(native)['train']
    assert len(groups) == 6
    np.testing.assert_array_equal(truth[:, 1], native[:len(truth), -1])
    for (points, sigma), (features, _, sd) in groups.items():
        mask = features[:, 7:14].astype(bool)
        assert (mask.sum(1) == points).all() and (features[:, 14] == sigma).all()
        measured = groups[7, sigma][0][:, :7]
        np.testing.assert_array_equal(features[:, :7], measured*mask)
        np.testing.assert_allclose(sd, groups[points, .001][2]*(sigma/.001))
    with pytest.raises(ValueError):
        batches(native[::-1])

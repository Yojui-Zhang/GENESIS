import numpy as np
import pytest

from genesis_lite.futures import sensor_bounds
from scripts.study_sensor import score


def test_evidence_required():
    for z, tick, limit in [(1., 57, 12), (1., 58, None), (None, 58, 12)]:
        lo, hi = sensor_bounds(z, 1., 1., 1., tick=tick, limit=limit)
        assert np.isneginf(lo) and np.isposinf(hi)
    for limit in (-1, np.inf, np.nan):
        with pytest.raises(ValueError):
            sensor_bounds(1., 1., 1., 1., tick=58, limit=limit)


def test_all_sensor_corners_and_tail_extremes():
    signs = np.where(np.arange(16)[:, None] & (1 << np.arange(4)), 1., -1.)
    for g in (-30, -3):
        z = 2+signs[:, 0]*.01
        readings = 1+g*np.array([3, 8, 58])/60+signs[:, 1:]*.005
        lo, hi = sensor_bounds(z, *readings.T, tick=58, limit=12.)
        for a in (-12, 12):
            y = 2+(1+g*58/60)/30+(g+a)/1800
            assert np.all((lo <= y+1e-12) & (hi >= y-1e-12))
        assert np.isclose(lo.min(), lo.max()-.02-2*.005/30-2*.12/1800)


def test_same_measurements_can_hide_tail():
    lo, hi = sensor_bounds(np.zeros(2), 0., 0., 0., tick=58, limit=12.)
    outcome = np.array([60., -60.])/1800
    result = score(lo, hi, outcome)
    assert result["misses"] == 2
    assert result["near"] == 4
    assert result["near_answers"] == 2

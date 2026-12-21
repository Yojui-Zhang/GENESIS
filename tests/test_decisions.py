import numpy as np
import pytest

from genesis_lite.futures import CLOCK, height_bounds
from scripts.study_decisions import evaluate


def test_pulse_extremes_and_inconsistent_data():
    t = np.array(CLOCK)/60
    v = 1-9*t
    center, loose, tight = height_bounds([1], v[None])
    assert center[0] == pytest.approx(1+.5*(1-9*.75))
    assert tight[0] == loose[0]
    # Independent discrete integration of extremal pulses, including final tail.
    for sign in (-1, 1):
        extra = np.array(([4]*5+[-4]*5)*2+[4]*4+[-4]*4+[4]*2)*sign
        speeds = np.r_[0, extra.cumsum()/60]
        displacement = (speeds[1:]+speeds[:-1]).sum()/120
        assert abs(displacement) < tight[0]
    v[-1] += 1
    assert np.isinf(height_bounds([1], v[None])[2]).all()
    with pytest.raises(ValueError):
        height_bounds([1], v[None, :-1])


def test_bound_at_sensor_corners():
    t = np.array(CLOCK)/60
    signs = np.where(np.arange(256)[:, None] & (1 << np.arange(8)), 1., -1.)
    for a in (-4., 4.):
        v = 1-9*t+a*np.maximum(t-.5, 0)+signs[:, :7]*.005
        center, loose, tight = height_bounds(1+signs[:, 7]*.01, v)
        target = 1+.5*(1-9*.75)+a/8
        assert np.all(abs(center-target) <= tight+1e-12)
        assert np.all(tight < loose)


def test_strict_boundary():
    r = evaluate(np.array([1.]), np.array([2.]), np.array([2.]),
                 np.array([[0., 1., 2., 3.]]))
    assert r["answered"] == 2 and not r["wrong"]

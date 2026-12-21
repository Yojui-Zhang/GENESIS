import numpy as np
import pytest

from genesis_lite.futures import attributed_bounds, sensor_bounds
from scripts.study_reliability import delayed_heights


def test_delayed_corner_bounds_with_action_sign_changes():
    signs = np.where(np.arange(16)[:, None] & (1 << np.arange(4)), 1., -1.)
    ctx = np.ones((16, 3), dtype=int)
    for g in (-30., -3.):
        for before in (-12., 12.):
            v57 = 1.+g*57/60
            v58 = v57+(g+before)/60
            z58 = 2.+v57/60+(g+before)/7200
            v = np.array([1+g*3/60, 1+g*8/60, v58])+signs[:, 1:]*.005
            lo, hi = attributed_bounds(2.+signs[:, 0]*.01, v, expected=ctx, observed=ctx,
                                       tick=57, limit=12.)
            for after in (-12., 12.):
                y = z58+v58/30+(g+after)/1800
                assert np.all((lo <= y+1e-12) & (hi >= y-1e-12))


def test_context_checks_are_per_row():
    v = np.ones((5, 3))
    v[4, 1] = np.nan
    ctx = np.ones((5, 3), dtype=int)
    src = ctx.copy()
    src[:3] += np.eye(3, dtype=int)
    z = np.zeros(5)
    lo, hi = attributed_bounds(z, v, expected=ctx, observed=src, tick=58, limit=12.)
    assert np.flatnonzero(np.isfinite(lo)).tolist() == [3]
    assert np.flatnonzero(np.isfinite(hi)).tolist() == [3]
    np.testing.assert_array_equal([lo[3], hi[3]], sensor_bounds(0, 1, 1, 1, tick=58, limit=12.))
    with pytest.raises(ValueError):
        attributed_bounds(z, v, expected=ctx, observed=src[:, :2], tick=57, limit=12.)


def test_pulse_height_is_integrated_only_to_capture_time():
    tracks = np.zeros((1, 2, 59, 21))
    now = delayed_heights(17, tracks)
    tracks[..., -2:] = 1e6
    np.testing.assert_array_equal(now, delayed_heights(17, tracks))
    acceleration = np.repeat([4, -4, 4, -4], [5, 5, 4, 3])
    v = np.r_[0., acceleration.cumsum()/60]
    assert now[61]-now[0] == pytest.approx((v[1:]+v[:-1]).sum()/120)

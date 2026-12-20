import numpy as np
import pytest

from genesis_lite.mechanisms import onset_candidates
from genesis_lite.velocity import BASE, EXTRA, compatible


@pytest.mark.parametrize('lag', [0, 1])
def test_known_clock_and_impulse(lag):
    t = np.asarray(BASE)/60
    s = (np.asarray(EXTRA)+lag)/60
    z = 2+t-6*t*t+.5*np.maximum(t-.25, 0)
    v = 1-12*s+.5*(s >= .25)
    keep = compatible(z[None], v[None], 0, 0, lag=lag)
    assert np.flatnonzero(keep).tolist() == [2]
    wrong = compatible(z[None], v[None], 0, 0, lag=1-lag)
    assert not wrong.any()


def test_velocity_constraints_and_error_bound():
    t = np.asarray(BASE)/60
    s = np.asarray(EXTRA)/60
    z = 2+t-6*t*t
    v = 1-12*s
    x = z+.01*(-1.)**np.arange(len(t))
    y = v+.005*(-1.)**np.arange(len(s))
    assert compatible(x[None], y[None], .01, .005, lag=0)[0, 0]
    # Even completely loose position bounds cannot rescue inconsistent velocities.
    y[1] += 1
    assert not compatible(x[None], y[None], 10, .005, lag=0)[0, 0]


def test_position_matches_existing_and_invalid_sensor_rejected():
    t = np.asarray(BASE+EXTRA)/60
    order = np.argsort(t)
    rng = np.random.default_rng(23)
    z = 1+t-2*t*t+rng.uniform(-.02, .02, (20, len(t)))
    keep = compatible(z[:, :7], z[:, 7:], .01, .01, lag=None)
    np.testing.assert_array_equal(keep, onset_candidates(t[order], z[:, order], .01))
    with pytest.raises(ValueError):
        compatible(z[:, :7], z[:, 7:], .01, .01, lag=2)
    with pytest.raises(ValueError):
        compatible(z[:, :7], z[:, 7:]*np.nan, .01, .01, lag=0)

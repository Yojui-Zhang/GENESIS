import numpy as np
import pytest

from genesis_lite.mechanisms import candidates, effects, residual_features


def test_same_prefix_divergent_futures():
    t = np.arange(7)/12
    z = 3+2*t-5*t*t+effects(t)
    ids = [0, 1, 2, 3, 6]
    before, forecast = candidates(t[ids], z[:, ids], 0.)
    assert before.sum(1).tolist() == [1, 2, 2, 2, 2]
    assert forecast[2, 4]-forecast[2, 2] == pytest.approx(.75)
    after, forecast = candidates(t, z, 0.)
    np.testing.assert_array_equal(after, np.eye(5, dtype=bool))
    np.testing.assert_allclose(forecast.diagonal(), effects(np.array([1.]))[:, 0], atol=1e-12)
    assert np.isnan(forecast[~after]).all()


def test_error_bound_and_inconsistent_reading():
    t = np.arange(7)/12
    noise = np.array(np.meshgrid(*[[-.01, .01]]*7)).reshape(7, -1).T
    for i, offset in enumerate(effects(t)):
        keep, _ = candidates(t, noise+offset+1-t*t, .01)
        assert keep[:, i].all()
    bad = np.zeros((1, 7))
    bad[0, 3] = 1
    assert not candidates(t, bad, .01)[0].any()


def test_residual_ignores_initial_state_and_constant_acceleration():
    t = np.arange(7)/12
    _, a = residual_features(t, effects(t))
    _, b = residual_features(t, effects(t)+3-2*t-5*t*t)
    np.testing.assert_allclose(a, b, atol=1e-12)


@pytest.mark.parametrize('t,bound', [([0, .1, .5], 0.), ([0, .1, .2, .6], 0.),
                                     ([0, .1, .1, .5], 0.), ([0, .1, .2, .5], -.01)])
def test_invalid_design(t, bound):
    with pytest.raises(ValueError):
        candidates(t, np.ones((1, len(t))), bound)

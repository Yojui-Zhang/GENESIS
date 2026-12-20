import numpy as np
import pytest

from genesis_lite.shared_linear import fit_pair, predict_pair


def test_shared_when_one_direction_suffices():
    x = np.random.default_rng(17).normal(size=(64, 4))
    z = x[:, 0]+2*x[:, 3]
    y = np.column_stack((z+1, 3*z-2))
    models, gradients = fit_pair(x, y)
    assert np.all(gradients > 1e-8)
    for name in ('shared', 'stop', 'independent'):
        np.testing.assert_allclose(predict_pair(x, models[name]), y, atol=1e-12)
    assert not np.allclose(predict_pair(x, models['mismatch']), y)


def test_independent_initial_height_cannot_be_recovered_from_g():
    z, v, g = np.indices((2, 2, 2)).reshape(3, -1)
    g = -3-6*g
    t = np.array([0, .25, .5])
    x = z[:, None]+v[:, None]*t+g[:, None]*t*t/2
    y = np.column_stack((g, z+v+g/2))
    models, _ = fit_pair(x, y)
    np.testing.assert_allclose(predict_pair(x, models['independent']), y, atol=1e-12)
    stopped = predict_pair(x, models['stop'])
    np.testing.assert_allclose(stopped[:, 0], g)
    assert not np.allclose(stopped[:, 1], y[:, 1])
    scale = y.std(0)
    residual = (predict_pair(x, models['shared'])-y)/scale
    optimum = np.linalg.svd((y-y.mean(0))/scale, compute_uv=False)[1]**2
    assert np.sum(residual**2) == pytest.approx(optimum)
    assert optimum > 0


def test_bad_observations():
    x = np.random.default_rng(55).normal(size=(12, 3))
    for inputs, labels in [(x, x), (x, x[:-1, :2]), (x, np.ones((12, 2))),
                           (x*0, x[:, :2]), (x, x[:, :2]*np.nan)]:
        with pytest.raises(ValueError):
            fit_pair(inputs, labels)

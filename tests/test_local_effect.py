import numpy as np
import pytest

from genesis_lite.local_effect import decompose, fit_effect, predict_effect, step_candidates


def test_effect_recovers_noise_free_quadratics_and_preserves_initial_state():
    t = np.array([0., .25, .5])
    z, v, g = np.indices((2, 2, 2)).reshape(3, -1)
    g = -3-6*g
    x = z[:, None]+v[:, None]*t+g[:, None]*t*t/2
    y = np.column_stack((g, z+v+g/2))
    models, gradients = fit_effect(t, x, y)
    assert min(gradients) > 1e-8
    for name in ('separate', 'local', 'stop'):
        np.testing.assert_allclose(predict_effect(t, x, models[name]), y, atol=1e-12)
        shifted = predict_effect(t, x+3-8*t, models[name])
        np.testing.assert_allclose(shifted, y+[0, -5], atol=1e-12)


def test_joint_optimum_and_stop_gradient():
    rng = np.random.default_rng(65)
    t = np.linspace(0, .5, 7)
    x, labels = rng.normal(size=(40, 7)), rng.normal(size=(40, 2))
    models, _ = fit_effect(t, x, labels)
    residual, b, c = decompose(t, x)
    target = np.column_stack((labels[:, 0], (labels[:, 1]-b)/c))
    grad = residual.T @ (2*residual @ models['local']-target.sum(1))
    np.testing.assert_allclose(grad, 0, atol=1e-11)
    labels[:, 1] += rng.normal(size=40)
    changed, _ = fit_effect(t, x, labels)
    np.testing.assert_allclose(changed['stop'], models['stop'])
    assert not np.allclose(changed['local'], models['local'])


def test_hidden_step_does_not_choose_a_direction():
    heights = np.array([1., 2.])
    np.testing.assert_array_equal(step_candidates(heights), [[.5, 1.5], [1.5, 2.5]])
    np.testing.assert_array_equal(step_candidates(heights, 4), [[1.5], [2.5]])
    with pytest.raises(ValueError):
        step_candidates(heights, 0)


@pytest.mark.parametrize('times', [[0, .5], [0, .25, .25], [0, .25, 1], [0, np.nan, .5]])
def test_insufficient_or_invalid_prefix(times):
    with pytest.raises(ValueError):
        decompose(times, np.ones((4, len(times))))

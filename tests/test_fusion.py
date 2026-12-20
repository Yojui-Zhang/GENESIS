import numpy as np
import torch

from genesis_lite.fusion import SensorPair, features, guard
from genesis_lite.velocity import BASE, EXTRA
from scripts.study_fusion import observations


def test_invariance_and_missing():
    t, s = np.array(BASE)/60, np.array(EXTRA)/60
    z = (1+2*t-4*t*t)[None]
    v = (2-8*s)[None]
    for sensor in (v, None):
        x, nominal = features(z, sensor)
        np.testing.assert_allclose(nominal, -2, atol=1e-10)
        np.testing.assert_allclose(x[:, :-1], 0, atol=1e-9)
        assert x[0, -1] == (sensor is not None)


def test_hidden_target_and_sensor_removal():
    tracks = np.zeros((3, 17, 31, 2))
    views, _, _ = observations(tracks, 99, train=True)
    tracks[:, :, 30, 0] = 100
    changed, _, _ = observations(tracks, 99, train=True)
    for k in views:
        np.testing.assert_array_equal(views[k][0], changed[k][0])
    tracks[:, :, EXTRA, 0] = 10
    missing, _, _ = observations(tracks, 99, train=True)
    np.testing.assert_array_equal(missing['missing'][0], views['missing'][0])
    assert not np.array_equal(missing['full'][0], views['full'][0])


def test_auxiliary_gradient_control_and_initialization():
    models = []
    for mode in ('independent', 'shared', 'stop', 'shift'):
        torch.manual_seed(3)
        model = SensorPair(mode)
        outputs = model(torch.ones(4, 12))
        models.append(outputs)
        outputs[1].sum().backward()
        assert (model.encoder[0].weight.grad is not None) == (mode in ('shared', 'shift'))
    for pair in models[1:]:
        torch.testing.assert_close(pair, models[0])


def test_guard_rejects_empty_multiple_and_conflicts():
    np.testing.assert_array_equal(guard(np.array([1, 2, 3, 4]), np.array([-2, -1, 4, 4])),
                                  [-1, -1, -1, 4])

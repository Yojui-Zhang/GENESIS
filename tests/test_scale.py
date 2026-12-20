import numpy as np
import pytest

from scripts.study_scale import SEEDS, TIMES, encode, forecast, measure, run, shape, verdict


def test_scale_visible_only():
    x = np.random.default_rng(10).normal(size=(4, 7))
    a, fixed, _ = encode(x)
    b, shifted, _ = encode(x + 2 - TIMES - 3*TIMES**2)
    np.testing.assert_allclose(a, b, atol=1e-6)
    np.testing.assert_allclose(shifted, fixed-2, atol=1e-10)
    np.testing.assert_array_equal(a[0, :, 1:], np.eye(7))


def test_scale_no_holdout_leak():
    pred = forecast([shape(w).count()**-.2 for w in (16, 32, 64)])
    assert pred['predicted'] == pytest.approx(shape(128).count()**-.2)
    with pytest.raises(ValueError):
        forecast([4, 3, 2, 1])
    with pytest.raises(ValueError):
        forecast([1, np.nan, 2])


def test_scale_rejects_crossing_and_nonfinite():
    pred = np.array([[1., 0., 2.], [-1., 0., 1.]])
    scores = measure(pred, np.zeros(2), 1., 1.)
    assert scores['crossing'] == scores['coverage'] == .5
    pred[0, 0] = np.inf
    with pytest.raises(ValueError):
        measure(pred, np.zeros(2), 1., 1.)


def test_scale_independent_gates():
    rows, predictions = [], {}
    for seed in SEEDS:
        metrics = {k: dict(mae=1., fixed=2., linear=2., coverage=.8, crossing=0.)
                   for k in ('validation_known', 'confirm_known', 'extrapolate_known', 'confirm_early')}
        rows.append(dict(width=128, seed=seed, metrics=metrics))
        predictions[seed] = dict(predicted=1., flat=1.1)
    assert verdict(rows, predictions)['curve']
    rows[0]['metrics']['confirm_early']['coverage'] = .5
    assert not verdict(rows, predictions)['candidate']
    predictions[SEEDS[0]]['predicted'] = 1.21
    assert not verdict(rows, predictions)['curve']
    with pytest.raises(ValueError):
        verdict(rows[:-1], predictions)


def test_scale_preserves_existing_report(tmp_path):
    (tmp_path/'report.json').write_text('old')
    with pytest.raises(ValueError):
        run(tmp_path)
    assert (tmp_path/'report.json').read_text() == 'old'

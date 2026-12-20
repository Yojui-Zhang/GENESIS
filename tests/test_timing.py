import numpy as np
import pytest

from scripts.study_timing import GROUPS, SEEDS, decide, prepare, run, select_train


def test_only_persistent_pair_changes():
    tracks = np.broadcast_to(np.arange(17)[None, :, None], (6, 17, 8)).copy()
    before = tracks.copy()
    np.testing.assert_array_equal(select_train(tracks, False), tracks[:, :5])
    varied = select_train(tracks, True)
    np.testing.assert_array_equal(varied[:, :3], tracks[:, :3])
    np.testing.assert_array_equal(varied[:, 3:, 0], [[9, 10], [3, 4], [11, 12]]*2)
    np.testing.assert_array_equal(tracks, before)
    assert set(GROUPS) == {'original', 't10', 't20', 't13', 't17'}


def test_matched_observations_and_held_out_times():
    tracks = np.random.default_rng(1).normal(size=(12, 17, 8))
    split = dict(train=(1, 8), confirm=(2, 4))
    x, a, _ = prepare(tracks, split, False)
    y, b, _ = prepare(tracks, split, True)
    for u, v in zip(x, y):
        np.testing.assert_array_equal(u.reshape(8, 5, -1)[:, :3], v.reshape(8, 5, -1)[:, :3])
    for key in a:
        for u, v in zip(a[key][:3], b[key][:3]):
            np.testing.assert_array_equal(u, v)
    tracks[:8, [5, 6, 7, 8, 13, 14, 15, 16]] = np.nan
    for original, varied in ((x, False), (y, True)):
        for u, v in zip(original, prepare(tracks, split, varied)[0]):
            np.testing.assert_array_equal(u, v)


def test_worst_case_and_calibration_veto():
    rows = []
    for s in SEEDS:
        for varied in (False, True):
            metrics = {p+'_'+g: dict(mae=.8 if varied else 1., fixed=1., linear=1.,
                                     coverage=.80, crossing=0.)
                       for p in ('validation', 'confirm', 'extrapolate') for g in GROUPS}
            rows.append(dict(seed=s, varied=varied, metrics=metrics))
    assert decide(rows)['candidate']
    m = rows[-1]['metrics']
    m['confirm_t10']['crossing'] = .02
    assert not decide(rows)['candidate']
    assert all(decide(rows)['stable'].values())
    m['validation_t17']['mae'] = .91
    assert decide(rows)['stable'] == {'interpolation': False, 'extrapolation': True}
    m['extrapolate_original']['mae'] = 1.06
    assert not any(decide(rows)['stable'].values())
    with pytest.raises(ValueError):
        decide(rows[:-1])


def test_no_reuse(tmp_path):
    (tmp_path/'report.json').touch()
    with pytest.raises(ValueError):
        run(tmp_path)

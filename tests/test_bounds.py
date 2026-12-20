import numpy as np
import pytest

from genesis_lite.mechanisms import onset_candidates, onset_intervals, onset_offsets
from scripts.study_bounds import TIMES, errors, frozen, reference, run


def test_noise_free_and_rejected_observations():
    y = 2+TIMES-4*TIMES**2+onset_offsets(TIMES)
    lo, hi = onset_intervals(TIMES, y, 0.)
    expected = -1+onset_offsets(np.array([1.]))[:, 0]
    np.testing.assert_allclose(lo.diagonal(), expected, atol=1e-12)
    np.testing.assert_allclose(hi.diagonal(), expected, atol=1e-12)
    np.testing.assert_array_equal(np.isfinite(lo), onset_candidates(TIMES, y, 0.))
    y[:, 3] += 1
    assert all(np.isnan(v).all() for v in onset_intervals(TIMES, y, .001))


def test_all_compatible_hypotheses_match_primal_lp():
    y = onset_offsets(TIMES)[-1:]+.001
    lo, hi = onset_intervals(TIMES, y, .01)
    columns = np.flatnonzero(np.isfinite(lo[0]))
    assert len(columns) > 1
    for k in columns:
        np.testing.assert_allclose([lo[0, k], hi[0, k]], reference(y[0], .01, k),
                                   atol=1e-8, rtol=0)


def test_internal_gap_is_not_feasible():
    lo = np.array([[0., np.nan, 3.]])
    m = errors(lo, lo+1., np.array([.5]), {'point': np.array([2.])})
    assert m['point'] == dict(gap_sum=1., abs_sum=1.5, outside=1)


def test_untrusted_checkpoint_and_existing_results(tmp_path):
    (tmp_path/'report.json').write_text('untrusted')
    with pytest.raises(ValueError, match='unexpected timing report'):
        frozen(tmp_path)
    with pytest.raises(ValueError, match='fresh tracks'):
        run(tmp_path, tmp_path)

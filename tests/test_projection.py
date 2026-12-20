import numpy as np
import pytest

from genesis_lite.mechanisms import feasible_point
from scripts.study_projection import GROUPS, allowed, decide, run


def test_gap_tie_is_lower_independent_of_column_order():
    lo = np.array([[4., 0.], [np.nan, 1.], [np.nan, np.nan], [0., 2.]])
    hi = np.array([[6., 2.], [np.nan, 7.], [np.nan, np.nan], [3., 4.]])
    for order in (slice(None), slice(None, None, -1)):
        a, b = lo[:, order], hi[:, order]
        np.testing.assert_equal(feasible_point(a, b), [2., 4., np.nan, 2.])
        np.testing.assert_equal(feasible_point(a, b, [3., 12., 0., 1.]), [2., 7., np.nan, 1.])
        np.testing.assert_equal(feasible_point(a, b, [3.1, -1., 0., 2.5]), [4., 1., np.nan, 2.5])


@pytest.mark.parametrize('lo,hi,point', [(2, 1, 0), (np.nan, 0, 1), (0, np.inf, 2), (0, 1, np.nan)])
def test_reject_invalid_union(lo, hi, point):
    with pytest.raises(ValueError):
        feasible_point([[lo]], [[hi]], [point])


def test_abstention():
    n = np.array([0, 1, 2, 25])
    np.testing.assert_array_equal(allowed(n, .001), [False, True, False, False])
    assert not allowed(n, .01).any()


def test_no_gain_from_just_clipping():
    rows = []
    for s in (4501, 4502, 4511, 4512, 4521, 4522):
        for bound in (.001, .01):
            groups = {name: {'all': {k: {'mae': m} for k, m in
                       [('raw', 2.), ('projected', .9), ('analytic', 1.)]}} for name in GROUPS}
            rows.append(dict(seed=s, bound=bound, groups=groups,
                             controls={k: dict(answered=0) for k in ('weak', 'pulse')}))
    assert decide(rows)['neural_gain']
    rows[0]['groups']['t20']['all']['analytic']['mae'] = .5
    assert decide(rows)['local'] and not decide(rows)['neural_gain']
    rows[-1]['controls']['weak']['answered'] = 1
    assert not decide(rows)['safe']
    with pytest.raises(ValueError):
        decide(rows[:-1])


def test_no_overwrite(tmp_path):
    (tmp_path/'report.json').touch()
    with pytest.raises(ValueError, match='fresh tracks'):
        run(tmp_path, tmp_path)

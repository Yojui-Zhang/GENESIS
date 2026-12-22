import numpy as np
import pytest

from genesis_lite.world.inquiry import allocate, update
from scripts.study_inquiry import evaluate, qualifies


def test_equal_budget_and_tie_control():
    order = np.arange(8)[::-1]
    p, arms = allocate(np.full((3,6), .5), np.ones((8,6)), 6, order)
    assert np.all(p == 1/3)
    for ids in arms.values():
        assert sorted(ids) == sorted(order[:6])


def test_conflict_and_uncertainty_are_distinct():
    rates = np.tile(.1+.8*np.eye(3), 2)
    x = np.array([[1,0,0,0,1,0], [1,0,0,1,0,0], [0,0,0,0,0,0]])
    _, arms = allocate(rates, x, 3, np.arange(3))
    assert arms["conflict"][0] == 0
    assert arms["uncertain"][0] == 2


def test_only_returned_checks_change_belief():
    p = np.tile([.9,.05,.05], (4,1))
    q = update(p, [3, 1], [2, -1])
    np.testing.assert_array_equal(q[:3], p[:3])
    np.testing.assert_allclose(q[3], np.array([.9,.05,1.9])/2.85)
    assert p[3,0] == .9


def test_bias_cost_and_high_confidence_withdrawal():
    p = np.tile([.9,.05,.05], (4,1))
    y = np.array([1,2,0,0])
    row = evaluate(p, np.array([0,1]), np.array([1,-1,0,0]), y)
    assert row["cost"] == pytest.approx(.31)
    assert (row["targeted"],row["reached"],row["withdrawn"],row["high_after"]) == (2,1,1,1)
    assert not qualifies(row, row, row)


@pytest.mark.parametrize("ids,answers", [([0,0],[0,0]),([-1],[1]),([0],[3]),([1],[]),([2],[0])])
def test_invalid_replies(ids, answers):
    with pytest.raises(ValueError):
        update(np.full((2,3), 1/3), ids, answers)


def test_c12_single_reply_limit_for_frozen_six_bit_model():
    """Post-study diagnostic over all possible traces, independent of test labels."""
    from itertools import product
    from genesis_lite.world.attribution import fit_rates, recall
    from scripts.study_attribution import samples

    x, _, labels = samples(83000, 2048)
    rates = fit_rates(x[:, 1:], labels)
    traces = np.array(list(product((0, 1), repeat=6)))
    p = recall(rates, [("original", traces)])
    high = p[p.max(axis=1) >= .9]
    assert len(high) == 33
    alternatives = []
    for k in range(3):
        q = update(high, np.arange(len(high)), np.full(len(high), k))
        alternatives.extend(q[high.argmax(axis=1) != k, k])
    assert max(alternatives) == pytest.approx(.61335895989)

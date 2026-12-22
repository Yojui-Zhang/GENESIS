import numpy as np
import pytest

from genesis_lite.world.subgoals import choose, fit_value, shortlist
from scripts.study_subgoals import outcomes, plans


def test_values_and_unseen_price():
    w = fit_value([0., .5, 1.], [-.1, .4, .9])
    np.testing.assert_allclose(w, [-.1, 1.])
    risks = [[.1, .4], [.9, .9], [.2, .1]]
    assert choose(risks, w, .2).tolist() == [1, 0, -1]
    assert choose(risks, w, .5).tolist() == [-1, 0, -1]
    assert choose([[.5, .5]], [0, 1], .5).tolist() == [-1]


def test_shortlist_has_exact_budget_and_visible_groups():
    groups = np.array([[True, False, True, False]])
    masks = shortlist(groups, np.array([[3, 2, 1, 4]]), 1)
    assert masks[0].argmax(axis=1).tolist() == [1, 2, 2]
    assert masks.sum() == 3
    with pytest.raises(ValueError):
        shortlist(groups, np.ones_like(groups), 3)


def test_only_forecast_intervention_and_matched_spending():
    p = np.array([[.8, .1], [.02, .01], [.1, .9]])
    signals = dict(private=p, pooled=p, swapped=1-p)
    actions = plans(signals, [-.05, 1], .1)
    assert actions["private"].tolist() == [0, -1, 1]
    assert actions["matched_conflict"].tolist() == [1, -1, 1]
    assert actions["matched_random"].tolist() == [2, -1, 2]
    signals["swapped"] = p
    np.testing.assert_array_equal(plans(signals, [-.05, 1], .1)["private"], actions["private"])


def test_paired_cost():
    row = outcomes(np.array([True, True, False]), np.array([False, True, True]),
                   np.array([True, False, True]), .1)
    assert row["corrected"] == row["damaged"] == 1
    assert row["cost"] == pytest.approx(2.2/3)


def test_reject_unidentified_fit_or_invalid_risk():
    with pytest.raises(ValueError):
        fit_value([.5, .5], [.1, .2])
    with pytest.raises(ValueError):
        choose([[.1, np.nan]], [0, 1], .2)

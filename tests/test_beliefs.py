import numpy as np
import pytest

from genesis_lite.world.identity_belief import belief, decide, location_odds
from scripts.study_beliefs import changes, observe, qualifies, score


def test_projection_order_and_common_acceleration():
    x = np.array([[[1., 2.], [2., 2.1], [3., 2.2]]])
    odds = location_odds(x, .05, mode="motion")
    assert odds[0] > 0 and location_odds(x, .05, mode="last")[0] < 0
    np.testing.assert_allclose(location_odds(x+np.array([0., -1., -4.])[None, :, None],
                                             .05, mode="motion"), odds)
    x[:, 2] = x[:, 2, ::-1]
    np.testing.assert_allclose(location_odds(x, .05, mode="motion"), -odds)


def test_hidden_exchange_and_cue_correction():
    x = np.ones((2, 3, 2))
    x[1, 0] = [4, 0]
    prior = location_odds(x, .05, mode="unknown")
    assert np.all(belief(prior) == .5)
    cue = np.array([False, True])
    np.testing.assert_allclose(belief(prior, cue), [.1, .9])
    before = belief(np.array([1.5, -1.5]))
    after = belief(np.array([1.5, -1.5]), cue)
    row = changes(before, after, cue)
    assert row["wrong_to_unknown"] == 2 and row["corrected"] == 0


def test_threshold_cost_and_rejections():
    p = np.array([.1, .2, .5, .8, .9])
    y = np.array([True, False, True, True, True])
    assert decide(p).tolist() == [0, -1, -1, -1, 1]
    r = score(p, y)
    assert r["0.2"]["wrong"] == 1 and r["0.2"]["loss"] == pytest.approx(.32)
    assert r["brier"] == pytest.approx(np.mean((p-y)**2))
    for bad in (-.1, .51, np.nan):
        with pytest.raises(ValueError):
            decide(p, bad)
    with pytest.raises(ValueError):
        location_odds(np.zeros((1, 4, 2)), .05, mode="motion")


def test_observation_does_not_reveal_assignment_order():
    z = np.zeros((100, 3, 2))
    z[:, :, 1] = 10
    x, labels, _ = observe(z, np.random.default_rng(12))
    assert labels.any() and not labels.all()
    np.testing.assert_array_equal(x[:, 2, 0] < 5, labels)
    assert (x[:, :2, 0] < 5).all()


def test_small_group_never_passes():
    row = dict(n=299, brier=0., ece=0., **{"0.2": {"answered": 299, "loss": 0.}})
    assert not qualifies({"all": {"fused": row}}, {})

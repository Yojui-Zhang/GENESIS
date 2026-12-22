import numpy as np
import pytest

from genesis_lite.world.active_view import revise, select


def test_select_flip_tie_and_threshold():
    # 測試翻轉、平手與未達門檻 (>0.10)
    early = np.array([[1.0, 0.2], [0.2, 1.0], [1.0, 1.0], [0.2, 0.1]])
    late = np.array([[1.0, 1.0], [1.0, 1.0], [1.0, 1.0], [0.2, 1.0]])
    got = select(early, late)
    assert np.array_equal(got, np.array([0, 1, -1, -1]))


def test_revise_delay_missing_unselected_and_immutability():
    prior = np.array([[10.0, 20.0], [10.0, 20.0], [10.0, 20.0], [10.0, 20.0]])
    orig = prior.copy()
    early = np.array([[1.0, 2.0], [1.0, 2.0], [1.0, 2.0], [1.0, 2.0]])
    late = np.array([[3.0, 2.0], [3.0, 2.0], [3.0, 2.0], [3.0, 2.0]])
    action = np.array([0, 1, -1, 0])
    reply = np.array([14.0, 24.0, 99.0, np.nan])

    # tick < 40 延遲不更新
    early_out = revise(prior, early, late, action, reply, tick=39)
    assert np.allclose(early_out, orig)
    assert early_out is not prior
    assert np.array_equal(prior, orig)

    # tick >= 40 融合選中目標，未選(-1)與缺失(nan)維持原值
    out = revise(prior, early, late, action, reply, tick=40)
    expected = np.array([[11.0, 20.0], [10.0, 22.0], [10.0, 20.0], [10.0, 20.0]])
    assert np.allclose(out, expected)
    assert np.array_equal(prior, orig)


@pytest.mark.parametrize("bad_action", [2, -2])
def test_revise_invalid_action_raises(bad_action):
    prior = np.ones((1, 2))
    var = np.ones((1, 2))
    with pytest.raises(ValueError):
        revise(prior, var, var, np.array([bad_action]), np.array([1.0]), tick=40)


@pytest.mark.parametrize("bad_val", [0.0, -0.5])
def test_non_positive_variance_raises(bad_val):
    good = np.ones((1, 2))
    bad = np.array([[bad_val, 1.0]])
    with pytest.raises(ValueError):
        select(bad, good)
    with pytest.raises(ValueError):
        select(good, bad)
    with pytest.raises(ValueError):
        revise(good, bad, good, np.array([0]), np.array([1.0]), tick=40)
    with pytest.raises(ValueError):
        revise(good, good, bad, np.array([0]), np.array([1.0]), tick=40)


def test_hidden_branch_does_not_change_prefix_or_unselected_prediction():
    from scripts.study_active_view import packet
    prior = np.zeros((2, 2))
    a = np.array([[.16, .0025], [.0025, .16]])
    b = a[:, ::-1]
    action = select(a, b)
    late = np.ones_like(prior)
    reply, received = packet(action, prior, late, "full", np.zeros(2))
    late[0, 1] = late[1, 0] = 123
    other, _ = packet(action, prior, late, "full", np.zeros(2))
    assert received == 2
    np.testing.assert_array_equal(reply, other)
    np.testing.assert_array_equal(revise(prior, a, b, action, None, 39), prior)
    for channel, expected in (("absent", 0), ("replay", 2), ("biased", 0)):
        reply, received = packet(action, prior, late, channel, np.ones(2))
        assert received == expected
        np.testing.assert_array_equal(revise(prior, a, b, action, reply, 40), prior)


def test_policy_uses_private_quality_and_rejects_invalid_table():
    a = np.array([[.16,.0025], [.16,.16]])
    b = np.array([[.0025,.16], [.16,.16]])
    table = [[0., 0.], [.15, .08]]
    assert select(a, b, table).tolist() == [0, -1]
    with pytest.raises(ValueError):
        select(a, b, [[1, np.nan], [0, 0]])

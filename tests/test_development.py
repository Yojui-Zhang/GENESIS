import numpy as np
import pytest

from genesis_lite.world.development import experience, infer_axis, predict
from scripts.study_development import history, replay, test_pairs as paired_inputs


def test_same_evidence_different_intervals_and_empty_clock():
    x = np.ones((3, 4), bool)
    y = x.copy()
    y[1] = False
    a = experience(x, y, 1)
    np.testing.assert_array_equal(a, experience(x, y, 8))
    assert a[0] == a[2] > a[1]
    for gap in (1, 8):
        np.testing.assert_array_equal(experience(x[:, :0], y[:, :0], gap), np.full(3, .9))


def test_private_replay_and_no_effect_of_labels():
    x, keys, _ = paired_inputs(2, 0)
    h = history(2, 0, 1, "fair")
    view = dict(reports=h[0], checks=h[1])
    before = replay(view, 1, x, keys)
    experience(*history(2, 0, 0, "selected"), 8)
    after = replay(dict(view, age=900), 8, x, keys)
    for a, b in zip(before, after):
        np.testing.assert_array_equal(a, b)


def test_transfer_uses_experience_and_tracks_source_order():
    a, rates = infer_axis([.6, .5, .95])
    assert a == 0
    np.testing.assert_allclose(rates, [.55, .95])
    assert infer_axis([.55, .95, .55])[0] == 1
    x = np.array([[False, True], [True, False]])
    p = predict(rates, x, [[0, 3], [3, 0]])
    assert p[0] == p[1] > .8
    assert predict(rates[::-1], x, [[0, 3], [3, 0]])[0] < .2


def test_equal_budget_and_invalid_inputs():
    for policy in ("selected", "fair"):
        assert all(z.shape == (3, 128) for z in history(3, 1, 1, policy))
    with pytest.raises(ValueError):
        predict([.6, .9], [[True, False]], [[3, 3]])
    with pytest.raises(ValueError):
        infer_axis([.9, np.nan, .8])
    with pytest.raises(ValueError):
        experience(np.ones((3,1)), np.ones((3,1)), 1)

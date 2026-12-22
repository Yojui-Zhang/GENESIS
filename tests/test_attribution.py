import numpy as np
import pytest

from genesis_lite.world.attribution import fit_rates, recall
from scripts.study_attribution import samples, score


def test_matched_content_and_controlled_substitution():
    x, vivid, y = samples(14, 101)
    r = fit_rates(x, y)
    np.testing.assert_array_equal(r[:, 0], np.repeat(r[0, 0], 3))
    np.testing.assert_array_equal(x[:, 1:4], vivid[:, :3])
    np.testing.assert_array_equal(x[y == 0, 1:], vivid[y == 0])
    assert np.any(x[y != 0, 4:] != vivid[y != 0, 3:])


def test_missing_is_not_negative_or_personal():
    r = np.array([[.9], [.1], [.1]])
    p = recall(r, [("A", [[-1]]*3)])
    row = score(p, np.arange(3))
    assert row["coverage"] == row["false_direct"] == 0
    assert row["accuracy"] == pytest.approx(1/3)
    assert row["loss"] == pytest.approx(.2)
    assert recall(r, [("A", [[0]])])[0, 0] < 1/3


def test_shared_roots_preserve_confidence():
    r = np.array([[.8], [.2], [.2]])
    record = [("A", [[1]])]
    p = recall(r, record)
    np.testing.assert_allclose(p, [[2/3, 1/6, 1/6]])
    np.testing.assert_array_equal(recall(r, record*3), p)
    assert recall(r, record+[("B", [[1]])])[0, 0] > .8
    with pytest.raises(ValueError, match="conflicting"):
        recall(r, record+[("A", [[0]])])


def test_confusion_and_defer_boundary():
    row = score(np.array([[.8,.1,.1],[.9,.05,.05],[.05,.05,.9]]), np.arange(3))
    assert row["false_direct"] == .5
    assert row["loss"] == pytest.approx(.4)
    assert row["confusion"] == [[0,0,0,1],[1,0,0,0],[0,0,1,0]]


@pytest.mark.parametrize("bad", [[], [("", [[1]])], [("a", [[2]])],
                                 [("a", [[1]]), ("b", [[1],[1]])]])
def test_malformed_recall(bad):
    with pytest.raises(ValueError):
        recall(np.full((3,1), .5), bad)

import numpy as np
import pytest

from genesis_lite.world.receipt_stream import limit_growth
from scripts.study_receipt_allocation import Allocation, improvement


@pytest.mark.parametrize("side", (0, 1))
def test_keep_largest_advantages_and_skip_unprofitable(side):
    key = np.full(4, side)
    gain = np.array([[.40, .15], [.22, .20], [.11, .08], [.37, .12]])
    limit_growth(key, gain[:, ::1 if side == 0 else -1], [0, 0], step=2)
    np.testing.assert_array_equal(key, [side, 1-side, -1, side])


def test_both_caps_and_no_compulsory_spend():
    key = np.zeros(8, int)
    limit_growth(key, np.tile([.3, .2], (8, 1)), [0, 0], step=2)
    assert [(key == j).sum() for j in (-1, 0, 1)] == [4, 2, 2]


def test_fixed_probes_and_matched_volume_after_reopening():
    probes = np.arange(0, 16, 2)
    a = np.tile([.4, .2], (128, 1))
    b = a / 10
    for shuffle in (None, np.tile(np.arange(127, -1, -1), (2, 1))):
        allocate = Allocation(True, shuffle)
        for t, flags in enumerate(([False, True], [True, True])):
            key = np.full(128, 1-t)
            key[probes] = np.arange(8) % 2
            allocate(t, key, probes, np.array(flags), a, b)
            np.testing.assert_array_equal(key[probes], np.arange(8) % 2)
            assert (key == 0).sum() == (4 if t == 0 else 28)


def test_savings_cannot_hide_other_side_loss():
    change = dict(cost=-.01, other_mse=0.)
    rows = [dict(groups={f"{s}_{b}": dict(delta=change.copy())
                         for s in range(2) for b in ("biased", "absent")})]
    assert improvement(rows)
    rows[0]["groups"]["1_absent"]["delta"]["other_mse"] = .001
    assert not improvement(rows)

import numpy as np
import pytest

from genesis_lite.futures import CLOCK, PATHS, forecast
from scripts.study_ambiguity import score


@pytest.mark.parametrize("change", [-4, 4])
def test_same_speed_distinct_heights(change):
    ticks = np.array(CLOCK)
    speed = change*np.clip(ticks-10, 0, 40)/60
    lo, hi = forecast([0], [change], speed[None], reversals=True)
    assert set(np.array(PATHS)[np.isfinite(lo[0])]) == {50, -54}
    for bounds in (lo, hi):
        assert bounds[0, PATHS.index(-54)]-bounds[0, PATHS.index(50)] == pytest.approx(
            change*(10**2-2*6**2)/7200)
    unknown = forecast([0], [0], speed[None], reversals=True)
    assert np.isnan(unknown).all()


def test_incidental_height_hit_does_not_identify_unknown_cause():
    lo = np.array([[1., np.nan], [np.nan, np.nan], [1., 3.]])
    result = score((lo, lo+1), np.array([1.5, 0., 2.5]), np.array([2, 0, 1]))
    assert result["hits"] == result["wrong_single"] == 1
    assert result["true_path_hits"] == 0
    assert result["ambiguous"] == result["abstain"] == result["misses"] == 1
    with pytest.raises(ValueError):
        score((lo, lo-1), np.zeros(3), np.zeros(3))

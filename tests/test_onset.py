import numpy as np
import pytest

from genesis_lite.mechanisms import (ONSET_NAMES, candidates, classify_onsets,
                                     onset_candidates)
from scripts.study_onset import ORDER, scores


def test_exact_onsets_keep_sign_and_time():
    t = np.arange(7)/12
    for tick in range(10, 21):
        for sign in (-1, 1):
            x = 3+2*t-5*t*t+sign*2*np.maximum(t-tick/60, 0.)**2
            keep = onset_candidates(t, x[None], 0.)
            np.testing.assert_array_equal(keep[:, :5], candidates(t, x[None], 0.)[0])
            exact, coarse = classify_onsets(keep)
            assert exact[0] == ONSET_NAMES.index(f"step{'+' if sign > 0 else '-'}@{tick}")
            assert coarse[0] == (4 if sign > 0 else 3)


def test_partial_is_not_full_and_empty_is_not_multiple():
    keep = np.zeros((4, len(ONSET_NAMES)), dtype=bool)
    keep[1, [3, 5]] = True
    keep[2, [3, 4]] = True
    keep[3, [1, 3]] = True
    full, coarse = classify_onsets(keep)
    assert full.tolist() == [-2, -1, -1, -1]
    assert coarse.tolist() == [-2, 3, -1, -1]
    with pytest.raises(ValueError):
        classify_onsets(keep[:, :5])


def test_external_singleton_is_always_wrong():
    keep = np.zeros((len(ORDER), len(ONSET_NAMES)), dtype=bool)
    keep[:, 3] = True
    keep[3, 5] = True
    result = scores(keep)
    assert result['original']['partial_only'] == 1
    assert result['original']['correct'] == 0
    for group in ('weak', 'pulse'):
        assert result[group]['wrong'] == 2
        assert result[group]['correct'] == 0

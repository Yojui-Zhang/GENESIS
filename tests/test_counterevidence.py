import numpy as np
import pytest

from genesis_lite.world.identity_belief import evidence_history
from scripts.study_counterevidence import evaluate, replay


def test_duplicate_does_not_vote_again():
    prior = np.zeros(2)
    first = np.array([True, False])
    reports = [("A", first), ("B", ~first)]
    record = dict(prior=prior, reports=reports + [("B", ~first)])
    p, a = replay(record)
    np.testing.assert_allclose(p, [[.9, .1], [.5, .5], [.5, .5]])
    assert a.tolist() == [[1, 0], [-1, -1], [-1, -1]]
    independent = evaluate(prior, (first, ~first, ~first), "ABC", ~first)
    assert independent["first_fix"] == dict(one=0, two=2, never=0)
    assert independent["step3"]["corrected"] == 2


def test_missing_source_and_prefix():
    first = np.array([True])
    reports = [("A", first), (None, ~first), ("A", ~first)]
    stream = evidence_history(np.zeros(1), reports)
    np.testing.assert_array_equal(next(stream), next(stream))
    with pytest.raises(ValueError, match="conflicting"):
        next(stream)


@pytest.mark.parametrize("root,cue", [("", [True]), (1, [True]), ("A", [1]), ("A", [True, False])])
def test_bad_evidence(root, cue):
    with pytest.raises(ValueError):
        next(evidence_history(np.zeros(1), [(root, cue)]))

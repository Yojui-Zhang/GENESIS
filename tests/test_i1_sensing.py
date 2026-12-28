import csv
import hashlib
from pathlib import Path

import numpy as np
import pytest

from research.i1_sensing.choice import Selector
from research.i1_sensing.report import summarize


def test_feedback_and_unselected_evidence():
    # Same variance inputs. Only the selected channel fails, then goes unobserved.
    a = np.array([[1., .8]])
    b = np.array([[1., 1.]])
    for arm in ("current", "recent", "total", "discount"):
        policy = Selector(arm)
        assert policy.choose(a, b).item() == 0
        policy.record(np.zeros(4, dtype=int), np.full(4, np.nan))
        assert policy.choose(a, b).item() == (0 if arm == "current" else 1)
        for _ in range(5):
            key = np.array([1])  # controlled right-only feedback, no left evidence
            policy.record(key, np.zeros(1))
        assert policy.received[0] == 0
        assert policy.choose(a, b).item() == (0 if arm in ("current", "discount") else 1)
        before = policy.paid.copy()
        with pytest.raises(ValueError):
            policy.record(np.array([1]), np.array([np.inf]))
        np.testing.assert_array_equal(policy.paid, before)


def test_frozen_choice_rejection():
    path = Path(__file__).resolve().parents[1] / "research/i1_sensing/result.csv"
    assert hashlib.sha256(path.read_bytes()).hexdigest() == "fd3509ac0d421d33e923580f611726d7489514653edec1a1df1fe3bb85b0b9da"
    with path.open() as f:
        rows = list(csv.DictReader(f))
    assert not summarize(rows)
    with pytest.raises(AssertionError):
        summarize(rows[:-1])
    with pytest.raises(AssertionError):
        summarize(rows + rows[:1])

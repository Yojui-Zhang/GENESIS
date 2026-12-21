import itertools

import pytest
import torch

from genesis_lite.world.repeated import corroborate
from scripts.study_sources import fixture, majority, predict


def test_vote_matches_independent_reference_for_all_partitions():
    values = torch.tensor(list(itertools.product((-1., 1.), repeat=4)))
    origins = torch.tensor(list(itertools.product(range(1, 5), repeat=4)))
    votes = values.repeat_interleave(len(origins), dim=0)
    roots = origins.repeat(len(values), 1)
    expected = []
    for row, ids in zip(votes.tolist(), roots.tolist(), strict=True):
        pairs = set(zip(ids, row))
        if len(pairs) != len(set(ids)):
            expected.append(0.)
        else:
            signs = [value for _, value in pairs]
            expected.append(1. if signs.count(1) >= 3 else -1. if signs.count(-1) >= 3 else 0.)
    result = corroborate(votes, roots)
    assert torch.equal(result, torch.tensor(expected))
    assert torch.equal(result, corroborate(votes.flip(1), roots.flip(1)+1000))
    assert torch.equal(majority(values), corroborate(values, torch.arange(1, 5).expand_as(values)))


def test_missing_and_invalid_evidence_isolated():
    values = torch.ones(4, 4)
    roots = torch.arange(1, 5).repeat(4, 1)
    values[0, 0] = float("nan")
    values[1, 0] = 0
    roots[2, 0] = -1
    assert corroborate(values, roots).tolist() == [0, 0, 0, 1]
    assert not corroborate(values, None).any()
    with pytest.raises(ValueError):
        corroborate(values, roots.float())


def test_no_snapshot_or_inference_for_unsupported_history():
    results = predict({"test": None}, [], None, None, torch.zeros(3))
    assert torch.equal(results["test"], torch.zeros(3))


def test_cues_are_paired_before_any_outcome_switch():
    x, prior, noise = fixture("shift", 32)
    assert prior.shape == (32, 3)
    assert noise.shape == (32, 4)
    assert x.shape == (32, 4, 5, 16)
    old, fresh = prior[:, :1]*noise, -prior[:, :1]*noise
    assert torch.equal(majority(old), -majority(fresh))

import numpy as np
import pytest
import torch

from scripts.study_budgets import (PRIMARY, SEEDS, SIZES, STEPS, TRANSFER, decide,
                                   paired_batches, run)
from scripts.study_scale import initialize, prepare, update


def test_same_branches_nested_trajectories():
    small, large = [paired_batches(4201, n) for n in SIZES]
    assert torch.equal(small % 5, large % 5)
    assert torch.equal(small, large % (5*SIZES[0]))
    assert large.max() < 5*SIZES[-1]
    rng = np.random.default_rng(1)
    tracks = rng.normal(size=(12, 7, 8))
    x, a, _ = prepare(tracks, dict(train=(1, 8), confirm=(2, 4)))
    y, b, _ = prepare(np.concatenate((tracks[:4], tracks[8:])), dict(train=(1, 4), confirm=(2, 4)))
    for u, v in zip(x, y):
        assert torch.equal(u[:len(v)], v)
    for key in ('confirm_known', 'confirm_early'):
        for u, v in zip(a[key][:3], b[key][:3]):
            np.testing.assert_array_equal(u, v)


def test_checkpoint_does_not_restart_adam():
    data = torch.ones(5, 7, 8), torch.ones(5, 1)
    batches = torch.arange(4).reshape(2, 2)
    a, opt_a, _ = initialize(1, 16)
    b, opt_b, _ = initialize(1, 16)
    update(a, opt_a, data, batches)
    update(b, opt_b, data, batches[:1])
    b.eval()
    update(b, opt_b, data, batches[1:])
    assert all(torch.equal(u, v) for u, v in zip(a.parameters(), b.parameters()))


def test_axes_and_candidate_are_independent():
    rows = []
    for s in SEEDS:
        for n in SIZES:
            for t in STEPS:
                m = {k: dict(mae=256/t, fixed=1., linear=1., coverage=.8, crossing=0.)
                     for k in PRIMARY+TRANSFER}
                rows.append(dict(seed=s, size=n, steps=t, metrics=m))
    result = decide(rows)
    assert result['stable'] == {'updates': True, 'data': False}
    assert result['candidate']
    rows[-1]['metrics']['confirm_early']['mae'] = 1.06
    assert not decide(rows)['stable']['updates']
    assert not decide(rows)['candidate']
    with pytest.raises(ValueError):
        decide(rows[:-1])
    with pytest.raises(ValueError):
        decide(rows + rows[:1])


def test_no_reuse(tmp_path):
    (tmp_path/'report.json').touch()
    with pytest.raises(ValueError):
        run(tmp_path)

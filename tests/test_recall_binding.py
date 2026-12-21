from dataclasses import replace

import pytest
import torch

from genesis_lite.world.recall_binding import Context, capture, verified_batch
from scripts.study_recall import episodes


def test_mixed_private_rows_are_isolated_and_snapshotted():
    h, q, _ = episodes(torch.Generator().manual_seed(617), 3, "ordinary")
    ctx = [Context(i+1, 1, 2, 5, 4, 5, 6) for i in range(3)]
    p, r = zip(*(capture(*row) for row in zip(ctx, h, q)))
    original = h.clone(), q.clone()
    h.zero_()
    q.zero_()
    indices, history, cue = verified_batch([p[0], p[2], p[2]], ctx, r)
    assert indices == [0, 2]
    assert torch.equal(history, original[0][indices])
    assert torch.equal(cue, original[1][indices])
    history.zero_()
    assert torch.equal(verified_batch(p, ctx, r)[1], original[0])
    with pytest.raises(ValueError):
        verified_batch(p, ctx, r[:-1])


def test_context_is_bound_even_if_values_are_identical():
    h, q, _ = episodes(torch.Generator().manual_seed(618), 1, "ordinary")
    a = Context(1, 1, 2, 5, 4, 5, 6)
    b = replace(a, branch=2)
    p, r = capture(a, h[0], q[0])
    other, s = capture(b, h[0], q[0])
    assert p.payload == other.payload and r != s
    assert verified_batch([other], [b], [r]) is None
    assert verified_batch([other], [a], [s]) is None
    assert verified_batch([replace(p, payload=bytearray(p.payload))], [a], [r]) is None
    assert verified_batch([replace(p, payload=p.payload[:-1])], [a], [r]) is None
    assert verified_batch([p], [a], [None]) is None


def test_capture_refuses_future_or_nonfinite():
    h, q, _ = episodes(torch.Generator().manual_seed(619), 1, "ordinary")
    context = Context(1, 1, 2, 5, 4, 5, 6)
    for key, val in (("available", 7), ("acquired", 6), ("entity", 0), ("branch", True)):
        with pytest.raises(ValueError):
            capture(replace(context, **{key: val}), h[0], q[0])
    q.fill_(float("nan"))
    with pytest.raises(ValueError):
        capture(context, h[0], q[0])

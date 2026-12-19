"""Exact sheet matching likelihood for sparse faces during offline training."""
from functools import lru_cache

import numpy as np
import torch


@lru_cache(maxsize=9)
def matchings(size: int) -> torch.Tensor:
    """Incidence matrix over all non-crossing partial matchings, including empty."""
    if not 2 <= size <= 8:
        raise ValueError("training face budget")

    def walk(lo, hi):
        if lo >= hi:
            yield ()
            return
        yield from walk(lo+1, hi)
        for j in range(lo+1, hi):
            for left in walk(lo+1, j):
                for right in walk(j+1, hi):
                    yield ((lo, j),)+left+right

    arcs = list(zip(*np.triu_indices(size, 1)))
    return torch.tensor([[int(pair in m) for m in walk(0, size)] for pair in arcs], dtype=torch.float32)


def face_batch(rows: np.ndarray, size: int) -> np.ndarray:
    """Pack rows by face and perimeter rank. Last channels are truth and eligibility."""
    if (not 2 <= size <= 96 or rows.ndim != 2 or not len(rows)
            or rows.shape[1] not in (29, 33) or not np.isfinite(rows).all()
            or np.any(rows[:, -4:] != np.floor(rows[:, -4:]))
            or np.any(rows[:, -4] < 0) or np.any(np.diff(rows[:, -4]) < 0)
            or not np.isin(rows[:, -5], (0, 1)).all()):
        raise ValueError("invalid matching metadata")
    if np.any((np.diff(rows[:, -4]) == 0) & (np.diff(rows[:, -3]) != 0)):
        raise ValueError("inconsistent face sizes")
    i, j = rows[:, -2:].astype(np.int64).T
    if np.any((i < 0) | (i >= j) | (j >= rows[:, -3]) | (rows[:, -3] > size)):
        raise ValueError("invalid matching ranks")
    face = np.r_[0, np.cumsum(np.diff(rows[:, -4]) != 0)]
    idx = i*(2*size-i-1)//2+j-i-1
    width = rows.shape[1]-5
    if len(np.unique(face*(size*size) + idx)) != len(idx):
        raise ValueError("duplicate arc")
    truth = rows[:, -5] == 1
    f, a, b = face[truth], i[truth], j[truth]
    ends = np.r_[f*size+a, f*size+b]
    if len(np.unique(ends)) != len(ends):
        raise ValueError("shared endpoint")
    for offset in range(1, size//2):
        same = f[:-offset] == f[offset:]
        def inside(t):
            return (a[:-offset] < t) & (t < b[:-offset])
        if np.any(same & (inside(a[offset:]) != inside(b[offset:]))):
            raise ValueError("crossing truth")
    batch = np.zeros((face[-1]+1, size*(size-1)//2, width+2), np.float32)
    batch[face, idx, :-1] = rows[:, :-4]
    batch[face, idx, -1] = 1
    return batch


def matching_nll(logits: torch.Tensor, batch: torch.Tensor, matrix: torch.Tensor) -> torch.Tensor:
    # Impossible pairs include padding and blocked arcs. All-open has score 0.
    scores = logits.masked_fill(batch[..., -1] == 0, -1.e6) @ matrix
    return torch.logsumexp(scores, 1) - (logits*batch[..., -2]).sum(1)


class _IntervalPartition(torch.autograd.Function):
    """Log partition of partial noncrossing matches. Save only arc marginals."""

    @staticmethod
    def forward(ctx, logits, eligible, size):
        if not 2 <= size <= 96 or logits.shape[1] != size*(size-1)//2:
            raise ValueError("invalid interval size")
        arc = torch.triu_indices(size, size, 1, device=logits.device)
        energy = logits.new_full((len(logits), size, size), -torch.inf)
        energy[:, arc[0], arc[1]] = logits.masked_fill(~eligible, -torch.inf)
        z = logits.new_zeros((len(logits), size+1, size+1))
        ranks = torch.arange(size, device=logits.device)

        def choices(span):
            # [i,end) starts with an open hit or a mate j. Each (i,j)
            # occurs once per span, including in the reverse scatter.
            i = ranks[:size-span+1, None]
            end = i + span
            j = i + ranks[None, 1:span]
            paired = energy[:, i, j] + z[:, i+1, j] + z[:, j+1, end]
            return i, end, j, torch.cat((z[:, i+1, end], paired), -1)

        for span in range(2, size+1):
            i, end, _, scores = choices(span)
            z[:, i, end] = torch.logsumexp(scores, -1, keepdim=True)

        # Reverse the recurrence without retaining cubic autograd intermediates.
        reach = torch.zeros_like(z)
        reach[:, 0, size] = 1
        marginal = torch.zeros_like(energy)
        for span in range(size, 1, -1):
            i, end, j, scores = choices(span)
            prob = reach[:, i, end] * (scores - z[:, i, end]).exp()
            reach[:, i+1, end] += prob[..., :1]
            reach[:, i+1, j] += prob[..., 1:]
            reach[:, j+1, end] += prob[..., 1:]
            marginal[:, i, j] += prob[..., 1:]
        ctx.save_for_backward(marginal[:, arc[0], arc[1]])
        return z[:, 0, size]

    @staticmethod
    def backward(ctx, grad):
        return grad[:, None] * ctx.saved_tensors[0], None, None


def interval_nll(logits, batch, size):
    log_z = _IntervalPartition.apply(logits, batch[..., -1].bool(), size)
    return log_z - (logits*batch[..., -2]).sum(1)

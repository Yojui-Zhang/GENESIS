"""Exact sheet matching likelihood for small faces during offline training."""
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
    i, j = rows[:, -2:].astype(np.int64).T
    if np.any((i < 0) | (i >= j) | (j >= rows[:, -3]) | (rows[:, -3] > size)):
        raise ValueError("invalid matching ranks")
    face = np.r_[0, np.cumsum(np.diff(rows[:, -4]) != 0)]
    idx = i*(2*size-i-1)//2+j-i-1
    batch = np.zeros((face[-1]+1, size*(size-1)//2, 26), np.float32)
    batch[face, idx, :25] = rows[:, :25]
    batch[face, idx, 25] = 1
    return batch


def matching_nll(logits: torch.Tensor, batch: torch.Tensor, matrix: torch.Tensor) -> torch.Tensor:
    # Impossible pairs include padding and blocked arcs. All-open has score 0.
    scores = logits.masked_fill(batch[..., 25] == 0, -1.e6) @ matrix
    return torch.logsumexp(scores, 1) - (logits*batch[..., 24]).sum(1)

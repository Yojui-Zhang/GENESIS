"""Offline source attribution. Columns describe traces, never world identity."""
import numpy as np


def _matrix(values, missing=False):
    x = np.asarray(values)
    allowed = (-1, 0, 1) if missing else (0, 1)
    if x.ndim != 2 or not all(x.shape) or not np.isin(x, allowed).all():
        raise ValueError("expected binary trace matrix")
    return x


def fit_rates(features, labels):
    x = _matrix(features)
    y = np.asarray(labels)
    if y.shape != (len(x),) or not np.array_equal(np.unique(y), [0, 1, 2]):
        raise ValueError("three labeled source groups required")
    return np.stack([(x[y == k].sum(axis=0)+1)/(np.sum(y == k)+2) for k in range(3)])


def recall(rates, records):
    """Each local root denotes one original trace per row across a batch.

    Unlinked copies must have distinct keys. Missing features contribute no
    likelihood. The records may share keys only for exact replays.
    """
    r = np.asarray(rates, float)
    if r.ndim != 2 or r.shape[0] != 3 or not np.all((r > 0) & (r < 1)):
        raise ValueError("invalid fitted probabilities")
    seen = {}
    logits = None
    for root, features in records:
        x = _matrix(features, missing=True)
        if not isinstance(root, str) or not root.strip() or x.shape[1] != r.shape[1]:
            raise ValueError("invalid trace")
        if logits is None:
            logits = np.zeros((len(x), 3))
        if len(x) != len(logits):
            raise ValueError("misaligned traces")
        if root in seen:
            if not np.array_equal(x, seen[root]):
                raise ValueError("conflicting replay")
            continue
        seen[root] = x.copy()
        logits += (x == 1) @ np.log(r).T + (x == 0) @ np.log1p(-r).T
    if logits is None:
        raise ValueError("missing trace batch")
    weights = np.exp(logits-logits.max(axis=1, keepdims=True))
    return weights/weights.sum(axis=1, keepdims=True)

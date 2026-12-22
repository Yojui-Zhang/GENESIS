"""Offline one-shot allocation of a private source-check budget."""
import numpy as np

from .attribution import recall


def _validate(p):
    if (p.ndim != 2 or p.shape[1] != 3 or not len(p) or not np.all(p >= 0)
            or not np.allclose(p.sum(axis=1), 1, rtol=0, atol=1e-12)):
        raise ValueError("expected normalized three-way probabilities")


def allocate(rates, traces, budget, order):
    """Inputs exclude source labels, verifier replies and manipulation flags."""
    if traces.ndim != 2 or traces.shape[1] != 6:
        raise ValueError("expected sensory and context triples")
    n = len(traces)
    if type(budget) is not int or not 0 < budget <= n or budget % 3:
        raise ValueError("budget must allow three equal blocks")
    order = np.asarray(order)
    if order.dtype.kind not in "iu" or not np.array_equal(np.sort(order), np.arange(n)):
        raise ValueError("invalid tie-break permutation")

    def read(cols):
        return recall(rates[:, cols], [("original", traces[:, cols])])

    prior = read(slice(None))
    conflict = np.abs(read(slice(3))-read(slice(3, 6))).sum(axis=1)/2

    def rank(key):
        return order[np.argsort(key[order], kind="stable")]

    low = rank(prior.max(axis=1))
    split = rank(-conflict)
    mixed = np.zeros(n, bool)
    for ranked in (order, split, low):
        mixed[ranked[~mixed[ranked]][:budget//3]] = True
    return prior, dict(random=order[:budget], uncertain=low[:budget],
                       conflict=split[:budget], mixed=np.flatnonzero(mixed))


def update(prior, selected, replies):
    """Only queried replies are accepted, aligned to selected indices. -1 means absent."""
    _validate(prior)
    ids, answers = np.asarray(selected), np.asarray(replies)
    if (ids.ndim != 1 or ids.dtype.kind not in "iu" or len(np.unique(ids)) != len(ids)
            or np.any(ids < 0) or np.any(ids >= len(prior))
            or answers.shape != ids.shape or answers.dtype.kind not in "iu"
            or not np.isin(answers, [-1, 0, 1, 2]).all()):
        raise ValueError("invalid queries or replies")
    result = prior.astype(float, copy=True)
    keep = answers != -1
    rows = ids[keep]
    likelihood = np.where(answers[keep, None] == np.arange(3), .95, .025)
    weights = result[rows]*likelihood
    result[rows] = weights/weights.sum(axis=1, keepdims=True)
    return result

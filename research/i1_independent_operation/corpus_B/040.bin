"""Offline private source estimates for symmetric binary reports."""
import numpy as np

from .identity_belief import belief


def estimate_history(reports, arrivals, *, delay, retention):
    """Rows are events, columns are stable sources. -1 means no arrival.

    arrivals[t] can only describe row t-delay. Delivery precedes decision t.
    Forgetting is measured in received checks, not elapsed world time.
    """
    x = np.asarray(reports)
    seen = np.asarray(arrivals)
    if x.ndim != 2 or not all(x.shape) or x.dtype.kind != "b":
        raise ValueError("expected nonempty binary source matrix")
    if type(delay) is not int or delay < 1 or not 0 < retention <= 1:
        raise ValueError("invalid feedback clock")
    if (seen.shape != (len(x),) or seen.dtype.kind not in "iu" or
            not np.isin(seen, [-1, 0, 1]).all() or np.any(seen[:delay] != -1)):
        raise ValueError("invalid arrival stream")
    counts = np.full(x.shape[1], 8.6)
    total = 10.
    rates = np.empty(x.shape)
    current = np.full(x.shape[1], .9)
    for t, result in enumerate(seen):
        if result != -1:
            counts = retention*counts + (x[t-delay] == result)
            total = retention*total + 1
            # P(agreement) = .05 + .90 * accuracy for a .95 independent check.
            current = np.clip((counts/total - .05)/.90, .5, .99)
        rates[t] = current
    return rates


def combine(reports, rates):
    """Equal-prior assignment, one vote per independent binary source."""
    x, r = np.asarray(reports), np.asarray(rates, float)
    if (x.ndim != 2 or not all(x.shape) or x.dtype.kind != "b" or x.shape != r.shape
            or not np.all((.5 <= r) & (r < 1))):
        raise ValueError("invalid source probabilities")
    return belief((np.where(x, 1., -1.) * np.log(r/(1-r))).sum(axis=1))

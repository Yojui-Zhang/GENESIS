"""Offline C13 private estimates for sources described by two binary attributes."""
import numpy as np

from .source_trust import combine, estimate_history


def experience(reports, checks, gap):
    """Aligned received examples, rows 00, 01, 10. One tick delivery delay."""
    x, y = np.asarray(reports), np.asarray(checks)
    if (x.ndim != 2 or x.shape[0] != 3 or y.shape != x.shape or
            x.dtype.kind != "b" or y.dtype.kind != "b" or gap not in (1, 8)):
        raise ValueError("expected three binary history rows and a supported gap")
    ticks = gap*np.arange(x.shape[1])
    size = int(ticks[-1]+2) if len(ticks) else gap+1
    result = []
    for row, verified in zip(x, y):
        trace = np.zeros((size, 1), bool)
        arrivals = np.full(size, -1, dtype=np.int8)
        trace[ticks, 0] = row
        arrivals[ticks+1] = verified
        result.append(estimate_history(trace, arrivals, delay=1, retention=1.)[-1, 0])
    return np.array(result)


def infer_axis(state):
    """Fit a one-attribute rule; return axis and reliability for values 0 and 1."""
    r = np.asarray(state, float)
    if r.shape != (3,) or not np.all((.5 <= r) & (r < 1)):
        raise ValueError("invalid private estimates")
    base, second, first = r
    if abs(first-base) >= abs(second-base):
        return 0, np.array([(base+second)/2, first])
    return 1, np.array([(base+first)/2, second])


def predict(pair_rates, reports, profiles):
    """Test pairs contain one 00 and one 11, in either order."""
    r, x, keys = np.asarray(pair_rates, float), np.asarray(reports), np.asarray(profiles)
    if (r.shape != (2,) or x.ndim != 2 or x.shape[1] != 2 or keys.shape != x.shape or
            keys.dtype.kind not in "iu" or not np.all(np.sort(keys, axis=1) == [0, 3])):
        raise ValueError("expected one 00 and one 11 per test case")
    return combine(x, r[keys//3]).round(12)

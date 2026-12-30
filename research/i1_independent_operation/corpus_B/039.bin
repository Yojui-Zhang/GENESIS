"""Offline inference on noisy synthetic measurements in SI units."""
import math

import numpy as np


def ballistic_map(times, horizon=1.):
    """Linear map from heights to [acceleration, future height], or no unique fit."""
    t = np.asarray(times, dtype=float)
    if (t.ndim != 1 or not np.isfinite(t).all() or not np.isfinite(horizon)
            or np.any(np.diff(t) <= 0) or np.any(t >= horizon)):
        raise ValueError('invalid observation clock')
    design = np.column_stack((np.ones_like(t), t, t*t/2))
    if len(t) < 3 or np.linalg.matrix_rank(design) < 3:
        return None
    return np.array([[0., 0., 1.], [1., horizon, horizon**2/2]]) @ np.linalg.pinv(design)


def radius95(predictions, truth):
    """Split calibration, per output. The last axis contains the two quantities."""
    if predictions.shape != truth.shape or truth.ndim != 2 or not np.isfinite([predictions, truth]).all():
        raise ValueError('bad calibration batch')
    rank = math.ceil(.95*(len(truth)+1))
    if rank > len(truth):
        raise ValueError('insufficient calibration')
    return np.partition(abs(predictions-truth), rank-1, axis=0)[rank-1]


def endpoint_bounds(stresses, residuals, tolerance):
    """Bounds on Y and H, in Pa, for monotonic tests unloaded to zero.

    Strain r=max(0,(s-Y)/H). Every upper bound gives Y >= s-H*r_hi;
    only a strictly positive lower bound gives Y <= s-H*r_lo.
    """
    s, r = np.asarray(stresses, dtype=float), np.asarray(residuals, dtype=float)
    if (s.ndim != 1 or s.shape != r.shape or not len(s) or not np.isfinite([s, r]).all()
            or not np.isfinite(tolerance) or tolerance < 0 or np.any(s <= 0)):
        raise ValueError('invalid endpoints')
    lo, hi = r-tolerance, r+tolerance
    if np.any(hi < 0):
        raise ValueError('negative residual')
    # Include Y >= 0. Eliminate Y by comparing every lower line to every upper.
    lower = [(0., 0.), *zip(s, hi)]
    upper = list(zip(s[lo > 0], lo[lo > 0]))
    hmin, hmax = 0., math.inf
    for a, b in lower:
        for c, d in upper:
            if b > d:
                hmin = max(hmin, (a-c)/(b-d))
            elif b < d:
                hmax = min(hmax, (a-c)/(b-d))
            elif a > c:
                raise ValueError('inconsistent endpoints')
    if hmax < hmin or hmax <= 0:
        raise ValueError('inconsistent endpoints')
    # Both envelopes are non-increasing on the feasible H interval.
    ymin = max(a-b*hmax if b else a for a, b in lower)
    ymax = min((a-b*hmin for a, b in upper), default=math.inf)
    return (ymin, ymax), (hmin, hmax)

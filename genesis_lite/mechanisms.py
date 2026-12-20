"""Offline bounded-noise hypothesis tests on vertical motion in SI units."""
from itertools import combinations

import numpy as np

from genesis_lite.uncertainty import ballistic_map

NAMES = ('none', 'impulse-', 'impulse+', 'step-', 'step+')


def effects(t):
    elapsed = np.maximum(t-.25, 0.)
    return np.stack([np.zeros_like(t), -.5*elapsed, .5*elapsed, -2*elapsed**2, 2*elapsed**2])


def design(t):
    return np.column_stack((np.ones_like(t), t, t**2/2))


def candidates(t, observed, bound):
    """Return a compatibility mask and a nominal LS forecast per retained hypothesis."""
    t, observed = np.asarray(t, float), np.asarray(observed, float)
    if (t.ndim != 1 or len(t) < 4 or t[0] < 0 or t[-1] > .5
            or observed.ndim != 2 or observed.shape[1] != len(t)
            or not np.isfinite(observed).all() or not np.isfinite(bound) or bound < 0):
        raise ValueError('bad measurement batch')
    op = ballistic_map(t)
    if op is None:
        raise ValueError('insufficient time rank')
    # Any four samples of a quadratic annihilate one signed contrast.
    # L1 normalization bounds its error by the per-reading error bound.
    matrix = design(t)
    subsets = list(combinations(range(len(t)), 4))
    contrasts = np.zeros((len(subsets), len(t)))
    for row, ids in zip(contrasts, subsets):
        normal = np.linalg.qr(matrix[list(ids)], mode='complete')[0][:, -1]
        row[list(ids)] = normal/np.linalg.norm(normal, 1)
    corrected = observed[:, None, :]-effects(t)
    keep = (np.abs(corrected @ contrasts.T) <= bound+1e-12).all(axis=2)
    forecast = corrected @ op[1]+effects(np.array([1.]))[:, 0]
    return keep, np.where(keep, forecast, np.nan)


def residual_features(t, observed):
    op = ballistic_map(t)
    if op is None or len(t) < 4 or not np.isfinite(observed).all():
        raise ValueError('invalid residual design')
    orthogonal = np.linalg.qr(design(t), mode='complete')[0][:, 3:]
    return observed @ op[1], observed @ orthogonal

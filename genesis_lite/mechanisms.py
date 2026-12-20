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


def _compatible(t, observed, bound, offsets):
    """Test the same quadratic nuisance model for every supplied effect."""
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
    offsets = offsets(t)
    if offsets.ndim != 2 or offsets.shape[1] != len(t) or not np.isfinite(offsets).all():
        raise ValueError('invalid action offsets')
    corrected = observed[:, None, :]-offsets
    keep = (np.abs(corrected @ contrasts.T) <= bound+1e-12).all(axis=2)
    return keep, corrected, op


def candidates(t, observed, bound):
    """Return a compatibility mask and a nominal LS forecast per retained hypothesis."""
    keep, corrected, op = _compatible(t, observed, bound, effects)
    forecast = corrected @ op[1]+effects(np.array([1.]))[:, 0]
    return keep, np.where(keep, forecast, np.nan)


def residual_features(t, observed):
    op = ballistic_map(t)
    if op is None or len(t) < 4 or not np.isfinite(observed).all():
        raise ValueError('invalid residual design')
    orthogonal = np.linalg.qr(design(t), mode='complete')[0][:, 3:]
    return observed @ op[1], observed @ orthogonal


# Maintain the five original columns so the fixed control uses the same arithmetic.
ONSET_TICKS = (15, *(k for k in range(10, 21) if k != 15))
ONSET_NAMES = NAMES[:3]+tuple(f'step{sign}@{tick}' for tick in ONSET_TICKS for sign in '-+')


def onset_offsets(clock):
    steps = [2*np.maximum(clock-tick/60, 0.)**2 for tick in ONSET_TICKS[1:]]
    return np.vstack([effects(clock), *(row for step in steps for row in (-step, step))])


def onset_candidates(t, observed, bound):
    """One column per ONSET_NAMES hypothesis. Multiple starts remain distinct."""
    return _compatible(t, observed, bound, onset_offsets)[0]


def classify_onsets(keep):
    """-2 means no compatible explanation, -1 unresolved, otherwise column ID.

    Coarse IDs follow NAMES, collapsing only the start of persistent changes.
    """
    if keep.dtype != bool or keep.ndim != 2 or keep.shape[1] != len(ONSET_NAMES):
        raise ValueError('bad onset mask')
    coarse = np.column_stack((keep[:, :3], keep[:, 3::2].any(1), keep[:, 4::2].any(1)))

    def classify(mask):
        n = mask.sum(1)
        return np.where(n == 1, mask.argmax(1), np.where(n == 0, -2, -1))

    return classify(keep), classify(coarse)


def onset_intervals(t, observed, bound):
    """Conditional T60 height intervals (m), one column per ONSET_NAMES entry.

    For compatible samples the LP dual expresses height as a linear combination
    of the readings. An optimal basic solution uses <=3 signed weights (three
    polynomial coefficients). Enumerate the triples and intersect their bounds.
    Incompatible hypotheses have NaN endpoints, never an interpolated gap.
    """
    keep, corrected, _ = _compatible(t, observed, bound, onset_offsets)
    matrix = design(np.asarray(t, float))
    triples = np.array(list(combinations(range(len(t)), 3)))
    weights = np.zeros((len(triples), len(t)))
    weights[np.arange(len(triples))[:, None], triples] = np.linalg.solve(
        matrix[triples].transpose(0, 2, 1), np.array([1., 1., .5])[:, None])[..., 0]
    radius = bound*np.abs(weights).sum(axis=1)
    projected = corrected[keep] @ weights.T
    offset = onset_offsets(np.array([1.]))[np.nonzero(keep)[1], 0]
    lo = (projected-radius).max(axis=1)+offset
    hi = (projected+radius).min(axis=1)+offset
    if not np.isfinite([lo, hi]).all() or np.any(lo > hi+1e-9):
        raise ArithmeticError('inconsistent height bounds')
    lower = np.full(keep.shape, np.nan)
    upper = np.full_like(lower, np.nan)
    lower[keep], upper[keep] = np.minimum(lo, hi), np.maximum(lo, hi)
    return lower, upper


def feasible_point(lower, upper, target=None):
    """Nearest point in each union, lower tie break; empty rows return NaN.

    Without a target minimize worst absolute error among feasible point
    estimates. The worst loss equals half the hull width plus distance
    to the hull center. A point here does not resolve ambiguous mechanisms.
    """
    lo, hi = np.asarray(lower, float), np.asarray(upper, float)
    if (lo.ndim != 2 or lo.shape != hi.shape or not lo.shape[1]
            or np.isinf(lo).any() or np.isinf(hi).any() or np.any(lo > hi)
            or not np.array_equal(np.isnan(lo), np.isnan(hi))):
        raise ValueError('invalid interval union')
    valid = np.isfinite(lo)
    active = valid.any(axis=1)
    if target is None:
        left = np.where(valid, lo, np.inf).min(axis=1)
        right = np.where(valid, hi, -np.inf).max(axis=1)
        target = np.zeros(len(lo))
        target[active] = left[active]/2 + right[active]/2
    target = np.asarray(target, float)
    if target.shape != (len(lo),) or not np.isfinite(target).all():
        raise ValueError('invalid point estimates')
    points = np.maximum(lo, np.minimum(hi, target[:, None]))
    distance = np.where(valid, abs(points-target[:, None]), np.inf)
    nearest = valid & (distance == distance.min(axis=1, keepdims=True))
    return np.where(active, np.where(nearest, points, np.inf).min(axis=1), np.nan)

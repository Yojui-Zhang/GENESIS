"""Gravity60 offline study. Fixed kinematics, learned acceleration readout."""
import numpy as np


def decompose(times, heights):
    """Split off the affine trajectory, keeping its one-second extrapolation."""
    t, z = np.asarray(times, float), np.asarray(heights, float)
    if (t.ndim != 1 or len(t) < 3 or z.ndim != 2 or z.shape[1] != len(t)
            or not np.isfinite(z).all() or not np.isfinite(t).all()
            or t[0] < 0 or t[-1] > .5 or np.any(np.diff(t) <= 0)):
        raise ValueError('invalid or insufficient observations')
    design = np.column_stack((np.ones_like(t), t))
    q, r = np.linalg.qr(design, mode='complete')
    trend = q[:, :2] @ np.linalg.solve(r[:2].T, np.ones(2))
    return z @ q[:, 2:], z @ trend, .5 - (t*t/2) @ trend


def fit_effect(times, heights, labels):
    x, b, c = decompose(times, heights)
    if labels.shape != (len(x), 2) or not np.isfinite(labels).all():
        raise ValueError('invalid supervision')
    g, future = labels.T
    targets = np.column_stack((g, (future-b)/c, (np.roll(future, 1)-b)/c))
    w, _, rank, _ = np.linalg.lstsq(x, targets, rcond=None)
    if rank != x.shape[1]:
        raise ValueError('unidentifiable design')
    gradients = 2*np.linalg.norm(x.T @ targets[:, :2], axis=0)/len(x)
    return {'separate': w[:, :2], 'local': w[:, :2].mean(1),
            'stop': w[:, 0], 'mismatch': w[:, [0, 2]].mean(1)}, gradients


def predict_effect(times, heights, weights):
    x, b, c = decompose(times, heights)
    a = x @ weights
    if a.ndim == 1:
        return np.column_stack((a, b+c*a))
    return np.column_stack((a[:, 0], b+c*a[:, 1]))


def step_candidates(forecast, delta=None):
    """Known binary intervention family. Columns correspond to possible branches."""
    values = np.asarray(forecast, float)
    if values.ndim != 1 or not np.isfinite(values).all() or delta not in (None, -4, 4):
        raise ValueError('unsupported intervention')
    steps = np.array([-4., 4.] if delta is None else [delta])
    return values[:, None]+.5*.5**2*steps

"""Offline inverse baselines. Only noiseless SI observations, no fixture state."""
import numpy as np


def gravity(times, heights):
    t = np.asarray(times, dtype=float)
    z = np.asarray(heights, dtype=float)
    if t.shape != z.shape or not np.isfinite([t, z]).all() or not np.all(np.diff(t) > 0):
        raise ValueError('invalid samples')
    design = np.column_stack((np.ones_like(t), t, t*t/2))
    params, _, rank, _ = np.linalg.lstsq(design, z, rcond=None)
    if rank < 3:
        return None
    if not np.allclose(design @ params, z, atol=1e-10, rtol=0):
        raise ValueError('constant acceleration inconsistent')
    return params


def endpoint(peak, residual):
    # A family of solutions, not a posterior or an estimate of Young's modulus.
    if not np.isfinite([peak, residual]).all() or peak <= 0 or residual < 0:
        raise ValueError('invalid endpoint')
    if residual == 0:
        return []
    return [(peak*f, peak*(1-f)/residual) for f in (.5, .75, .9)]


def material(stress, length):
    s, x = np.asarray(stress), np.asarray(length)
    if (s.ndim != 1 or len(s) < 3 or s.shape != x.shape or not np.isfinite([s, x]).all()
            or s[0] != 0 or s[-1] != 0 or np.any(x <= 0)):
        raise ValueError('expected one complete tensile cycle')
    peak = int(np.argmax(s))
    if s[peak] <= 0 or np.any(np.diff(s[:peak+1]) <= 0) or np.any(np.diff(s[peak:]) >= 0):
        raise ValueError('invalid loading path')
    strain = x/x[0]-1
    compliance = np.polyfit(s[peak:], strain[peak:], 1)[0]
    if compliance <= 0:
        raise ValueError('invalid unloading slope')
    plastic = strain-s*compliance
    used = np.flatnonzero(plastic[:peak+1] > 1e-11)
    if len(used) < 2:
        return None
    hardening, onset = np.polyfit(plastic[used], s[used], 1)
    if min(hardening, onset) <= 0:
        raise ValueError('invalid coefficients')
    predicted = np.maximum(0, np.maximum.accumulate(s)-onset)/hardening
    if not np.allclose(plastic, predicted, atol=1e-10, rtol=0):
        raise ValueError('inconsistent mechanism')
    return np.array([1/compliance, onset, hardening])

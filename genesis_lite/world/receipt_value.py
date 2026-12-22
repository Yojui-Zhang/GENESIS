"""Offline velocity correction value from private receipts; missing checks count as zero."""
import numpy as np


def _arr(x):
    try:
        return np.asarray(x, dtype=float)
    except (TypeError, ValueError) as exc:
        raise ValueError("invalid array") from exc


def values(a, b, d):
    a, b, d = _arr(a), _arr(b), _arr(d)
    if a.ndim != 2 or a.shape[1] != 2 or b.shape != a.shape:
        raise ValueError("a and b must have shape (N, 2)")
    if d.ndim != 3 or d.shape[:2] != a.shape or d.shape[2] < 1:
        raise ValueError("d must have shape (N, 2, H) with H >= 1")
    if not (np.all(np.isfinite(a)) and np.all(a > 0) and np.all(np.isfinite(b)) and np.all(b > 0)):
        raise ValueError("a and b must be positive and finite")
    if np.any(np.isinf(d)):
        raise ValueError("d must not contain infinities")
    k = a / (a + b)
    finite = np.isfinite(d)
    frac = np.mean(finite, axis=2)
    dz = np.where(finite, d, 0.0)
    analytic = a * k
    ab = np.where(a <= 0.2 ** 2, 0.05 ** 2, 0.40 ** 2)
    bb = np.where(b <= 0.2 ** 2, 0.05 ** 2, 0.40 ** 2)
    return {
        "empirical": np.mean((k[:, :, None] * dz) ** 2, axis=2),
        "analytic": analytic,
        "availability": analytic * frac,
        "binned": (ab * ab / (ab + bb)) * frac,
    }


def choose(value):
    v = _arr(value)
    if v.ndim != 2 or v.shape[1] != 2 or not np.all(np.isfinite(v)) or np.any(v < 0):
        raise ValueError("value must be finite nonnegative (N, 2)")
    mx = np.max(v, axis=1)
    idx = np.argmax(v, axis=1)
    return np.where((mx > 0.10) & (v[:, 0] != v[:, 1]), idx, -1)

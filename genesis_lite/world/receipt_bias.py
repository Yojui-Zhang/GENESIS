"""One-batch signed bias estimates from selected readings only (offline)."""
import numpy as np


def threshold(value):
    return np.where(np.abs(value) > .22, value, 0.)


def estimate(early, key, reply, reference=None):
    """Return disagreement and optional (channel, reading time) correction for next batch."""
    x = np.asarray(early, float)
    j = np.asarray(key)
    y = np.asarray(reply, float)
    if (x.ndim != 2 or x.shape[1] != 2 or j.shape != (len(x),) or j.dtype.kind not in "iu"
            or y.shape != j.shape or not np.isin(j, [0, 1]).all()
            or not np.isfinite(x).all() or not np.isfinite(y).all()
            or not all(np.any(j == side) for side in (0, 1))):
        raise ValueError("expected complete paired receipts for both channels")
    diff = y - x[np.arange(len(j)), j]
    d = np.array([diff[j == side].mean() for side in (0, 1)])
    if reference is None:
        return d, None
    ref = np.asarray(reference, float)
    if ref.shape != y.shape or np.isinf(ref).any():
        raise ValueError("invalid calibration readings")
    late = np.empty(2)
    for side in (0, 1):
        picked = (j == side) & np.isfinite(ref)
        if not picked.any():
            raise ValueError("missing channel calibration")
        late[side] = (y[picked] - ref[picked]).mean()
    return d, threshold(np.column_stack((late-d, late)))

"""Private one-shot sensor choice and delayed velocity fusion (offline)."""
import numpy as np

COST = .10


def _variances(early, late):
    a, b = np.asarray(early, float), np.asarray(late, float)
    if (a.ndim != 2 or a.shape[1] != 2 or b.shape != a.shape or
            not all(np.all(np.isfinite(v) & (v > 0)) for v in (a, b))):
        raise ValueError("expected two positive finite variance pairs")
    return a, b


def select(early, late, table=None):
    a, b = _variances(early, late)
    if table is None:
        gain = a*(a/(a+b))
    else:
        t = np.asarray(table, float)
        if t.shape != (2, 2) or not np.isfinite(t).all():
            raise ValueError("invalid gain table")
        gain = t[(a > .2**2).astype(int), (b > .2**2).astype(int)]
    left, right = gain.T
    return np.where((gain.max(axis=1) > COST) & (left != right), gain.argmax(axis=1), -1)


def revise(prior, early, late, action, reply, tick):
    a, b = _variances(early, late)
    v = np.array(prior, dtype=float, copy=True)
    key = np.asarray(action)
    if (v.shape != a.shape or not np.isfinite(v).all() or key.shape != (len(v),)
            or key.dtype.kind not in "iu" or not np.isin(key, [-1, 0, 1]).all()
            or type(tick) is not int or tick < 15):
        raise ValueError("invalid forecast or action")
    if tick < 40:
        return v
    z = np.asarray(reply, float)
    if z.shape != key.shape or np.isinf(z).any():
        raise ValueError("invalid sensor packet")
    i = np.flatnonzero((key >= 0) & np.isfinite(z))
    j = key[i]
    v[i, j] += a[i, j]/(a[i, j]+b[i, j])*(z[i]-v[i, j])
    return v

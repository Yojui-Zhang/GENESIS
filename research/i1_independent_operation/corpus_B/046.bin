"""Offline C15 single-batch inquiry values. Actions: skip -1, agree 0, disagree 1."""
import numpy as np


def _probabilities(values):
    x = np.asarray(values, float)
    if not np.all((0 <= x) & (x <= 1)):
        raise ValueError("invalid predicted risk")
    return x


def fit_value(risk, gain):
    """Fit only observed rewards under uniform randomized group assignment."""
    x, y = _probabilities(risk), np.asarray(gain, float)
    if x.ndim != 1 or y.shape != x.shape or not np.all(np.abs(y) <= 1):
        raise ValueError("invalid inquiry outcomes")
    coeff, _, rank, _ = np.linalg.lstsq(np.column_stack((np.ones_like(x), x)), y, rcond=None)
    if rank != 2:
        raise ValueError("cannot identify slope")
    return coeff


def choose(risks, coeff, price):
    x, w = _probabilities(risks), np.asarray(coeff, float)
    if (x.ndim != 2 or x.shape[1] != 2 or w.shape != (2,) or
            not np.isfinite(w).all() or not np.isfinite(price) or price < 0):
        raise ValueError("invalid inquiry options")
    gain = w[0] + w[1]*x
    return np.where(gain.max(axis=1) > price, gain.argmax(axis=1), -1)


def shortlist(conflict, priority, size=16):
    """Rank each visible group without access to outcomes or verifier replies."""
    g, key = np.asarray(conflict), np.asarray(priority)
    if (g.ndim != 2 or g.dtype.kind != "b" or key.shape != g.shape or
            not np.isfinite(key).all() or type(size) is not int or size < 1):
        raise ValueError("invalid query batch")
    masks = []
    for eligible in (~g, g, np.ones_like(g)):
        if np.any(eligible.sum(axis=1) < size):
            raise ValueError("insufficient group size")
        order = np.argsort(np.where(eligible, key, np.inf), axis=1, kind="stable")
        mask = np.zeros_like(g)
        np.put_along_axis(mask, order[:, :size], True, axis=1)
        masks.append(mask)
    return np.stack(masks, axis=1)

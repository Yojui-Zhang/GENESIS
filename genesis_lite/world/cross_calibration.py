"""R4y offline cross-check of bias attribution from a single batch of receipts.

A source ID is the original lineage *reported to the observer*, not a promise
of physical independence. Hidden shared bias is not observable in general.
"""
from typing import NamedTuple

import numpy as np

from genesis_lite.world.receipt_bias import threshold


class CrossEstimate(NamedTuple):
    disagreement: np.ndarray   # per side: mean(raw late - selected raw early)
    correction: np.ndarray     # per side: (early, late), for the NEXT batch
    supported: np.ndarray      # conditional agreement; not ground truth
    reason: tuple[str, str]    # apply, supported_zero, conflict, unknown, single_source


def estimate_cross(early, key, reply, reference, source):
    """Compare two visible reference roots; defer on missing/duplicate roots or disagreement.

    Fixed budget: 64 replies and 16 purchased reference readings per side.
    Source IDs are nonnegative integers; -1 means no ID. NaN reference / -1
    ID denotes no purchased reading, distinct from a reading with unknown ID.
    The function takes no scoring truth, scenario, latent ancestry, or prior
    correction. Deferral yields exactly zero correction, never stale memory.
    """
    x, k = np.asarray(early, dtype=float), np.asarray(key)
    y, ref = np.asarray(reply, dtype=float), np.asarray(reference, dtype=float)
    src = np.asarray(source)
    if (k.shape != (128,) or k.dtype.kind not in "iu" or not np.isin(k, [0, 1]).all()
            or x.shape != (128, 2) or y.shape != k.shape or ref.shape != k.shape
            or src.shape != k.shape or src.dtype.kind not in "iu"):
        raise ValueError("expected 128 paired readings with integer sides and visible source IDs")
    selected = x[np.arange(len(k)), k]
    audited = ~np.isnan(ref)
    if (not np.isfinite(selected).all() or not np.isfinite(y).all() or np.isinf(ref).any()
            or (src < -1).any() or (src[~audited] != -1).any()):
        raise ValueError("invalid selected receipt, reference, or visible source ID")

    d = np.empty(2, dtype=float)
    correction = np.zeros((2, 2), dtype=float)
    supported = np.zeros(2, dtype=bool)
    reasons = []
    for side in (0, 1):
        picked = k == side
        observed = picked & audited
        if picked.sum() != 64 or observed.sum() != 16:
            raise ValueError("expected 64 replies and 16 purchased references per side")
        d[side] = (y[picked] - selected[picked]).mean()
        if not np.isfinite(d[side]):
            raise ValueError("nonfinite receipt disagreement")

        labels = src[observed]
        known, counts = np.unique(labels[labels >= 0], return_counts=True)
        if len(known) > 2:
            raise ValueError("expected at most two visible original roots per side")
        if (labels == -1).any():
            reasons.append("unknown")
            continue
        if len(known) < 2:
            reasons.append("single_source")
            continue
        if not np.all(counts == 8):
            raise ValueError("two visible roots require eight reference readings each")

        residual = y[observed] - ref[observed]
        late = np.array([residual[labels == root].mean() for root in known])
        estimates = np.column_stack((late - d[side], late))
        if not np.isfinite(estimates).all():
            raise ValueError("nonfinite source bias estimate")
        signs = np.sign(threshold(estimates))
        if not np.array_equal(signs[0], signs[1]) or abs(late[0] - late[1]) > .22:
            reasons.append("conflict")
            continue

        pooled = residual.mean()
        pair = np.asarray((pooled - d[side], pooled))
        if not np.isfinite(pair).all():
            raise ValueError("nonfinite pooled bias estimate")
        correction[side] = threshold(pair)
        supported[side] = True
        reasons.append("apply" if np.any(correction[side]) else "supported_zero")
    return CrossEstimate(d, correction, supported, tuple(reasons))

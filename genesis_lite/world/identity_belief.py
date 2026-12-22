"""Offline two-track belief. No entity identifiers, private state or world writes."""
import numpy as np


def location_odds(observed, sigma, *, mode):
    """Log odds that detection 0 continues track 0, under equal prior assignment.

    Rows contain two ordered tracks at ticks 0 and 30 then anonymous detections
    at 60. Same acceleration cancels in the difference. Independent position
    errors yield residual variance 2*(1+4+1)*sigma² for linear extrapolation.
    """
    x = np.asarray(observed, dtype=float)
    if x.ndim != 3 or x.shape[1:] != (3, 2) or not np.isfinite(x).all():
        raise ValueError("expected three finite pairs")
    if not np.isfinite(sigma) or sigma <= 0:
        raise ValueError("invalid sensor noise")
    if mode == "unknown":
        return np.zeros(len(x))
    d0, d30, d60 = (x[:, :, 0]-x[:, :, 1]).T
    if mode == "motion":
        expected = 2*d30-d0
    elif mode == "last":
        # Same score scale for this deliberately stale comparison.
        expected = d30
    else:
        raise ValueError("unknown motion assumption")
    return 2*expected*d60/(12*sigma**2)


def belief(log_odds, cue=None, *, reliability=.9):
    """Apply a later, conditionally independent binary cue in log space."""
    odds = np.asarray(log_odds, float)
    if not np.isfinite(odds).all():
        raise ValueError("invalid odds")
    if cue is not None:
        cue = np.asarray(cue)
        if cue.shape != odds.shape or cue.dtype.kind != "b" or not .5 <= reliability < 1:
            raise ValueError("invalid cue")
        odds = odds + np.where(cue, 1., -1.)*np.log(reliability/(1-reliability))
    return np.exp(-np.logaddexp(0., -odds))


def decide(probability, defer=.2):
    """-1 is unknown; only decide if cheaper than deferring under unit error cost."""
    p = np.asarray(probability, float)
    if not 0 <= defer <= .5 or not np.all((0 <= p) & (p <= 1)):
        raise ValueError("invalid probability or cost")
    return np.where(p > 1-defer, 1, np.where(p < defer, 0, -1))


def evidence_history(log_odds, reports):
    """Offline batch of tracks sharing one visible provenance pattern.

    Yield after each report. A missing root supplies no additional evidence.
    Roots are local to this history and never resolved through a global ID.
    """
    odds = np.asarray(log_odds, float)
    seen = {}
    for root, cue in reports:
        cue = np.asarray(cue)
        if cue.dtype.kind != "b" or cue.shape != odds.shape:
            raise ValueError("invalid report")
        if root is not None:
            if not isinstance(root, str) or not root.strip():
                raise ValueError("invalid evidence root")
            if root in seen:
                if not np.array_equal(cue, seen[root]):
                    raise ValueError("conflicting copy")
            else:
                seen[root] = cue.copy()
                odds = odds + np.where(cue, 1., -1.)*np.log(.9/(1-.9))
        yield belief(odds)

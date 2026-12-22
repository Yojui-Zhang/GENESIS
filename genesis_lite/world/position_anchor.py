"""Frozen offline R4z reader, one side and one batch. No simulation or scoring state.

Call only with 64 selected raw E/L pairs and the two booked events, in booking
order. The returned correction belongs to the *next* batch. A position anchor
is a full paid noisy Reading; a matched anchor is only an A/B scalar. Neither
an ID match nor agreement is evidence about hidden acquisition independence.
"""
from dataclasses import dataclass
from numbers import Integral, Real
from typing import NamedTuple
import math

import numpy as np

from genesis_lite.sensor_binding import Reading, validate

VERSION = "r4z-anchor-v1"
ZERO = (0., 0.)


@dataclass(frozen=True)
class Booking:
    index: int                    # local index into this side's 64 E/L pairs
    entity: str
    event: str
    source: str                   # observable instrument or ordinary A/B label
    version: str = VERSION


@dataclass(frozen=True)
class AnchorReceipt:
    entity: str
    event: str
    source: str
    arrived: int                  # acquisition ticks are on the position Reading
    value: object                 # position Reading, finite ordinary scalar, or None
    version: str = VERSION


class AnchorEstimate(NamedTuple):
    disagreement: float | None    # D (None before lawful arrival or invalid E/L)
    q: float | None               # None on missing/invalid/late pair
    correction: tuple[float, float]  # subtract from (early, late) on t+1 only
    reason: str


def _integer(x):
    return isinstance(x, Integral) and not isinstance(x, (bool, np.bool_))


def _ids(x):
    return (x.entity, x.event, x.source)


def _valid_ids(x):
    return all(isinstance(n, str) and n.strip() for n in _ids(x))


def _pair_status(bookings, receipts, kind):
    """Check all visible booking, clock and identity metadata before consuming any values."""
    for pair in (bookings, receipts):
        if pair is None: return "missing"
        if not isinstance(pair, (tuple, list)): return "invalid"
        if len(pair) < 2: return "missing"
        if len(pair) != 2: return "invalid"
    if any(v is None for v in (*bookings, *receipts)): return "missing"
    if any(not isinstance(b, Booking) or not _integer(b.index) or not 0 <= b.index < 64 or not _valid_ids(b)
           for b in bookings): return "invalid"
    if any(not isinstance(r, AnchorReceipt) or not _valid_ids(r) or not _integer(r.arrived)
           for r in receipts): return "invalid"
    if any(r.arrived != 40 for r in receipts): return "late"
    if (bookings[0].index == bookings[1].index
            or len({(b.entity, b.event) for b in bookings}) != 2
            or len({(r.entity, r.event) for r in receipts}) != 2
            or (kind == "reference" and bookings[0].source == bookings[1].source)):
        return "duplicate"
    if any(b.version != VERSION or r.version != VERSION or _ids(b) != _ids(r)
           for b,r in zip(bookings,receipts)):
        return "mismatch"
    if any(r.value is None for r in receipts): return "missing"
    if kind == "position":
        if not all(isinstance(r.value, Reading) for r in receipts): return "invalid"
        # Never interpret values whose acquisition does not match the booked event.
        if any(_ids(r.value) != _ids(b) for b,r in zip(bookings,receipts)): return "mismatch"
    return None


def _anchor_value(r, kind):
    if kind == "reference":
        if not isinstance(r.value, Real) or isinstance(r.value, (bool, np.bool_)):
            raise ValueError("expected ordinary scalar")
        result = float(r.value)
    else:
        # Existing protocol validates all seven entries: exact ticks/units/bound,
        # internal-evaluation use, schema, frame, clock, complete finite scalars.
        validate(r.value, "position")
        z = r.value.values
        result = (-3*z[0]+4*z[3]-z[6]) / (2*(15/60))
    if not math.isfinite(result): raise ValueError("nonfinite selected anchor")
    return result


def estimate_anchor(early, late, bookings, receipts, *, kind="position", now_tick=40):
    """Score only this side's visible packets. Missing evidence always clears correction."""
    if kind not in ("position", "reference"):
        raise ValueError("unknown anchor mode")
    if not _integer(now_tick) or now_tick != 40:
        return AnchorEstimate(None, None, ZERO, "late")
    x,y = np.asarray(early), np.asarray(late)
    if any(z.ndim == 1 and len(z)<64 for z in (x,y)):
        return AnchorEstimate(None, None, ZERO, "missing")
    if any(z.shape != (64,) or z.dtype.kind not in "iuf" or not np.isfinite(z).all() for z in (x,y)):
        return AnchorEstimate(None, None, ZERO, "invalid")
    x,y = x.astype(np.float64,copy=False), y.astype(np.float64,copy=False)
    with np.errstate(invalid="ignore", over="ignore"):
        d = float((y-x).mean())
    if not math.isfinite(d): return AnchorEstimate(None, None, ZERO, "invalid")
    status = _pair_status(bookings, receipts, kind)
    if status is not None: return AnchorEstimate(d, None, ZERO, status)
    try:
        anchors = [_anchor_value(r, kind) for r in receipts]
        # Pair within each purchased event; never subtract two unrelated trajectories.
        with np.errstate(invalid="ignore", over="ignore"):
            q = float(np.mean([.5*(x[b.index]+y[b.index])-v for b,v in zip(bookings,anchors)]))
        if not math.isfinite(q): raise ValueError("nonfinite residual")
    except (TypeError, ValueError, OverflowError):
        return AnchorEstimate(d, None, ZERO, "invalid")
    if abs(d) <= .22: return AnchorEstimate(d, q, ZERO, "supported_zero")
    if d < -.22: return AnchorEstimate(d, q, ZERO, "out_of_scope")
    if q > .16: return AnchorEstimate(d, q, (0.,d), "apply_late")
    if q < -.16: return AnchorEstimate(d, q, (-d,0.), "apply_early")
    return AnchorEstimate(d, q, ZERO, "ambiguous")

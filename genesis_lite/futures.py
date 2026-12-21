"""Offline conditional T60 intervals, for verified clocks and bounded sensors."""
import numpy as np

from genesis_lite.mechanisms import ONSET_NAMES
from genesis_lite.velocity import EXTRA, compatible

CLOCK = EXTRA[:3]+(30, 40, 50, 58)
STOPS = tuple(range(31, 61))  # 60 means continued through the forecast horizon
PATHS = STOPS + tuple(-t for t in STOPS[:-1])  # negative ticks denote reversals
POSITION_ERROR = .01
SPEED_ERROR = .005


def identify(position, speed):
    """Infer signed acceleration from the T30 prefix only, with zero for abstention."""
    keep = compatible(position, speed, POSITION_ERROR, SPEED_ERROR, lag=0, ticks=CLOCK[:4])
    change = np.zeros(len(ONSET_NAMES))
    change[ONSET_NAMES.index('step-@10')] = -4
    change[ONSET_NAMES.index('step+@10')] = 4
    return np.where(keep.sum(1) == 1, change[keep.argmax(1)], 0.)


def forecast(z30, change, speed, *, ticks=None, reversals=False):
    """Columns follow STOPS or PATHS with reversals enabled. NaN means incompatible or unrecognized prefix."""
    z30, change, speed = (np.asarray(a, float) for a in (z30, change, speed))
    if (speed.ndim != 2 or not 4 <= speed.shape[1] <= len(CLOCK)
            or z30.shape != (len(speed),) or change.shape != z30.shape
            or not np.isin(change, [-4, 0, 4]).all()
            or not np.isfinite(z30).all() or not np.isfinite(speed).all()):
        raise ValueError('invalid forecast inputs')
    ticks = np.asarray(CLOCK[:speed.shape[1]] if ticks is None else ticks)
    if (ticks.shape != (speed.shape[1],) or ticks.dtype.kind not in "iu"
            or not np.array_equal(ticks[:4], CLOCK[:4]) or ticks[-1] > 58
            or np.any(ticks[1:] <= ticks[:-1])):
        raise ValueError("invalid forecast clock")
    t = ticks/60
    paths = np.array(PATHS if reversals else STOPS)[:, None]
    stop = abs(paths)/60
    # Switching from +a to -a removes twice the continued contribution.
    factor = np.where(paths < 0, 2., 1.)
    elapsed = np.maximum(t-10/60, 0)-factor*np.maximum(t-stop, 0)
    residual = speed[:, None, :]-change[:, None, None]*elapsed

    # A common intercept exists iff all pairs of slope bounds intersect.
    i, j = np.triu_indices(len(t), 1)
    diff = residual[:, :, j]-residual[:, :, i]
    span = t[j]-t[i]
    feasible = ((diff-2*SPEED_ERROR)/span).max(2) <= ((diff+2*SPEED_ERROR)/span).min(2)+1e-12
    feasible &= change[:, None] != 0

    # Time integral of a line on [0.5,1] is half its value at 0.75.
    # Intersect the bounds from each pair (two free coefficients).
    w = (.75-t[i])/span
    center = residual[:, :, i]+w*diff
    radius = SPEED_ERROR*(abs(1-w)+abs(w))
    integral = .5*((1-10/60)**2-(.5-10/60)**2-factor[:, 0]*(1-stop[:, 0])**2)
    base = z30[:, None]+change[:, None]*integral
    lo = base-POSITION_ERROR+.5*(center-radius).max(2)
    hi = base+POSITION_ERROR+.5*(center+radius).min(2)
    return np.where(feasible, lo, np.nan), np.where(feasible, hi, np.nan)


def height_bounds(z30, speed):
    """Offline T60 center and two radii, conditional on constant g and |extra| <= 4.

    T3..8 must be free of forcing. A feasible endpoint check cannot certify
    acceleration between readings. Inconsistent readings get infinite radii.
    """
    z, v = np.asarray(z30, float), np.asarray(speed, float)
    if (v.shape != (len(z) if z.ndim else 0, len(CLOCK)) or z.ndim != 1
            or not np.isfinite(v).all() or not np.isfinite(z).all()):
        raise ValueError("expected finite T30 heights and CLOCK speeds")
    h = np.diff(CLOCK[3:])/60
    tail = (60-CLOCK[-1])/60
    prefix = (CLOCK[1]-CLOCK[0])/60
    g = (v[:, 1]-v[:, 0])/prefix
    dg = 2*SPEED_ERROR/prefix
    center = (z+((v[:, 3:-1]+v[:, 4:])*h/2).sum(1)
              +v[:, -1]*tail+.5*g*tail**2)
    limit = 4.
    common = POSITION_ERROR+.5*SPEED_ERROR+.5*(limit+dg)*tail**2
    loose = np.full_like(z, common+limit*(h@h)/4)
    # After subtracting gravity the maximum trapezoid error is achieved
    # by slopes +limit then -limit. Fixed endpoint change d removes d²/(4L).
    change = abs(np.diff(v[:, 3:], axis=1)-g[:, None]*h)
    lower = np.maximum(change-2*SPEED_ERROR-dg*h, 0)
    valid = (lower <= limit*h+1e-12).all(1)
    tight = loose-(np.minimum(lower, limit*h)**2).sum(1)/(4*limit)
    return center, np.where(valid, loose, np.inf), np.where(valid, tight, np.inf)


def sensor_bounds(z58, v3, v8, v58, *, tick, limit):
    """Conditional T60 interval from a synchronized height and three speeds.

    The caller must independently establish a bound on extra acceleration
    throughout the last two ticks. Missing evidence produces no decision.
    """
    z, early, later, v = np.broadcast_arrays(*[np.asarray(x, float) for x in (z58, v3, v8, v58)])
    unknown = np.full(z.shape, np.inf)
    if tick != 58 or limit is None:
        return -unknown, unknown
    if not np.isfinite(limit) or limit < 0:
        raise ValueError("invalid acceleration bound")
    return _project_height(z, early, later, v, 0., limit)


def _project_height(z, early, later, v, lag, limit):
    # Integrals on either side of v58 have opposite gravity terms.
    # The unknown action may change sign at T58, so its error radii add.
    dt = 2/60
    g = (later-early)*12
    center = z+(dt+lag)*v+.5*(dt**2-lag**2)*g
    radius = (POSITION_ERROR+(dt+lag)*SPEED_ERROR
              + .5*((dt**2+lag**2)*limit+(dt**2-lag**2)*24*SPEED_ERROR))
    ok = np.isfinite(center)
    return np.where(ok, center-radius, -np.inf), np.where(ok, center+radius, np.inf)


def attributed_bounds(height, speeds, *, expected, observed, tick, limit):
    """Batch of height packets against trusted velocity contexts (entity, branch, revision).

    Context equality cannot authenticate a falsely labelled measurement.
    The independent bound must cover the full interval from tick through T60.
    """
    z, v = np.asarray(height, float), np.asarray(speeds, float)
    if z.ndim != 1 or v.shape != (z.size, 3):
        raise ValueError("expected one height and three speeds per context")
    unknown = np.full(z.shape, np.inf)
    if tick not in (57, 58) or limit is None or expected is None or observed is None:
        return -unknown, unknown
    if not np.isfinite(limit) or limit < 0:
        raise ValueError("invalid acceleration bound")
    ref, src = np.asarray(expected), np.asarray(observed)
    for ids in (ref, src):
        if ids.shape != v.shape or ids.dtype.kind not in "iu":
            raise ValueError("invalid evidence context")
    valid = ((ref == src) & (ref > 0)).all(1) & np.isfinite(z) & np.isfinite(v).all(1)
    lo, hi = -unknown, unknown
    lo[valid], hi[valid] = _project_height(z[valid], *v[valid].T, (58-tick)/60, limit)
    return lo, hi

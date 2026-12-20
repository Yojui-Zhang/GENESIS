"""Bounded-error action identification with fixed, independent sensor clocks."""
from functools import lru_cache
from itertools import combinations

import numpy as np

from genesis_lite.mechanisms import ONSET_TICKS, design, onset_offsets

BASE = (0, 5, 10, 15, 20, 25, 30)
EXTRA = (3, 8, 17, 28)


def velocity_offsets(t):
    impulse = .5*(t >= .25)
    steps = [4*np.maximum(t-tick/60, 0.) for tick in ONSET_TICKS]
    return np.vstack([np.zeros_like(t), -impulse, impulse,
                      *(row for step in steps for row in (-step, step))])


@lru_cache(maxsize=4)
def _operators(lag, ticks):
    # A position row observes [1,t,t²/2], a velocity row its derivative.
    p = np.asarray(BASE)/60
    t = (np.asarray(ticks)+(lag or 0))/60
    if lag is None:
        matrix = design(np.r_[p, t])
        offsets = onset_offsets(np.r_[p, t])
    else:
        derivative = np.column_stack((np.zeros_like(t), np.ones_like(t), t))
        matrix = np.vstack((design(p), derivative))
        offsets = np.hstack((onset_offsets(p), velocity_offsets(t)))
    # Minimal linear dependencies have at most four rows. Include triples:
    # three velocities, or a velocity at the midpoint of two positions.
    contrasts = []
    for size in (3, 4):
        for ids in combinations(range(len(matrix)), size):
            rows = matrix[list(ids)]
            if np.linalg.matrix_rank(rows) == size-1:
                normal = np.linalg.svd(rows, full_matrices=True)[0][:, -1]
                contrast = np.zeros(len(matrix))
                contrast[list(ids)] = normal/np.linalg.norm(normal, 1)
                contrasts.append(contrast)
    return offsets, np.stack(contrasts)


def compatible(position, extra, position_bound, extra_bound, *, lag, ticks=EXTRA):
    """lag=None for extra position samples, 0/1 for velocity at the indicated lag."""
    if lag not in (None, 0, 1):
        raise ValueError('unsupported clock')
    if (position.ndim != 2 or position.shape[1] != len(BASE)
            or extra.shape != (len(position), len(EXTRA))
            or not np.isfinite(position).all() or not np.isfinite(extra).all()
            or not np.isfinite([position_bound, extra_bound]).all()
            or min(position_bound, extra_bound) < 0):
        raise ValueError('invalid sensor readings')
    if ticks != EXTRA and not (lag == 0 and ticks == EXTRA[:3]+(30,)):
        raise ValueError('unsupported sampling schedule')
    offsets, contrasts = _operators(lag, ticks)
    data = np.hstack((position, extra))
    bounds = np.repeat([position_bound, extra_bound], [len(BASE), len(EXTRA)])
    limit = abs(contrasts) @ bounds + 1e-12
    keep = np.empty((len(data), len(offsets)), dtype=bool)
    # Bound the intermediate buffer even for a large number of trajectories.
    for i in range(0, len(data), 128):
        corrected = data[i:i+128, None, :]-offsets
        keep[i:i+128] = (np.abs(corrected @ contrasts.T) <= limit).all(axis=2)
    return keep

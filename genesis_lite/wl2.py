"""Offline historical queries with a fixed two-reading budget."""
import numpy as np

from genesis_lite.mechanisms import candidates, design, effects

PREFIX = (0, 5, 10, 15, 30)
POOL = (16, 18, 20, 22, 24, 25, 27, 29)


def choose(ticks, visible, keep):
    """Only visible readings and the surviving library enter the policy."""
    remaining = sorted(set(POOL)-set(ticks),
                       key=lambda k: (-min(abs(k-t) for t in ticks), k))
    t = np.asarray(ticks)/60
    query = np.asarray(remaining)/60
    op = design(query) @ np.linalg.pinv(design(t))
    # Subtract the common fitted trajectory. Only the hypothesis-dependent
    # part contributes to the range, including the correction for past effects.
    offsets = effects(query)-effects(t) @ op.T
    if not np.isfinite(visible).all() or visible.shape != (len(keep), len(ticks)):
        raise ValueError('invalid visible measurements')
    mask = keep[:, :, None]
    high = np.where(mask, offsets, -np.inf).max(1)
    low = np.where(mask, offsets, np.inf).min(1)
    spread = np.maximum(0., high-low)
    return np.asarray(remaining)[np.round(spread, 12).argmax(1)]


def observe(readings, bound, schedule=None):
    """Batch by revealed clocks. A missing schedule selects the active policy."""
    n = len(readings)
    if readings.shape != (n, 31) or not n:
        raise ValueError('expected 31 clock slots')
    if schedule is not None and (schedule.shape != (n, 2)
                                 or not np.isin(schedule, POOL).all()
                                 or np.any(schedule[:, 0] == schedule[:, 1])):
        raise ValueError('invalid observation budget')
    picked = np.empty((n, 2), dtype=int)
    masks = np.empty((n, 3, 5), dtype=bool)
    groups = {PREFIX: np.arange(n)}
    for step in range(3):
        following = {}
        for ticks, rows in groups.items():
            visible = readings[np.ix_(rows, ticks)]
            keep, _ = candidates(np.asarray(ticks)/60, visible, bound)
            masks[rows, step] = keep
            if step == 2:
                continue
            choice = choose(ticks, visible, keep) if schedule is None else schedule[rows, step]
            picked[rows, step] = choice
            for tick in np.unique(choice):
                key = tuple(sorted((*ticks, int(tick))))
                following.setdefault(key, []).append(rows[choice == tick])
        groups = {k: np.concatenate(v) for k, v in following.items()}
    return picked, masks

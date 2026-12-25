"""Offline, per-channel paid observation memory. No access to hidden readings."""
import numpy as np

from .active_view import COST, _variances, revise
from .receipt_value import choose


class ReceiptMemory:
    def __init__(self, cumulative=False):
        self.factor = np.ones(2)
        self.mass = np.full(2, 8.) if cumulative else None
        self.total = np.full(2, 8.) if cumulative else None

    def plan(self, early, late):
        a, b = _variances(early, late)
        return choose(a * (a / (a + b)) * self.factor)

    def settle(self, prior, a, b, action, reply):
        """Close one batch at T40. Do not infer a missing receipt from a skip."""
        with np.errstate(over="raise", invalid="raise"):
            posterior = revise(prior, a, b, action, reply, 40)
            keys = np.asarray(action, dtype=np.intp)
            i = np.flatnonzero(keys >= 0)
            j = keys[i]
            delta = np.asarray(reply, float)[i] - np.asarray(prior, float)[i, j]
            delta[np.isnan(delta)] = 0
            score = delta**2 / (np.asarray(a, float)[i, j] + np.asarray(b, float)[i, j])
            count = np.bincount(j, minlength=2)
            gain = np.bincount(j, weights=score, minlength=2)
            # Weighted bincount can overflow silently even under errstate.
            if not np.isfinite(gain).all():
                raise FloatingPointError("nonfinite channel gain")
            paid = count > 0
            if self.mass is None:
                updated = .5 * (self.factor[paid] + gain[paid] / count[paid])
            else:
                total = self.total + gain
                mass = self.mass + count
                updated = total[paid] / mass[paid]
            factor = np.clip(updated, 0, 1)
            if self.mass is not None:
                self.total, self.mass = total, mass
            self.factor[paid] = factor
        return posterior


class ProbeWindow:
    """Test sustained delivery on each channel using only balanced random probes."""
    def __init__(self, width=2):
        if width not in (1, 2):
            raise ValueError("expected one or two batches")
        self.history = np.ones((width, 2), dtype=bool)

    @property
    def available(self):
        return self.history.all(axis=0)

    def plan(self, early, late):
        a, b = _variances(early, late)
        return choose(a * (a / (a + b)) * self.available)

    def record(self, actions, replies):
        keys = np.asarray(actions)
        values = np.asarray(replies, float)
        if (keys.shape != (8,) or keys.dtype.kind not in "iu" or
                not np.array_equal(np.sort(keys), [0]*4 + [1]*4) or
                values.shape != keys.shape or np.isinf(values).any()):
            raise ValueError("expected four probes per channel")
        self.history[:-1] = self.history[1:]
        self.history[-1] = [np.isfinite(values[keys == j]).all() for j in (0, 1)]


def limit_growth(key, gain, previous, step=24):
    """Reassign the cheapest excess choices among non-probe rows, in place."""
    for side in (0, 1):
        rows = np.flatnonzero(key == side)
        excess = len(rows) - previous[side] - step
        if excess <= 0:
            continue
        alternative = gain[rows, 1-side]
        loss = gain[rows, side] - np.maximum(alternative, COST)
        move = rows[np.argsort(loss, kind="stable")[:excess]]
        room = max(0, previous[1-side] + step - np.count_nonzero(key == 1-side))
        key[move] = -1
        eligible = move[gain[move, 1-side] > COST]
        key[eligible[:room]] = 1-side

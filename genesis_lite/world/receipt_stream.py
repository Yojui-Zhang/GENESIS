"""Offline, per-channel paid observation memory. No access to hidden readings."""
import numpy as np

from .active_view import _variances, revise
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
        posterior = revise(prior, a, b, action, reply, 40)
        i = np.flatnonzero(np.asarray(action) >= 0)
        j = np.asarray(action)[i]
        delta = np.asarray(reply, float)[i] - np.asarray(prior)[i, j]
        delta[np.isnan(delta)] = 0
        with np.errstate(over="raise", invalid="raise"):
            score = delta**2 / (np.asarray(a, float)[i, j] + np.asarray(b, float)[i, j])
            count = np.bincount(j, minlength=2)
            gain = np.bincount(j, weights=score, minlength=2)
            paid = count > 0
            if self.mass is None:
                updated = .5 * (self.factor[paid] + gain[paid] / count[paid])
            else:
                self.total += gain
                self.mass += count
                updated = self.total[paid] / self.mass[paid]
            self.factor[paid] = np.clip(updated, 0, 1)
        return posterior

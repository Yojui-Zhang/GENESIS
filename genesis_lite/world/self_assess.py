"""Offline forecasts for forced binary choices, before observing the next batch."""
import numpy as np


class ErrorForecast:
    """One private four-batch window. A missing reply is not an agreement."""

    def __init__(self):
        self._window = []

    def receive(self, choices, conflict, replies):
        a, g, v = map(np.asarray, (choices, conflict, replies))
        if (a.ndim != 1 or not len(a) or a.dtype.kind != "b" or g.dtype.kind != "b"
                or g.shape != a.shape or v.shape != a.shape or v.dtype.kind not in "iu"
                or not np.isin(v, [-1, 0, 1]).all()):
            raise ValueError("invalid private feedback")
        seen = v != -1
        n = np.bincount(g[seen].astype(int), minlength=2)
        bad = np.bincount(g[seen & (v != a)].astype(int), minlength=2)
        self._window = self._window[-3:] + [(n, bad)]

    def forecast(self):
        """Return group rates for agreement/disagreement and a pooled rate."""
        if not self._window:
            return np.full(2, .05), .05
        n, bad = np.sum(self._window, axis=0)
        rates = np.divide(bad, n, out=np.full(2, .095), where=n > 0)
        group = np.where(n > 0, np.clip((rates-.05)/.9, 0., 1.), .05)
        pooled = float(np.clip((bad.sum()/n.sum()-.05)/.9, 0., 1.)) if n.sum() else .05
        return group, pooled

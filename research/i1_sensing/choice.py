"""Offline matched sensor selection. The policy sees only its own deliveries."""
import csv
from pathlib import Path
import sys

import numpy as np

from genesis_lite.world.active_view import COST, _variances, revise
from scripts.study_receipt_window import BATCH, BRANCHES, RESTORED, STEPS, deliver, mechanism, sample

ARMS = ("current", "recent", "total", "discount")
SEEDS = (122901, 122902, 122903)


class Selector:
    def __init__(self, arm):
        if arm not in ARMS:
            raise ValueError(arm)
        self.arm = arm
        self.paid = np.zeros(2)
        self.received = np.zeros(2)

    def choose(self, early, late):
        a, b = _variances(early, late)
        rate = (self.received + 1) / (self.paid + 1)
        return np.argmax(a * (a / (a + b)) * rate, axis=1)

    def record(self, key, reply):
        if (key.ndim != 1 or key.dtype.kind not in "iu" or key.shape != reply.shape
                or not np.isin(key, [0, 1]).all() or np.isinf(reply).any()):
            raise ValueError("invalid delivery")
        if self.arm == "current":
            return
        paid = np.bincount(key, minlength=2)
        received = np.bincount(key[np.isfinite(reply)], minlength=2)
        if self.arm == "recent":
            used = paid > 0
            self.paid[used], self.received[used] = paid[used], received[used]
        else:
            keep = .5 if self.arm == "discount" else 1.
            self.paid = keep * self.paid + paid
            self.received = keep * self.received + received


def rollout(data, side, branch, arm):
    a, b, prior, late, coin = data[:5]
    actions = np.empty((STEPS, BATCH), dtype=int)
    posterior = np.empty_like(prior)
    received = np.zeros_like(actions, dtype=bool)
    policy = Selector(arm)
    for t in range(STEPS):
        s = slice(t*BATCH, (t+1)*BATCH)
        key = actions[t]
        key[:] = policy.choose(a[s], b[s])
        reply = deliver(key, prior[s], late[s], coin[s], side, mechanism(branch, t+1))
        posterior[s] = revise(prior[s], a[s], b[s], key, reply, 40)
        received[t] = np.isfinite(reply)
        policy.record(key, reply)
    return actions, posterior, received


def rows(folder):
    for seed in SEEDS:
        data, offset, truth = sample(folder, seed)
        prefix = {}
        for side in range(2):
            for branch in BRANCHES:
                for arm in ARMS:
                    actions, post, received = rollout(data, side, branch, arm)
                    np.testing.assert_array_equal(actions[:9], prefix.setdefault(arm, actions[:9].copy()))
                    assert np.isin(actions, (0, 1)).all() and received[actions != side].all()
                    error = np.square(offset + post - truth).reshape(STEPS, BATCH, 2)
                    assert np.isfinite(error).all()
                    paid = (actions == side).sum(axis=1)
                    got = ((actions == side) & received).sum(axis=1)
                    first = next((i+1 for i in range(20, STEPS) if paid[i]), "unknown")
                    yield dict(seed=seed, side=side, branch=branch, arm=arm,
                               cost=error.mean()+COST, middle=error[8:20].mean()+COST,
                               end=error[20:].mean()+COST, target=error[:, :, side].mean(),
                               other=error[:, :, 1-side].mean(), paid=actions.size,
                               received=received.sum(), retry=first if branch in RESTORED else "",
                               target_paid=" ".join(map(str, paid)), target_received=" ".join(map(str, got)))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("validation required")
    stream = rows(Path(sys.argv[1]))
    first = next(stream)
    writer = csv.DictWriter(sys.stdout, fieldnames=first.keys(), lineterminator="\n")
    writer.writeheader()
    writer.writerow(first)
    writer.writerows(stream)

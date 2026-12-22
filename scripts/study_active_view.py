"""R4s: choose one additional observation before predicting two occluded heights."""
import io
from pathlib import Path
import resource
import subprocess
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.world.active_view import COST, revise, select

QUALITY = np.array([.05, .40])
CHANNELS = ("full", "absent", "replay", "biased")


def tracks(folder, rng, n):
    s = rng.uniform([1., -2., -15.], [4., 2., -3.], (n, 2, 3))
    s[:, 1, 2] = s[:, 0, 2]
    buf = io.StringIO()
    np.savetxt(buf, s.reshape(-1, 3), header=str(2*n), comments="")

    def read(name, width):
        raw = subprocess.check_output([folder/name], input=buf.getvalue().encode(), timeout=60)
        return np.loadtxt(io.BytesIO(raw)).reshape(n, 2, width)

    z = read("history", 4)
    t = np.array([0., .25, .5, 1.])
    for other in (read("tracks", 8)[:, :, [0, 3, 6, 7]], s @ np.stack((t**0, t, .5*t*t))):
        np.testing.assert_allclose(z, other, atol=1e-12, rtol=0)
    z.setflags(write=False)
    return z, s[:, :, 2]


def sensors(folder, seed, n):
    rng = np.random.default_rng(seed)
    z, gravity = tracks(folder, rng, n)
    diff = z[:, :, 1:3]-z[:, :, :1]
    t = np.array([.25, .5])
    velocities = diff/t-.5*gravity[:, :, None]*t
    # The simulator owns both possible readings. The updater sees a single packet.
    noise = rng.normal(size=velocities.shape)
    residual = rng.normal(size=(*velocities.shape, 64))
    rms2 = np.mean(residual**2, axis=-1)
    return rng, velocities, noise, rms2, z[:, :, 0]+gravity/2, z[:, :, 3]


def train(folder):
    n = 4096
    rng, v, noise, rms2, offset, truth = sensors(folder, 88000, n)
    keys = rng.permutation(np.arange(n) % 4)
    sigma = QUALITY[np.column_stack((keys//2, keys % 2))]
    i = np.arange(n)
    j = rng.integers(2, size=n)
    readings = v[i, j]+sigma*noise[i, j]
    a, b = (sigma**2*rms2[i, j]).T
    early, late = readings.T
    error = offset[i, j]+early-truth[i, j]
    revised = error+a/(a+b)*(late-early)
    gain = error**2-revised**2
    bins = 2*(a > .2**2) + (b > .2**2)
    return np.array([gain[bins == k].mean() for k in range(4)]).reshape(2, 2)


def packet(action, early, late, channel, coin):
    """Simulator-side gate. NaN for no independent observation."""
    i = np.flatnonzero(action >= 0)
    j = action[i]
    value = np.full(len(action), np.nan)
    if channel == "absent":
        return value, 0
    if channel == "replay":
        # All queried packets reference the original T15 sample; suppress duplicates.
        return value, len(i)
    if channel == "independent":
        keep = coin[i] < .5
        i, j = i[keep], j[keep]
    elif channel == "biased":
        keep = (np.abs(early[i, j]-late[i, j]) <= .15) | (coin[i] < .1)
        i, j = i[keep], j[keep]
    elif channel != "full":
        raise ValueError("invalid channel")
    value[i] = late[i, j]
    return value, len(i)


def evaluate(action, a, b, prior, late, channel, coin, offset, truth):
    reply, received = packet(action, prior, late, channel, coin)
    before = revise(prior, a, b, action, None, 39)
    np.testing.assert_array_equal(before, prior)
    posterior = revise(before, a, b, action, reply, 40)
    valid = np.isfinite(reply)[:, None] & (action[:, None] == np.arange(2))
    np.testing.assert_array_equal(posterior[~valid], prior[~valid])
    error = np.square(offset+posterior-truth).sum(axis=1)
    paid = int((action >= 0).sum())
    return dict(actions=np.bincount(action+1, minlength=3).tolist(), received=int(received),
                updated=int(valid.sum()), error=float(error.mean()), fee=paid*COST/len(error),
                cost=float(error.mean()+paid*COST/len(error)))


def trial(folder, seed, table):
    n = 2048
    rng, v, noise, rms2, offset, truth = sensors(folder, seed, n)
    coin = rng.random(n)
    random = rng.integers(2, size=n)
    rows = []
    for initial in ((1, 0), (0, 1), (0, 0), (1, 1)):
        for extra in ((0, 1), (1, 0)):
            sigma = QUALITY[np.array([initial, extra]).T]
            prior, late = np.moveaxis(v+sigma*noise, -1, 0)
            a, b = np.moveaxis(sigma**2*rms2, -1, 0)
            real_a, real_b = np.moveaxis(np.broadcast_to(sigma**2, v.shape), -1, 0)
            reset = np.full_like(a, .04)
            pick = select(a, b, table)
            oracle = select(real_a, real_b)
            mirror = select(a[:, ::-1], b[:, ::-1], table)
            np.testing.assert_array_equal(mirror, np.where(pick < 0, -1, 1-pick))
            mirrored = evaluate(mirror, a[:, ::-1], b[:, ::-1], prior[:, ::-1], late[:, ::-1],
                                "full", coin, offset[:, ::-1], truth[:, ::-1])
            arms = dict(learned=(pick, a, b), skip=(np.full(n, -1), a, b),
                        left=(np.zeros(n, int), a, b), right=(np.ones(n, int), a, b),
                        matched=(np.where(pick < 0, -1, random), a, b),
                        swapped=(mirror, a[:, ::-1], b[:, ::-1]),
                        empty=(select(reset, reset, table), reset, reset),
                        analytic=(select(a, b), a, b), oracle=(oracle, real_a, real_b))
            result = {}
            for channel in CHANNELS:
                result[channel] = {k: evaluate(*args, prior, late, channel, coin, offset, truth)
                                   for k, args in arms.items()}
            if mirrored["cost"] != result["full"]["learned"]["cost"]:
                raise AssertionError("target order changed physical cost")
            rows.append(dict(initial=initial, extra=extra, expected=int(oracle[0]),
                             hit=float(np.mean(pick == oracle)), channels=result))
    costs = {c: {k: float(np.mean([row["channels"][c][k]["cost"] for row in rows]))
                 for k in arms} for c in CHANNELS}
    full = costs["full"]
    checks = {k: full["learned"] < full[k] for k in ("left", "right", "matched", "skip")}
    checks["target"] = all(row["hit"] >= .95 for row in rows)
    support = {k: val["learned"] <= val["skip"] for k, val in costs.items()}
    return dict(seed=seed, cases=rows, costs=costs, checks=checks, support=support,
                gain=full["learned"] < full["analytic"], passed=all(checks.values()))


def run(folder):
    if {p.name for p in folder.iterdir()} != {"tracks", "history"}:
        raise ValueError("expected fresh native build")
    start = perf_counter()
    table = train(folder)
    rows = [trial(folder, s, table) for s in (88011, 88021, 88031)]
    paths = ("scripts/test_phase4.sh", "scripts/study_active_view.py", "tests/active_history.cpp",
             "tests/world_tracks.cpp", "native/world/gravity.hpp", "native/world/history.hpp",
             "genesis_lite/io.py", "genesis_lite/world/active_view.py")
    report = dict(protocol="6c72775", sources={p: digest(Path(p)) for p in paths},
                  table=table.tolist(), rows=rows, passed=all(r["passed"] for r in rows),
                  learning_gain=all(r["gain"] for r in rows), numpy=np.__version__,
                  seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss)
    publish(folder/"report.json", report)
    print(report["passed"], report["learning_gain"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))

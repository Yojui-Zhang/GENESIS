"""R4t: offline value of paid observations using private delivery histories."""
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.world.receipt_value import choose, values
from scripts.study_active_view import sensors, evaluate


def past(channel, innovations, draw):
    if channel in ("full", "shift"):
        return innovations
    if channel in ("replay", "absent"):
        return np.full_like(innovations, np.nan)
    if channel == "independent":
        return np.where(draw < .5, innovations, np.nan)
    if channel == "biased":
        return np.where((np.abs(innovations) <= .15) | (draw < .1), innovations, np.nan)
    raise ValueError("unknown history")


def allocations(a, b, history, random):
    arms = {name: choose(value) for name, value in values(a, b, history).items()}
    pick = arms["empirical"]
    opposite = choose(values(a[:, ::-1], b[:, ::-1], history[:, ::-1])["empirical"])
    np.testing.assert_array_equal(opposite, np.where(pick < 0, -1, 1-pick))
    arms.update(swapped=choose(values(a, b, history[:, ::-1])["empirical"]),
                skip=np.full_like(pick, -1), left=np.zeros_like(pick),
                right=np.ones_like(pick), matched=np.where(pick < 0, -1, random))
    return arms


def trial(folder, seed):
    n = 4096
    rng, v, noise, rms2, offset, truth = sensors(folder, seed, n)
    sigma = rng.uniform(.06, .55, v.shape)
    a, b = np.moveaxis(rms2*sigma**2, -1, 0)
    innovations = rng.normal(size=(n, 2, 64))*np.sqrt((sigma**2).sum(axis=2))[:, :, None]
    draw = rng.random(innovations.shape)
    random = rng.integers(2, size=n)
    plans = {ch: allocations(a, b, past(ch, innovations, draw), random)
             for ch in ("full", "independent", "biased", "absent", "replay", "shift")}
    for arm, pick in plans["full"].items():
        np.testing.assert_array_equal(pick, plans["shift"][arm])
    early, late = np.moveaxis(v+sigma*noise, -1, 0)
    coin = rng.random(n)
    groups = {}
    for name, choices in plans.items():
        now = "biased" if name == "shift" else name
        rows = {arm: evaluate(key, a, b, early, late, now, coin, offset, truth)
                for arm, key in choices.items()}
        price = rows["empirical"]["cost"]
        assert rows["matched"]["fee"] == rows["empirical"]["fee"]
        if name in ("absent", "replay"):
            assert rows["empirical"]["fee"] == 0
        wins = {arm: price < rows[arm]["cost"] for arm in
                ("skip", "left", "right", "matched", "analytic", "availability", "binned")}
        groups[name] = dict(arms=rows, wins=wins, gain=all(wins.values()),
                            supported=price <= rows["skip"]["cost"])
    return dict(seed=seed, groups=groups, passed=all(g["supported"] for g in groups.values()))


def run(folder):
    if {p.name for p in folder.iterdir()} != {"tracks", "history"}:
        raise ValueError("fresh native build required")
    start = perf_counter()
    rows = [trial(folder, seed) for seed in (89011, 89021, 89031)]
    paths = ("scripts/test_phase4.sh", "scripts/study_receipts.py", "scripts/study_active_view.py",
             "tests/active_history.cpp", "tests/world_tracks.cpp", "native/world/gravity.hpp",
             "native/world/history.hpp", "genesis_lite/io.py", "genesis_lite/world/active_view.py",
             "genesis_lite/world/receipt_value.py")
    report = dict(protocol="f028634", sources={p: digest(Path(p)) for p in paths}, rows=rows,
                  passed=all(r["passed"] for r in rows), numpy=np.__version__,
                  seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss)
    publish(folder/"report.json", report)
    print(report["passed"], report["rss_kib"], report["seconds"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))

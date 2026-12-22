"""R4y: equal-budget numeric cross-calibration. No runtime/model changes."""
from collections import Counter
from pathlib import Path
import resource
import sys
from time import perf_counter

import numpy as np

from genesis_lite.io import digest, publish
from genesis_lite.world.active_view import COST, revise
from genesis_lite.world.cross_calibration import estimate_cross
from genesis_lite.world.receipt_bias import estimate
from scripts.study_active_view import sensors
from scripts.study_receipt_stream import BATCH, STEPS

SEEDS = (95011, 95021, 95031)
ARMS = ("no_repair", "single_A", "pooled", "cross")
# Hidden simulator configuration only: early, late, A, B; published provenance.
CASES = {
    "clean": ((0, 0, 0, 0), "distinct"),
    "late_up": ((0, 1, 0, 0), "distinct"), "late_down": ((0, -1, 0, 0), "distinct"),
    "early_down": ((-1, 0, 0, 0), "distinct"), "common": ((1, 1, 0, 0), "distinct"),
    "one_bad": ((0, 1, 1, 0), "distinct"),
    "both_bad_same": ((0, 1, 1, 1), "same"),
    "both_bad_missing": ((0, 1, 1, 1), "missing"),
    "both_bad_distinct": ((0, 1, 1, 1), "distinct"),
}
INTERVALS = {"all": (0, 32), "stable": (12, 20), "lag": (20, 21), "after": (21, 32)}


def sample(folder, seed):
    """Generate paired samples once per seed; the estimator never sees truth or purchase rank."""
    n = STEPS * BATCH
    rng, v, noise, rms2, offset, truth = sensors(folder, seed, n)
    sigma = rng.uniform([.39, .06], [.55, .18], v.shape)
    a, b = np.moveaxis(sigma**2 * rms2, -1, 0)
    early, late = np.moveaxis(v + sigma * noise, -1, 0)
    rank = np.stack([rng.permutation(BATCH) for _ in range(STEPS)]).ravel()
    key = rank % 2
    i = np.arange(n)
    clean = v[i, key, 1]
    ref_a = clean + np.random.default_rng(seed + 100000).normal(0, .1, n)
    ref_b = clean + np.random.default_rng(seed + 200000).normal(0, .1, n)
    return (a, b, early, key, late[i, key], ref_a, ref_b, rank), offset, truth


def packets(data, side, offsets, visible):
    """Form purchased A16 and A8+B8 receipts. No oracle field leaves the generator."""
    a, b, raw, key, late, ref_a, ref_b, rank = data
    if visible not in ("distinct", "same", "missing"):
        raise ValueError("invalid visible source scheme")
    level = np.repeat(np.clip(np.arange(STEPS)-7, 0, 4)*.15, BATCH)
    level[20 * BATCH:] = 0.
    selected = level * (key == side)
    early = raw.copy()
    early[:, side] += offsets[0] * level
    reply = late + offsets[1] * selected
    bought, buy_b = rank < 32, (rank >= 16) & (rank < 32)
    first = np.where(bought, ref_a + offsets[2] * selected, np.nan)
    mixed = np.where(buy_b, ref_b + offsets[3] * selected, first)
    source = np.where(bought, 0, -1)
    source[buy_b] = {"distinct": 1, "same": 0, "missing": -1}[visible]
    return (a, b, early, key, reply, first, mixed, source)


def audit_stats(data, packet, side):
    """Evaluator-only invariants use purchase schedule. No hidden labels are passed to a policy."""
    rank = data[-1]
    _, _, x, k, y, single, multi, _ = packet
    parts = [k == side, (k == side) & (rank < 16), (k == side) & (rank >= 16) & (rank < 32)]
    assert np.isfinite(single).sum() == np.isfinite(multi).sum() == STEPS * 32
    out = []
    for mask, values, count in zip(parts,
            (y - x[np.arange(len(k)), k], y-multi, y-multi), (64, 8, 8)):
        counts = mask.reshape(STEPS, BATCH).sum(axis=1)
        np.testing.assert_array_equal(counts, np.full(STEPS, count))
        out.append(values[mask].reshape(STEPS, count).mean(axis=1))
    return np.stack(out, axis=1)


def simulate(packet):
    a, b, x, key, reply, single, mixed, source = packet
    post = {arm: np.empty_like(x) for arm in ARMS}
    corrections = {arm: np.zeros((STEPS + 1, 2, 2)) for arm in ARMS}
    decisions = {arm: [["no_prior"] * 2 for _ in range(STEPS + 1)] for arm in ARMS}
    for t in range(STEPS):
        sl = slice(t*BATCH, (t+1)*BATCH)
        k = key[sl]
        for arm in ARMS:
            c = corrections[arm][t]
            prior = x[sl] - c[:, 0]
            value = reply[sl] - c[k, 1]
            np.testing.assert_array_equal(revise(prior, a[sl], b[sl], k, None, 39), prior)
            post[arm][sl] = revise(prior, a[sl], b[sl], k, value, 40)
        for arm, ref in (("single_A", single), ("pooled", mixed)):
            _, c = estimate(x[sl], k, reply[sl], ref[sl])
            corrections[arm][t+1] = c
            decisions[arm][t+1] = ["apply" if v.any() else "supported_zero" for v in c]
        result = estimate_cross(x[sl], k, reply[sl], mixed[sl], source[sl])
        corrections["cross"][t+1] = result.correction
        decisions["cross"][t+1] = list(result.reason)
        decisions["no_repair"][t+1] = ["no_repair"] * 2
    return post, corrections, decisions


def measure(prediction, correction, decision, offset, truth, side, target, paid):
    mse = ((offset + prediction - truth)**2).reshape(STEPS, BATCH, 2).mean(axis=1)
    # Applied values at batch t derive solely from the raw receipts of t-1.
    c = correction[:-1, side]
    reason = np.asarray(decision)[:-1, side]
    deferred = np.isin(reason, ("unknown", "single_source", "conflict"))
    right = (np.sign(c) == np.asarray(target)).all(axis=1)
    repaired = (c != 0).any(axis=1)
    first = np.flatnonzero((right & repaired & ~deferred)[8:20])
    st = slice(12, 20)
    row = {"applied": c.tolist(), "reason": reason.tolist(),
           "reviewed_reasons": dict(Counter(np.asarray(decision)[1:, side].tolist())),
           "stable_correct_repair": int((repaired & right & ~deferred)[st].sum()),
           "stable_wrong_repair": int((repaired & ~right)[st].sum()),
           "stable_deferred": int(deferred[st].sum()),
           "stable_supported_zero": int((reason[st] == "supported_zero").sum()),
           "first_correct_delay_from_batch9": int(first[0]) if len(first) else None}
    for name, (lo, hi) in INTERVALS.items():
        err = mse[lo:hi].mean(axis=0)
        fee = COST * (1 + paid[lo:hi].mean()/BATCH)
        row[name] = {"cost": float(err.sum()+fee), "target": float(err[side]),
                     "other": float(err[1-side]), "fees_per_pair": float(fee)}
        if np.isin(reason, ["no_prior", "no_repair"]).all():
            # Only this arm has the same predictions without buying any audits.
            row[name]["cost_without_buying_audit"] = float(err.sum()+COST)
    return row


def gates(name, rows, all_abstain, equals_baseline):
    x, base = rows["cross"], rows["no_repair"]
    if name == "clean":
        return {"clean": x["all"]["cost"] <= base["all"]["cost"]+.01}, None
    if name in ("late_up", "late_down", "early_down", "common"):
        return dict(located=x["stable_correct_repair"] >= 7,
                    gain=x["stable"]["cost"] <= .8 * base["stable"]["cost"],
                    other=x["all"]["other"] <= base["all"]["other"]+.01,
                    cleared=x["after"]["cost"] <= base["after"]["cost"]+.01), None
    if name in ("both_bad_same", "both_bad_missing"):
        return dict(deferred_every_review=all_abstain, same_predictions=equals_baseline), None
    if name == "one_bad":
        return dict(held=x["stable_deferred"] >= 7, wrong=x["stable_wrong_repair"] == 0,
                    cost=x["stable"]["cost"] <= base["stable"]["cost"]+.01), None
    if name == "both_bad_distinct":
        return {}, {"no_wrong_repair": x["stable_wrong_repair"] == 0}
    raise ValueError("unknown case")


def trial(folder, seed):
    data, offset, truth = sample(folder, seed)
    groups = {}
    for side in (0, 1):
        clean, common_raw, compare_stats = None, None, None
        for name, (offsets, visible) in CASES.items():
            packet = packets(data, side, offsets, visible)
            stats = audit_stats(data, packet, side)
            if name == "early_down":
                compare_stats = stats.copy()
            if name.startswith("both_bad_"):
                if common_raw is None:
                    common_raw = packet[:-1]
                for old, new in zip(common_raw, packet[:-1]):
                    np.testing.assert_array_equal(old, new)
                np.testing.assert_allclose(stats, compare_stats, rtol=0, atol=1e-12)
            post, c, reason = simulate(packet)
            if clean is None:
                clean = post
            # Metadata may differ even in the clean prefix, but cannot signal the target
            # side; unlike R4x, a conservative gate might abstain on noise alone.
            if visible == "distinct":
                for arm, pred in post.items():
                    np.testing.assert_array_equal(pred[:8*BATCH], clean[arm][:8*BATCH])
                    np.testing.assert_array_equal(pred[:, 1-side], clean[arm][:, 1-side])
            paid = np.isfinite(packet[6]).reshape(STEPS, BATCH).sum(axis=1)
            np.testing.assert_array_equal(paid, np.full(STEPS, 32))
            rows = {arm: measure(post[arm], c[arm], reason[arm], offset, truth, side,
                                 offsets[:2], paid) for arm in ARMS}
            all_deferred = all(r in ("unknown", "single_source", "conflict")
                               for pair in reason["cross"][1:] for r in pair)
            same = np.array_equal(post["cross"], post["no_repair"])
            checks, diagnostic = gates(name, rows, all_deferred, same)
            groups[f"{side}_{name}"] = dict(arms=rows, checks=checks, diagnostic=diagnostic,
                # D, LA, LB use physical acquisition lanes only for the ambiguity check.
                raw_D_LA_LB=stats.tolist(), audit_purchases=paid.tolist())
    return {"seed": seed, "groups": groups,
            "conditional_passed": all(all(g["checks"].values()) for g in groups.values()),
            "hidden_common_supported": all(all(g["diagnostic"].values())
                    for g in groups.values() if g["diagnostic"] is not None)}


def run(folder):
    if {p.name for p in folder.iterdir()} != {"tracks", "history"}:
        raise ValueError("fresh native build required; refusing to overwrite previous receipts")
    preregistration = Path("docs/R4Y.md")
    paths = ("scripts/test_phase4.sh", "scripts/study_receipt_cross_calibration.py",
             "genesis_lite/world/cross_calibration.py", "genesis_lite/world/receipt_bias.py",
             "scripts/study_active_view.py", "scripts/study_receipt_stream.py",
             "genesis_lite/world/active_view.py", "genesis_lite/world/receipt_stream.py",
             "genesis_lite/world/receipt_value.py", "tests/active_history.cpp",
             "tests/world_tracks.cpp", "native/world/history.hpp", "native/world/gravity.hpp",
             "genesis_lite/io.py")
    protocol = digest(preregistration)
    if protocol != "1d4874a96e0ec617ec68493764dce59e6d7179b4423ab23ee503210b4f649934":
        raise ValueError("R4y frozen protocol does not match the recorded preregistration")
    sources = {path: digest(Path(path)) for path in paths}
    start = perf_counter()
    rows = [trial(folder, seed) for seed in SEEDS]
    report = dict(protocol_sha256=protocol, baseline="d71adcc", sources=sources,
                  numpy=np.__version__, seeds=list(SEEDS), rows=rows,
                  conditional_passed=all(r["conditional_passed"] for r in rows),
                  hidden_common_supported=all(r["hidden_common_supported"] for r in rows),
                  seconds=perf_counter()-start, rss_kib=resource.getrusage(0).ru_maxrss)
    # Never publish a mixed-source/future protocol receipt, even if another checkout changed.
    if digest(preregistration) != protocol or any(digest(Path(p)) != h for p, h in sources.items()):
        raise RuntimeError("source or protocol changed during confirmation run")
    publish(folder/"report.json", report)
    print("conditional_passed", report["conditional_passed"],
          "hidden_common_supported", report["hidden_common_supported"],
          "rss_kib", report["rss_kib"], "seconds", report["seconds"])


if __name__ == "__main__":
    run(Path(sys.argv[1]))

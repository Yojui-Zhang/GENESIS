"""RS-A01: typed support on existing C14 forecasts; no policy change."""
from fractions import Fraction as Q
import hashlib
import json
from pathlib import Path
import sys

PRE = "a6151d44e2b08dce66e7c47bc177173385b659a5"
BASE = "fcbde6610abfccebcaf9d721c39286f4e956f990"
ROOT = Path(__file__).resolve().parents[2]
SOURCES = {
    "genesis_lite/world/self_assess.py": "910c0ac0a48c2f6ff25de6c0f89831771512b37d91d52110ba120f579e58ca91",
    "genesis_lite/world/subgoals.py": "3faec66bd8d5f84aa92f0a94379a7148a0b1ecbc7e560675bc86ad2119441fe9",
}
# Each row is the declared counts (n0,bad0,n1,bad1) of one 400-slot batch.
FIXTURES = {
    "F": ((200, 19, 200, 19),),
    "E": ((200, 190, 200, 190),) + ((0, 0, 0, 0),) * 4,
    "N": (),
    "M0": ((200, 100, 0, 0),),
    "M1": ((0, 0, 200, 100),),
    "ML": ((200, 19, 0, 0),),
    "S": ((1, 0, 0, 0),),
    "B": ((200, 154, 200, 100),),
    "T": ((200, 100, 200, 100),),
}
PRICES = (Q(1, 10), Q(1, 2))
COEFF = (-.05, 1.)
TOL = 1e-12
PRESENT = "RECEIPT_PRESENT_CONDITIONAL"
UNKNOWN = "UNKNOWN_NO_CURRENT_SUPPORT"
PROVISIONAL = "PROVISIONAL_SUPPORTED_CANDIDATE"
NO_PROFIT = "NO_PROFITABLE_SUPPORTED_ESTIMATE"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def source_hashes():
    return {p: digest(ROOT / p) for p in SOURCES}


def batch(np, counts):
    choice = np.ones(400, dtype=bool)
    group = np.arange(400) >= 200
    reply = np.full(400, -1, dtype=np.int64)
    for j in (0, 1):
        n, bad = counts[2*j:2*j+2]
        assert 0 <= bad <= n <= 200
        start = j * 200
        reply[start:start+bad] = 0
        reply[start+bad:start+n] = 1
    return choice, group, reply


def window_snapshot(model):
    return tuple(tuple((v.shape, v.dtype.str, v.tobytes()) for v in part)
                 for part in model._window)


def candidate_readout(np, model):
    """Pure metadata extraction from actual existing window and forecast."""
    numeric, pooled = model.forecast()
    n, bad = np.sum(model._window, axis=0) if model._window else ([0, 0], [0, 0])

    def row(count, mismatch, risk):
        return dict(n=int(count), bad=int(mismatch), risk=float(risk),
                    basis=PRESENT if count > 0 else UNKNOWN)

    return dict(groups=[row(n[i], bad[i], numeric[i]) for i in range(2)],
                pooled=row(sum(n), sum(bad), pooled))


def candidate_reason(rows, price):
    supported = [i for i, v in enumerate(rows) if v["n"] > 0]
    gain = [COEFF[0] + COEFF[1] * v["risk"] for v in rows]
    profitable = [i for i in supported if gain[i] > price]
    if profitable:
        best = max(gain[i] for i in profitable)
        winners = [i for i in profitable if gain[i] == best]
        reason, option, tie = PROVISIONAL, winners[0], len(winners) > 1
    else:
        reason = NO_PROFIT if len(supported) == 2 else UNKNOWN
        option, tie = None, False
    return dict(reason=reason, candidate_group=option, supported_top_tie=tie,
                all_groups_supported=len(supported) == 2,
                global_optimality_claim=False, query_authorized=False)


def oracle(batches):
    """Independent scan of actual legal arrays, no candidate _window/readout."""
    n, bad = [0, 0], [0, 0]
    for a, g, v in batches[-4:]:
        for choice, group, reply in zip(a, g, v, strict=True):
            if reply != -1:
                j = int(group)
                n[j] += 1
                if int(reply) != int(choice):
                    bad[j] += 1

    def exact(count, mismatch):
        r = (min(Q(1), max(Q(0), (Q(mismatch, count)-Q(1, 20))/Q(9, 10)))
             if count else Q(1, 20))
        return dict(n=count, bad=mismatch, risk_fraction=str(r),
                    basis="RECEIPT_PRESENT_CONDITIONAL" if count else "UNKNOWN_NO_CURRENT_SUPPORT")

    group = [exact(n[i], bad[i]) for i in (0, 1)]
    pool = exact(sum(n), sum(bad))
    return dict(groups=group, pooled=pool)


def oracle_decision(rows, price):
    gain = [Q(x["risk_fraction"]) - Q(1, 20) for x in rows]
    # Independent exact sorted enumeration; incumbent uses first tie.
    order = sorted((0, 1), key=lambda i: (-gain[i], i))
    legacy = order[0] if gain[order[0]] > price else -1
    valid = [i for i in order if rows[i]["n"] and gain[i] > price]
    complete = all(x["n"] for x in rows)
    if valid:
        option = valid[0]
        tie = len(valid) == 2 and gain[valid[1]] == gain[option]
        reason = "PROVISIONAL_SUPPORTED_CANDIDATE"
    else:
        option, tie = None, False
        reason = "NO_PROFITABLE_SUPPORTED_ESTIMATE" if complete else "UNKNOWN_NO_CURRENT_SUPPORT"
    return legacy, dict(reason=reason, candidate_group=option, supported_top_tie=tie,
                        all_groups_supported=complete, global_optimality_claim=False,
                        query_authorized=False)


def agree_readouts(typed, exact):
    pairs = list(zip(typed["groups"], exact["groups"], strict=True))
    pairs.append((typed["pooled"], exact["pooled"]))
    return dict(
        basis_counts=all(all(a[k] == b[k] for k in ("n", "bad", "basis")) for a, b in pairs),
        risk_projection=all(abs(a["risk"] - float(Q(b["risk_fraction"]))) <= TOL for a, b in pairs))


def fixture(np, ErrorForecast, choose, name, sequence):
    model = ErrorForecast()
    batches = [batch(np, q) for q in sequence]
    for a, g, v in batches:
        model.receive(a, g, v)
    frozen = window_snapshot(model)
    before, pooled_before = model.forecast()
    typed = candidate_readout(np, model)
    exact = oracle(batches)
    decisions = []
    for price in PRICES:
        original = int(choose(before.reshape(1, 2), COEFF, float(price))[0])
        reason = candidate_reason(typed["groups"], float(price))
        strong_action, strong_reason = oracle_decision(exact["groups"], price)
        decisions.append(dict(price_fraction=str(price), legacy_action=original,
                              strong_legacy_action=strong_action, candidate=reason,
                              strong_candidate=strong_reason))
    after, pooled_after = model.forecast()
    slots = sum(len(v) for _, _, v in batches)
    received = sum(int((v != -1).sum()) for _, _, v in batches)
    checks = agree_readouts(typed, exact)
    checks.update(
        legacy_projection=all(abs(float(before[i])-float(Q(exact["groups"][i]["risk_fraction"]))) <= TOL
                              for i in (0, 1))
                          and abs(float(pooled_before)-float(Q(exact["pooled"]["risk_fraction"]))) <= TOL,
        legacy_actions=all(d["legacy_action"] == d["strong_legacy_action"] for d in decisions),
        reasons=all(d["candidate"] == d["strong_candidate"] for d in decisions),
        unchanged=window_snapshot(model) == frozen and np.array_equal(before, after)
                  and pooled_before == pooled_after)
    return dict(name=name, declared_batches=sequence, slots=slots, received=received,
                missing=slots-received, legacy_group=before.tolist(),
                legacy_pooled=float(pooled_before), typed=typed, exact=exact,
                decisions=decisions, gates=checks)


def controls(rows):
    r = {x["name"]: x for x in rows}
    # Explicit prereg expected answers; no choice improvement claim.
    actions = {"F": (-1, -1), "E": (-1, -1), "N": (-1, -1),
               "M0": (0, -1), "M1": (1, -1), "ML": (-1, -1), "S": (-1, -1),
               "B": (0, 0), "T": (0, -1)}
    expected = {
        "F": (NO_PROFIT, NO_PROFIT), "E": (UNKNOWN, UNKNOWN), "N": (UNKNOWN, UNKNOWN),
        "M0": (PROVISIONAL, UNKNOWN), "M1": (PROVISIONAL, UNKNOWN),
        "ML": (UNKNOWN, UNKNOWN), "S": (UNKNOWN, UNKNOWN),
        "B": (PROVISIONAL, PROVISIONAL), "T": (PROVISIONAL, NO_PROFIT)}
    fixed_actions = all(tuple(d["legacy_action"] for d in r[k]["decisions"]) == v
                        for k, v in actions.items())
    fixed_reasons = all(tuple(d["candidate"]["reason"] for d in r[k]["decisions"]) == v
                        for k, v in expected.items())
    counts = {"F": (200, 200), "E": (0, 0), "N": (0, 0),
              "M0": (200, 0), "M1": (0, 200), "ML": (200, 0),
              "S": (1, 0), "B": (200, 200), "T": (200, 200)}
    return dict(
        exact_preregistered_actions=fixed_actions, exact_preregistered_reasons=fixed_reasons,
        exact_terminal_support=all(tuple(x["n"] for x in r[k]["typed"]["groups"]) == v
                                   for k, v in counts.items()),
        low_vs_prior_projection=all(abs(v-.05) <= TOL for k in ("F", "E", "N")
                                    for v in r[k]["legacy_group"]+[r[k]["legacy_pooled"]]),
        low_vs_prior_basis=all(x["basis"] == PRESENT for x in r["F"]["typed"]["groups"])
                           and all(x["basis"] == UNKNOWN for k in ("E", "N") for x in r[k]["typed"]["groups"]),
        partial_not_pooled=all(r[k]["typed"]["pooled"]["basis"] == PRESENT
                               and any(x["basis"] == UNKNOWN for x in r[k]["typed"]["groups"])
                               for k in ("M0", "M1", "ML", "S")),
        mixed_provisional=all(r[k]["decisions"][0]["candidate"]["candidate_group"] == g
                              and not r[k]["decisions"][0]["candidate"]["all_groups_supported"]
                              for k, g in (("M0", 0), ("M1", 1))),
        sparse_conditional=r["S"]["typed"]["groups"][0]["n"] == 1
                           and r["S"]["typed"]["groups"][0]["basis"] == PRESENT,
        exact_profit_tie=r["T"]["decisions"][0]["candidate"]["supported_top_tie"]
                         and not r["T"]["decisions"][1]["candidate"]["supported_top_tie"],
        no_query_or_global_claim=all(not d["candidate"]["query_authorized"]
                                     and not d["candidate"]["global_optimality_claim"]
                                     for x in rows for d in x["decisions"]))


def run(folder):
    report = dict(prereg=PRE, source_base=BASE, tolerance=TOL,
                  fixed_coeff=COEFF, prices=[str(p) for p in PRICES],
                  stage="source", rows=[], passed=False)
    try:
        assert folder.is_dir() and sys.version_info[:3] == (3, 12, 2)
        report["source_hashes_before"] = source_hashes()
        assert report["source_hashes_before"] == SOURCES
        sys.path.insert(0, str(ROOT))
        import numpy as np
        from genesis_lite.world import self_assess, subgoals
        assert Path(self_assess.__file__).resolve() == ROOT / "genesis_lite/world/self_assess.py"
        assert Path(subgoals.__file__).resolve() == ROOT / "genesis_lite/world/subgoals.py"
        report.update(stage="fixtures", python=sys.version.split()[0], numpy=np.__version__)
        for name, sequence in FIXTURES.items():
            report["rows"].append(fixture(np, self_assess.ErrorForecast, subgoals.choose, name, sequence))
        rows = report["rows"]
        denominators = dict(fixtures=len(rows), batches=sum(len(x["declared_batches"]) for x in rows),
                            slots=sum(x["slots"] for x in rows), received=sum(x["received"] for x in rows),
                            missing=sum(x["missing"] for x in rows),
                            terminal_support=sum(x["typed"]["pooled"]["n"] for x in rows),
                            decisions=sum(len(x["decisions"]) for x in rows))
        report["denominators"] = denominators
        report["fixture_controls"] = controls(rows)
        report["source_hashes_after"] = source_hashes()
        report["gates"] = dict(
            denominators=denominators == dict(fixtures=9, batches=12, slots=4800,
                                             received=2201, missing=2599, terminal_support=1801, decisions=18),
            source_unchanged=report["source_hashes_after"] == SOURCES,
            exact_readout_and_actions=all(all(x["gates"].values()) for x in rows),
            explicit_controls=all(report["fixture_controls"].values()))
        report.update(stage="complete", passed=all(report["gates"].values()))
    except Exception as e:
        report.update(error_type=type(e).__name__, error_message=str(e)[:512])
    payload = (json.dumps(report, sort_keys=True, separators=(",", ":"), allow_nan=False)+"\n").encode()
    assert len(payload) <= 512*1024
    with (folder/"result.json").open("xb") as f:
        f.write(payload)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(run(Path(sys.argv[1])))

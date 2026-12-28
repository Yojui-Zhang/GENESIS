"""Exact offline valuation by observable classes, independent of the analytic count formula."""
import argparse
from collections import defaultdict
from dataclasses import asdict
from fractions import Fraction as F
from hashlib import sha256
import json
from pathlib import Path

from d2_data import CASES, DEV, DISPOSITIONS, exact_atoms, series

W, Z, S, Y, M, N = 1, 2, 3, 4, 5, 6
ZERO = F(0)


def visible(warm, memory):
    return warm if memory == "full" else warm[-1:] if memory == "last" else ()


def evidence(row, q):
    # q=-1 reads both passive reports; q=2 is no query (not offered to an active q=0/1).
    if q == 2:
        return ("not_asked",)
    if row[M] != "value":
        return (None, None) if q == -1 else (row[M],)
    return row[S] if q == -1 else row[S][q]


def evaluate(rows, memory, rule, frozen_choice=None):
    """Upper bound using the exact measure, *not* an implemented decision-making actor.
    Choose the action BEFORE seeing its answer. Then condition on that action's answer alone.
    Integer masses by legal history, queried source and selected reply; every optimal tied
    query gets equal weight and a tied forecast abstains. No H or labels in the lookup key.
    """
    options = {"passive": (-1,), "unasked": (2,), "A": (0,), "B": (1,),
               "random": (0, 1), "best": (0, 1)}[rule]
    bins = defaultdict(lambda: defaultdict(lambda: defaultdict(lambda: [0, 0])))
    good = defaultdict(int)
    for row in rows:
        key, weight = visible(row[W], memory), row[N]
        target = row[Z] if rule == "passive" else row[Y]
        for q in options:
            bins[key][q][evidence(row, q)][target] += weight
            good[key, q] += weight * (row[0] == q)
    total = defaultdict(F)
    selected = {}
    for key, actions in bins.items():
        payoff = {q: sum(max(v) for v in groups.values()) for q, groups in actions.items()}
        best = max(payoff.values())
        choices = (frozen_choice[key] if frozen_choice is not None else
                   tuple(q for q in options if rule == "random" or payoff[q] == best))
        assert choices and all(q in options for q in choices)
        selected[key] = choices
        p = F(1, len(choices))
        for q in choices:
            total["good"] += p * good[key, q]  # evaluator labels only after the policy is fixed
            for v0, v1 in actions[q].values():
                n = v0 + v1
                total["n"] += p * n
                total["brier_sum"] += p * F(v0 * v1, n)
                total["fee"] += p * n * (q in (0, 1))
                if v0 == v1:
                    total["unknown"] += p * n
                else:
                    total["right"] += p * max(v0, v1)
                    total["wrong"] += p * min(v0, v1)
    n = total["n"]
    assert n == sum(row[N] for row in rows)
    assert total["right"] + total["unknown"] + total["wrong"] == n
    return {"acc": (total["right"] + total["unknown"] / 2) / n,
            "brier": total["brier_sum"] / n, "cover": 1 - total["unknown"] / n,
            "fee": total["fee"] / n, "good": total["good"] / n}, selected


def symmetrize(rows, mode):
    """Two paired transformations per original atom, not additional roots."""
    for row in rows:
        yield row
        rr = list(row)
        if mode == "independent_target":
            rr[Y] = 1 - row[Y]
        else:
            rr[W] = tuple((b, a, c) if mode == "all" or i == 0 else (a, b, c)
                          for i, (a, b, c) in enumerate(row[W]))
        yield tuple(rr)


def exact_check():
    atoms = list(exact_atoms())
    n = sum(row[N] for row in atoms)
    assert len(atoms) == 6144 and n == 2**4 * 4**7 * 8
    masses = {row[:-1]: row[N] for row in atoms}
    null_twins = 0
    for h, warm, z, (a, b), y, mask, count in atoms:
        swapped = tuple((b1, a1, c) for a1, b1, c in warm)
        assert masses[1-h, swapped, z, (b, a), y, mask] == count
        if mask != "value":
            twin = (h, warm, 1-z, (1-a, 1-b), 1-y, mask)
            assert masses[twin] == count
            for q in (0, 1, 2):
                assert evidence((h, warm, z, (a, b), y, mask), q) == evidence(twin, q)
            null_twins += 1
    yes = [r for r in atoms if r[M] == "value"]
    miss = [r for r in atoms if r[M] != "value"]
    conflict = [r for r in yes if r[S][0] != r[S][1]]
    assert F(sum(r[N] for r in conflict), n) == F(3, 8)
    print(f"exact: {len(atoms)} atoms / total integer mass {n}; null twin pairs "
          f"{null_twins // 2}; conflict mass 3/8 of all opportunities")
    expected = {
        ("active-value", "full", "best"): F(75, 128),
        ("active-value", "last", "best"): F(74, 128),
        ("active-value", "empty", "best"): F(72, 128),
        ("active-all", "full", "best"): F(289, 512),
        ("active-all", "last", "best"): F(286, 512),
        ("active-all", "empty", "best"): F(280, 512),
        ("passive-conflict", "full", "passive"): F(19, 32),
        ("passive-conflict", "last", "passive"): F(18, 32),
        ("passive-conflict", "empty", "passive"): F(1, 2),
    }
    # Subgroups are revealed AFTER the expenditure. Condition forecasts on that reply,
    # but do not reselect a source knowing we ended up in the missing/value subgroup.
    joint = {mem: evaluate(atoms, mem, "best")[1] for mem in ("full", "last", "empty")}
    for group, data, rules in (("active-value", yes, ("best", "A", "B", "random", "unasked")),
                                ("active-all", atoms, ("best", "A", "B", "random", "unasked")),
                                ("active-missing", miss, ("best",)),
                                ("passive-conflict", conflict, ("passive",)),
                                ("passive-all", atoms, ("passive",))):
        for rule in rules:
            for memory in ("full", "last", "empty") if rule in ("best", "passive") else ("full",):
                lock = joint[memory] if rule == "best" and group in ("active-value", "active-missing") else None
                val, choice = evaluate(data, memory, rule, lock)
                if lock is not None:
                    assert choice == lock
                if (group, memory, rule) in expected:
                    assert val["acc"] == expected[group, memory, rule]
                if group == "active-missing":
                    assert val["cover"] == 0 and val["acc"] == F(1, 2) and val["fee"] == 1
                if group in ("active-value", "active-missing") and rule == "best":
                    assert val["good"] == {"full": F(11, 16), "last": F(5, 8),
                                           "empty": F(1, 2)}[memory]
                    if memory == "full":
                        assert choice[((0, 1, 0), (0, 0, 0))] == (0,)
                        assert choice[((1, 0, 0), (0, 0, 0))] == (1,)
                print(group, memory, rule, *(f"{k}={v}" for k, v in val.items()))
    for mode, target in (("earliest", F(74, 128)), ("all", F(72, 128)),
                          ("independent_target", F(1, 2))):
        v, _ = evaluate(list(symmetrize(yes, mode)), "full", "best")
        assert v["acc"] == target
        print("negative", mode, "active-value acc", v["acc"], "coverage", v["cover"])
    # Compact receipt per entire raw warm transcript, not a made-up confidence sample.
    parts = defaultdict(list)
    for row in atoms:
        parts[row[W]].append(row)
    lines = ["warm_A0B0C0A1B1C1\tmass\tvalid_mass\tconflict_mass\tarefused_mass\tatimeout_mass"
             "\tactive_best_accuracy\tquery_choices\tA_accuracy\tB_accuracy\tpaid_coverage"
             "\tpaid_brier\tpassive_all_accuracy"]
    for warm, records in sorted(parts.items()):
        weight = sum(x[N] for x in records)
        ds = [sum(x[N] for x in records if x[M] == kind) for kind in DISPOSITIONS]
        assert ds == [weight*3//4, weight//8, weight//8]  # same public prefix at every disposition
        cm = sum(x[N] for x in records if x[M] == "value" and x[S][0] != x[S][1])
        val, choice = evaluate(records, "full", "best")
        fixed = [evaluate(records, "full", q)[0]["acc"] for q in ("A", "B")]
        pas = evaluate(records, "full", "passive")[0]
        qs = "".join("AB"[q] for q in choice[warm])
        # Independent comparison: direct source counts vs. the privacy-projected Bayes table.
        d = sum((a == c) - (b == c) for a, b, c in warm)
        assert qs == ("A" if d > 0 else "B" if d < 0 else "AB")
        label = "".join(str(v) for triple in warm for v in triple)
        lines.append("\t".join(map(str, (label, weight, ds[0], cm, ds[1], ds[2],
                                          val["acc"], qs, *fixed, val["cover"], val["brier"], pas["acc"]))))
    assert len(parts) == 64
    return "\n".join(lines) + "\n"


def series_check():
    lines = ["seed\troot\tcase\tmirror\tdecisions\tvalue\trefused\ttimeout\tmissing_outcomes"
             "\ttrue_pulses\tquiet_pulses\tmax_pending\tsha256_evaluator_record"]
    for seed in DEV:
        for idx in range(16):
            ref = series(seed, idx, "stable")
            for case in CASES:
                default = series(seed, idx, case)
                for mirror in (False, True):
                    stream = series(seed, idx, case, mirror)
                    warm, test = stream.opportunities[:2], stream.opportunities[2:]
                    assert len(test) == 16 and stream.neutral_ticks == (-2, -1)
                    assert max(x.due for x in warm) < min(stream.neutral_ticks) < test[0].opened
                    assert stream.alarms == ref.alarms
                    opened = {x.opened for x in test}
                    scenarios = zip(stream.opportunities, default.opportunities, ref.opportunities)
                    last_due = {}
                    for x, raw, stable in scenarios:
                        # Verify the actor-visible query offer never contains outcome, label or potential.
                        assert x.opened == stable.opened and x.due == stable.due
                        if not x.warm:
                            assert x.opening("active") == stable.opening("active") == (
                                "offer", x.slot, x.generation, 0, 1, x.deadline-x.opened)
                            for q in (0, 1):
                                status, slot, seq, src, val = x.paid(q)
                                assert (slot, seq, src) == (x.slot, x.generation, q)
                                assert val == (x.claims[q] if status == "value" else None)
                        assert x.local_z == stable.local_z and x.local_y == stable.local_y
                        assert x.claims == (raw.claims[::-1] if mirror else raw.claims)
                        assert 0 <= x.slot < 4 and x.generation in (0, 1)
                        if x.slot in last_due:
                            due, seq = last_due[x.slot]
                            assert due < x.opened and seq != x.generation
                        last_due[x.slot] = x.due, x.generation
                        for arm in ("active", "passive"):
                            expected = x.local_z if x.warm or arm == "passive" else x.local_y
                            assert x.receipt(arm)[-1] == (None if x.missing_receipt else expected)
                    assert len(opened) == 16 and all(3 <= b-a <= 5 for a, b in zip(sorted(opened), sorted(opened)[1:]))
                    assert sum(x.warm for x in stream.opportunities) == 2
                    if case == "no_reply":
                        assert all(x.disposition != "value" for x in test)
                    counts = [sum(x.disposition == m for x in test) for m in DISPOSITIONS]
                    max_pending = max(sum(y.opened <= x.opened < y.due for y in stream.opportunities)
                                      for x in stream.opportunities)
                    assert max_pending <= 2
                    packed = json.dumps(asdict(stream), separators=(",", ":"), sort_keys=True).encode("ascii")
                    digest = sha256(packed).hexdigest()
                    real = len(opened.intersection(stream.alarms))
                    fields = (seed, idx, case, int(mirror), len(test), *counts,
                              sum(x.missing_receipt for x in test), real, len(stream.alarms)-real,
                              max_pending, digest)
                    lines.append("\t".join(map(str, fields)))
    try:
        series(31013, 0, "stable")
    except ValueError:
        pass
    else:
        raise AssertionError("transfer seed registry accidentally open")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true", help="create new receipts only, never overwrite")
    args = parser.parse_args()
    root = Path(__file__).resolve().parent
    tables = {"d2_exact.tsv": exact_check(), "d2_streams.tsv": series_check()}
    if args.write and any((root / name).exists() for name in tables):
        raise FileExistsError("refuse to overwrite a receipt")
    for name, table in tables.items():
        path = root / name
        if args.write:
            with path.open("x", encoding="ascii", newline="") as output:
                output.write(table)
        elif path.read_bytes() != table.encode("ascii"):
            raise ValueError("receipt differs: " + name)
        print(name, len(table.splitlines())-1, "rows", sha256(table.encode("ascii")).hexdigest())


if __name__ == "__main__":
    main()

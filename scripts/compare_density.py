"""B18/B19. Offline paired comparison, including all attempts in the cost."""
import argparse
from collections import Counter
import json
import hashlib
from pathlib import Path
from statistics import mean

from genesis_lite.gre.data import digest
from genesis_lite.io import atomic_bytes
if __package__:
    from .compare_sheet_fans import clean
else:
    from compare_sheet_fans import clean

PILOT = "rand_1LEED0NHXS"


def evidence_digest(doc):
    """Freeze geometry, labels, versions and scores independently of host timings."""
    cost = {"scan_wall_ms", "decode_wall_ms", "ms", "peak_kib"}
    rows = [{k: v for k, v in r.items() if k not in cost} for r in doc["cases"]]
    raw = json.dumps([doc["binary"], doc.get("cohort"), rows], sort_keys=True, allow_nan=False)
    return hashlib.sha256(raw.encode()).hexdigest()


def retry(low, *, single=None, rescan=False, unlocked=False):
    """Only output geometry and explicit external permissions can trigger a retry."""
    return (single is True and rescan is True and unlocked is True
            and "rejected" not in low and low["pieces"] > 1)


def accept(high):
    return ("rejected" not in high and high["pieces"] == 1
            and high["intersection_pairs"] == high["nonmanifold_vertices"] == 0)


def summary(rows, attempts):
    visible = [r for r in rows if "rejected" not in r]
    clear = [r for r in rows if not r["reference"]["intersection_pairs"]]
    scan = sum(r["scan_wall_ms"] for r in attempts)
    decode = sum(r.get("decode_wall_ms", 0) for r in attempts)
    return dict(n=len(rows), clean=sum(map(clean, rows)),
                rejects=dict(Counter(r["rejected"] for r in rows if "rejected" in r)),
                fragments=sum(r["pieces"] != r["reference_pieces"] for r in visible),
                intersections=sum(r["intersection_pairs"] > 0 for r in visible),
                nonmanifold=sum(r["nonmanifold_vertices"] > 0 for r in visible),
                f5=mean(r["f5"] for r in rows), legal_f5=mean(r["f5"] if clean(r) else 0 for r in rows),
                clear_n=len(clear), clear_clean=sum(map(clean, clear)),
                clear_rejects=sum("rejected" in r for r in clear), clear_f5=mean(r["f5"] for r in clear),
                attempts=len(attempts), hits=sum(r.get("hits", 0) for r in attempts),
                scan_ms=scan, decode_ms=decode, total_ms=scan+decode,
                peak_kib=max((r["peak_kib"] for r in attempts if "rejected" not in r), default=None))


def change(low, selected):
    gains, losses, rejects, intersections = [], [], [], []
    for a, b in zip(low, selected, strict=True):
        if clean(b) and not clean(a):
            gains.append(a["id"])
        if clean(a) and not clean(b):
            losses.append(a["id"])
        if "rejected" not in a and "rejected" in b:
            rejects.append(a["id"])
        if not a.get("intersection_pairs") and b.get("intersection_pairs"):
            intersections.append(a["id"])
    return dict(gains=gains, losses=losses, new_rejects=rejects, new_intersections=intersections)


def compare(low, high):
    pairs = list(zip(low, high, strict=True))
    if not pairs or len({r["id"] for r in low}) != len(pairs):
        raise ValueError("empty or duplicate cohort")
    selected, tried, fallback = [], [], []
    for a, b in pairs:
        if (a["grid"] != 64 or b["grid"] != 128 or
                any(a[k] != b[k] for k in ("id", "source", "model", "seed", "reference", "reference_pieces"))):
            raise ValueError("unmatched density pair")
        if a["reference_pieces"] != 1:
            raise ValueError("single-component scenario inapplicable")
        chosen = a
        if retry(a, single=True, rescan=True, unlocked=True):
            tried.append(b)
            if accept(b):
                chosen = b
            else:
                fallback.append(a["id"])
        selected.append(chosen)
    report = dict(A=summary(low, low), B=summary(high, high), C=summary(selected, low+tried),
                  retries=[b["id"] for b in tried], fallback=fallback)
    for arm, result in [("B", high), ("C", selected)]:
        metrics = report[arm]
        metrics.update(change(low, result))
        metrics["passes"] = bool(not metrics["losses"] and not metrics["new_rejects"]
                                 and not metrics["new_intersections"] and metrics["gains"]
                                 and not metrics["clear_rejects"] and metrics["clear_f5"] >= .98
                                 and (arm == "B" or metrics["total_ms"] < report["B"]["total_ms"]))
    return report


def evaluate(rows):
    if len(rows) != 120:
        raise ValueError("incomplete trial")
    reports, observations = [], {}
    for seed in (17, 29, 43):
        group = [r for r in rows if r["seed"] == seed]
        low, high = ([r for r in group if r["grid"] == g] for g in (64, 128))
        if len(low) != 20 or PILOT not in {r["id"] for r in low} or len({r["model"] for r in group}) != 1:
            raise ValueError("wrong seed or cohort")
        for r in group:
            key = r["id"], r["grid"]
            value = r["source"], r["payload"]
            if observations.setdefault(key, value) != value:
                raise ValueError("different seed observations")
        main = compare(low, high)
        other = compare(*[[r for r in arm if r["id"] != PILOT] for arm in (low, high)])
        for arm in ("B", "C"):
            main[arm]["passes"] &= bool(other[arm]["gains"])
        reports.append(dict(seed=seed, all=main, other19=other))
    if len(observations) != 40:
        raise ValueError("changed assets")
    return dict(runs=reports, eligible={arm: all(d["all"][arm]["passes"] for d in reports)
                                       for arm in ("B", "C")})


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("audit", type=Path)
    p.add_argument("out", type=Path)
    args = p.parse_args()
    if args.out.exists():
        p.error("new report path required")
    sha = digest(args.audit)
    doc = json.loads(args.audit.read_text())
    report = evaluate(doc["cases"])
    if digest(args.audit) != sha:
        raise ValueError("audit changed")
    atomic_bytes(args.out, json.dumps(dict(audit=sha, **report), allow_nan=False, indent=2).encode())
    print(report["eligible"])

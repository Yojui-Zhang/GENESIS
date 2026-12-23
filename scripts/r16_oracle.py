"""Independent R16 public engineering oracle; stdlib only, never a runtime input."""
import argparse
import json
import re
import sys
from decimal import Decimal
from fractions import Fraction as F
from pathlib import Path

DEFAULT_R6 = Path(__file__).resolve().parents[1] / "docs/results_reuse/r6_live.json"
R6_SOURCE = "95e447c35157f88ab1ca59f4ff46805253a35ccc14a35e9bc8d0add18ad7b800"
SEEDS = (17, 29, 43)
RADII = (F(82, 100), F(116, 100))
PITCH, FIXED, GAP, TOL_M = F(2, 23), F(115, 100), F(6, 100), F(1, 10**10)


def r6_reconstruction(source):
    """Archived mesh capacities are judge-only, never a section-sensor input."""
    blob = json.loads(Path(source).read_text(encoding="ascii"), parse_float=Decimal)
    if blob.get("manifest") != R6_SOURCE:
        raise ValueError("unexpected public generator manifest")
    found, excluded = {}, []
    for row in blob["rows"]:
        if row["status"] != "PASS":
            if "capacity_m" in row or "probe_pass" in row:
                raise ValueError("control supplied an unexpected gauge result")
            excluded.append((row["seed"], F(row["radius"]), row["status"]))
            continue
        seed, radius = row["seed"], F(row["radius"])
        key = (seed, radius)
        if key in found:
            raise ValueError("duplicate R6 row")
        c = F(row["capacity_m"])
        request_margin = c - (radius + GAP) * PITCH
        fixed_space = c - FIXED * PITCH
        fixed_margin = fixed_space - GAP * PITCH
        result = fixed_margin > TOL_M
        if type(row["probe_pass"]) is not bool or result != row["probe_pass"]:
            raise ValueError("R6 fixed-probe mismatch")
        if request_margin <= TOL_M or abs(request_margin - F(row["margin_m"])) > TOL_M:
            raise ValueError("R6 request-margin mismatch")
        if F(row["error_m"]) != 0:
            raise ValueError("R6 archived comparison error changed")
        found[key] = (seed, radius, c, request_margin, fixed_space, fixed_margin,
                      "PASS" if result else "FAIL")
    if set(found) != {(s, r) for s in SEEDS for r in RADII}:
        raise ValueError("missing or unexpected R6 row")
    if sorted(excluded) != [(17, FIXED, "FAIL"), (17, FIXED, "UNVERIFIED")]:
        raise ValueError("incomplete R6 control accounting")
    return [found[key] for key in sorted(found)]


def print_r6(source):
    print("seed\trequest_cells\tcapacity_m\trequest_margin_m\tfixed_space_m\tfixed_margin_m\tfixed_status")
    for row in r6_reconstruction(source):
        print(*row, sep="\t")


class BatchError(ValueError):
    """An unpairable batch has no usable output."""


def read_cases(stream):
    records, ids = [], set()
    while True:
        line = stream.readline(1026)  # at most 1024 payload bytes plus LF
        if line == b"":
            break
        raw = line.removesuffix(b"\n")
        if len(records) == 64 or len(raw) > 1024:
            raise BatchError("batch limit")
        tokens = [t for t in raw.split(b" ") if t]
        if not tokens or not re.fullmatch(rb"[a-z0-9_]{1,32}", tokens[0]):
            raise BatchError("missing or invalid id")
        ident = tokens[0].decode("ascii")
        if ident in ids:
            raise BatchError("duplicate id")
        ids.add(ident)
        info = None
        if len(tokens) >= 7 and all(t.isdigit() for t in tokens[1:]):
            n, step, err, radius, gap, cover, *y = map(int, tokens[1:])
            if (2 <= n == len(y) <= 33 and 0 < step <= 10**9 and step % 2 == 0
                and 0 < radius <= 10**9 and err <= 10**9 and gap <= 10**9
                and cover in (0, 1) and max(y) <= 10**9
                and all(abs(y[i] - y[j]) <= step * (j - i) + 2 * err
                        for i in range(n) for j in range(i+1, n))):
                info = (step, err, radius, gap, cover, tuple(y))
        records.append((ident, info))
    return records


def exact(step, err, y):
    """Extrema of the profile minimum, in nm. Fractions preserve half-nm intersections."""
    floors = []
    for k in range(len(y)-1):
        # x relative to left sample k; all left cones are a-x, right cones b+x.
        a = max(y[i]-err-(k-i)*step for i in range(k+1))
        b = max(y[j]-err-(j-k)*step for j in range(k+1, len(y)))
        x = min(F(step), max(F(0), F(a-b, 2)))
        floors.append(max(F(0), a-x, b+x))
    return min(floors), F(min(y)+err)


def decide(lower, upper, target):
    # Exact half-nm extrema; preserve 0.1 nm tolerance even on the exact side.
    threshold = target + F(1, 10)
    return "PASS" if lower > threshold else "FAIL" if upper <= threshold else "UNKNOWN"


def derive(info):
    if info is None:
        return ("REJECT", "-", "-", "INVALID"), ("-", "-", "REJECT", "impossible_or_malformed")
    step, err, radius, gap, cover, y = info
    if not cover:
        return ("UNKNOWN", "-", "-", "UNCOVERED"), ("-", "-", "UNKNOWN", "no_cover_certificate")
    low, high = exact(step, err, y)
    L, U = max(0, min(y)-err-step//2), min(y)+err
    target = radius + gap
    status, exact_status = decide(L, U, target), decide(low, high, target)
    reasons = {"PASS": "LOWER", "FAIL": "UPPER", "UNKNOWN": "OVERLAP"}
    evidence = {"PASS": "every_feasible_profile_passes", "FAIL": "every_feasible_profile_fails",
                "UNKNOWN": "both_extremal_profiles_feasible"}
    if not (L <= low <= high <= U) or (status != "UNKNOWN" and status != exact_status):
        raise RuntimeError("unsound contract decision")
    return (status, str(L), str(U), reasons[status]), (str(low), str(high), exact_status, evidence[exact_status])


def judge(stream, output_mode):
    records = read_cases(stream)   # validate all batch identities before emitting any row
    outputs = [(ident, *derive(info)) for ident, info in records]
    if output_mode == "expected":
        return [" ".join((i, *contract)) for i, contract, _ in outputs]
    return ["case_id\texact_lower_nm\texact_upper_nm\texact_status\tbasis"] + [
        "\t".join((i, *envelope)) for i, _, envelope in outputs]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    subs = p.add_subparsers(dest="mode", required=True)
    r6 = subs.add_parser("r6")
    r6.add_argument("--source", type=Path, default=DEFAULT_R6)
    for mode in ("expected", "oracle"):
        case_parser = subs.add_parser(mode)
        case_parser.add_argument("--input", type=Path, help="measurement batch; defaults to stdin")
    args = p.parse_args()
    try:
        if args.mode == "r6":
            print_r6(args.source)
        elif args.input:
            with args.input.open("rb") as stream:
                for line in judge(stream, args.mode):
                    print(line)
        else:
            for line in judge(sys.stdin.buffer, args.mode):
                print(line)
    except (KeyError, ValueError, OSError) as exc:
        print(f"invalid evidence: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

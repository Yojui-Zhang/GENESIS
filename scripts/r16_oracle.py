"""Independent R16 public engineering oracle; stdlib only, never a runtime input."""
import argparse
import json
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


def main():
    p = argparse.ArgumentParser(description=__doc__)
    subs = p.add_subparsers(dest="mode", required=True)
    r6 = subs.add_parser("r6")
    r6.add_argument("--source", type=Path, default=DEFAULT_R6)
    args = p.parse_args()
    try:
        print_r6(args.source)
    except (KeyError, ValueError, OSError) as exc:
        print(f"invalid evidence: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

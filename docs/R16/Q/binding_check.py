"""S2 independent readback of simulated evidence dependencies; no Genesis runtime."""
from dataclasses import dataclass, replace
from fractions import Fraction as F
import argparse
import importlib.util
from pathlib import Path


QDIR = Path(__file__).resolve().parent
ROOT = QDIR.parents[2]
spec = importlib.util.spec_from_file_location("q_s1", ROOT / "scripts/r16_oracle.py")
q = importlib.util.module_from_spec(spec)
spec.loader.exec_module(q)


@dataclass(frozen=True)
class Context:
    ident: str = "fixture-observer-a"
    object_id: str = "specimen-a"
    mesh: str = "shape-a"
    axis: str = "+axial"
    scale: str = "nm-1"
    cover: str = "full-section-certificate-a"
    calibration: str = "calibration-a"
    now: int = 2
    view: str = "side"
    target: tuple = (900, 100)


@dataclass(frozen=True)
class Receipt:
    origin: Context
    start: int
    until: int
    low: int
    high: int


def assess(receipt, new):
    old = receipt.origin
    if new.ident != old.ident:
        return "DENY", 0, "no_read_authority", None
    if not receipt.start <= new.now < receipt.until:
        return "INVALIDATE", 0, "outside_valid_period", None
    for field in ("object_id", "mesh", "axis", "scale", "cover", "calibration"):
        if getattr(new, field) != getattr(old, field):
            return "INVALIDATE", 0, "changed_"+field, None
    status = q.decide(receipt.low, receipt.high, sum(new.target))
    if new.target != old.target:
        return "RECOMPUTE", 1, "recompute_new_target_from_interval", status
    return "REUSE", 1, "same_valid_interval", status


def cases():
    with (QDIR / "cases.txt").open("rb") as source:
        return dict(q.read_cases(source))


def verify():
    fixtures = cases()
    original = fixtures["q01"]
    contract, _ = q.derive(original)
    ctx = Context()
    receipt = Receipt(ctx, 1, 5, int(contract[1]), int(contract[2]))
    # Declared policy expectations, separate from the generic dependency checker.
    changes = [
        ("same", {}, "REUSE"), ("view", {"view":"above"}, "REUSE"),
        ("goal", {"target":(1010,100)}, "RECOMPUTE"),
        ("mesh", {"mesh":"shape-b"}, "INVALIDATE"),
        ("axis", {"axis":"tilted"}, "INVALIDATE"), ("scale", {"scale":"nm-2"}, "INVALIDATE"),
        ("coverage", {"cover":"partial"}, "INVALIDATE"),
        ("calibration", {"calibration":"calibration-b"}, "INVALIDATE"),
        ("expired", {"now":5}, "INVALIDATE"), ("reader", {"ident":"other"}, "DENY")]
    rows = []
    replay = []
    for case_id, updates, expected in changes:
        candidate = replace(ctx, **updates)
        actual, reused, reason, obtained = assess(receipt, candidate)
        assert actual == expected, (case_id, expected, actual)
        assert reused == int(expected in ("REUSE", "RECOMPUTE")), case_id
        if reused:
            fresh = (*original[:2], *candidate.target, *original[4:])
            retraced = q.derive(fresh)[0][0]
            assert obtained == retraced, (case_id, obtained, retraced)
            replay.append(obtained)
        else:
            assert obtained is None, case_id
        rows.append((case_id, expected, actual, reused, reason))
    assert replay == ["PASS", "PASS", "FAIL"], replay
    # Same mesh hash need not imply access to a different physical object's evidence.
    assert assess(receipt, replace(ctx,object_id="other"))[:2] == ("INVALIDATE",0)
    assert assess(receipt, replace(ctx,now=0))[:2] == ("INVALIDATE",0)
    denied = assess(receipt, replace(ctx,ident="other",now=6,mesh="changed"))
    assert denied[:2] == ("DENY",0) and denied[-1] is None  # no existence feedback
    comparisons = 0
    for ident, info in fixtures.items():
        if not info or not info[4]:
            continue
        step, error, radius, gap, cover, y = info
        prev = q.derive(info)
        for extra in [1,10,200]:
            cur = q.derive((step,error+extra,radius,gap,cover,y))
            for oldrow, newrow, si, li, ui in [(prev[0],cur[0],0,1,2),(prev[1],cur[1],2,0,1)]:
                assert F(newrow[li]) <= F(oldrow[li]) and F(oldrow[ui]) <= F(newrow[ui]), ident
                assert newrow[si] == "UNKNOWN" or newrow[si] == oldrow[si], ident
            prev = cur
            comparisons += 1
    # Counterexample if the GLOBAL slope certificate is removed: all observed values
    # identical to q01, but an intersample dip violates the target and the slope bound.
    notch = lambda z: 1100 - 4*min(z,100-z) if z <= 100 else 1100
    assert tuple(notch(z) for z in (0,100,200)) == original[-1]
    assert notch(50) == 900 < sum(ctx.target)
    assert abs(notch(1)-notch(0)) > 1
    assert q.derive((*original[:4],0,original[-1]))[0] == ("UNKNOWN","-","-","UNCOVERED")
    checks = ["binding_rows=10/10", "reusable_interval_fresh_replay=3/3 (PASS PASS FAIL)",
              "invalidated_future_uses=6/6", "unauthorized_reads_denied=1/1",
              "additional_object_foredate_denied_reader_controls=3/3",
              f"widened_error_comparisons={comparisons}/{comparisons} (contract+exact)",
              "unsound_reuse=0", "uncovered_hidden_notch=UNKNOWN",
              "physical_sensor_certification=NOT_TESTED"]
    return rows, checks


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode",choices=("binding","checks"))
    mode = p.parse_args().mode
    rows, checks = verify()
    if mode == "binding":
        print("case_id","expected","actual","reused","reason",sep="\t")
        for row in rows:
            print(*row,sep="\t")
    else:
        for check in checks:
            print(check)


if __name__ == "__main__":
    main()

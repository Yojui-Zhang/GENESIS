"""Compare R4y reports offline, without running a study or asserting host identity.

A zero exit means the candidate matches the frozen local scientific results. It
does not authenticate the computer, prove independent execution, or promote G5.
Use --require-run-metrics when budgeting the complete build + study run; a
returned report alone measures only the Python study's time/RSS and its own size.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import stat
import sys


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "docs/results_reuse/r4y.json"
ARCHIVE_SHA256 = "8828cbd46a7fb17ce264e5035cca0bbfe6e3376035cb5a2eee767a0adf43e3d3"
ATOL = 1e-10
MAX_SECONDS = 180
MAX_RSS_KIB = 4 * 1024**2
MAX_BYTES = 32 * 1024**2
META = {"seconds", "rss_kib", "numpy"}


class InvalidReport(ValueError):
    """Bad input, incompatible scientific result, or a breached research budget."""


def _object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InvalidReport("duplicate JSON object key")
        result[key] = value
    return result


def _finite(token):
    value = float(token)
    if not math.isfinite(value):
        raise InvalidReport("non-finite JSON number")
    return value


def read_json(path, limit):
    path = Path(path)
    if path.is_symlink() or not stat.S_ISREG(path.stat().st_mode):
        raise InvalidReport("expected a regular non-symlink file")
    if path.stat().st_size > limit:
        raise InvalidReport("input file exceeds byte budget")
    with path.open("rb") as stream:
        data = stream.read(limit+1)
    if len(data) > limit:
        raise InvalidReport("input grew beyond byte budget")
    obj = json.loads(data.decode("utf-8"), object_pairs_hook=_object, parse_float=_finite,
                     parse_constant=_finite)
    if not isinstance(obj, dict):
        raise InvalidReport("expected a JSON object")
    return obj, hashlib.sha256(data).hexdigest(), len(data)


def _bounded_int(obj, key, high):
    val = obj.get(key)
    if type(val) is not int or not 0 < val <= high:
        raise InvalidReport(f"{key}: expected an integer in (0, {high}]")
    return val


def _bounded_seconds(obj, key):
    val = obj.get(key)
    if type(val) not in (float, int) or not 0 < val <= MAX_SECONDS:
        raise InvalidReport(f"{key}: must be positive and no more than {MAX_SECONDS}s")
    return val


def _runtime(doc):
    version = doc.get("numpy")
    if not isinstance(version, str) or not version.isascii() or not version.isprintable() or not 0 < len(version) <= 80:
        raise InvalidReport("numpy: invalid version metadata")
    return {"seconds": _bounded_seconds(doc, "seconds"),
            "rss_kib": _bounded_int(doc, "rss_kib", MAX_RSS_KIB), "numpy": version}


def _same_science(ref, observed):
    """Pinned shape defines typed counters, paths, decisions, and numeric tolerances."""
    scores = {"compared_leaves": 0, "float_leaves": 0, "max_abs_float_error": 0.,
              "max_error_path": None}

    def visit(x, y, p):
        if type(x) is dict:
            if type(y) is not dict or x.keys() != y.keys():
                raise InvalidReport(f"{p}: different object keys (missing, extra, or wrong type)")
            for k in x:
                visit(x[k], y[k], f"{p}.{k}")
        elif type(x) is list:
            if type(y) is not list or len(x) != len(y):
                raise InvalidReport(f"{p}: different array length or type")
            for i, (a, b) in enumerate(zip(x, y)):
                visit(a, b, f"{p}[{i}]")
        elif type(x) is float:
            # Integral JSON notation is allowed for floating-point scores only.
            if type(y) not in (int, float):
                raise InvalidReport(f"{p}: expected a numeric score")
            try:
                d = abs(x-y)
            except OverflowError:
                d = math.inf
            if not math.isfinite(d) or d > ATOL:
                raise InvalidReport(f"{p}: absolute numeric error exceeds {ATOL} (no relative tolerance)")
            if d > scores["max_abs_float_error"]:
                scores.update(max_abs_float_error=d, max_error_path=p)
            scores["float_leaves"] += 1
            scores["compared_leaves"] += 1
        else:
            # In particular True != 1 here, and 1.0 is not an integer counter.
            if type(x) is not type(y) or x != y:
                raise InvalidReport(f"{p}: different typed value (expected exact equality)")
            scores["compared_leaves"] += 1

    visit({k:v for k,v in ref.items() if k not in META},
          {k:v for k,v in observed.items() if k not in META}, "$")
    return scores


def verify_metrics(metrics, checksum, size, inner):
    """Check reported outer command metrics, not the identity of their author."""
    if set(metrics) != {"report_sha256", "wall_seconds", "max_rss_kib", "artifact_bytes", "cpu_threads"}:
        raise InvalidReport("whole-run metrics fields must match the documented schema")
    if metrics["report_sha256"] != checksum:
        raise InvalidReport("whole-run metrics not bound to candidate report_sha256")
    wall = _bounded_seconds(metrics, "wall_seconds")
    rss = _bounded_int(metrics, "max_rss_kib", MAX_RSS_KIB)
    total = _bounded_int(metrics, "artifact_bytes", MAX_BYTES)
    _bounded_int(metrics, "cpu_threads", 2)
    # GNU time may emit hundredths of a second. Its scope must include the child study.
    if wall + .01 < inner["seconds"] or rss < inner["rss_kib"] or total < size:
        raise InvalidReport("outer metrics cannot cover the reported inner study or report bytes")


def compare(candidate, metrics_path=None, require_metrics=False):
    ref, checksum, _ = read_json(ARCHIVE, MAX_BYTES)
    if checksum != ARCHIVE_SHA256:
        raise InvalidReport("archived es912 reference is not the pinned R4y result")
    observed, observed_checksum, size = read_json(candidate, MAX_BYTES)
    environment = _runtime(observed)
    stats = _same_science(ref, observed)
    metrics = None
    if metrics_path is not None:
        metrics, _, _ = read_json(metrics_path, 8192)
        verify_metrics(metrics, observed_checksum, size, environment)
    elif require_metrics:
        raise InvalidReport("whole-run metrics missing (Python-only time/RSS cannot substitute)")
    return dict(scientific_match=True, conditional_passed=observed["conditional_passed"],
                hidden_common_supported=observed["hidden_common_supported"],
                cases=sum(len(row["groups"]) for row in observed["rows"]),
                float_abs_tolerance=ATOL, **stats, baseline_report_sha256=checksum,
                candidate_report_sha256=observed_checksum, candidate_report_bytes=size,
                exact_copy_of_reference=observed_checksum == checksum,
                reference_runtime=_runtime(ref), candidate_runtime=environment,
                matching_numpy_version=ref["numpy"] == environment["numpy"],
                candidate_whole_run_metrics=("reported_within_limits_not_attested" if metrics_path is not None
                                             else "not_supplied_only_inner_study_checked"),
                candidate_reported_whole_run=metrics,
                reference_whole_run_metrics="not_revalidated_here_see_docs_R4Y_RESULTS",
                second_machine_verified=False)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("candidate", type=Path, help="R4y report.json; use the local archive only for a self-check")
    parser.add_argument("--run-metrics", type=Path,
                        help="JSON: report_sha256, wall_seconds, max_rss_kib, artifact_bytes, cpu_threads")
    parser.add_argument("--require-run-metrics", action="store_true",
                        help="non-zero exit unless complete reported resource evidence is supplied")
    args = parser.parse_args(argv)
    try:
        result = compare(args.candidate, args.run_metrics, args.require_run_metrics)
    except (ValueError, OSError, RecursionError) as exc:
        print(json.dumps({"comparison_ok": False, "error": str(exc), "second_machine_verified": False},
                         ensure_ascii=True), file=sys.stderr)
        return 1
    print(json.dumps(result, allow_nan=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

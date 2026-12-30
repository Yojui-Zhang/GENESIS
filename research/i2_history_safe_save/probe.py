"""H2 exact metadata-only ordinary JSON save guard probe; no world or Runtime."""
from __future__ import annotations

import hashlib
import importlib
import json
import os
from pathlib import Path
import sys
import sysconfig
import traceback
import warnings


ROOT = Path(__file__).resolve().parents[2]
FIT = "BUDGET_FIT"
EXCEEDED = "BUDGET_EXCEEDED"
UNKNOWN = "BUDGET_UNKNOWN"
PRIOR = '{"preserve":"舊資料"}'.encode("utf-8")
ABORT = "H2 deterministic writer abort before publication"


def emit(event, **fields):
    print(json.dumps(dict(event=event, **fields), ensure_ascii=False,
                     allow_nan=False), flush=True)


def require(test, message):
    if not test:
        raise RuntimeError(message)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def legacy(data):
    # Bytes used by the existing Runtime.save JSON branch; no Runtime import.
    return json.dumps(data, ensure_ascii=False, indent=2).encode()


def metadata(head, tick, frames, branches=()):
    return {
        "head": head,
        "tick": tick,
        "branches": {name: h for name, h, _ in branches},
        "branch_ticks": {name: q for name, _, q in branches},
        "keyframes": [{"head": h, "tick": q} for h, q in frames],
    }


def file_state(path):
    if not path.exists():
        return {"present": False, "sha256": None, "bytes_utf8": None}
    value = path.read_bytes()
    return {"present": True, "sha256": sha(value),
            "bytes_utf8": value.decode("utf-8")}


def contents(folder):
    return sorted(p.name for p in folder.iterdir())


def capture(action):
    caught_error = None
    with warnings.catch_warnings(record=True) as caught_warnings:
        warnings.simplefilter("always")
        try:
            action()
        except Exception as exc:
            caught_error = exc
    rows = [{"category": w.category.__name__, "message": str(w.message)}
            for w in caught_warnings]
    return caught_error, rows


def exception_data(exc):
    return {"type": None if exc is None else type(exc).__name__,
            "message": None if exc is None else str(exc)}


def budget_message(message, status, cap):
    return status in message and str(cap) in message


def save_case(role, scratch, label, data, cap, status, upper, exists, io, timeline):
    folder = scratch / label
    folder.mkdir(exist_ok=False)
    path = folder / "history.json"
    if exists:
        path.write_bytes(PRIOR)
    before_file = file_state(path)
    before_input = legacy(data)
    legacy_sha = sha(before_input)
    actual_classification = None
    if role == "C":
        classification_error = None
        try:
            actual_classification = timeline.history_budget(data, cap)
        except Exception as exc:
            classification_error = exc
        input_error = None
        try:
            after_classification = legacy(data)
        except Exception as exc:
            input_error, after_classification = exc, None
        if (classification_error is not None or actual_classification != (status, upper)
                or after_classification != before_input):
            emit("classification_failure", label=label, fixture=json.loads(before_input),
                 max_ticks=cap, expected_status=status, expected_upper=upper,
                 actual_classification=repr(actual_classification),
                 exception=exception_data(classification_error),
                 input_serialization_exception=exception_data(input_error),
                 input_ordered_before_sha256=legacy_sha,
                 input_ordered_after_sha256=None if after_classification is None else sha(after_classification),
                 input_unchanged=(before_input == after_classification))
            raise RuntimeError(label + " classification failed before save")
        action = lambda: timeline.save_timeline_json(path, data, cap)
    else:
        # Real original writer, not a fake history classifier or Runtime.
        action = lambda: io.atomic_bytes(path, legacy(data))
    error, warning_rows = capture(action)
    after_input = legacy(data)
    after_file = file_state(path)
    files = contents(folder)
    emit("save_case", label=label, fixture=data, max_ticks=cap,
         expected_status=status, expected_upper=upper,
         actual_classification=actual_classification,
         before=before_file, after=after_file,
         legacy_sha256=legacy_sha, input_ordered_before_sha256=legacy_sha,
         input_ordered_after_sha256=sha(after_input),
         input_unchanged=(before_input == after_input),
         exception=exception_data(error), warnings=warning_rows,
         remaining_entries=files,
         temporary_leftovers=[name for name in files if name != path.name])
    require(before_input == after_input, label + " input changed")
    require(files == [path.name], label + " unexpected temp/file entries")
    reject = role == "C" and exists and status != FIT
    if reject:
        require(type(error) is ValueError and
                budget_message(str(error), status, cap),
                label + " missing distinct nonfit rejection")
        message = str(error).lower()
        require(("new" in message and ("path" in message or "destination" in message))
                or ("increase" in message and "budget" in message),
                label + " no safe recovery guidance")
        require(after_file == before_file and not warning_rows, label + " rejected save changed data")
    else:
        require(error is None, label + " unexpected save error")
        require(path.read_bytes() == before_input and after_file["sha256"] == legacy_sha,
                label + " bytes differ from legacy")
        if role == "C" and not exists and status != FIT:
            require(len(warning_rows) == 1 and warning_rows[0]["category"] == "RuntimeWarning"
                    and budget_message(warning_rows[0]["message"], status, cap),
                    label + " missing archive warning")
            if status == UNKNOWN:
                message = warning_rows[0]["message"].lower()
                require("prove" in message or "proven" in message,
                        label + " unknown must describe lack of proof")
        else:
            require(not warning_rows, label + " unexpected save warning")


def no_clobber(role, scratch, io):
    folder = scratch / "G"
    folder.mkdir(exist_ok=False)
    path = folder / "history.json"
    path.write_bytes(PRIOR)
    before = file_state(path)
    payload = '{"replacement":"新資料"}'.encode("utf-8")
    payload_sha = sha(payload)
    if role == "B":
        action = lambda: io.atomic_bytes(path, payload)
    else:
        # Actual no-replace publication boundary, destination already exists.
        # No second thread/process, timing simulation, or monkeypatch.
        action = lambda: io.atomic_bytes(path, payload, replace=False)
    error, warning_rows = capture(action)
    after = file_state(path)
    files = contents(folder)
    emit("no_clobber", label="G", before=before, after=after,
         replacement_bytes_utf8=payload.decode("utf-8"),
         replacement_sha256=payload_sha, exception=exception_data(error),
         warnings=warning_rows, remaining_entries=files,
         temporary_leftovers=[name for name in files if name != path.name])
    require(not warning_rows and files == [path.name], "G warning/temp cleanup")
    if role == "B":
        require(error is None and path.read_bytes() == payload, "G original did not replace")
    else:
        require(type(error) is FileExistsError and after == before, "G no-clobber failed")


def writer_abort(role, scratch, io):
    folder = scratch / "H"
    folder.mkdir(exist_ok=False)
    path = folder / "history.json"
    path.write_bytes(PRIOR)
    before = file_state(path)
    partial = '{"partial":'.encode("utf-8")
    partial_observations = []

    def action():
        with io._writer(path) as stream:
            count = stream.write(partial)
            stream.flush()
            temps = [p for p in folder.iterdir() if p != path]
            require(count == len(partial) and len(temps) == 1 and
                    temps[0].suffix == ".tmp" and temps[0].read_bytes() == partial,
                    "H real temporary write not observed")
            require(file_state(path) == before, "H destination changed before publication")
            partial_observations.append({
                "temporary_name": temps[0].name,
                "written_bytes_utf8": partial.decode("utf-8"),
                "written_sha256": sha(partial), "write_count": count,
            })
            raise OSError(ABORT)

    error, warning_rows = capture(action)
    after = file_state(path)
    files = contents(folder)
    emit("writer_abort", label="H", before=before, after=after,
         partial_observations=partial_observations,
         exception=exception_data(error), warnings=warning_rows,
         remaining_entries=files,
         temporary_leftovers=[name for name in files if name != path.name])
    require(type(error) is OSError and str(error) == ABORT and
            len(partial_observations) == 1 and after == before and
            files == [path.name] and not warning_rows,
            "H original destination or temp cleanup failed")


def main():
    require(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
            and sys.flags.optimize == 0 and sys.version_info[:3] == (3, 12, 16),
            "unexpected runtime flags/version")
    require(sys.argv[1:] in (["B"], ["C"]), "expected role B or C")
    role = sys.argv[1]
    purelib = Path(sysconfig.get_path("purelib")).resolve(strict=True)
    tmp = Path(os.environ["TMPDIR"]).resolve(strict=True)
    expected_tmp = (Path(__file__).resolve().parent / ".scratch" / role).resolve(strict=True)
    require(tmp == expected_tmp and tmp.is_dir() and not any(tmp.iterdir()),
            "unexpected scratch root")
    require(purelib.is_dir() and not any(n.startswith("genesis_lite") for n in sys.modules),
            "missing dependencies or preloaded project")
    sys.path[:0] = [str(ROOT), str(purelib)]
    emit("environment", role=role, python=sys.version.split()[0],
         executable=sys.executable, root=str(ROOT), purelib=str(purelib))
    for name, version in (("numpy", "2.3.5"), ("pydantic", "2.13.4")):
        module = importlib.import_module(name)
        file = Path(module.__file__).resolve(strict=True)
        emit("dependency", module=name, version=module.__version__, file=str(file))
        require(module.__version__ == version and file.is_relative_to(purelib),
                "dependency version or origin mismatch")
    io = importlib.import_module("genesis_lite.io")
    timeline = importlib.import_module("genesis_lite.world.timeline")
    for module in (io, timeline):
        file = Path(module.__file__).resolve(strict=True)
        emit("source", module=module.__name__, file=str(file),
             sha256=sha(file.read_bytes()))
        require(file == ROOT.joinpath(*module.__name__.split(".")).with_suffix(".py"),
                "project source path mismatch")

    a = metadata("root", 3600, [("root", q) for q in range(0, 3601, 120)])
    b = metadata("root", 3601, [("root", q) for q in range(0, 3601, 120)]
                 + [("root", 3601)])
    c = metadata("root", 0, [("root", 0)], [("late", "root", 3601)])
    d = metadata("Q", 0, [("P", 0), ("Q", 0)],
                 [("p", "P", 1), ("q", "Q", 1)])
    e = metadata("root", 1, [("root", 0), ("root", 1)],
                 [("one", "root", 1), ("alias", "root", 1)])
    cases = [
        ("A", a, 3600, FIT, 3600, True),
        ("B", b, 3600, EXCEEDED, None, True),
        ("C", c, 3600, EXCEEDED, None, True),
        ("D", d, 1, UNKNOWN, 2, True),
        ("E", e, 1, FIT, 1, True),
        ("F_exceeded", b, 3600, EXCEEDED, None, False),
        ("F_unknown", d, 1, UNKNOWN, 2, False),
    ]
    for label, data, cap, status, upper, exists in cases:
        save_case(role, tmp, label, data, cap, status, upper, exists, io, timeline)
    no_clobber(role, tmp, io)
    writer_abort(role, tmp, io)
    require(not any(n == "genesis_lite.runtime" or n == "torch" or n.startswith("torch.")
                    for n in sys.modules), "unexpected runtime or torch module")
    require(sorted(p.name for p in tmp.iterdir()) == sorted(
        [label for label, *_ in cases] + ["G", "H"]), "unexpected scratch case directories")
    emit("summary", role=role, cases=8, observations=9,
         result="JSON_SAVE_BUDGET_GUARD_HELPER_PASS" if role == "C"
         else "EXPECTED_BASELINE_UNGUARDED_JSON_SAVE",
         existing_nonfit_rejected=3 if role == "C" else 0,
         nonfit_archive_warnings=2 if role == "C" else 0,
         no_clobber_rejected=role == "C", writer_abort_preserved=True)


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        emit("failure", exception=type(exc).__name__, message=str(exc),
             traceback=traceback.format_exc())
        raise SystemExit(1)

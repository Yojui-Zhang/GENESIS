"""Read the frozen R4y receipt only. Never run an experiment to test the checker."""
import json

import pytest

from scripts.compare_receipt_cross_calibration import (
    ARCHIVE, ARCHIVE_SHA256, ATOL, MAX_BYTES, MAX_RSS_KIB, InvalidReport,
    _same_science, compare, main, read_json, verify_metrics,
)


def write_report(path, doc):
    path.write_text(json.dumps(doc, allow_nan=False), encoding="utf-8")
    return path


def document():
    return json.loads(ARCHIVE.read_bytes())


def group(d):
    return d["rows"][0]["groups"]["0_both_bad_distinct"]


def test_original_cli_is_self_check_with_negative_result_and_no_host_claim(capsys):
    assert main([str(ARCHIVE)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out["cases"] == 54 and out["conditional_passed"] is True
    assert out["hidden_common_supported"] is False and out["exact_copy_of_reference"] is True
    assert out["second_machine_verified"] is False
    assert out["candidate_whole_run_metrics"] == "not_supplied_only_inner_study_checked"
    assert out["candidate_reported_whole_run"] is None
    assert "not_revalidated" in out["reference_whole_run_metrics"]
    assert out["float_leaves"] > 1000 and out["max_abs_float_error"] == 0


def test_distinct_metadata_and_small_scientific_difference_reported_but_no_host_claim(tmp_path):
    d = document()
    d["seconds"], d["numpy"], d["rss_kib"] = 17.5, "2.2.0", 60012
    g = group(d)["arms"]["cross"]["stable"]
    g["cost"] += .5 * ATOL
    out = compare(write_report(tmp_path/"candidate.json", d))
    assert out["scientific_match"] and out["matching_numpy_version"] is False
    assert out["exact_copy_of_reference"] is False and out["second_machine_verified"] is False
    assert out["max_error_path"].endswith(".0_both_bad_distinct.arms.cross.stable.cost")
    assert 0 < out["max_abs_float_error"] <= ATOL


@pytest.mark.parametrize("change", [
    lambda d: d.update(protocol_sha256="not-the-protocol"),
    lambda d: d["sources"].pop(next(iter(d["sources"]))),
    lambda d: d["sources"].update({"scripts/test_phase4.sh": "changed-source"}),
    lambda d: d["rows"].reverse(),
    lambda d: d["seeds"].reverse(),
    lambda d: d["rows"][0]["groups"].pop("0_one_bad"),
    lambda d: group(d)["arms"]["cross"].update(unregistered_number=12),
    lambda d: group(d)["arms"]["cross"].update(stable_wrong_repair=8.0),
    lambda d: group(d)["arms"]["cross"].update(first_correct_delay_from_batch9=0),
    lambda d: group(d)["arms"]["cross"]["reason"].pop(),
    lambda d: group(d)["arms"]["cross"]["stable"].update(cost=.76),
    lambda d: d.update(hidden_common_supported=0),
    lambda d: group(d)["diagnostic"].update(no_wrong_repair=True),
])
def test_reject_missing_misordered_or_changed_scientific_record(tmp_path, change):
    d = document()
    change(d)
    with pytest.raises(InvalidReport):
        compare(write_report(tmp_path/"candidate.json", d))


@pytest.mark.parametrize("field,value", [
    ("seconds",181), ("seconds",0), ("seconds",False), ("rss_kib",MAX_RSS_KIB+1),
    ("rss_kib",10.5), ("numpy",""), ("numpy", None),
])
def test_candidate_metadata_is_not_a_scientific_leaf_but_has_its_own_checks(tmp_path, field, value):
    d = document()
    d[field] = value
    with pytest.raises(InvalidReport):
        compare(write_report(tmp_path/"candidate.json", d))


def test_local_resource_envelope_self_check_never_establishes_independence(tmp_path):
    sidecar = {"report_sha256": ARCHIVE_SHA256, "wall_seconds": 19.95,
               "max_rss_kib": 264764, "artifact_bytes": 1460555, "cpu_threads": 2}
    m = write_report(tmp_path/"outer.json", sidecar)
    out = compare(ARCHIVE, m, require_metrics=True)
    assert out["candidate_whole_run_metrics"] == "reported_within_limits_not_attested"
    assert out["candidate_reported_whole_run"] == sidecar and out["second_machine_verified"] is False
    with pytest.raises(InvalidReport, match="missing"):
        compare(ARCHIVE, require_metrics=True)


@pytest.mark.parametrize("field,value", [
    ("report_sha256","wrong"), ("wall_seconds",180.1), ("max_rss_kib",MAX_RSS_KIB+1),
    ("artifact_bytes",MAX_BYTES+1), ("cpu_threads",3), ("cpu_threads",True),
    ("wall_seconds",10), ("max_rss_kib",42), ("artifact_bytes",999), ("extra",1),
])
def test_outer_envelope_must_cover_study_and_stay_in_budget(field, value):
    valid = dict(report_sha256="abc",wall_seconds=20,max_rss_kib=1200,artifact_bytes=2000,cpu_threads=2)
    valid[field] = value
    with pytest.raises(InvalidReport):
        verify_metrics(valid, "abc", 1300, {"seconds":17.02, "rss_kib":1100})


@pytest.mark.parametrize("payload", [
    b'{"count": 8, "count": 7}', b'{"score": NaN}', b'{"score": 1e999}', b'[]',
])
def test_reject_ambiguous_or_nonfinite_input(tmp_path, payload):
    p = tmp_path/"bad.json"
    p.write_bytes(payload)
    with pytest.raises(InvalidReport):
        read_json(p, MAX_BYTES)


def test_byte_budget_and_unpinned_baseline_rejection(tmp_path, monkeypatch):
    from scripts import compare_receipt_cross_calibration as checker
    p = write_report(tmp_path/"other.json", {"value":1})
    with pytest.raises(InvalidReport, match="byte budget"):
        read_json(p, 3)
    monkeypatch.setattr(checker, "ARCHIVE", p)
    with pytest.raises(InvalidReport, match="not the pinned"):
        checker.compare(ARCHIVE)


def test_reject_numeric_tolerance_by_relative_scale_and_distinguish_exact_types():
    with pytest.raises(InvalidReport, match="absolute"):
        _same_science({"cost":1e6}, {"cost":1e6+1e-9})
    with pytest.raises(InvalidReport, match="exact"):
        _same_science({"n":1}, {"n":True})
    assert _same_science({"score":1.}, {"score":1})["max_abs_float_error"] == 0

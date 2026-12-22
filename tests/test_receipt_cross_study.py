"""Runner invariants on deterministic toy arrays only (no confirmation seeds)."""
import numpy as np
import pytest

from scripts.study_receipt_cross_calibration import (
    ARMS, BATCH, CASES, STEPS, audit_stats, gates, measure, packets, run, simulate,
)


def toy():
    n = BATCH*STEPS
    rank = np.tile(np.arange(BATCH), STEPS)
    variances, x = np.ones((n, 2)), np.zeros((n, 2))
    zero = np.zeros(n)
    return variances, variances, x, rank % 2, zero, zero, zero, rank


def test_both_bad_same_numbers_only_visible_label_changes_and_cost_identities():
    data = toy()
    packets3 = [packets(data, 1, *CASES[k]) for k in
                ("both_bad_same", "both_bad_missing", "both_bad_distinct")]
    for alternate in packets3[1:]:
        for a, b in zip(packets3[0][:-1], alternate[:-1]):
            np.testing.assert_array_equal(a, b)
        assert not np.array_equal(alternate[-1], packets3[0][-1])
    early_down = packets(data, 1, *CASES["early_down"])
    np.testing.assert_allclose(audit_stats(data, packets3[-1], 1),
                               audit_stats(data, early_down, 1), atol=1e-12, rtol=0)
    for p, label in zip(packets3[:2], ("single_source", "unknown")):
        post, _, reasons = simulate(p)
        np.testing.assert_array_equal(post["cross"], post["no_repair"])
        assert reasons["cross"][0] == ["no_prior", "no_prior"]
        assert all(pair == [label, label] for pair in reasons["cross"][1:])


def test_one_bad_defers_hidden_common_reports_wrong_repair_without_promotion():
    data = toy()
    clean = data[2]
    for name, check, wrong, abstain in (("late_up", True, 0, 0),
                                       ("one_bad", True, 0, 8),
                                       ("both_bad_distinct", False, 8, 0)):
        offsets, visible = CASES[name]
        p = packets(data, 0, offsets, visible)
        paid = np.isfinite(p[6]).reshape(STEPS, BATCH).sum(axis=1)
        post, corr, reasons = simulate(p)
        rows = {arm: measure(post[arm], corr[arm], reasons[arm], clean, clean, 0,
                             offsets[:2], paid) for arm in ARMS}
        row = rows["cross"]
        assert row["stable_wrong_repair"] == wrong and row["stable_deferred"] == abstain
        assert row["first_correct_delay_from_batch9"] == (2 if name == "late_up" else None)
        assert row["all"]["fees_per_pair"] == .125
        no_repair = rows["no_repair"]["all"]
        assert no_repair["cost"]-no_repair["cost_without_buying_audit"] == pytest.approx(.025)
        assert "cost_without_buying_audit" not in row["all"]
        np.testing.assert_array_equal(corr["cross"][:10], 0)
        np.testing.assert_array_equal(corr["cross"][21:], 0)
        checks, diag = gates(name, rows, False, False)
        if name == "both_bad_distinct":
            assert checks == {} and diag == {"no_wrong_repair": False}
        else:
            assert all(checks.values()) == check and diag is None


def test_reading_suffix_cannot_change_earlier_batches_and_replay_is_exact():
    data = toy()
    p = packets(data, 0, *CASES["late_up"])
    extra_late = p[4].copy()
    t = 17
    extra_late[t*BATCH:] += 10.
    changed = (*p[:4], extra_late, *p[5:])
    orig = simulate(p)
    again = simulate(p)
    future = simulate(changed)
    for arm in ARMS:
        for i in (0, 1):
            np.testing.assert_array_equal(orig[i][arm], again[i][arm])
        assert orig[2][arm] == again[2][arm]
        np.testing.assert_array_equal(orig[0][arm][:t*BATCH], future[0][arm][:t*BATCH])
        np.testing.assert_array_equal(orig[1][arm][:t+1], future[1][arm][:t+1])
        assert orig[2][arm][:t+1] == future[2][arm][:t+1]


def test_refuse_nonfresh_output(tmp_path):
    sentinel = tmp_path/"report.json"
    sentinel.write_text("keep")
    with pytest.raises(ValueError, match="fresh native build"):
        run(tmp_path)
    assert sentinel.read_text() == "keep"

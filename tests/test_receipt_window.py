import numpy as np
import pytest

from genesis_lite.world.receipt_stream import ProbeWindow
from scripts.study_receipt_window import BATCH, STEPS, deliver, metrics, mechanism


@pytest.mark.parametrize("side", [0, 1])
def test_pulse_and_sustained_delivery(side):
    key = np.arange(8) % 2
    both = np.zeros(8)
    partial = both.copy()
    partial[side] = np.nan
    one, two = ProbeWindow(1), ProbeWindow()
    var = np.full((1, 2), .4)
    for window in (one, two):
        window.record(key, partial)
        assert window.plan(var, var).item() == 1-side
        window.record(key, both)
    assert one.available.all()
    assert two.available[1-side] and not two.available[side]
    two.record(key, partial)
    two.record(key, both)
    assert not two.available[side]
    two.record(key, both)
    assert two.available.all()


def test_invalid_probes_leave_history_unchanged():
    window = ProbeWindow()
    window.record(np.arange(8) % 2, np.full(8, np.nan))
    before = window.history.copy()
    for key, reply in [(np.zeros(8, int), np.zeros(8)), (np.arange(8) % 2, np.full(8, np.inf))]:
        with pytest.raises(ValueError):
            window.record(key, reply)
        np.testing.assert_array_equal(window.history, before)


def test_deliver_does_not_expose_skips_or_hidden_values():
    key = np.array([-1, 0, 1])
    prior = np.zeros((3, 2))
    late = np.arange(6.).reshape(3, 2)
    for scale in (1., 99.):
        late[:, 0] *= scale
        reply = deliver(key, prior, late, np.ones(3), 0, "absent")
        np.testing.assert_array_equal(reply, [np.nan, np.nan, 5.])


def test_recovery_window_and_pulse_boundaries():
    key = np.ones((STEPS, BATCH), int)
    key[[14, 15, 24, 25], :32] = 0
    error = np.zeros((*key.shape, 2))
    assert mechanism("pulse", 15) == "full"
    assert metrics(key, error, "pulse", 0)["false_batches"] == [16, 25, 26]
    row = metrics(key, error, "biased", 0)
    assert row["elapsed"] == 6 and not row["missed"]
    key[25, 0] = 1
    assert metrics(key, error, "biased", 0)["missed"]

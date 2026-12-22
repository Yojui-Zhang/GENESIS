"""R4y contract: fresh, visible, budget-matched reference readings only."""
import numpy as np
import pytest

from genesis_lite.world.cross_calibration import estimate_cross


def batch():
    key = np.tile([0, 1], 64)
    reference = np.full(128, np.nan)
    reference[:32] = 0.
    source = np.full(128, -1, dtype=int)
    source[:32] = np.repeat(np.tile([10, 27], 8), 2)
    return np.zeros((128, 2)), key, np.zeros(128), reference, source


def test_distinct_roots_pool_selected_readings_only_and_exchange_sides():
    x, key, reply, ref, src = batch()
    x[np.arange(len(key)), 1-key] = 777.  # never selected for the raw difference
    reply[key == 0] = .75
    ref[(key == 0) & (src == 10)] = .10
    ref[(key == 0) & (src == 27)] = -.05
    result = estimate_cross(x, key, reply, ref, src)
    np.testing.assert_allclose(result.disagreement, [.75, 0.])
    np.testing.assert_allclose(result.correction, [[0., .725], [0., 0.]])
    np.testing.assert_array_equal(result.supported, [True, True])
    assert result.reason == ("apply", "supported_zero")
    perm = np.arange(127, -1, -1)
    swapped = estimate_cross(x[perm, ::-1], 1-key[perm], reply[perm], ref[perm],
                             np.where(src == 27, 2, src)[perm])
    np.testing.assert_allclose(swapped.correction[::-1], result.correction)
    np.testing.assert_allclose(swapped.disagreement[::-1], result.disagreement)
    np.testing.assert_array_equal(swapped.supported[::-1], result.supported)
    assert swapped.reason[::-1] == result.reason


def test_same_or_unknown_root_defers_despite_identical_numeric_evidence():
    x, key, reply, ref, src = batch()
    reply[:] = .6
    src[(key == 0) & np.isfinite(ref)] = 10
    src[1] = -1  # one purchased reading has unknown provenance; not a free reading
    result = estimate_cross(x, key, reply, ref, src)
    np.testing.assert_allclose(result.disagreement, [.6, .6])
    np.testing.assert_array_equal(result.correction, 0.)
    np.testing.assert_array_equal(result.supported, False)
    assert result.reason == ("single_source", "unknown")


@pytest.mark.parametrize("left,right,reason", [
    (.30, .56, "conflict"),  # same nonzero signs but residual means too far apart
    (.21, .23, "conflict"),  # small distance but thresholded signs disagree
    (0., .22, "supported_zero"),  # inclusive tolerance; strict R4x bias threshold
    (0., np.nextafter(.22, np.inf), "conflict"),
])
def test_agreement_requires_both_gates(left, right, reason):
    x, key, reply, ref, src = batch()
    ref[src == 10], ref[src == 27] = -left, -right
    result = estimate_cross(x, key, reply, ref, src)
    assert result.reason == (reason, reason)
    np.testing.assert_array_equal(result.supported, reason == "supported_zero")
    np.testing.assert_array_equal(result.correction, 0.)


def test_hidden_common_bias_and_early_bias_have_same_observable_differences():
    x, key, reply, ref, src = batch()
    early_down = estimate_cross(x-.6, key, reply, ref, src)
    shared_up = estimate_cross(x, key, reply+.6, ref+.6, src)
    # Exposed source IDs still *look* distinct; shared bias is not an input.
    for result in (early_down, shared_up):
        np.testing.assert_allclose(result.disagreement, [.6, .6])
        np.testing.assert_allclose(result.correction, [[-.6, 0.], [-.6, 0.]])
        assert result.reason == ("apply", "apply")


@pytest.mark.parametrize("error", ["side", "shape", "budget", "unequal", "extra", "lost",
                                   "invalid_id", "float_id", "nonfinite_ref", "nonfinite_reply"])
def test_malformed_receipt_is_not_silent_deferral(error):
    x, key, reply, ref, src = batch()
    if error == "side":
        key[0] = 1
    elif error == "shape":
        ref = ref[:, None]
    elif error == "budget":
        ref[0], src[0] = np.nan, -1
    elif error == "unequal":
        src[0] = 27
    elif error == "extra":
        src[0] = 99
    elif error == "lost":
        src[-1] = 0  # a reference was never purchased here
    elif error == "invalid_id":
        src[0] = -2
    elif error == "float_id":
        src = src.astype(float)
    elif error == "nonfinite_ref":
        ref[0] = np.inf
    elif error == "nonfinite_reply":
        reply[0] = np.nan
    with pytest.raises(ValueError):
        estimate_cross(x, key, reply, ref, src)

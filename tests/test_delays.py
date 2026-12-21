import numpy as np
import pytest

from genesis_lite.futures import CLOCK, STOPS, forecast
from scripts.study_delays import ARMS, REVERSE, delays, qualifies, run


@pytest.mark.parametrize("bad", [(3, 8, 18, 30, 40), (3, 8, 17, 30, 30),
                                 (3, 8, 17, 30, 59), (3, 8, 17, 30, 40.5), CLOCK])
def test_clock_guard(bad):
    with pytest.raises(ValueError, match="clock"):
        forecast([0], [4], np.zeros((1, 5)), ticks=bad)


@pytest.mark.parametrize("schedule", ARMS.values())
def test_clock_bounds_and_default(schedule):
    ticks = CLOCK[:4]+schedule
    t = np.array(ticks)/60
    stops = np.array(STOPS)/60
    v = 1-9*t+4*np.clip(t-10/60, 0, stops[:, None]-10/60)
    v += .005*(-1.)**np.arange(len(t))
    y = 2+1-4.5+2*((1-10/60)**2-(1-stops)**2)
    z = 2+.5-9/8+2*(.5-10/60)**2
    for n in range(4, 8):
        args = (np.full(len(STOPS), z+.01), np.full(len(STOPS), 4), v[:, :n])
        lo, hi = forecast(*args, ticks=ticks[:n])
        assert (lo.diagonal() <= y+1e-9).all() and (hi.diagonal() >= y-1e-9).all()
        if schedule == ARMS["base"]:
            np.testing.assert_array_equal((lo, hi), forecast(*args))


def test_late_reversal_and_stop_are_indistinguishable():
    # T54 reversal and T50 stop differ after T50 but agree at T58.
    t = np.asarray(CLOCK)
    stop = np.maximum(t-10, 0)-np.maximum(t-50, 0)
    reverse = np.maximum(t-10, 0)-2*np.maximum(t-54, 0)
    np.testing.assert_array_equal(stop, reverse)
    lo, hi = forecast([1], [4], (4*reverse/60)[None])
    assert np.isfinite(lo[0, 50-31]) and np.isfinite(hi[0, 50-31])
    assert 2*(10**2-2*6**2)/60**2 > .015


def test_delay_censoring_and_invalid_alarm():
    first = np.zeros((1, len(REVERSE)), dtype=int)
    first[0, 0] = 40
    d = delays(first)
    assert (d["detected"], d["no_read"], d["unresolved"]) == (1, 2, 26)
    assert d["mean_lag"] == 9
    assert d["mean_wait"] == (9+sum(range(27)))/29
    first[0, 9] = 40
    with pytest.raises(ValueError, match="alarm"):
        delays(first)


def test_per_onset_regression_blocks_promotion(tmp_path):
    def arm(wait, counts):
        return dict(valid=True, delay=dict(mean_wait=wait, missed_by_onset=counts),
                    stages={58: dict(inside=dict(mean_width_m=.02))})
    base = arm(10, [1, 1])
    assert qualifies(base, arm(9, [0, 1]))
    assert not qualifies(base, arm(8, [0, 2]))
    assert not qualifies(base, arm(9.1, [0, 0]))
    (tmp_path/"report.json").touch()
    with pytest.raises(ValueError, match="fresh"):
        run(tmp_path)


@pytest.mark.parametrize("schedule", ARMS.values())
def test_integer_tick_aliases_vs_bounded_forecast(schedule):
    # With the T10 prefix identified, any nonzero integer-tick discrepancy
    # exceeds the two possible residual lines' combined speed uncertainty.
    assert .01*(1+2*(58-30)/(30-3))+.01 < 4/60
    ticks = np.array(CLOCK[:4]+schedule)
    t = ticks[None, :]
    stop = np.maximum(t-10, 0)-np.maximum(t-np.array(STOPS)[:, None], 0)
    rev = np.maximum(t-10, 0)-2*np.maximum(t-np.array(REVERSE)[:, None], 0)
    for n in range(4, 8):
        exact = (rev[:, None, :n] == stop[None, :, :n]).all(2)
        for sign in (-1, 1):
            speed = 1-30*t/60+sign*4*rev/60+.005*(-1.)**np.arange(len(ticks))
            lo, _ = forecast(np.zeros(len(rev)), np.full(len(rev), sign*4),
                             speed[:, :n], ticks=ticks[:n])
            np.testing.assert_array_equal(np.isfinite(lo), exact)
    np.testing.assert_array_equal(exact.any(1), 2*np.array(REVERSE) >= schedule[1]+58)

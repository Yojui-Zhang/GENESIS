import numpy as np
import pytest
from scipy.optimize import linprog

from genesis_lite.futures import CLOCK, STOPS, forecast, identify
from scripts.study_futures import check_step, run, summary


def test_all_stop_times_under_opposite_sensor_errors():
    t = np.asarray(CLOCK)/60
    stops = np.array(STOPS)/60
    for delta in (-4, 4):
        v = 1-8*t+delta*(np.maximum(t-10/60, 0)-np.maximum(t-stops[:, None], 0))
        v += .005*(-1.)**np.arange(len(t))
        z = 3+.5-1+delta/2*(.5-10/60)**2
        truth = 3+1-4+delta/2*((1-10/60)**2-(1-stops)**2)
        for n in range(4, 8):
            lo, hi = forecast(np.full(len(stops), z-.01), np.full(len(stops), delta), v[:, :n])
            assert (lo.diagonal() <= truth+1e-9).all()
            assert (hi.diagonal() >= truth-1e-9).all()


def test_bounds_against_linear_program():
    t = np.asarray(CLOCK)/60
    v = 2-6*t+4*np.maximum(t-10/60, 0)+np.linspace(-.003, .002, len(t))
    for n in range(4, 8):
        lo, hi = forecast([1], [4], v[None, :n])
        a = np.column_stack([np.ones(n), t[:n]])
        for k, tick in enumerate(STOPS):
            stop = tick/60
            y = v[:n]-4*np.clip(t[:n]-10/60, 0, stop-10/60)
            c = np.array([.5, .375])
            base = 1+2*((1-10/60)**2-(.5-10/60)**2-(1-stop)**2)
            for sign, limit in ((1, lo), (-1, hi)):
                result = linprog(sign*c, np.vstack([a, -a]), .005+np.r_[y, -y], bounds=(None, None), options={"threads": 1})
                if result.status == 2:
                    assert np.isnan(limit[0, k])
                else:
                    assert result.success
                    assert limit[0, k] == pytest.approx(base+sign*(result.fun-.01), abs=1e-9)


def test_abstain_and_invalid_prefix():
    z, v = np.zeros((1, 7)), np.zeros((1, 4))
    change = identify(z, v)
    assert change[0] == 0
    lo, hi = forecast(z[:, -1], change, v)
    assert summary(lo, hi, np.zeros(1))['abstain'] == 1
    with pytest.raises(ValueError):
        forecast([1], [4], np.zeros((1, 8)))
    with pytest.raises(ValueError):
        forecast([1], [4], np.full((1, 4), np.nan))
    with pytest.raises(ValueError, match='expanded'):
        check_step(np.zeros_like(lo), np.ones_like(hi), (lo, hi))


def test_preserve_run(tmp_path):
    (tmp_path/'report.json').touch()
    with pytest.raises(ValueError, match='fresh tracks'):
        run(tmp_path)

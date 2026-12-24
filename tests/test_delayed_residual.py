"""No trial files. Compare the streaming control with batch weighted ridge."""
from pathlib import Path
import subprocess

import numpy as np
import pytest


def compile_control(tmp_path_factory, horizon):
    binary = tmp_path_factory.mktemp('delay')/'control'
    subprocess.run(['g++', '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror', '-Inative/world',
                    *([] if horizon == 2 else [f'-DTEST_HORIZON={horizon}']),
                    'tests/delayed_residual.cpp', '-o', str(binary)], check=True,
                   cwd=Path(__file__).resolve().parents[1])
    return binary


def run(binary, lines):
    data = '\n'.join(lines) + '\n'
    output = subprocess.check_output([str(binary)], text=True, input=data, timeout=3)
    assert len(output.splitlines()) == len(lines)
    return [row.split() for row in output.splitlines()]


@pytest.mark.parametrize('horizon', [1, 2, 10])
def test_against_batch_refit(tmp_path_factory, horizon):
    binary = compile_control(tmp_path_factory, horizon)
    random = np.random.default_rng(1224)
    lines, expected, samples, targets, pending = [], [], [], [], {}
    fast = slow = 0.
    for t in range(128):
        y = -1 if t % 11 in (4, 5) else random.random()
        if t-horizon in pending and y >= 0:
            x, anchor, offset = pending[t-horizon]
            samples.append(x)
            targets.append(y - (anchor + offset))
            error = y - np.clip(anchor + offset, 0, 1)
            fast += (error - fast)/16
            slow += (error - slow)/128
        if t < 2 or t % 13 == 0 or t >= 126:
            lines.append(f'{t} {y} 0')
            expected.append((-1, len(samples)))
            continue
        f = random.uniform(-1, 1, 16)
        anchor, offset = random.random(), random.uniform(-.6, .6)
        lines.append(f'{t} {y} 1 {anchor} {offset} ' + ' '.join(map(str, f)))
        x = np.r_[f, fast, slow]
        pending[t] = x, anchor, offset
        correction = 0
        if samples:
            # Rebuild from all observed rows, never the native sufficient statistics.
            scale = .995 ** (np.arange(len(samples))[::-1] / 2)
            a = np.vstack((np.asarray(samples)*scale[:, None], .1*np.eye(18)))
            b = np.r_[targets*scale, np.zeros(18)]
            correction = x @ np.linalg.lstsq(a, b, rcond=None)[0]
        expected.append((np.clip(anchor + offset + correction, 0, 1), len(samples)))
    got = np.asarray(run(binary, lines), dtype=float)
    np.testing.assert_allclose(got[:, 0], np.asarray(expected)[:, 0], atol=1e-10, rtol=0)
    np.testing.assert_array_equal(got[:, 1], np.asarray(expected)[:, 1])


def test_reject_without_consuming_pending(tmp_path_factory):
    binary = compile_control(tmp_path_factory, 2)
    features = '1 ' + '0 '*15
    start = ['0 0 1 0.2 0 '+features, '1 1 0']
    bad = ['3 0 0', '1 0 0', '2 1.1 0', '2 0 2 0 0 '+features, '2 0 1 -1 0 '+features,
           '2 0 1 0 0 1e300 ' + '0 '*15]
    end = ['2 0.6 1 0.2 0 '+features, '3 1 0', '4 -1 0', '5 0 0']
    actual = run(binary, start + bad + end)
    assert actual[2:2+len(bad)] == [['reject', '0']]*len(bad)
    assert actual[-4:] == run(binary, start + end)[-4:]
    assert float(actual[-4][0]) == pytest.approx(.2 + .4/1.01)
    assert actual[-1] == ['-1', '1']


def test_bounded_clock_feedback(tmp_path):
    binary = tmp_path/'timed'
    subprocess.run(['g++', '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror', '-Inative/world',
                    'tests/timed_residual.cpp', '-o', str(binary)], check=True,
                   cwd=Path(__file__).resolve().parents[1])
    subprocess.run([str(binary)], check=True, timeout=3)

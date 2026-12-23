from pathlib import Path
import subprocess

import pytest

from scripts.study_local_recheck import paired, reader, run, scenario


@pytest.fixture(scope='module')
def binary(tmp_path_factory):
    out = tmp_path_factory.mktemp('verify')/'reader'
    subprocess.run(['g++', '-std=c++17', '-Inative/world', 'tests/local_recheck.cpp',
                    '-o', str(out)], cwd=Path(__file__).resolve().parents[1], check=True)
    return out


def test_interventions():
    for seed in range(101, 357):
        a = scenario(seed, 'stable')
        b = scenario(seed, 'rule')
        assert b == scenario(seed, 'sensor')
        assert a[:2] == b[:2] and a[4] == b[4]
        for s in range(4):
            for (x, v), (z, w) in zip(a[2][s], b[2][s], strict=True):
                assert x == z and (v != w) == (s == a[4])
        assert [(-y if i%4 == a[4] else y) for i, y in enumerate(a[3])] == b[3]


def test_reference_policy_and_reset(binary):
    with reader(binary) as proc:
        for seed in range(501, 510):
            for results, _, _ in paired(proc, seed).values():
                base = results['none'][2]
                for arm, (trace, flags, guesses) in results.items():
                    margins = [0]*4
                    for i, (s, x, bit) in enumerate(trace):
                        if arm == 'fixed' or i < 4:
                            assert s == i%4
                        elif arm == 'active':
                            assert s == min(range(4), key=lambda j: (abs(2*margins[j]+3), (j-i)%4))
                        train = scenario(seed, 'stable')[0]
                        p = run(proc, 'none', train, [x]*32, [])[2][0]
                        delta = p*(2*bit-1)
                        margins[s] = delta if arm == 'latest' else margins[s]+delta
                    assert flags == [v < (0 if arm == 'latest' else -1) for v in margins]
                    assert guesses == [(-v if flags[i%4] else v) for i,v in enumerate(base)]


@pytest.mark.parametrize('s', range(4))
@pytest.mark.parametrize('bit', [0, 1])
def test_counter_boundaries(binary, s, bit):
    train = [(x, x & 1) for x in range(96)]
    with reader(binary) as proc:
        _, flags, _ = run(proc, 'replay', train, [1]*32, [], [(s, 1, bit)]*12)
        assert flags == [j == s and not bit for j in range(4)]


def test_unknown_not_forced(binary):
    with reader(binary) as proc:
        _, flags, out = run(proc, 'fixed', [(0, 1)]*96, [0]*32, [[(0, 0)]*3]*4)
        assert not any(flags) and not any(out)


@pytest.mark.parametrize('payload', ['none 128 0', 'active 0 2', 'fixed 0', 'replay '+96*'1 0 '+'4'])
def test_refusal(binary, payload):
    assert subprocess.run([str(binary)], input=payload, text=True, timeout=2).returncode == 1

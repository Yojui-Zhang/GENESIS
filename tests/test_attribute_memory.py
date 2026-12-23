from itertools import combinations
from pathlib import Path
import subprocess

import pytest

from scripts.study_attribute_memory import CASES, ROOTS, SIZES, run, world


@pytest.fixture(scope='module')
def reader(tmp_path_factory):
    out = tmp_path_factory.mktemp('attribute')/'reader'
    subprocess.run(['g++', '-std=c++17', '-Inative/world', 'tests/attribute_memory.cpp',
                    '-o', str(out)], cwd=Path(__file__).resolve().parents[1], check=True)
    return out


def test_split_and_sensor_intervention():
    for seed in ROOTS:
        original, probes, truth = world(seed, 'pair')
        for case in CASES:
            train, test, y = world(seed, case)
            assert len({k for k, *_ in train + test}) == 128
            if case == 'inverted':
                assert train == original and y == truth
                changes = {x ^ z for (_, x), (_, z) in zip(test, probes)}
                assert len(changes) == 1 and changes.pop().bit_count() == 1
            else:
                assert len({x for _, x, *_ in train + test}) == 128


def reference(train, query):
    terms = [1 << i for i in range(7)]
    terms += [a | b for a, b in combinations(terms, 2)]

    def sign(x, mask):
        return (-1)**((x & mask).bit_count())

    def score(mask):
        return sum(sign(x, mask)*(2*b-1) for _, x, b in train)

    def select(masks, gate):
        m = max(masks, key=lambda mask: abs(scores[mask]))
        if gate and (abs(scores[m]) < .4*len(train)
                     or sum(abs(scores[i]) == abs(scores[m]) for i in masks) != 1):
            return 0
        return sign(query, m) * (1 if scores[m] >= 0 else -1)

    scores = {m: score(m) for m in terms}
    distances = [((query ^ x).bit_count(), 2*b-1) for _, x, b in train]
    nearest = min(distances)[0]
    vote = sum(v for d, v in distances if d == nearest)
    return (0, (vote > 0)-(vote < 0), select(terms[:7], True),
            select(terms, True), select(terms, False))


def test_frozen_predictions_and_reset(reader):
    keys = [(777, case, n) for case in CASES for n in SIZES]
    result = run(reader, keys)
    assert result == run(reader, keys[::-1], rename=True)
    for seed, case, n in keys:
        train, queries, _ = world(seed, case)
        expected = [reference(train[:n], x) for _, x in queries]
        assert result[seed, case, n] == expected


@pytest.mark.parametrize('payload', ['0', '1 97', '1 1 0 128 1', '1 2 0 1 1 1 1 0',
                                    '1 1 0 0 -1', '1 1 256 1 1', '1 1 0 1 1'])
def test_bad_input(reader, payload):
    result = subprocess.run([str(reader)], text=True, input=payload, capture_output=True)
    assert result.returncode == 1 and not result.stdout

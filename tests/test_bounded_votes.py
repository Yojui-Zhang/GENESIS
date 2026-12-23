from pathlib import Path
import subprocess

import pytest

from scripts.study_bounded_votes import evaluate, trajectory


@pytest.fixture(scope="module")
def reader(tmp_path_factory):
    root = Path(__file__).resolve().parents[1]
    binary = tmp_path_factory.mktemp("votes") / "reader"
    subprocess.run(["g++", "-std=c++17", "-Inative/world", "tests/bounded_votes.cpp",
                    "-o", str(binary)], cwd=root, check=True)
    return binary


def test_predict_before_observation_and_reset(reader):
    rows = [(1, b, 1) for b in [1, 0, 1]]
    expected = [(0, 0, 0, 0), (1, 1, 1, 1), (0, -1, -1, 0)]
    for _ in range(2):
        assert evaluate(reader, rows)[1] == expected


def test_saturation_and_reversal(reader):
    rows = [(0, b, 1) for b in [1]*8 + [0]*6]
    scores = evaluate(reader, rows)[1]
    assert [r[-1] for r in scores[-3:]] == [1, 0, -1]
    assert scores[-1][0] == 1


def test_eviction_by_observation(reader):
    rows = [(k, 1, 1) for k in [0, 1, 2, 3, 0, 4, 0, 1]]
    scores = evaluate(reader, rows)[1]
    assert scores[-2] == (1, 1, 1, 1)
    assert scores[-1] == (1, 0, 0, 0)


@pytest.mark.parametrize("payload", ["1 -1 0", "1 256 1", "1 0 2", "2 0 0", "4097", "1 0 1 1"])
def test_invalid_input(reader, payload):
    assert subprocess.run([str(reader)], input=payload, text=True).returncode != 0


def test_paired_reversal():
    a = list(trajectory(41, 4, False))
    b = list(trajectory(41, 4, True))
    assert a[:2048] == b[:2048]
    assert [(k, 1-v, -t) for k, v, t in a[2048:]] == b[2048:]

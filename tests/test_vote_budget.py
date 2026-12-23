from collections import OrderedDict
from pathlib import Path
from random import Random
import subprocess

import pytest

from scripts.study_vote_budget import predict


@pytest.fixture(scope="module")
def binary(tmp_path_factory):
    binary = tmp_path_factory.mktemp("budget") / "reader"
    subprocess.run(["g++", "-std=c++17", "-Inative/world", "tests/vote_budget.cpp",
                    "-o", str(binary)], cwd=Path(__file__).resolve().parents[1], check=True)
    return binary


def test_independent_reference(binary):
    rng = Random(0)
    rows = [(k, rng.randrange(2), None) for k in range(256)]
    rows += [(rng.randrange(19), rng.randrange(2), None) for _ in range(2048)]
    memory = OrderedDict()
    for (key, bit, _), line in zip(rows, predict(binary, rows).splitlines(), strict=True):
        in4 = key in list(memory)[-4:]
        seen = key in memory
        latest, score, fast, pending = memory.pop(key, (0, 0, 0, False))
        sign = (score > 0) - (score < 0)
        actual = list(map(int, line.split()))
        assert actual[1:] == [latest, sign, (fast > 0)-(fast < 0), in4, seen]
        vote = 2*bit - 1
        if fast * vote == -4:
            if pending:
                fast = vote
            pending = not pending
        else:
            pending = False
            fast = min(4, max(-4, fast + vote))
        memory[key] = vote, min(4, max(-4, score + vote)), fast, pending
        if len(memory) > 16:
            memory.popitem(last=False)


@pytest.mark.parametrize("key", [0, 127, 255])
def test_confirm_or_cancel(binary, key):
    rows = [(key, b, 0) for b in [1]*4 + [0, 1, 0, 0, 0]]
    lines = predict(binary, rows).splitlines()
    assert [int(s.split()[3]) for s in lines] == [0] + [1]*7 + [-1]
    assert lines[-1].split()[2] == '1'


def test_seen_tie_vs_miss(binary):
    rows = [(0, 1, 0), (0, 0, 0), (0, 1, 0)]
    first, _, last = predict(binary, rows).splitlines()
    assert first == '0 0 0 0 0 0'
    assert last == '0 -1 0 0 1 1'

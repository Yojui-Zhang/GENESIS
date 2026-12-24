"""Offline checks on the retained engineering trace. Never start a hardware run."""
import csv
import hashlib
from pathlib import Path
from statistics import median

import pytest


def read_trace():
    with (Path(__file__).parent.parent / 'docs/wake_cost.csv').open() as f:
        return [{k: int(v) for k, v in row.items()} for row in csv.DictReader(f)]


def verify(rows):
    plan = []
    for seed in range(1224, 1227):
        order = sorted(range(8), key=lambda i: hashlib.sha256(f'{seed}|{i}'.encode()).digest())
        plan.extend((0, 8192, 32768, 65536)[i % 4] for i in order)
    assert len(rows) == len(plan)
    total = cursor = 0
    last = None
    for row, n in zip(rows, plan):
        assert row['requested'] == row['done'] == n
        total += n
        assert row['learned_total'] == max(0, total - 2)
        assert cursor == row['read_ns'] <= row['start_ns'] <= row['end_ns'] < row['next_read_ns']
        assert row['end_ns'] - row['start_ns'] <= 10**9
        assert row['cpu_ns'] >= 0
        assert row['next_read_ns'] - cursor >= 1_200_000_000
        assert last is None or row['initial_mC'] == last
        assert all(0 <= row[k] < 75000 for k in ('initial_mC', 'final_mC'))
        last, cursor = row['final_mC'], row['next_read_ns']


def test_recorded_cost():
    verify(read_trace())


@pytest.mark.parametrize('field', ['done', 'learned_total', 'next_read_ns', 'initial_mC'])
def test_reject_broken_trace(field):
    rows = read_trace()
    rows[8][field] += 1
    with pytest.raises(AssertionError):
        verify(rows)


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('verification requires assertions')
    rows = read_trace()
    verify(rows)
    for n in sorted({r['requested'] for r in rows}):
        group = [r for r in rows if r['requested'] == n]
        wall = [(r['end_ns'] - r['start_ns']) / 1e6 for r in group]
        delta = [(r['final_mC'] - r['initial_mC']) / 1000 for r in group]
        print(n, median(r['cpu_ns'] for r in group) / 1e6, median(wall), max(wall), min(delta), max(delta))
    for i in (0, 8, 16):
        print('block max ms', max(r['end_ns'] - r['start_ns'] for r in rows[i:i+8]) / 1e6)

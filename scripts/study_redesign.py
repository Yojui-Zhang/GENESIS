"""Check the native grid search independently via pairwise line intersections."""
from collections import Counter
from itertools import combinations
import json
from pathlib import Path
import sys

import numpy as np

from genesis_lite.io import atomic_bytes, digest

GOALS = ((3000, 500, 100), (2000, 500, 100), (2500, 100, 78), (3000, 500, 85))


def vertices(readings, error):
    # Coordinates (H in MPa, Y in MPa), independent of native reciprocal coordinates.
    lines = [(1, 0, 40000), (-1, 0, -10000), (0, 1, 310), (0, -1, -180)]
    for s, y in zip((317, 260, 290), readings):
        lines.append((-(y+error)*1e-6, -1, -s))
        if y > error:
            lines.append(((y-error)*1e-6, 1, s))
    a, b = np.array(lines)[:, :2], np.array(lines)[:, 2]
    corners = []
    for pair in combinations(range(len(b)), 2):
        idx = list(pair)
        if abs(np.linalg.det(a[idx])) > 1e-14:
            v = np.linalg.solve(a[idx], b[idx])
            if np.all(a@v <= b+1e-9):
                corners.append(v)
    if not corners:
        raise ValueError('inconsistent endpoints')
    return np.array(corners).T


def verify(results, readings, error):
    h, y = vertices(readings, error)
    passed = []
    if len(results) != len(GOALS):
        raise ValueError('missing goal')
    for i, (row, (force, limit, cap)) in enumerate(zip(results, GOALS)):
        d = np.arange(90, 121)
        stress = force*1000/d**2
        valid = (stress <= 317) & (d**2*7800 <= cap*1e6)
        values = np.maximum(0, stress[:, None]-y)*1e6/h
        fits = d[valid & (values.max(1) <= limit)]
        possible = (valid & (values.min(1) <= limit)).any()
        expected = 'accepted' if fits.size else 'uncertain' if possible else 'infeasible'
        chosen = row.get('candidate', {}).get('mm')
        if (row['goal'] != i or row['status'] != expected or
                chosen != (int(fits[0]) if fits.size else None)):
            raise ValueError('grid disagreement')
        for part in [row['original']]+([row['candidate']] if chosen else []):
            v = values[part['mm']-90]
            np.testing.assert_allclose(part['bounds_um'], [v.min(), v.max()], atol=1e-6, rtol=0)
        if i == 0:
            passed.append(bool(chosen and row['candidate']['um'] < row['original']['um']))
        elif i == 1:
            passed.append(bool(chosen and row['candidate']['kg'] < row['original']['kg']))
        elif i == 2:
            passed.append(bool(chosen and row['original']['bounds_um'][1] <= limit))
        else:
            passed.append(chosen is None)
    return passed


def run(folder):
    raw = json.loads((folder/'trials.json').read_text())
    verify(raw['prior'], [], 0)
    groups = []
    for seed in (1301, 1311, 1321):
        for error in (10, 50):
            rows = [r for r in raw['trials'] if r['seed'] == seed and r['error_um'] == error]
            if [r['repeat'] for r in rows] != list(range(64)):
                raise ValueError('repeat drift')
            checks = [verify(r['results'], r['readings_um'], error) for r in rows]
            counts = [dict(Counter(str(r['results'][i].get('candidate', {}).get('mm',
                                  r['results'][i]['status'])) for r in rows)) for i in range(4)]
            group = dict(seed=seed, error_um=error, passed=np.sum(checks, axis=0).tolist(), choices=counts)
            print(group)
            groups.append(group)
    sources = ['native/world/axial_design.hpp', 'native/world/axial_inverse.hpp',
               'native/world/axial.hpp', 'native/world/bore.hpp', 'tests/world_redesign.cpp',
               'scripts/study_redesign.py', 'scripts/test_redesign.sh']
    report = dict(protocol=raw['protocol'], goals=GOALS, groups=groups,
                  all_pass=all(g['passed'] == [64]*4 for g in groups),
                  sources={p: digest(Path(p)) for p in sources},
                  artifacts={p.name: digest(p) for p in folder.iterdir()})
    atomic_bytes(folder/'report.json', json.dumps(report, allow_nan=False, indent=2).encode())


if __name__ == '__main__':
    folder = Path(sys.argv[1])
    if (folder/'report.json').exists():
        raise FileExistsError(folder)
    run(folder)

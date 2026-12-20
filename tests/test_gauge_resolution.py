import math

import pytest

from scripts.check_gauge_resolution import check


def controls():
    sweep, refit, rows = [], [], []
    for i in range(54):
        name = f'17-{i}'
        free = 1.2115 if i < 30 else 1.18
        codes = ''.join('P' if d/100+.06 < free else 'X' for d in range(70, 301))
        sweep.append(dict(id=name, receipt=name, pitch_m=1, reference_m=free, codes=['', codes]))
        for d in (70, 115, 130, 185):
            for n in (48, 96, 192):
                margin = free-(d/100+.06)/math.cos(math.pi/n)
                for phase in (False, True):
                    rows.append(dict(id=name, seed=17, sides=n, radius=d, half_step=phase,
                                     receipt=name, pitch=1, capacity=free, outer_margin=margin,
                                     edge_error=0, status='PASS' if margin > 0 else 'FAIL'))
            refit.append(dict(id=f'{name}-{d}', radius=d, baseline=.01, selected=dict(original=.1),
                              fixed=dict(status='PASS' if d == 70 else 'FAIL'),
                              circle_pass=codes[d-70]=='P'))
    return rows, sweep, refit


def test_requires_both_resolutions_and_phases():
    rows, sweep, refit = controls()
    assert check(rows, sweep, refit)['eligible']
    for i in (8, 9, 10, 11):
        changed = rows.copy()
        changed[i] = rows[i] | dict(status='FAIL')
        assert not check(changed, sweep, refit)['eligible']
    for index, status in [(0, 'UNVERIFIED'), (12, 'PASS')]:
        changed = rows.copy()
        changed[index] = rows[index] | dict(status=status)
        assert not check(changed, sweep, refit)['eligible']


def test_reject_repeated_phase_and_false_bound():
    rows, sweep, refit = controls()
    with pytest.raises(ValueError, match='duplicate'):
        check([rows[1], *rows[1:]], sweep, refit)
    rows[0]['outer_margin'] = 1
    with pytest.raises(ValueError, match='margin'):
        check(rows, sweep, refit)

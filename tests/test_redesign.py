import pytest

from scripts.study_redesign import GOALS, verify, vertices


def test_exact_material_and_rejected_grid_changes():
    readings = [3350, 500, 2000]
    rows = []
    for i, (goal, chosen) in enumerate(zip(GOALS, (108, 90, 100, None))):
        def section(d):
            residual = max(0, goal[0]*1000/d**2-250)*50
            return dict(mm=d, bounds_um=[residual]*2, um=residual, kg=d**2*.0078)

        row = dict(goal=i, original=section(100), status='infeasible')
        if chosen:
            row.update(candidate=section(chosen), status='accepted')
        rows.append(row)
    assert verify(rows, readings, 0) == [True]*4
    rows[3]['status'] = 'uncertain'
    with pytest.raises(ValueError, match='grid disagreement'):
        verify(rows, readings, 0)
    rows[3]['status'] = 'infeasible'
    rows[0]['candidate']['mm'] = 109
    with pytest.raises(ValueError, match='grid disagreement'):
        verify(rows, readings, 0)


def test_inconsistent_measurements():
    with pytest.raises(ValueError, match='inconsistent'):
        vertices([0, 1000, 2000], 10)

from pathlib import Path

import pytest
import trimesh


@pytest.fixture
def refit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/'scripts'))
    import study_refit
    return study_refit


def test_projected_face_and_degenerate_edges(refit):
    box = trimesh.creation.box(extents=(2, 2, 2))
    assert refit.capacity(box, [.2, .3], 1) == 0
    assert refit.capacity(box, [2, 0], .5) == 0
    assert refit.capacity(box, [2, 0], 1) == 1


def test_refit_must_not_hide_unknown_or_regression(refit):
    good = dict(status='PASS', radial=.01, original=.12)
    bad = dict(status='FAIL')
    rows = []
    for d in refit.RADII:
        for i in range(18):
            a = good if d==70 else bad
            b = bad if d==185 else good
            rows.append(dict(id=f'{d}-{i}', radius=d, fixed=a, guided=b,
                             selected=b, circle_pass=d==70, baseline=.01))
    assert refit.summarize(rows)['advance']
    for index, change in [(0, dict(guided=bad)), (18, dict(fixed=dict(status='UNVERIFIED'))),
                          (18, dict(selected=dict(good, radial=1.))), (54, dict(guided=good))]:
        trial = rows.copy()
        trial[index] = trial[index] | change
        assert not refit.summarize(trial)['advance']

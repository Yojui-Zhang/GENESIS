"""Grid correction must preserve conservative distances at all queried surface points."""
from pathlib import Path

import numpy as np
import pytest
from scipy.ndimage import map_coordinates


def test_subvoxel_witnesses_and_out_of_volume(monkeypatch):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    from prepare_clearance import compensate

    verts = np.array([[.017, .011, .855], [.038, .042, .832], [.054, -.032, .878]])
    faces = np.array([[0, 1, 2]])
    n = 32
    shape = (n//2, n, n)
    sdf = np.random.default_rng(38).uniform(-.005, .01, size=np.prod(shape)).astype("<f4")
    before = sdf.copy()
    result, log = compensate(sdf, verts, faces, n)
    assert np.array_equal(sdf, before)
    assert 0 < log["affected"] < 8*7 and np.all(result <= sdf)
    points = np.concatenate((verts, (verts+verts[[1, 2, 0]])*.5, verts.mean(0, keepdims=True)))
    coords = (points[:, [1, 2, 0]]-[0, .86, 0])*[1, -1, 1]*n/1.92 + (np.array(shape)-1)/2
    assert map_coordinates(sdf.reshape(shape), coords.T, order=1).max() > .001
    assert map_coordinates(result.reshape(shape), coords.T, order=1).max() < 1.e-8
    with pytest.raises(ValueError, match="volume"):
        compensate(sdf, verts + [0., .48, 0.], faces, n)

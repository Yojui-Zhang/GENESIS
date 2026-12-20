"""WF3b-5 transfer tests, independent of local E4b assets."""
import numpy as np
import pytest

from scripts.check_world_grid import BITS, prolongation


@pytest.mark.parametrize("stride,phase", [(2, 0), (2, 1), (3, 0), (3, 1)])
def test_disjoint_support_and_rigid_grip(stride, phase):
    # Coincident corners on two unconnected material sheets stay independent.
    nodes = np.tile(BITS + [29, 21, 31], (2, 1)).astype(float)
    T, y = prolongation(nodes, np.arange(16).reshape(2, 8), stride, phase)
    assert not set(T[:24].indices).intersection(T[24:].indices)
    assert np.all(y == 22)
    assert np.allclose(T @ np.tile([0, -1., 0], len(y)), np.tile([0, -1., 0], 16))


@pytest.mark.parametrize("stride,phase", [(2, 0), (2, 1), (3, 0), (3, 1)])
def test_shared_support_and_center_interval(stride, phase):
    nodes = np.vstack([BITS + [30, j, 30] for j in (33, 34)])
    nodes, ids = np.unique(nodes.astype(float), axis=0, return_inverse=True)
    T, y = prolongation(nodes, ids.reshape(2, 8), stride, phase)
    # A hinge in slope at index 34 must survive coarsening.
    field = np.maximum(y-34, 0.)
    assert np.allclose(T @ np.repeat(field, 3), np.repeat(np.maximum(nodes[:, 1]-34, 0.), 3))

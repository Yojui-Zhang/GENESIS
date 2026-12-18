import numpy as np
import pytest
import torch

from genesis_lite.gre.layers.matching import face_batch, matchings, matching_nll


def test_partition_includes_open_and_nested_but_not_crossing():
    matrix = matchings(4)
    assert matrix.shape == (6, 9)
    # Arc order 01,02,03,12,13,23. Disallow the interleaving 02 and 13.
    assert not (matrix[1]*matrix[4]).any()
    assert (matrix[2]*matrix[3]).sum() == 1
    assert matchings(8).shape == (28, 323)
    with pytest.raises(ValueError):
        matchings(9)


def test_masked_likelihood_and_gradients():
    rows = np.zeros((3, 29), np.float32)
    rows[:, 24:] = [[1, 5, 3, 0, 2], [0, 5, 3, 0, 1], [0, 7, 2, 0, 1]]
    batch = torch.from_numpy(face_batch(rows, 4))
    logits = torch.zeros(2, 6, requires_grad=True)
    nll = matching_nll(logits, batch, matchings(4))
    torch.testing.assert_close(nll, torch.log(torch.tensor([3., 2.])))
    nll.sum().backward()
    torch.testing.assert_close(logits.grad[0], torch.tensor([1/3, -2/3, 0, 0, 0, 0]))
    rows[0, -1] = 3
    with pytest.raises(ValueError):
        face_batch(rows, 4)

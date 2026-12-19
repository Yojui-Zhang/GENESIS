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


def test_extended_feature_columns_do_not_leak_labels():
    rows = np.zeros((1, 33), np.float32)
    rows[0, 24:] = [.1, .2, -.3, .4, 1, 7, 2, 0, 1]
    packed = face_batch(rows, 2)
    assert packed.shape == (1, 1, 30)
    np.testing.assert_array_equal(packed[0, 0, :28], rows[0, :28])
    assert packed[0, 0, -2:].tolist() == [1, 1]


def test_fold_comparison_uses_common_cases_and_counts_rejections():
    from scripts.compare_sheet_models import compare

    row = dict(source="mesh", id="a", payload="input", reference=dict(intersection_pairs=0),
               reference_pieces=1, pieces=1, intersection_pairs=0, nonmanifold_vertices=0,
               pairs=3, open_truth=1, blocked_pairs=1, recovered=0, wrong_pairs=1)
    before = dict(links=False, boundary=False, model="old", n=2, side=64, offset=0,
                  format="directed-sheet-val-v2", fan_guard=True, rim_tips=True,
                  cases=[row, dict(row, id="b", source="mesh2")])
    after = dict(before, model="new", cases=[dict(row, recovered=1, wrong_pairs=0),
                                            dict(before["cases"][1], rejected="invalid")])
    result = compare(before, after)
    assert result["common"] == result["blocked"] == result["losses"] == 1
    assert result["new_clear_rejections"] == result["after"]["recovered"] == 1
    with pytest.raises(ValueError):
        compare(before, dict(after, rescan=True))
    after["cases"][0]["payload"] = "changed"
    with pytest.raises(ValueError):
        compare(before, after)

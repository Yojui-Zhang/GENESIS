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


@pytest.mark.parametrize("size", range(2, 9))
def test_interval_exact(size):
    from genesis_lite.gre.layers.matching import interval_nll
    rng = torch.Generator().manual_seed(size)
    scores = torch.randn(5, size*(size-1)//2, generator=rng, dtype=torch.double, requires_grad=True)
    batch = torch.zeros(*scores.shape, 2, dtype=torch.double)
    batch[..., 1] = torch.rand(scores.shape, generator=rng) > .4
    batch[0] = 0
    batch[1, 0] = 1
    ref = matching_nll(scores, batch, matchings(size).double())
    grad = torch.autograd.grad(ref.sum(), scores)[0]
    for device, dtype, eps in [("cpu", torch.double, 1e-9), ("cuda", torch.float, 1e-5)]:
        if device == "cuda" and not torch.cuda.is_available():
            continue
        x = scores.detach().to(device, dtype).requires_grad_()
        y = interval_nll(x, batch.to(device, dtype), size)
        y.sum().backward()
        torch.testing.assert_close(y.double().cpu(), ref, atol=eps, rtol=0)
        torch.testing.assert_close(x.grad.double().cpu(), grad, atol=eps, rtol=0)


@pytest.mark.parametrize("size", [9, 14, 96])
def test_interval_counts_and_marginals(size):
    from math import log
    from genesis_lite.gre.layers.matching import interval_nll
    counts = [1, 1]
    for m in range(2, size+1):
        counts.append(counts[-1]+sum(counts[i]*counts[m-2-i] for i in range(m-1)))
    x = torch.zeros(1, size*(size-1)//2, dtype=torch.double, requires_grad=True)
    batch = torch.zeros(*x.shape, 2, dtype=x.dtype)
    batch[..., 1] = 1
    y = interval_nll(x, batch, size)
    y.backward()
    assert y.item() == pytest.approx(log(counts[size]), abs=1e-9)
    assert torch.isfinite(x.grad).all()
    assert x.grad[0, 0].item() == pytest.approx(counts[size-2]/counts[size], abs=1e-9)


@pytest.mark.parametrize("arc", [(0, 2), (1, 2), (1, 3), (.5, 3), (1, np.inf)])
def test_reject_invalid_truth(arc):
    rows = np.zeros((2, 29), np.float32)
    rows[:, -5:] = [[1, 1, 4, 0, 2], [1, 1, 4, *arc]]
    with pytest.raises(ValueError):
        face_batch(rows, 4)


def test_interval_mixed_large_face_finite_difference():
    from genesis_lite.gre.layers.matching import interval_nll
    x = torch.linspace(-2, 1, 90, dtype=torch.double).reshape(2, 45).requires_grad_()
    batch = torch.zeros(2, 45, 2, dtype=x.dtype)
    batch[:, 1:, 1] = 1
    batch[1, 3, 0] = 1
    assert torch.autograd.gradcheck(lambda y: interval_nll(y, batch, 10), x, fast_mode=True)

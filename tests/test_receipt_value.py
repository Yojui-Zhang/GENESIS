import numpy as np
import pytest
from genesis_lite.world.receipt_value import choose, values


def test_values_and_missing():
    a = np.array([[0.04, 0.09], [0.01, 0.16]])
    b = np.array([[0.04, 0.01], [0.16, 0.04]])
    d = np.array([[[2.0, np.nan], [-1.0, 3.0]], [[np.nan, np.nan], [0.0, 0.0]]])
    a0, b0, d0 = a.copy(), b.copy(), d.copy()
    out = values(a, b, d)
    assert set(out) == {"empirical", "analytic", "availability", "binned"}
    np.testing.assert_array_equal(a, a0)
    np.testing.assert_array_equal(b, b0)
    np.testing.assert_array_equal(d, d0)
    k = a / (a + b)
    np.testing.assert_allclose(out["analytic"], a * k)
    frac = np.array([[0.5, 1.0], [0.0, 1.0]])
    np.testing.assert_allclose(out["availability"], a * k * frac)
    emp = np.array([[0.5 * (0.5 * 2.0) ** 2, 0.5 * ((0.9 * -1.0) ** 2 + (0.9 * 3.0) ** 2)], [0.0, 0.0]])
    np.testing.assert_allclose(out["empirical"], emp)
    lo, hi = 0.05 ** 2, 0.40 ** 2
    ab = np.array([[lo, hi], [lo, hi]])
    bb = np.array([[lo, lo], [hi, lo]])
    np.testing.assert_allclose(out["binned"], (ab * ab / (ab + bb)) * frac)


def test_zero_duplicates_and_swap_equivariance():
    a = np.array([[0.02, 0.10]])
    b = np.array([[0.05, 0.02]])
    d1 = np.array([[[0.0], [0.5]]])
    d2 = np.array([[[0.0, 0.0, 0.0], [0.5, 0.5, 0.5]]])
    o1, o2 = values(a, b, d1), values(a, b, d2)
    for key in o1:
        np.testing.assert_allclose(o1[key], o2[key])
    sw = values(a[:, [1, 0]], b[:, [1, 0]], d2[:, [1, 0], :])
    for key in o2:
        np.testing.assert_allclose(sw[key], o2[key][:, [1, 0]])


def test_choose_arms_ties_roundoff_and_swap():
    v = np.array([[0.2, 0.1], [0.05, 0.25], [0.10, 0.0], [np.nextafter(0.1, 0.0), 0.0], [0.10 + 2e-12, 0.0], [0.5, 0.5]])
    v0 = v.copy()
    c = choose(v)
    np.testing.assert_array_equal(v, v0)
    np.testing.assert_array_equal(c, np.array([0, 1, -1, -1, 0, -1]))
    assert np.issubdtype(c.dtype, np.integer)
    cs = choose(v[:, [1, 0]])
    np.testing.assert_array_equal(cs, np.where(c == -1, -1, 1 - c))


@pytest.mark.parametrize("args", [
    (np.ones((2, 3)), np.ones((2, 2)), np.ones((2, 2, 1))),
    (np.ones((2, 2)), np.ones((2, 2)), np.ones((2, 2, 0))),
    (np.array([[0.0, 1.0]]), np.ones((1, 2)), np.ones((1, 2, 1))),
    (np.array([[np.nan, 1.0]]), np.ones((1, 2)), np.ones((1, 2, 1))),
    (np.ones((1, 2)), np.array([[np.inf, 1.0]]), np.ones((1, 2, 1))),
    (np.ones((1, 2)), np.ones((1, 2)), np.array([[[np.inf], [1.0]]])),
])
def test_values_invalid(args):
    with pytest.raises(ValueError):
        values(*args)


@pytest.mark.parametrize("val", [np.array([0.2, 0.1]), np.array([[-0.1, 0.2]]), np.array([[np.nan, 0.2]]), np.array([[np.inf, 0.2]])])
def test_choose_invalid(val):
    with pytest.raises(ValueError):
        choose(val)


def test_matched_missing_and_unannounced_shift():
    from scripts.study_receipts import allocations, past
    from scripts.study_active_view import packet
    d = np.array([[[.1, .7, .8, -.8], [.2, .3, .4, .5]]])
    coin = np.array([[[.1, .2, .6, .8], [.2, .4, .5, .5]]])
    a, b = np.array([[.25, .01]]), np.array([[.01, .25]])
    def choice(ch):
        return allocations(a, b, past(ch, d, coin), np.array([1]))["empirical"].item()
    assert choice("full") == choice("shift") == choice("independent") == 0
    assert choice("absent") == choice("replay") == choice("biased") == -1
    assert np.isfinite(past("independent", d, coin)).sum() == 4
    reply, count = packet(np.array([0, 1]), np.zeros((2,2)), np.ones((2,2)),
                          "independent", np.array([.5, .49]))
    assert count == 1 and np.isnan(reply[0]) and reply[1] == 1

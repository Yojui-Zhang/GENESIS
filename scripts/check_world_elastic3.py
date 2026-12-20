"""Offline reference sharing only the cut geometry, basis topology and extension."""
from itertools import product
from pathlib import Path
import struct
import sys

import numpy as np
from scipy.sparse import coo_matrix, diags, kron
from scipy.sparse.linalg import cg

H = .2/69


def quadrature():
    # Different vertex permutation and order from the native Duffy rule.
    x, w = np.polynomial.legendre.leggauss(5)
    r, s, t = np.array(list(product((x+1)/2, repeat=3))).T
    weights = np.prod(list(product(w/2, repeat=3)), axis=1)*(1-r)**2*(1-s)
    bary = np.array([(1-r)*(1-s)*t, r, (1-r)*(1-s)*(1-t), (1-r)*s]).T
    return weights, bary


def monomials(x):
    a = np.stack([np.ones_like(x), x, x*x], axis=-1)
    return np.einsum("...i,...j,...k->...ijk", a[..., 0, :], a[..., 1, :],
                     a[..., 2, :]).reshape(*x.shape[:-1], 27)


def coefficients():
    # Build B^T D B independently in engineering Voigt notation and convert
    # each entry to monomials using an interior Gauss grid.
    nu = .3
    compliance = np.eye(6)
    compliance[:3, :3] = np.eye(3)*(1+nu)-nu
    compliance[3:, 3:] *= 2*(1+nu)
    D = np.linalg.inv(compliance)*2e11
    q = np.array(list(product((np.polynomial.legendre.leggauss(3)[0]+1)/2, repeat=3)))
    corners = np.arange(8)[:, None] >> np.arange(3) & 1
    factors = np.where(corners, q[:, None], 1-q[:, None])
    grad = (2*corners-1)*np.roll(factors, 1, 2)*np.roll(factors, 2, 2)/H
    dx, dy, dz = np.moveaxis(grad, 2, 0)
    B = np.zeros((27, 6, 24))
    B[:, 0, ::3], B[:, 1, 1::3], B[:, 2, 2::3] = dx, dy, dz
    B[:, 3, ::3], B[:, 3, 1::3] = dy, dx
    B[:, 4, 1::3], B[:, 4, 2::3] = dz, dy
    B[:, 5, ::3], B[:, 5, 2::3] = dz, dx
    return np.linalg.solve(monomials(q), (B.transpose(0, 2, 1) @ D @ B).reshape(27, -1))


def reference(path, *, fixed_grip=False):
    with path.open("rb") as f:
        n, pieces, count = struct.unpack(">III", f.read(12))
        if not (0 < n < 30000 and 0 < pieces < 25000 and 0 < count < 200000):
            raise ValueError("invalid size")
        nodes = np.empty((n, 3))
        native = np.empty((n, 3))
        entries = []
        for i in range(n):
            *v, length = struct.unpack(">3i3di", f.read(40))
            nodes[i], native[i] = v[:3], v[3:]
            if length not in range(1, 9):
                raise ValueError("bad extension")
            entries.extend((i, *struct.unpack(">id", f.read(12))) for _ in range(length))
        cells = np.fromfile(f, ">i4", 8*pieces).reshape(-1, 8)
        data = np.fromfile(f, [("cell", ">i4"), ("x", ">f8", (4, 3))], count)
        energy, force = struct.unpack(">dd", f.read(16))
        if f.read(1):
            raise ValueError("unexpected data")
    weights, bary = quadrature()
    moments = np.zeros((pieces, 27))
    for start in range(0, count, 512):
        batch = data[start:start+512]
        t = batch["x"]*.1
        J = np.abs(np.linalg.det(t[:, 1:]-t[:, :1]))
        origin = nodes[cells[batch["cell"], 0]]*H-.1
        q = bary @ ((t-origin[:, None])/H)
        integrals = weights @ monomials(q)
        np.add.at(moments, batch["cell"], integrals*J[:, None])
    blocks = moments @ coefficients()
    dofs = (cells[:, :, None]*3+np.arange(3)).reshape(-1, 24)
    i, j = np.broadcast_arrays(dofs[:, :, None], dofs[:, None, :])
    K = coo_matrix((blocks.ravel(), (i.ravel(), j.ravel()))).tocsr()
    i, j, v = zip(*entries)
    P = coo_matrix((v, (i, j)), shape=(n, n)).tocsr()
    master = P.diagonal() == 1
    T = kron(P[:, master], np.eye(3), format='csr')
    A = T.T @ K @ T
    y = nodes[master, 1]*H-.1
    side = np.sign(y)*(np.abs(nodes[master, 1]-34.5) >= 12.5 if fixed_grip else np.abs(y) >= .032)
    free = np.repeat(side == 0, 3)
    u = np.zeros(len(free))
    u[1::3] = side*1e-6
    interior = A[free][:, free].tocsr()
    rhs = -(A @ u)[free]
    u[free], status = cg(interior, rhs, M=diags(1/interior.diagonal()), rtol=1e-11, maxiter=2500)
    if status:
        raise ValueError("reference convergence")
    F = A @ u
    reference = u @ F / 2
    right = F[1::3][side > 0].sum()
    delta = native[master].ravel()-u
    errors = [abs(energy/reference-1), np.linalg.norm(delta[free])/np.linalg.norm(u[free]), abs(force/right-1)]
    print(path.stem, "energy, free displacement, reaction errors", *map(float, errors), flush=True)
    passed = bool(np.all(np.asarray(errors) <= 1e-5))
    if not passed and not fixed_grip:
        raise ValueError("reference mismatch")
    if fixed_grip:
        if not np.all(master):
            raise ValueError("fixed grip requires unconstrained basis")
        return nodes, cells, data, K, native, u.reshape(-1, 3), reference, right, passed


if __name__ == "__main__":
    for seed in (17, 29, 43):
        reference(Path(sys.argv[1])/f"{seed}-flat-0.bin")

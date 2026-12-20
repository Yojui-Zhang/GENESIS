"""Independent exact box integration for the native extension matrix."""
import json
from pathlib import Path
import sys

import numpy as np
from itertools import product


def stiffness(width):
    # Reference dimensions in units of one grid spacing, E normalized to one.
    nodes = np.arange(8)[:, None] >> np.arange(3) & 1
    gauss, weights = np.polynomial.legendre.leggauss(3)
    C = np.zeros((6, 6))
    C[:3, :3] = .3/(1.3*.4)
    C += np.diag([1/1.3]*3+[1/2.6]*3)
    K = np.zeros((24, 24))
    for ijk in product(range(3), repeat=3):
        xi = (gauss[list(ijk)]+1)*.5*[width, 1, 1]
        f = np.where(nodes, xi, 1-xi)
        dx, dy, dz = ((2*nodes-1)*np.roll(f, 1, 1)*np.roll(f, 2, 1)).T
        B = np.zeros((6, 24))
        B[0, ::3], B[1, 1::3], B[2, 2::3] = dx, dy, dz
        B[3, ::3], B[3, 1::3] = dy, dx
        B[4, 1::3], B[4, 2::3] = dz, dy
        B[5, 2::3], B[5, ::3] = dx, dz
        K += B.T @ C @ B * (np.prod(weights[list(ijk)])*width/8)
    return K


def main(path):
    rows = [json.loads(line) for line in Path(path).read_text().splitlines()]
    full = stiffness(1.)
    for row, width in zip(rows, (1, 1e-2, 1e-4, 1e-6, 1e-8), strict=True):
        if row["ratio"] != width:
            raise ValueError("case mismatch")
        K = np.zeros((36, 36))
        K[:24, :24] = full
        ids = (np.array([1, 8, 3, 9, 5, 10, 7, 11])[:, None]*3+np.arange(3)).ravel()
        K[np.ix_(ids, ids)] += stiffness(width)
        P = np.kron(np.array(row["P"]), np.eye(3))
        keep = np.ones(36, bool)
        keep[:24].reshape(8, 3)[::2] = False
        raw = K[np.ix_(keep, keep)]
        T = P[:, keep & (np.diag(P) == 1)]
        stable = T.T @ K @ T
        if len(stable) != (24 if width == 1 else 12):
            raise ValueError("unsupported dimension")
        np.linalg.cholesky(stable)
        before, after = np.linalg.cond(raw), np.linalg.cond(stable)
        # Unit traction on the physical end face, inside the second background cell.
        force = np.zeros((12, 3))
        force[1:8:2, 0] = (1-width)/4
        force[8:, 0] = width/4
        nodes = np.arange(8)[:, None] >> np.arange(3) & 1
        xyz = np.vstack((nodes, nodes[1::2]+[1, 0, 0]))
        free = (xyz.ravel() != 0) & (np.diag(P) == 1)
        A = P[:, free]
        u = A @ np.linalg.solve(A.T @ K @ A, A.T @ force.ravel())
        exact = (xyz * [1., -.3, -.3]).ravel()
        error = np.linalg.norm(u-exact)/np.linalg.norm(exact)
        if not error <= 1e-8:
            raise ValueError("uniaxial displacement error")
        lateral = np.roll(force, 1, axis=1).ravel()
        ref = lateral[keep] @ np.linalg.solve(raw, lateral[keep])
        rhs = T.T @ lateral
        change = rhs @ np.linalg.solve(stable, rhs)/ref - 1
        print(width, "raw", before, "extended", after, "axial", error, "compliance_change", change)
        if not (after <= 1e5 and (width != 1e-8 or before >= 100*after)):
            raise ValueError("stability gate")


if __name__ == "__main__":
    main(sys.argv[1])

"""Offline WF3b-5. Compare nested displacement spaces on one audited solid."""
import sys
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix, diags, kron
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import cg

if __package__:
    from .check_world_elastic3 import H, reference
else:
    from check_world_elastic3 import H, reference

BITS = np.arange(8)[:, None] >> np.arange(3) & 1


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def prolongation(nodes, cells, stride, phase):
    # Central one-pitch interval permits a symmetric 25-pitch clear span.
    knots = np.r_[np.arange(22, 35, stride), np.arange(35, 48, stride)]
    y = nodes[:, 1].clip(22, 47)
    j = np.searchsorted(knots, y, side='right').clip(1, len(knots)-1)
    q = (nodes-phase)/stride
    q[:, 1] = j-1+(y-knots[j-1])/(knots[j]-knots[j-1])
    base = np.floor(q).astype(int)
    w = np.where(BITS, (q-base)[:, None], 1-(q-base)[:, None]).prod(2)
    row, bit = np.nonzero(w)
    corners = base[row]+BITS[bit]
    _, group = np.unique(corners, axis=0, return_inverse=True)
    # A coarse basis gets separate coefficients on disconnected patches.
    # Connect (fine node, coarse corner) pairs only inside one material cell.
    slots = np.full(w.shape, -1, dtype=int)
    slots[row, bit] = np.arange(len(row))
    piece, local, bit_in = np.nonzero(w[cells])
    idx = slots[cells[piece, local], bit_in]
    order = np.lexsort((group[idx], piece))
    a, b = order[:-1], order[1:]
    same = (piece[a] == piece[b]) & (group[idx[a]] == group[idx[b]])
    graph = coo_matrix((np.ones(same.sum()), (idx[a[same]], idx[b[same]])),
                       shape=(len(row), len(row)))
    n, col = connected_components(graph, directed=False)
    T = coo_matrix((w[row, bit], (row, col)), shape=(len(nodes), n)).tocsr()
    xyz = np.empty((n, 3))
    xyz[col] = corners
    xyz[:, 1] = knots[xyz[:, 1].astype(int)]
    xyz[:, [0, 2]] = xyz[:, [0, 2]]*stride+phase
    target = nodes.copy()
    target[:, 1] = y
    require(np.max(abs(T @ xyz-target)) < 1e-10 and
            np.max(abs(T.sum(axis=1).A1-1)) < 1e-12, "affine reproduction")
    return kron(T, np.eye(3), format='csr'), xyz[:, 1]


def coarse(nodes, cells, K, stride, phase):
    T, y = prolongation(nodes, cells, stride, phase)
    A = T.T @ K @ T
    free = np.repeat((y > 22) & (y < 47), 3)
    u = np.zeros(len(free))
    u[1::3] = np.where(y == 22, -1e-6, np.where(y == 47, 1e-6, 0))
    interior = A[free][:, free].tocsr()
    rhs = -(A @ u)[free]
    require(np.all(interior.diagonal() > 0), "empty support")
    u[free], status = cg(interior, rhs, M=diags(1/interior.diagonal()), rtol=1e-11, maxiter=2500)
    force = A @ u
    energy = u @ force/2
    reaction = force[1::3][y == 47].sum()
    require(status == 0 and np.linalg.norm(force[free]) <= 1e-8*np.linalg.norm(rhs),
            "coarse convergence")
    require(reaction > 0 and abs(energy/reaction/1e-6-1) <= 1e-6 and
            np.linalg.norm(force[~free].reshape(-1, 3).sum(0)) <= 1e-6*reaction,
            "coarse balance")
    return (T @ u).reshape(-1, 3), energy, reaction


def observations(nodes, cells, data):
    # The face opposite each apex is either paired internally or on the OBJ.
    faces = data['x'][:, 1:]
    ids = np.unique(faces.reshape(-1, 3), axis=0, return_inverse=True)[1].reshape(-1, 3)
    _, first, count = np.unique(np.sort(ids, axis=1), axis=0, return_index=True, return_counts=True)
    require(count.max() == 2, "invalid face incidence")
    idx = first[count == 1]
    tri = faces[idx]*.1
    elem = data['cell'][idx]
    _, vertex = np.unique(ids[idx].ravel(), return_index=True)
    origin = nodes[cells[elem, 0]]*H-.1
    local = ((tri-origin[:, None])/H).reshape(-1, 3)[vertex]
    weights = np.where(BITS, local[:, None], 1-local[:, None]).prod(2)
    surface = cells[elem[vertex//3]]
    centroid = tri.mean(1)
    x, y, z = centroid.T
    x = (x-3*H)/(2.9*3*H)
    y = y/(1.2*3*H)
    mask = (abs(z) <= .004) & (np.hypot(x, y) <= 1.3)
    require(tri[mask, :, 0].max() > .032 and np.max(abs(tri[mask, :, 1])) < .020,
            "expected X overlap or Y clearance missing")
    sectors = np.floor(np.arctan2(y[mask], x[mask])*4/np.pi).astype(int) % 8
    a, b, c = tri[mask].transpose(1, 0, 2)
    area = np.linalg.norm(np.cross(b-a, c-a), axis=1)/2
    total = np.bincount(sectors, area, minlength=8)
    require(np.all(total > 0), "missing wall sector")
    q = (centroid[mask]-origin[mask])/H
    factors = np.where(BITS, q[:, None], 1-q[:, None])
    grad = (2*BITS-1)*np.roll(factors, 1, 2)*np.roll(factors, 2, 2)/H

    def measure(u, energy, force):
        fixed = abs(nodes[:, 1]-34.5) >= 12.5
        prescribed = np.sign(nodes[fixed, 1:2]-34.5)*np.array([0, 1e-6, 0])
        require(np.max(abs(u[fixed]-prescribed)) < 1e-18, "grip drift")
        displacement = np.einsum('ij,ijk->ik', weights, u[surface])
        du = u[cells[elem[mask]]].transpose(0, 2, 1) @ grad
        strain = .5*(du+du.transpose(0, 2, 1))
        dev = strain-np.trace(strain, axis1=1, axis2=2)[:, None, None]*np.eye(3)/3
        vm = np.sqrt(1.5)*200e9/1.3*np.linalg.norm(dev, axis=(1, 2))
        return force, energy, displacement, np.bincount(sectors, area*vm)/total
    return measure


def trial(path, previous):
    nodes, cells, data, K, native, other, energy, force, passed = reference(path, fixed_grip=True)
    measure = observations(nodes, cells, data)
    fine = measure(native, energy, force)
    print(path.stem, "fixed N J", force, energy, "relative to round4", force/previous-1,
          "sector MPa", fine[3]/1e6)
    second = measure(other, energy, force)
    delta = np.linalg.norm(native-other, axis=1)
    worst = delta.argmax()
    print("max nodal discrepancy m", delta[worst], nodes[worst], "diagonal N/m",
          K.diagonal().reshape(-1, 3)[worst], "surface and wall relative differences",
          *[np.linalg.norm(a-b)/np.linalg.norm(a) for a, b in zip(fine[2:], second[2:])])
    for step in (3, 2):
        pair = []
        for phase in (0, 1):
            pair.append(measure(*coarse(nodes, cells, K, step, phase)))
        require(min(x[1] for x in pair) >= energy*(1-1e-6), "coarse energy below fine")
        for label, x, y in [('0/fine', pair[0], fine), ('1/fine', pair[1], fine),
                            ('1/0', pair[1], pair[0])]:
            errors = [float(np.linalg.norm(a-b)/np.linalg.norm(b)) for a, b in zip(x, y)]
            print(step, label, "N", x[0], "force energy surface wall", *errors, flush=True)
            require(np.isfinite(errors).all(), "invalid metric")
            if step == 2:
                passed &= all(np.array(errors) <= [.03, .03, .05, .10])
    return passed


if __name__ == '__main__':
    results = []
    for seed, previous in [(17, 5517.47), (29, 5917.81), (43, 5433.08)]:
        results.append(trial(Path(sys.argv[1])/f"{seed}-flat-0.bin", previous))
    print("WF3b-5", results, "PASS" if all(results) else "HOLD")

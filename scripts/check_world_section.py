"""Offline WF3b check: independent connectivity, sparse assembly and direct solve."""
import json
import sys
from pathlib import Path

import trimesh

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve


def relative(value, reference):
    return np.linalg.norm(value - reference) / np.linalg.norm(reference)


def section(row):
    n = row['n']
    m = n // 8
    xy = np.asarray(row['xy'])
    # Check both radial endpoints against the source surface, independently
    # of native triangle slicing. Brute-force to avoid spatial index dependencies.
    root = Path("workspace/ed/e4b") / row["id"] / "support/candidate"
    report = json.loads((root / "report.json").read_text())
    mesh = trimesh.load_mesh(root / "mesh.obj", process=False)
    endpoints = xy.reshape(n, m+1, 2)[:, [0, -1]].reshape(-1, 2)
    endpoints = endpoints / .1 + np.array(report["request"]["center"]) * report["grid_pitch"]
    query = np.c_[endpoints, np.zeros(len(endpoints))]
    distances = [trimesh.proximity.closest_point_naive(mesh, chunk)[1].max()
                 for chunk in np.array_split(query, len(query)//16)]
    if not max(distances) < 1e-8:
        raise ValueError("section endpoints off source mesh")
    nodes = np.arange(n * (m+1)).reshape(n, m+1)
    a = nodes[:, :-1].ravel()
    b = np.roll(nodes, -1, axis=0)[:, :-1].ravel()
    # Split each radial quadrilateral along the opposite diagonal.
    triangles = np.stack((np.c_[a, a+1, b], np.c_[a+1, b+1, b]), axis=1).reshape(-1, 3)
    design = np.ones((len(triangles), 3, 3))
    design[:, :, 1:] = xy[triangles]
    area = np.linalg.det(design) / 2
    if area.min() <= 0:
        raise ValueError('inverted reference')
    grad = np.linalg.inv(design)[:, 1:, :]
    B = np.zeros((len(area), 3, 6))
    B[:, 0, ::2] = B[:, 2, 1::2] = grad[:, 0]
    B[:, 1, 1::2] = B[:, 2, ::2] = grad[:, 1]
    D = np.linalg.inv(np.array([[1., -.3, 0], [-.3, 1, 0], [0, 0, 2.6]]) / 2e11)
    K = (B.transpose(0, 2, 1) @ D @ B) * (.001 * area[:, None, None])
    idx = (2 * triangles[:, :, None] + np.arange(2)).reshape(-1, 6)
    i, j = np.broadcast_arrays(idx[:, :, None], idx[:, None, :])
    K = coo_matrix((K.ravel(), (i.ravel(), j.ravel()))).tocsr()
    free = (2 * a[:, None] + np.arange(2)).ravel()
    u = (xy * [1e-4, -3e-5]).ravel()
    u[free] = 0
    u[free] = spsolve(K[free][:, free], -(K @ u)[free])
    energy = .5 * u @ (K @ u)
    stress = (D @ B @ u[idx, None]).squeeze(-1)
    xx, yy, shear = stress.T
    vm = np.sqrt(xx**2 + yy**2 - xx*yy + 3*shear**2)
    native = np.stack((np.c_[a, a+1, b+1], np.c_[a, b+1, b]), axis=1).reshape(-1, 3)
    design[:, :, 1:] = xy[native]
    weights = np.linalg.det(design)/2

    def inner(values, areas):
        w = areas.reshape(n, m, 2)[:, 0]
        return (values.reshape(n, m, 2)[:, 0]*w).sum(1)/w.sum(1)

    rim = nodes[:, 0]
    disp = np.array(row['u']).reshape(-1, 2)[rim]
    errors = [relative(row['J'], energy), relative(disp, u.reshape(-1, 2)[rim]),
              relative(inner(np.array(row['vm']), weights), inner(vm, area))]
    return disp, errors, max(distances)


def main(path):
    with open(path) as data:
        rows = [json.loads(line) for line in data]
    cases = [(f'{seed}-flat-0', n) for seed in (17, 29, 43) for n in (64, 128, 256)]
    if [(r['id'], r['n']) for r in rows] != cases:
        raise ValueError('missing or unexpected case')
    passed = True
    for r in rows:
        u, err, distance = section(r)
        change = []
        if r['n'] != 64:
            change = [relative(last_energy, r['J']), relative(last_u, u[::2])]
        last_energy, last_u = r['J'], u
        print(r['id'], r['n'], 'surface', float(distance), 'reference', *map(float, err), 'refinement', *map(float, change))
        if r['n'] == 256:
            passed &= all(x <= y for x, y in zip(err+change, [.02, .03, .1, .05, .05]))
    if not passed:
        raise ValueError('hold WF3b')
    print('section reference PASS')


if __name__ == '__main__':
    main(sys.argv[1])

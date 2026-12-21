"""Small CPU parity fingerprint for workstations without the native build stack."""
import hashlib

import numpy as np

from genesis_lite.futures import CLOCK, height_bounds


def probe():
    t = np.array(CLOCK)/60
    signs = np.where(np.arange(256)[:, None] & (1 << np.arange(8)), 1., -1.)
    outputs = []
    for a in (-4., 0., 4.):
        v = 1-9*t+a*np.maximum(t-.5, 0)+signs[:, :7]*.005
        center, loose, tight = height_bounds(1+signs[:, 7]*.01, v)
        target = 1+.5*(1-9*.75)+a/8
        if not np.all((abs(center-target) <= tight+1e-12) & (tight <= loose)):
            raise ValueError("invalid sensor corner")
        outputs.append([center, loose, tight])
    return hashlib.sha256(np.asarray(outputs, dtype="<f8").tobytes()).hexdigest()


if __name__ == "__main__":
    print(np.__version__, probe())

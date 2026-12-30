"""The cell index always denotes the low xyz corner of one coarse cell."""
from __future__ import annotations

from itertools import product
import numpy as np

from ..field import validate_field

RES = 24
FACTOR = 6
HI = (RES - 1) * FACTOR + 1
DX = 2.0 / (RES - 1)
BAND = 1.25
PATCH = 4
WIDTH = FACTOR + 1
FORMAT = "cell-distance-v1"


def active_cells(coarse: np.ndarray,side: int=RES,*,allow_hidden: bool=False) -> np.ndarray:
    a = validate_field(coarse,solid=not allow_hidden)
    if len(a)!=side or not 8<=side<=96:
        raise ValueError("Unexpected coarse resolution")
    if allow_hidden and (a.min()>np.sqrt(3)/(side-1) or any(np.any(np.take(a,[0,-1],axis=d)<=0)
                                                              for d in range(3))):
        raise ValueError("Invalid surface support")
    windows = np.lib.stride_tricks.sliding_window_view(a, (2,)*3)
    low = windows.min(axis=(-1, -2, -3))
    high = windows.max(axis=(-1, -2, -3))
    threshold = np.float32(2./(side-1))*np.float32(BAND)
    return np.argwhere((low < threshold) & (high > -threshold))


def patches(coarse: np.ndarray, cells: np.ndarray) -> np.ndarray:
    windows = np.lib.stride_tricks.sliding_window_view(np.pad(coarse, 1, mode="edge"), (PATCH,)*3)
    return np.ascontiguousarray(windows[tuple(cells.T)] / (2./(len(coarse)-1)), dtype=np.float32)


def dense_targets(fine: np.ndarray, cells: np.ndarray) -> np.ndarray:
    if fine.shape != (HI,)*3:
        raise ValueError("Unaligned target")
    windows = np.lib.stride_tricks.sliding_window_view(fine, (WIDTH,)*3)
    return np.ascontiguousarray(windows[tuple((cells*FACTOR).T)] / DX, dtype=np.float32)


def interpolation_matrix() -> np.ndarray:
    xyz = np.indices((WIDTH,)*3).reshape(3, -1).T / FACTOR
    mat = np.zeros((PATCH**3, WIDTH**3), dtype=np.float32)
    for corner in product(range(2), repeat=3):
        idx = np.ravel_multi_index(tuple(1+c for c in corner), (PATCH,)*3)
        mat[idx] = np.prod(np.where(corner, xyz, 1-xyz), axis=1)
    return mat

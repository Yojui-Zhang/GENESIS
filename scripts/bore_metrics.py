"""Shared offline paired occupancy metrics for E2h and later studies."""
import numpy as np
from scipy.ndimage import binary_dilation, binary_erosion


def regions(solid, bored):
    hole = solid & ~bored
    if (bored & ~solid).any() or not hole.any():
        raise ValueError("expected nested paired targets")
    wall = bored & binary_dilation(hole)
    skin = bored & ~wall & ~binary_erosion(solid)
    return dict(hole=hole, wall=wall, skin=skin, bulk=bored & ~wall & ~skin, outside=~solid)


def errors(pred, target, masks):
    return {name:dict(size=int(mask.sum()), extra=int((mask & pred & ~target).sum()),
                      missing=int((mask & ~pred & target).sum()))
            for name,mask in masks.items()}


def measure(solid, bored, solid_field, bored_field):
    masks = regions(solid,bored)
    hole = masks["hole"]
    before, after = solid_field < 0, bored_field < 0
    changed = before ^ after
    opened = int((hole & before & ~after).sum())
    spill = int((~hole & changed).sum())
    n = int(hole.sum())
    center = (bored_field[11:13,11:13,:] <= 0).sum((0,1))
    layers = hole.any((0,1))
    # Exploratory continuous response. Sign changes alone miss subthreshold shifts.
    response = dict(increased=int((bored_field[hole]>solid_field[hole]).sum()),
                    solid_mean=float(solid_field[hole].mean(dtype=np.float64)),
                    bored_mean=float(bored_field[hole].mean(dtype=np.float64)),
                    bored_max=float(bored_field[hole].max()))
    return dict(response=response,solid=errors(before,solid,masks), bored=errors(after,bored,masks),
                flipped={k:int((changed & m).sum()) for k,m in masks.items()},
                opened=opened, spill=spill, opened_fraction=opened/n, spill_per_hole=spill/n,
                center_nonpositive=center.tolist(), fully_blocked=int((center[layers]==4).sum()),
                target_layers=np.flatnonzero(layers).tolist(),
                blocked=((bored_field<=0) & hole).sum((0,1)).tolist())

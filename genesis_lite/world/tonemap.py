from __future__ import annotations
import numpy as np


def filmic(rgb: np.ndarray, exposure_ev: float=0.) -> np.ndarray:
    """Fixed filmic display transform; no per-frame auto exposure or brightness drift."""
    if not np.isfinite(rgb).all() or not np.isfinite(exposure_ev) or abs(exposure_ev)>16:
        raise ValueError('nonfinite radiance/exposure or exposure outside +/-16 EV')
    x=np.maximum(rgb,0)*2.**exposure_ev
    return np.clip((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0,1)

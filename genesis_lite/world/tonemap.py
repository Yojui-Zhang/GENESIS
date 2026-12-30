from __future__ import annotations
import numpy as np


def srgb_to_linear(a: np.ndarray) -> np.ndarray:
    return np.where(a<=.04045,a/12.92,((a+.055)/1.055)**2.4)

def linear_to_srgb(a: np.ndarray) -> np.ndarray:
    a=np.clip(a,0,1);return np.where(a<=.0031308,12.92*a,1.055*a**(1/2.4)-.055)


def filmic(rgb: np.ndarray, exposure_ev: float=0.) -> np.ndarray:
    """Fixed filmic display transform; no per-frame auto exposure or brightness drift."""
    if not np.isfinite(rgb).all() or not np.isfinite(exposure_ev) or abs(exposure_ev)>16:
        raise ValueError('nonfinite radiance/exposure or exposure outside +/-16 EV')
    x=np.maximum(rgb,0)*2.**exposure_ev
    return np.clip((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0,1)

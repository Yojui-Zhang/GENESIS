from __future__ import annotations
import numpy as np


def srgb_to_linear(a: np.ndarray) -> np.ndarray:
    return np.where(a<=.04045,a/12.92,((a+.055)/1.055)**2.4)

def linear_to_srgb(a: np.ndarray) -> np.ndarray:
    a=np.clip(a,0,1);return np.where(a<=.0031308,12.92*a,1.055*a**(1/2.4)-.055)

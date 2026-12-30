from __future__ import annotations
from typing import Literal, Sequence
import math
import numpy as np

Curve = Literal['linear', 'smooth']


def sample_curve(times: Sequence[float], values: Sequence[float], time: float, curve: Curve = 'linear') -> float:
    """Bounded interpolation; smooth mode has zero endpoint velocity per segment."""
    if len(times) != len(values) or not times or not math.isfinite(time):
        raise ValueError('invalid motion samples')
    if curve == 'linear':
        return float(np.interp(time, times, values))
    if curve != 'smooth':
        raise ValueError('unknown motion interpolation')
    if time <= times[0]:
        return float(values[0])
    if time >= times[-1]:
        return float(values[-1])
    i = int(np.searchsorted(times, time, side='right')) - 1
    u = (time-times[i])/(times[i+1]-times[i])
    u = u*u*(3-2*u)
    return float(values[i]+u*(values[i+1]-values[i]))

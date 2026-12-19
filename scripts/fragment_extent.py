"""Offline B30. Support of a fragment along the observation normal."""
import numpy as np


def cross(a, b):
    return a[..., 0]*b[..., 1] - a[..., 1]*b[..., 0]


def hull(points):
    """Monotone chain, retaining endpoints even when the projection collapses."""
    def chain(sequence):
        result = []
        for p in sequence:
            while len(result) >= 2 and cross(result[-1]-result[-2], p-result[-2]) <= 0:
                result.pop()
            result.append(p)
        return result[:-1]

    unique = np.unique(points, axis=0)
    if len(unique) <= 2:
        return unique
    return np.array(chain(unique) + chain(unique[::-1]))


def distance(polygons):
    """Minimum origin distance to any filled convex polygon, including segments."""
    end = np.roll(polygons, -1, axis=1)
    signed = cross(polygons, end)
    inside = (signed > 0).all(1) | (signed < 0).all(1)
    if inside.any():
        return 0.
    v = end-polygons
    length2 = (v*v).sum(2)
    t = np.divide(-(polygons*v).sum(2), length2, where=length2 > 0, out=np.zeros_like(length2))
    return float(np.linalg.norm(polygons + np.clip(t, 0, 1)[..., None]*v, axis=2).min())


def extent(triangles, point, direction, pitch):
    normal = direction / np.linalg.norm(direction)
    u = np.cross(normal, np.eye(3)[np.argmin(abs(normal))])
    u /= np.linalg.norm(u)
    projected = (triangles-point) @ np.stack((u, np.cross(normal, u)), axis=1) / pitch
    if not np.isfinite(projected).all() or not len(projected):
        raise ValueError("invalid tangent projection")
    area = .5*abs(cross(projected[:, 1]-projected[:, 0], projected[:, 2]-projected[:, 0]))
    envelope = distance(hull(projected.reshape(-1, 2))[None])
    union = distance(projected)
    if envelope > union + 1e-7:
        raise ValueError("inconsistent projected distances")
    return dict(hull=envelope, union=union, collapsed=int((area <= 1e-12).sum()))

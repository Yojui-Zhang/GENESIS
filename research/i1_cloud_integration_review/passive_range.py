"""Operator-only one-beam view of a materialized, validated box-world snapshot.
No actor packet, receipt, solver, timeline, cache, or scene edit is produced.
"""
from dataclasses import dataclass
from typing import Literal
import numpy as np
from genesis_lite.world.contracts import World
from genesis_lite.world.geometry import ReferenceGeometry, euler
from genesis_lite.world.render import ReferenceRenderer

RANGE_M = 1.0
EPS_M = 1e-5
MAX_OBJECTS = 8
MAX_PARTS = 16


@dataclass(frozen=True)
class RangeView:
    status: Literal['HIT', 'NO_RETURN', 'UNKNOWN']
    distance_m: float | None = None


def bounded(values, low, high):
    a = np.asarray(values, dtype=float)
    return bool(np.isfinite(a).all() and (a >= low).all() and (a <= high).all())


def inspect_range(snapshot: World, actor_id: str) -> RangeView:
    """Synthetic root-mounted local +X beam; self excluded by definition.
    NO_RETURN means no accepted box hit along this one finite beam only.
    This is not clearance, a validated sensor, or a private actor interface.
    """
    unknown = RangeView('UNKNOWN')
    if not isinstance(snapshot, World) or len(snapshot.objects) > MAX_OBJECTS:
        return unknown
    actors = [obj for obj in snapshot.objects if obj.id == actor_id]
    if len(actors) != 1 or actors[0].agent is None:
        return unknown
    actor = actors[0]
    if not bounded(actor.position, -128, 128) or not bounded(actor.rotation, -2*np.pi, 2*np.pi):
        return unknown
    origin = np.asarray(actor.position, dtype=float)
    direction = (euler(actor.rotation) @ np.array([1., 0., 0.]))[None, :]
    geometry = ReferenceGeometry()
    nearest = np.inf
    total_parts = 0
    for obj in snapshot.objects:
        if obj.id == actor_id:
            continue
        definition = snapshot.definitions.get(obj.kind)
        if definition is None or definition.joints:
            return unknown
        total_parts += len(definition.parts)
        if total_parts > MAX_PARTS or any(p.primitive != 'box' or not p.visible for p in definition.parts):
            return unknown
        if not (bounded(obj.position, -128, 128) and bounded(obj.rotation, -2*np.pi, 2*np.pi)
                and bounded(obj.scale, .1, 10)):
            return unknown
        if any(not (bounded(p.offset, -128, 128) and bounded(p.rotation, -2*np.pi, 2*np.pi)
                    and bounded(p.half, .01, 2)) for p in definition.parts):
            return unknown
        for surface in geometry.surfaces(obj, definition):
            if not (np.isfinite(surface.center).all() and np.isfinite(surface.rotation).all()
                    and np.isfinite(surface.half).all() and (surface.half > 0).all()):
                return unknown
            local_origin = (origin - surface.center) @ surface.rotation
            if (np.abs(local_origin) <= surface.half + EPS_M).all():
                return unknown
            t, _, _ = ReferenceRenderer.hit(surface, origin, direction)
            distance = float(t[0])
            if np.isnan(distance) or distance <= EPS_M:
                return unknown
            nearest = min(nearest, distance)
    return RangeView('HIT', float(nearest)) if nearest <= RANGE_M else RangeView('NO_RETURN')

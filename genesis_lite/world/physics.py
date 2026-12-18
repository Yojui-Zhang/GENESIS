from __future__ import annotations
from typing import Protocol
import numpy as np
from .contracts import World, Object, Motor
from .geometry import ReferenceGeometry

class PhysicsBackend(Protocol):
    def step(self, world: World, time: float) -> World: ...

class ReferencePhysics:
    """Reduced-coordinate hinge motors and conservative root AABB contacts."""
    def __init__(self, geometry: ReferenceGeometry | None = None) -> None:
        self.geometry = geometry or ReferenceGeometry()

    def _animate(self, obj: Object, world: World, time: float) -> None:
        definition = world.definitions[obj.kind]
        keys = obj.motion
        elapsed = max(0., time - obj.motion_start)
        if obj.motion_loop and keys and keys[-1].time > 0:
            elapsed %= keys[-1].time
        def track_value(samples: list[tuple[float, float]], default: float) -> float:
            if not samples:
                return default
            return float(np.interp(elapsed, [s[0] for s in samples], [s[1] for s in samples]))
        if keys and time >= obj.motion_start:
            velocities = [k for k in keys if k.velocity is not None]
            if velocities:
                desired = np.array([track_value([(k.time, k.velocity[i]) for k in velocities if k.velocity is not None], obj.velocity[i]) for i in range(3)])
                delta = desired - np.asarray(obj.velocity)
                limit = obj.drive_acceleration * world.dt
                obj.velocity = tuple(np.asarray(obj.velocity) + delta * min(1., limit / max(float(np.linalg.norm(delta)), 1e-12)))
        poses = self.geometry.joint_poses(obj, definition)
        surfaces = [s for s in self.geometry.surfaces(obj, definition) if s.collision]
        parents = {j.id:j.parent for j in definition.joints}
        total_mass = sum(s.mass for s in surfaces)
        gravity = np.asarray(world.environment.gravity)
        for j in definition.joints:
            lo, hi = j.limits
            m = obj.motors.get(j.id, Motor(angle=max(lo,min(0.,hi)),target=max(lo,min(0.,hi))))
            target = m.target
            if keys and time >= obj.motion_start:
                target = track_value([(k.time,k.targets[j.id]) for k in keys if j.id in k.targets], target)
            for emotion, mapping in definition.emotion_motors.items():
                target += getattr(obj.emotion, emotion) * mapping.get(j.id, 0.)
            target = float(np.clip(target, lo, hi))
            pose = poses[j.id]
            axis = pose.rotation @ (np.asarray(j.axis)/np.linalg.norm(j.axis))
            torque = 0.
            for s in surfaces:
                ancestor = s.joint
                while ancestor is not None and ancestor != j.id:
                    ancestor = parents[ancestor]
                if ancestor == j.id:
                    torque += float(np.cross(s.center-pose.center, gravity * s.mass * obj.mass/total_mass) @ axis)
            drive = np.clip(j.stiffness*(target-m.angle)-j.damping*m.speed, -j.torque_limit, j.torque_limit)
            speed = m.speed + float(drive+torque)/j.inertia*world.dt
            angle = float(np.clip(m.angle+speed*world.dt,lo,hi))
            if (angle == lo and speed < 0) or (angle == hi and speed > 0):
                speed = 0.
            obj.motors[j.id] = Motor(angle=angle,speed=speed,target=m.target)

    def step(self, world: World, time: float) -> World:
        w = world.model_copy(deep=True)
        if not w.objects:
            return w
        for o in w.objects:
            if o.dynamic:
                self._animate(o, w, time)
        pos = np.array([o.position for o in w.objects],dtype=float)
        vel = np.array([o.velocity for o in w.objects],dtype=float)
        inv = np.array([1/o.mass if o.dynamic else 0 for o in w.objects])
        dynamic = inv > 0
        vel[dynamic] += np.asarray(w.environment.gravity)*w.dt
        pos[dynamic] += vel[dynamic]*w.dt
        bounds = []
        collidable=[]
        for o in w.objects:
            parts = [s.bounds() for s in self.geometry.surfaces(o,w.definitions[o.kind]) if s.collision]
            collidable.append(bool(parts))
            if not parts:parts=[(np.asarray(o.position),np.asarray(o.position))]
            bounds.append((np.min([a for a,b in parts],axis=0)-o.position,np.max([b for a,b in parts],axis=0)-o.position))
        lo = np.array([a for a,b in bounds]); hi = np.array([b for a,b in bounds])
        for _ in range(3):
            # Sweep-and-prune avoids evaluating every disjoint object pair.
            active: list[int] = []
            for i in np.argsort(pos[:,0]+lo[:,0]):
                if not collidable[i]:continue
                active = [j for j in active if pos[j,0]+hi[j,0] > pos[i,0]+lo[i,0]]
                for j in active:
                    weight = inv[i]+inv[j]
                    if weight == 0:
                        continue
                    amin,amax = pos[i]+lo[i],pos[i]+hi[i]
                    bmin,bmax = pos[j]+lo[j],pos[j]+hi[j]
                    left,right = amax-bmin,bmax-amin
                    overlap = np.minimum(left,right)
                    if np.any(overlap <= 0):
                        continue
                    axis = int(np.argmin(overlap))
                    sign = 1. if left[axis] <= right[axis] else -1.
                    shift = sign*overlap[axis]
                    pos[i,axis] -= shift*inv[i]/weight
                    pos[j,axis] += shift*inv[j]/weight
                    relative = sign*(vel[j,axis]-vel[i,axis])
                    if relative < 0:
                        impulse = -(1+min(w.objects[i].restitution,w.objects[j].restitution))*relative/weight
                        vel[i,axis] -= sign*impulse*inv[i]
                        vel[j,axis] += sign*impulse*inv[j]
                active.append(int(i))
            if w.environment.ground_enabled:
                for i,o in enumerate(w.objects):
                    if dynamic[i] and pos[i,2]+lo[i,2] < 0:
                        pos[i,2] = -lo[i,2]
                        if vel[i,2]<0:
                            vel[i,2] = -vel[i,2]*o.restitution if abs(vel[i,2])>.15 else 0.
                            vel[i,:2] *= max(0.,1-o.friction*w.dt*10)
        for i,o in enumerate(w.objects):
            o.position = tuple(pos[i]); o.velocity = tuple(vel[i])
        return World.model_validate(w.model_dump())

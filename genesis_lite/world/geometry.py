from __future__ import annotations
from dataclasses import dataclass
from typing import Protocol
import math
import numpy as np
from numpy.typing import NDArray
from .contracts import Definition, Object, Material, Motor
from .sdf import SDFNode
Array = NDArray[np.float64]

def axis_rotation(axis: Array, angle: float) -> Array:
    x,y,z = axis / np.linalg.norm(axis)
    k = np.array([[0,-z,y],[z,0,-x],[-y,x,0]])
    return np.eye(3) + math.sin(angle)*k + (1-math.cos(angle))*(k@k)

def euler(rotation: tuple[float,float,float]) -> Array:
    x,y,z = rotation
    return axis_rotation(np.array([0.,0.,1.]),z) @ axis_rotation(np.array([0.,1.,0.]),y) @ axis_rotation(np.array([1.,0.,0.]),x)

@dataclass(frozen=True)
class Pose:
    center: Array
    rotation: Array

@dataclass(frozen=True)
class Surface:
    primitive: str
    center: Array
    rotation: Array
    half: Array
    material: Material
    mass: float
    joint: str | None
    vertices: Array | None = None
    faces: NDArray[np.int64] | None = None
    uv: Array | None = None
    visible: bool = True
    collision: bool = True
    sdf: SDFNode | None = None

    def bounds(self) -> tuple[Array, Array]:
        if self.vertices is not None:
            return self.vertices.min(axis=0), self.vertices.max(axis=0)
        extent = np.sqrt((self.rotation**2) @ (self.half**2)) if self.primitive == 'ellipsoid' else np.abs(self.rotation) @ self.half
        return self.center - extent, self.center + extent

class GeometryBackend(Protocol):
    def surfaces(self, obj: Object, definition: Definition) -> list[Surface]: ...

class ReferenceGeometry:
    def joint_poses(self, obj: Object, definition: Definition) -> dict[str, Pose]:
        root = Pose(np.asarray(obj.position), euler(obj.rotation))
        scale = np.asarray(obj.scale)
        pending = {j.id: j for j in definition.joints}
        result: dict[str, Pose] = {}
        while pending:
            before=len(pending)
            for name,j in list(pending.items()):
                if j.parent is not None and j.parent not in result:
                    continue
                parent = root if j.parent is None else result[j.parent]
                angle = obj.motors[name].angle if name in obj.motors else max(j.limits[0], min(0.,j.limits[1]))
                result[name] = Pose(parent.center + parent.rotation @ (np.asarray(j.offset)*scale), parent.rotation @ axis_rotation(np.asarray(j.axis), angle))
                del pending[name]
            if len(pending)==before:raise ValueError('invalid joint topology')
        return result

    def surfaces(self, obj: Object, definition: Definition) -> list[Surface]:
        root = Pose(np.asarray(obj.position), euler(obj.rotation))
        poses = self.joint_poses(obj, definition)
        scale = np.asarray(obj.scale)
        out = []
        rest_poses=None
        for p in definition.parts:
            if p.primitive not in ('ellipsoid','box','mesh','sdf_torus','sdf'):
                raise ValueError(f'unsupported geometry primitive {p.primitive}; install a compatible geometry/render/physics backend')
            pose = root if p.joint is None else poses[p.joint]
            center=pose.center+pose.rotation@(np.asarray(p.offset)*scale); rotation=pose.rotation@euler(p.rotation);half=np.asarray(p.half)*scale
            vertices=faces=uv=None
            if p.mesh is not None:
                v=np.asarray(p.mesh.vertices,dtype=float).copy()
                for name,delta in p.mesh.morphs.items():
                    weight=obj.morph_weights.get(name,getattr(obj.emotion,name,0.))
                    v+=weight*np.asarray(delta)
                vertices=(v*half)@rotation.T+center
                if p.mesh.skin is not None:
                    if rest_poses is None:
                        rest=obj.model_copy(deep=True);rest.motors={j.id:Motor(angle=float(np.clip(0,*j.limits)),target=float(np.clip(0,*j.limits))) for j in definition.joints}
                        rest_poses=self.joint_poses(rest,definition)
                    result=np.zeros_like(vertices)
                    for name in sorted({k for weights in p.mesh.skin for k in weights}):
                        weights=np.asarray([w.get(name,0.) for w in p.mesh.skin])[:,None]
                        if name=='__root__':transformed=vertices
                        else:
                            src,dst=rest_poses[name],poses[name]
                            transformed=(vertices-src.center)@src.rotation@dst.rotation.T+dst.center
                        result+=weights*transformed
                    vertices=result
                faces=np.asarray(p.mesh.faces,dtype=np.int64);uv=np.asarray(p.mesh.uv) if p.mesh.uv is not None else None
            out.append(Surface(p.primitive,center,rotation,half,obj.part_materials.get(p.id,p.material or obj.material),p.mass,p.joint,vertices,faces,uv,p.visible,p.collision,p.sdf))
        return out

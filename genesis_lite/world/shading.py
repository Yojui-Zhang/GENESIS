from __future__ import annotations
import numpy as np
from .geometry import Surface


def unit(x: np.ndarray) -> np.ndarray:
    return x/np.maximum(np.linalg.norm(x,axis=-1,keepdims=True),1e-12)


def candidate_rays(s: Surface, origin: np.ndarray, d: np.ndarray) -> np.ndarray:
    lo,hi=s.bounds();o=np.broadcast_to(origin,d.shape);parallel=abs(d)<1e-12;safe=np.where(parallel,1.,d)
    a,b=(lo-1e-8-o)/safe,(hi+1e-8-o)/safe
    near=np.where(parallel,-np.inf,np.minimum(a,b)).max(-1)
    far=np.where(parallel,np.inf,np.maximum(a,b)).min(-1)
    return (~(parallel&((o<lo-1e-8)|(o>hi+1e-8))).any(-1))&(far>=np.maximum(near,1e-5))


def primitive_frame(s: Surface, p: np.ndarray, normal: np.ndarray) -> tuple[np.ndarray,np.ndarray]:
    local=((p-s.center)@s.rotation)/s.half
    if s.primitive=='ellipsoid':
        # UV increases with azimuth and toward the north pole; use the same chart as OBJ export.
        t=np.stack((-local[...,1],local[...,0],np.zeros_like(local[...,0])),-1)
        pole=np.linalg.norm(t,axis=-1)<1e-8
        t=np.where(pole[...,None],np.asarray([0.,1.,0.]),t)
        t=(t*s.half)@s.rotation.T
        b=np.cross(normal,unit(t))
    elif s.primitive=='box':
        axis=np.argmax(abs(local),-1)
        t=np.eye(3)[(axis+1)%3]@s.rotation.T
        b=np.eye(3)[(axis+2)%3]@s.rotation.T
    else:
        raise ValueError('normal mapping needs supported UV chart; export a UV mesh for SDF')
    return t,b


def mapped_normal(n: np.ndarray,t: np.ndarray,b: np.ndarray,texture: np.ndarray) -> np.ndarray:
    # Keep the chart handedness (including mirrored UV islands) and reject degenerate UVs.
    tangent=t-n*(t*n).sum(-1,keepdims=True)
    length=np.linalg.norm(tangent,axis=-1,keepdims=True)
    tangent=unit(tangent)
    cross=np.cross(n,tangent)
    handed=(cross*b).sum(-1,keepdims=True)
    bitangent=cross*np.where(handed<0,-1.,1.)
    local=unit(texture*2-1)
    mapped=unit(tangent*local[...,:1]+bitangent*local[...,1:2]+n*local[...,2:])
    return np.where((length>1e-8)&(abs(handed)>1e-8)&((mapped*n).sum(-1,keepdims=True)>0),mapped,n)


def mesh_frame_hit(s: Surface,origin: np.ndarray,d: np.ndarray) -> tuple[np.ndarray,np.ndarray,np.ndarray,np.ndarray,np.ndarray]:
    if s.vertices is None or s.faces is None or s.uv is None:
        raise ValueError('normal-mapped mesh requires explicit UV')
    from .mesh import triangle_hit
    best=np.full(d.shape[:-1],np.inf);n=np.zeros_like(d);uv=np.zeros((*best.shape,2));t=np.zeros_like(d);b=np.zeros_like(d)
    # The reference path only computes tangent frames for normal-mapped meshes; production uses its own shader.
    for face in s.faces:
        vertices=s.vertices[face];coords=s.uv[face]
        dist,normal,tex=triangle_hit(vertices,np.array([[0,1,2]]),coords,origin,d)
        mask=dist<best
        if not mask.any():continue
        edges=vertices[1:]-vertices[0];delta=coords[1:]-coords[0];det=np.linalg.det(delta)
        basis=np.linalg.solve(delta,edges) if abs(det)>1e-10 else np.zeros((2,3))
        best[mask]=dist[mask];n[mask]=normal[mask];uv[mask]=tex[mask];t[mask]=basis[0];b[mask]=basis[1]
    return best,n,uv,t,b

from __future__ import annotations
from typing import Annotated
from pathlib import Path
import numpy as np
from pydantic import Field, model_validator
from ..schema import Strict, Vec3, Scalar

UV = tuple[Scalar,Scalar]
Face = tuple[int,int,int]

class Mesh(Strict):
    vertices: list[Vec3] = Field(min_length=3)
    faces: list[Face] = Field(min_length=1)
    uv: list[UV] | None = None
    morphs: dict[str,list[Vec3]] = Field(default_factory=dict)
    skin: list[dict[str,Annotated[float,Field(ge=0,le=1)]]] | None = None

    @model_validator(mode='after')
    def validate_mesh(self) -> Mesh:
        n=len(self.vertices)
        if any(len(set(f))!=3 or min(f)<0 or max(f)>=n for f in self.faces):raise ValueError('invalid mesh face')
        if self.uv is not None and len(self.uv)!=n:raise ValueError('UV count must match vertices')
        if any(len(v)!=n for v in self.morphs.values()):raise ValueError('morph topology differs')
        if self.skin is not None and (len(self.skin)!=n or any(not weights or abs(sum(weights.values())-1.)>1e-5 for weights in self.skin)):
            raise ValueError('skin weights must match vertices and sum to one')
        v=np.asarray(self.vertices);f=np.asarray(self.faces)
        if np.any(np.linalg.norm(np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]]),axis=1)<1e-12):raise ValueError('degenerate triangle')
        return self


def load_obj(path: Path) -> Mesh:
    """Triangulated OBJ with per-corner UV expansion; no external MTL execution."""
    vertices: list[Vec3]=[]; tex: list[UV]=[]; out: list[Vec3]=[]; uv: list[UV]=[]; faces: list[Face]=[]; lookup: dict[tuple[int,int|None],int]={};has_uv=True
    def idx(s: str,n: int) -> int:
        i=int(s);i=i-1 if i>0 else n+i if i<0 else -1
        if not 0<=i<n:raise ValueError('OBJ index out of range')
        return i
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            row=line.split('#',1)[0].split()
            if not row:continue
            if row[0]=='v':vertices.append(tuple(map(float,row[1:4])))
            elif row[0]=='vt':tex.append(tuple(map(float,row[1:3])))
            elif row[0]=='f':
                if len(row)!=4:raise ValueError('triangulate OBJ before importing')
                ids=[]
                for s in row[1:]:
                    fields=s.split('/'); vi=idx(fields[0],len(vertices));ti=idx(fields[1],len(tex)) if len(fields)>1 and fields[1] else None
                    key=(vi,ti)
                    if key not in lookup:
                        lookup[key]=len(out);out.append(vertices[vi]);uv.append(tex[ti] if ti is not None else (0.,0.));has_uv=has_uv and ti is not None
                    ids.append(lookup[key])
                faces.append(tuple(ids))
    return Mesh(vertices=out,faces=faces,uv=uv if has_uv else None)


def triangle_hit(vertices: np.ndarray,faces: np.ndarray,uv: np.ndarray|None,origin: np.ndarray,d: np.ndarray) -> tuple[np.ndarray,np.ndarray,np.ndarray]:
    shape=d.shape[:-1]; origin=np.broadcast_to(origin,d.shape);t=np.full(shape,np.inf);normal=np.zeros_like(d);coords=np.zeros((*shape,2))
    for face in faces:
        a,b,c=vertices[face];e1=b-a;e2=c-a;h=np.cross(d,e2);det=h@e1;safe=np.where(abs(det)>1e-10,det,1.);s=origin-a;u=(s*h).sum(-1)/safe;q=np.cross(s,e1);v=(d*q).sum(-1)/safe;dist=(q@e2)/safe
        mask=(abs(det)>1e-10)&(u>=0)&(v>=0)&(u+v<=1)&(dist>1e-5)&(dist<t)
        if not mask.any():continue
        n=np.cross(e1,e2);length=np.linalg.norm(n)
        if length<1e-12:continue
        n/=length;t[mask]=dist[mask];normal[mask]=np.where((d@n)[mask,None]>0,-n,n)
        coords[mask]=((1-u-v)[...,None]*uv[face[0]]+u[...,None]*uv[face[1]]+v[...,None]*uv[face[2]])[mask] if uv is not None else np.stack((u,v),-1)[mask]
    return t,normal,coords


def torus_hit(origin: np.ndarray,d: np.ndarray,major: float=.65,minor: float=.25) -> tuple[np.ndarray,np.ndarray,np.ndarray]:
    """Local normalized torus SDF, bounded ray marching."""
    origin=np.broadcast_to(origin,d.shape);speed=np.linalg.norm(d,axis=-1);safe=np.maximum(speed,1e-12);t=np.zeros(d.shape[:-1]);active=speed>1e-12;hit=np.zeros_like(active)
    def sdf(p: np.ndarray) -> np.ndarray:return np.hypot(np.hypot(p[...,0],p[...,1])-major,p[...,2])-minor
    # Sphere intersection bounds work even when starting inside the bounding sphere.
    a=(d*d).sum(-1);b=(origin*d).sum(-1);c=(origin*origin).sum(-1)-1.;det=b*b-a*c;root=np.sqrt(np.maximum(det,0));near=(-b-root)/np.maximum(a,1e-12);far=(-b+root)/np.maximum(a,1e-12)
    t=np.maximum(near,1e-5);active&=(det>=0)&(far>=t)
    for _ in range(128):
        if not active.any():break
        p=origin+d*t[...,None];dist=sdf(p);found=active&(abs(dist)<1e-5);hit|=found;active&=~found
        t=np.where(active,t+np.maximum(abs(dist),1e-5)/safe,t);active&=t<=far
    p=origin+d*t[...,None];eps=1e-4;n=np.stack([(sdf(p+axis*eps)-sdf(p-axis*eps))/(2*eps) for axis in np.eye(3)],-1)
    n/=np.maximum(np.linalg.norm(n,axis=-1,keepdims=True),1e-12);uv=np.stack((np.arctan2(p[...,1],p[...,0])/(2*np.pi)+.5,np.arctan2(p[...,2],np.hypot(p[...,0],p[...,1])-major)/(2*np.pi)+.5),-1)
    return np.where(hit,t,np.inf),n,uv

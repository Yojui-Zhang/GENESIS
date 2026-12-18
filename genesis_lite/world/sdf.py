from __future__ import annotations
from typing import Literal
import math
import numpy as np
from pydantic import Field, model_validator
from ..schema import Strict, Vec3


class SDFNode(Strict):
    operation: Literal['sphere','box','torus','union','intersection','difference']
    center: Vec3=(0.,0.,0.)
    radius: float=Field(default=.5,gt=0)
    half: Vec3=(.3,.3,.3)
    major: float=Field(default=.55,gt=0)
    minor: float=Field(default=.2,gt=0)
    children: list[SDFNode]=Field(default_factory=list)

    @model_validator(mode='after')
    def validate_shape(self)->SDFNode:
        if self.operation in ('union','intersection','difference'):
            if len(self.children)<2 or (self.operation=='difference' and len(self.children)!=2):raise ValueError('invalid SDF CSG children')
            if self.center!=(0.,0.,0.):raise ValueError('translate primitive children, not CSG nodes')
        else:
            if self.children:raise ValueError('primitive SDF cannot contain children')
            if min(self.half)<=0:raise ValueError('invalid SDF extents')
            bound={'sphere':self.radius,'box':math.hypot(*self.half),'torus':self.major+self.minor}[self.operation]
            if math.hypot(*self.center)+bound>1.+1e-9:raise ValueError('SDF primitive must fit normalized unit bounding sphere')
        return self

    def distance(self,p: np.ndarray)->np.ndarray:
        q=p-np.asarray(self.center)
        if self.operation=='sphere':return np.linalg.norm(q,axis=-1)-self.radius
        if self.operation=='box':
            a=abs(q)-np.asarray(self.half)
            return np.linalg.norm(np.maximum(a,0),axis=-1)+np.minimum(np.max(a,axis=-1),0)
        if self.operation=='torus':return np.hypot(np.hypot(q[...,0],q[...,1])-self.major,q[...,2])-self.minor
        first=self.children[0].distance(p)
        if self.operation=='difference':return np.maximum(first,-self.children[1].distance(p))
        op=np.minimum if self.operation=='union' else np.maximum
        for child in self.children[1:]:first=op(first,child.distance(p))
        return first


def sdf_hit(node: SDFNode,origin: np.ndarray,d: np.ndarray)->tuple[np.ndarray,np.ndarray,np.ndarray]:
    origin=np.broadcast_to(origin,d.shape);speed=np.linalg.norm(d,axis=-1);safe=np.maximum(speed,1e-12)
    a=(d*d).sum(-1);b=(origin*d).sum(-1);c=(origin*origin).sum(-1)-1.;det=b*b-a*c;root=np.sqrt(np.maximum(det,0));near=(-b-root)/np.maximum(a,1e-12);far=(-b+root)/np.maximum(a,1e-12)
    t=np.maximum(near,1e-5);active=(speed>1e-12)&(det>=0)&(far>=t);hit=np.zeros_like(active)
    for _ in range(160):
        if not active.any():break
        p=origin+d*t[...,None];dist=node.distance(p);found=active&(abs(dist)<1e-5);hit|=found;active&=~found
        t=np.where(active,t+np.maximum(abs(dist),1e-5)/safe,t);active&=t<=far
    p=origin+d*t[...,None];eps=1e-4;n=np.stack([(node.distance(p+axis*eps)-node.distance(p-axis*eps))/(2*eps) for axis in np.eye(3)],-1);n/=np.maximum(np.linalg.norm(n,axis=-1,keepdims=True),1e-12)
    uv=np.stack((np.arctan2(p[...,1],p[...,0])/(2*np.pi)+.5,np.arccos(np.clip(p[...,2]/np.maximum(np.linalg.norm(p,axis=-1),1e-12),-1,1))/np.pi),-1)
    return np.where(hit,t,np.inf),n,uv

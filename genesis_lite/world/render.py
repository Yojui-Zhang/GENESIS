from __future__ import annotations
from pathlib import Path
from typing import Protocol
import numpy as np
from PIL import Image
def unit(x: np.ndarray) -> np.ndarray:
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-12)
from .contracts import World
from .geometry import GeometryBackend, ReferenceGeometry, Surface
from .mesh import torus_hit
from .sdf import sdf_hit
from ..materials import srgb_to_linear,linear_to_srgb
from .appearance import load_hdr,sample_hdr,direct_brdf,sample_map
from .shading import primitive_frame, mapped_normal, mesh_frame_hit, candidate_rays
from .tonemap import filmic

class Renderer(Protocol):
    def render(self, world: World, width: int, height: int) -> Image.Image: ...

class ReferenceRenderer:
    """Tile-based analytic renderer; no external engine or neural screen-space redraw."""
    def __init__(self, assets: Path, geometry: GeometryBackend | None = None, tile: int = 64, *, tone_map: str='legacy', exposure_ev: float=0.) -> None:
        self.assets,self.geometry,self.tile = assets,geometry or ReferenceGeometry(),tile
        if tone_map not in ('legacy','filmic'):raise ValueError('invalid tone map')
        self.tone_map,self.exposure_ev=tone_map,exposure_ev

    @staticmethod
    def hit(s: Surface, origin: np.ndarray, d: np.ndarray) -> tuple[np.ndarray,np.ndarray,np.ndarray]:
        if s.primitive=='mesh':
            if s.vertices is None or s.faces is None:raise ValueError('mesh data missing')
            from .native import mesh_hit
            mask=candidate_rays(s,origin,d);t=np.full(d.shape[:-1],np.inf);n=np.zeros_like(d);uv=np.zeros((*t.shape,2))
            if mask.any():t[mask],n[mask],uv[mask]=mesh_hit(s.vertices,s.faces,s.uv,np.broadcast_to(origin,d.shape)[mask],d[mask])
            return t,n,uv
        o = ((origin-s.center) @ s.rotation)/s.half
        ray = (d @ s.rotation)/s.half
        if s.primitive=='sdf':
            if s.sdf is None:raise ValueError('SDF data missing')
            t,n,uv=sdf_hit(s.sdf,o,ray);return t,unit(n/s.half@s.rotation.T),uv
        if s.primitive=='sdf_torus':
            t,n,uv=torus_hit(o,ray);return t,unit(n/s.half@s.rotation.T),uv
        if s.primitive == 'ellipsoid':
            a = (ray*ray).sum(-1); b = (o*ray).sum(-1); c = (o*o).sum(-1)-1
            det = b*b-a*c; root = np.sqrt(np.maximum(det,0))
            safe_a=np.where(a>1e-20,a,1.)
            near,far = (-b-root)/safe_a,(-b+root)/safe_a
            t = np.where(near>1e-5,near,far)
            t = np.where((a>1e-20)&(det>=0)&(t>1e-5),t,np.inf)
            p = o+ray*np.where(np.isfinite(t),t,0)[...,None]
            normal = unit(p/s.half @ s.rotation.T)
            uv = np.stack((np.arctan2(p[...,1],p[...,0])/(2*np.pi)+.5,1-np.arccos(np.clip(p[...,2],-1,1))/np.pi),-1)
        elif s.primitive == 'box':
            parallel = np.abs(ray)<1e-10; safe = np.where(parallel,1,ray)
            a,b = (-1-o)/safe,(1-o)/safe
            near = np.where(parallel,-np.inf,np.minimum(a,b)).max(-1)
            far = np.where(parallel,np.inf,np.maximum(a,b)).min(-1)
            t = np.where(near>1e-5,near,far)
            t = np.where(~(parallel&(np.abs(o)>1)).any(-1)&(far>=np.maximum(near,0))&(t>1e-5),t,np.inf)
            p = o+ray*np.where(np.isfinite(t),t,0)[...,None]
            axis = np.argmax(np.abs(p),-1)
            normal = (np.eye(3)[axis]*np.sign(np.take_along_axis(p,axis[...,None],-1))) @ s.rotation.T
            uv = .5+.5*np.stack([np.take_along_axis(p,((axis+i)%3)[...,None],-1)[...,0] for i in (1,2)],-1)
        else:
            raise ValueError(f'unsupported primitive {s.primitive}')
        return t,normal,uv

    def render(self, world: World, width: int, height: int) -> Image.Image:
        if width<1 or height<1:
            raise ValueError('invalid image dimensions')
        surfaces = [s for o in world.objects for s in self.geometry.surfaces(o,world.definitions[o.kind]) if s.visible]
        textures = {}
        for s in surfaces:
            for key in (s.material.texture,s.material.roughness_map,s.material.metallic_map,s.material.normal_map):
                if key and key not in textures:
                    with Image.open(self.assets/key) as image:
                        textures[key] = np.asarray(image.convert('RGB'),dtype=np.float32)/255
        camera,env = world.camera,world.environment
        hdr=load_hdr(self.assets/env.hdri) if env.hdri else None
        eye = np.asarray(camera.eye); forward = unit(np.asarray(camera.target)-eye)
        right = unit(np.cross(forward,[0,0,1])); up = np.cross(right,forward)
        fov = np.tan(np.deg2rad(camera.fov)/2)
        output = np.empty((height,width,3),dtype=np.uint8)
        for y0 in range(0,height,self.tile):
            for x0 in range(0,width,self.tile):
                y1,x1 = min(y0+self.tile,height),min(x0+self.tile,width)
                x,y = np.meshgrid((np.arange(x0,x1)+.5)/width*2-1,1-(np.arange(y0,y1)+.5)/height*2)
                d = unit(forward+x[...,None]*right*fov*width/height+y[...,None]*up*fov)
                t = np.where(d[...,2]<-1e-8,-eye[2]/np.where(abs(d[...,2])>1e-8,d[...,2],1),np.inf)
                t = np.where((t>0)&env.ground_enabled,t,np.inf)
                p = eye+d*np.where(np.isfinite(t),t,0)[...,None]
                ground = np.broadcast_to(np.asarray(env.ground),d.shape).copy()
                if env.checker:
                    ground *= (.85+.15*((np.floor(p[...,0])+np.floor(p[...,1]))%2))[...,None]
                sky=np.asarray(env.sky) if hdr is None else sample_hdr(hdr,d)*env.hdri_strength
                rgb = np.where(np.isfinite(t)[...,None],ground,sky)
                normal = np.zeros_like(d); normal[...,2]=1
                geometric = normal.copy()
                rough = np.full(t.shape,.8);metal=np.zeros(t.shape);scatter=np.zeros(t.shape)
                for s in surfaces:
                    if s.material.normal_map and s.primitive=='mesh':
                        hit,n,uv,tangent,bitangent=mesh_frame_hit(s,eye,d)
                    else:
                        hit,n,uv = self.hit(s,eye,d)
                        if s.material.normal_map:
                            local_point=eye+d*np.where(np.isfinite(hit),hit,0)[...,None]
                            tangent,bitangent=primitive_frame(s,local_point,n)
                    mask=hit<t
                    if not mask.any():
                        continue
                    if s.material.texture:
                        tex = textures[s.material.texture]
                        rgb[mask]=srgb_to_linear(sample_map(tex,uv)[mask])
                    else:
                        rgb[mask]=s.material.color
                    geometric[mask]=n[mask]
                    if s.material.normal_map:
                        n=mapped_normal(n,tangent,bitangent,sample_map(textures[s.material.normal_map],uv))
                    normal[mask]=n[mask]; rough[mask]=s.material.roughness;metal[mask]=s.material.metallic;scatter[mask]=s.material.skin_scatter;t[mask]=hit[mask]
                    if s.material.roughness_map:rough[mask]=sample_map(textures[s.material.roughness_map],uv)[...,0][mask]
                    if s.material.metallic_map:metal[mask]=sample_map(textures[s.material.metallic_map],uv)[...,0][mask]
                visible=np.isfinite(t); point=eye+d*np.where(visible,t,0)[...,None]
                lit=rgb*env.ambient
                if hdr is not None:
                    reflected=d-2*(d*normal).sum(-1)[...,None]*normal
                    mean=hdr.mean(axis=(0,1));spec=sample_hdr(hdr,reflected)*(1-rough[...,None])+mean*rough[...,None]
                    lit+=env.hdri_strength*(rgb*(1-metal[...,None])*mean*.3+spec*(.04*(1-metal[...,None])+rgb*metal[...,None]))
                for light in world.lights:
                    if light.type=='point':
                        delta=np.asarray(light.vector)-point; dist=np.linalg.norm(delta,axis=-1); ld=unit(delta); attenuation=1/np.maximum(dist**2,.25)
                    else:
                        ld=np.broadcast_to(unit(np.asarray(light.vector)),d.shape); dist=np.full(t.shape,np.inf); attenuation=1.
                    shadow=np.zeros(t.shape,dtype=bool)
                    for s in surfaces:
                        hit,_,_=self.hit(s,point+geometric*1e-4,ld)
                        shadow|=np.isfinite(hit)&(hit<dist)
                    power=light.intensity*attenuation*~shadow*((geometric*ld).sum(-1)>0)
                    lit+=direct_brdf(rgb,rough,metal,scatter,normal,ld,-d)*np.asarray(light.color)*power[...,None]
                rgb[visible]=lit[visible]
                if env.fog_density:
                    fog=1-np.exp(-env.fog_density*np.where(visible,t,0))
                    rgb=rgb*(1-fog[...,None])+np.asarray(env.fog_color)*fog[...,None]
                if self.tone_map=='filmic':rgb=filmic(rgb,self.exposure_ev)
                elif hdr is not None:rgb=rgb/(1+rgb)
                output[y0:y1,x0:x1]=(linear_to_srgb(rgb)*255).astype(np.uint8)
        return Image.fromarray(output)

from __future__ import annotations
from pathlib import Path
import math,tempfile
import numpy as np
from PIL import Image
from .contracts import World
from .geometry import ReferenceGeometry,Surface
from .sdf import SDFNode
from ..schema import Material
from ..materials import linear_to_srgb
from .tonemap import filmic


def mesh_arrays(s:Surface,resolution:int=48)->tuple[np.ndarray,np.ndarray,np.ndarray|None]:
    if s.vertices is not None:
        if s.faces is None:raise ValueError('mesh missing faces')
        return s.vertices,s.faces,s.uv
    if s.primitive=='box':
        # Separate UV islands for each face; outward winding preserved.
        vertices=[];faces=[];uv=[]
        for axis in range(3):
            a,b=(axis+1)%3,(axis+2)%3
            for sign in (-1,1):
                start=len(vertices)
                for u,v in ((-1,-1),(1,-1),(1,1),(-1,1)):
                    p=np.zeros(3);p[axis]=sign;p[a]=u;p[b]=v;vertices.append(p);uv.append(((u+1)/2,(v+1)/2))
                faces.extend([(start,start+1,start+2),(start,start+2,start+3)] if sign>0 else [(start,start+2,start+1),(start,start+3,start+2)])
        v=np.asarray(vertices);f=np.asarray(faces);u=np.asarray(uv)
    elif s.primitive=='ellipsoid':
        n=max(8,resolution);m=n*2;vertices=[];uv=[];faces=[]
        for j in range(n+1):
            theta=math.pi*j/n
            for i in range(m+1):
                phi=2*math.pi*i/m-math.pi;vertices.append((math.sin(theta)*math.cos(phi),math.sin(theta)*math.sin(phi),math.cos(theta)));uv.append((i/m,1-j/n))
        for j in range(n):
            for i in range(m):
                a=j*(m+1)+i;b=a+m+1
                if j>0:faces.append((a,b,a+1))
                if j<n-1:faces.append((a+1,b,b+1))
        v=np.asarray(vertices);f=np.asarray(faces);u=np.asarray(uv)
    elif s.primitive in ('sdf','sdf_torus'):
        from skimage.measure import marching_cubes
        node=s.sdf or SDFNode(operation='torus',major=.65,minor=.25)
        n=max(16,resolution);axis=np.linspace(-1.02,1.02,n);xyz=np.stack(np.meshgrid(axis,axis,axis,indexing='ij'),-1);field=node.distance(xyz)
        v,f,_,_=marching_cubes(field,level=0.,spacing=(axis[1]-axis[0],)*3,gradient_direction='ascent');v+=axis[0];u=None
        # UV generation for arbitrary CSG is not solved by spherical projection; require explicit UV asset when textured.
    else:raise ValueError('unsupported pathtrace shape')
    v=(v*s.half)@s.rotation.T+s.center
    if not np.isfinite(v).all() or np.any(np.linalg.norm(np.cross(v[f[:,1]]-v[f[:,0]],v[f[:,2]]-v[f[:,0]]),axis=1)<1e-12):raise ValueError('degenerate render triangles')
    return v,f,u


def write_obj(path:Path,s:Surface)->None:
    v,f,uv=mesh_arrays(s)
    if uv is None and any((s.material.texture,s.material.roughness_map,s.material.metallic_map,s.material.normal_map)):
        raise ValueError('textured mesh/SDF needs explicit UV; no invented UV on arbitrary topology')
    with path.open('w',encoding='utf-8') as file:
        for x,y,z in v:file.write(f'v {x:.10g} {y:.10g} {z:.10g}\n')
        if uv is not None:
            for u,vv in uv:file.write(f'vt {u:.10g} {vv:.10g}\n')
        smooth=s.primitive=='ellipsoid'
        if smooth:
            n=(((v-s.center)@s.rotation)/(s.half**2))@s.rotation.T
            n/=np.maximum(np.linalg.norm(n,axis=1,keepdims=True),1e-12)
            for x,y,z in n:file.write(f'vn {x:.10g} {y:.10g} {z:.10g}\n')
        for face in f:
            ids=[int(i)+1 for i in face]
            file.write('f '+' '.join(f'{i}/{i}/{i}' if smooth else f'{i}/{i}' if uv is not None else str(i) for i in ids)+'\n')


def bsdf(m:Material,assets:Path)->dict:
    def tex(key:str,raw:bool)->dict:
        path=assets/key
        if not path.is_file():raise FileNotFoundError(path)
        return {'type':'bitmap','filename':str(path.resolve()),'raw':raw,'wrap_mode':'repeat','filter_type':'bilinear'}
    b={'type':'principled','base_color':tex(m.texture,False) if m.texture else {'type':'rgb','value':list(m.color)},'roughness':tex(m.roughness_map,True) if m.roughness_map else max(.01,m.roughness),'metallic':tex(m.metallic_map,True) if m.metallic_map else m.metallic}
    if m.skin_scatter:b['sheen']=min(.5,m.skin_scatter*.5) # Surface proxy only; not subsurface scattering.
    return {'type':'normalmap','normalmap':tex(m.normal_map,True),'bsdf':b} if m.normal_map else b


def export_scene(world:World,assets:Path,folder:Path)->dict:
    """Backend-neutral export manifest. The same scene is used for every camera/light revision."""
    folder.mkdir(parents=True,exist_ok=True);out={'shapes':[],'lights':[l.model_dump(mode='json') for l in world.lights],'camera':world.camera.model_dump(mode='json'),'environment':world.environment.model_dump(mode='json')}
    for o in world.objects:
        for i,s in enumerate(ReferenceGeometry().surfaces(o,world.definitions[o.kind])):
            if not s.visible:continue
            path=folder/f'{len(out["shapes"])}.obj';write_obj(path,s)
            out['shapes'].append({'object_id':o.id,'path':str(path.resolve()),'bsdf':bsdf(s.material,assets)})
    return out

class MitsubaRenderer:
    backend_id='mitsuba3'
    def __init__(self,assets:Path,spp:int=64,variant:str='scalar_rgb',seed:int=42,*,tone_map:str='legacy',exposure_ev:float=0.)->None:
        if spp<1 or variant not in ('scalar_rgb','llvm_ad_rgb','cuda_ad_rgb'):raise ValueError('invalid pathtrace settings')
        self.assets=assets;self.spp=spp;self.variant=variant;self.seed=seed
        if tone_map not in ('legacy','filmic'):raise ValueError('invalid tone map')
        self.tone_map,self.exposure_ev=tone_map,exposure_ev
        try:import mitsuba as mi
        except ImportError as exc:raise RuntimeError('install genesis-lite[render] for production path tracing') from exc
        self.mi=mi;mi.set_variant(variant)
    def render(self,world:World,width:int,height:int)->Image.Image:
        if min(width,height)<1:raise ValueError('invalid render resolution')
        mi=self.mi;T=mi.ScalarTransform4f
        # Mitsuba variant selection is process-global; API serializes requests.
        mi.set_variant(self.variant)
        with tempfile.TemporaryDirectory(prefix='genesis-pathtrace-') as folder:
            spec=export_scene(world,self.assets,Path(folder));env=world.environment;c=world.camera
            if env.fog_density:raise ValueError('pathtrace volume/fog not implemented; set fog_density=0')
            scene={'type':'scene','integrator':{'type':'path','max_depth':8},'sensor':{'type':'perspective','fov':c.fov,'fov_axis':'y','to_world':T.look_at(origin=c.eye,target=c.target,up=(0,0,1)),'sampler':{'type':'independent','sample_count':self.spp},'film':{'type':'hdrfilm','width':width,'height':height,'pixel_format':'rgb','rfilter':{'type':'tent'}}}}
            if env.hdri:
                from .appearance import load_hdr
                a=load_hdr(self.assets/env.hdri);scene['environment']={'type':'envmap','bitmap':mi.Bitmap(np.ascontiguousarray(a)),'scale':env.hdri_strength,'to_world':T.rotate([1,0,0],90)}
            else:scene['environment']={'type':'constant','radiance':{'type':'rgb','value':list(np.asarray(env.sky)*env.ambient)}}
            if env.ground_enabled:
                # Large finite plane; independent environment control, not a baked image.
                scene['ground']={'type':'rectangle','to_world':T.scale([1000,1000,1]),'bsdf':{'type':'diffuse','reflectance':{'type':'rgb','value':list(env.ground)}}}
            for i,l in enumerate(world.lights):
                energy={'type':'rgb','value':list(np.asarray(l.color)*l.intensity)}
                scene[f'light{i}']={'type':'point','position':list(l.vector),'intensity':energy} if l.type=='point' else {'type':'directional','direction':list(-np.asarray(l.vector)/np.linalg.norm(l.vector)),'irradiance':energy}
            for i,s in enumerate(spec['shapes']):scene[f'shape{i}']={'type':'obj','filename':s['path'],'bsdf':s['bsdf']}
            rendered=np.asarray(mi.render(mi.load_dict(scene),spp=self.spp,seed=self.seed),dtype=np.float32)
            if rendered.shape!=(height,width,3) or not np.isfinite(rendered).all():raise RuntimeError('invalid pathtrace output')
            mapped=linear_to_srgb(filmic(rendered,self.exposure_ev) if self.tone_map=='filmic' else 1-np.exp(-np.maximum(rendered,0)))
            return Image.fromarray(np.rint(mapped*255).astype(np.uint8))

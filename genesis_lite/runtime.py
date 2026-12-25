from __future__ import annotations
from pathlib import Path
from typing import Protocol
import importlib.util,hashlib,json,sys
import torch
from PIL import Image
from .config import Settings
from .planning import Plan,Planner,compile_plan,summary
from .world.contracts import World,Draft,Definition,Emotion,Object
from .world.registry import instantiate,builtin
from .world.geometry import ReferenceGeometry
from .world.articulated import ArticulatedPhysics,Kinematics
from .world.render import ReferenceRenderer,Renderer
from .world.physics import PhysicsBackend
from .world.timeline import Timeline
from .materials import NativeModel,MaterialRecord,commit_maps,spatial_features,lock_albedo_mean
from .emotion import EmotionExpert
from .memory import MemoryManager
from .io import atomic_bytes


def physics_backend(name:str,options:dict|None=None)->PhysicsBackend:
    options=options or {}
    if name=='auto':
        name='mujoco' if importlib.util.find_spec('mujoco') else 'reference'
        print('physics auto selected '+name+(' (preview, not production)' if name=='reference' else ''),file=sys.stderr)
    if name in ('mujoco','mujoco-v1'):
        from .world.mujoco_backend import MujocoPhysics
        return MujocoPhysics(substeps=options.get('substeps',2),curve=options.get('curve','linear'))
    if name in ('reference','articulated-v1'):return ArticulatedPhysics(substeps=options.get('substeps',2),iterations=options.get('iterations',4),curve=options.get('curve','linear'))
    raise ValueError('unsupported physics backend')


def render_backend(name:str,assets:Path,settings:Settings,variant:str='scalar_rgb')->Renderer:
    if name=='auto':
        name='mitsuba' if importlib.util.find_spec('mitsuba') else 'reference'
        print('renderer auto selected '+name+(' (preview, not production)' if name=='reference' else ''),file=sys.stderr)
    if name=='reference':return ReferenceRenderer(assets,tile=settings.tile_size)
    if name=='mitsuba':
        from .world.pathtrace import MitsubaRenderer
        return MitsubaRenderer(assets,settings.render_spp,variant)
    raise ValueError('unsupported renderer')

def file_hash(path:Path)->str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

class EmotionBackend(Protocol):
    def predict(self,event:str,prior:Emotion,settings:Settings)->Emotion: ...

class Runtime:
    def __init__(self,assets:Path,settings:Settings,definitions:dict[str,Definition]|None=None,*,planner:Planner|None=None,native:NativeModel|None=None,emotion:EmotionBackend|None=None,physics:PhysicsBackend|None=None,renderer:Renderer|None=None)->None:
        self.assets=assets.resolve();self.settings=settings;self.planner=planner;self.native=native;self.emotion_model=emotion
        self.geometry=ReferenceGeometry();self.physics=physics or physics_backend('reference');self.renderer=renderer or render_backend('reference',self.assets,settings)
        self.manager=MemoryManager(settings.memory);self.last_plan:Plan|None=None
        total=getattr(planner,'parameters',0)+(native.count() if native is not None else 0)+(sum(p.numel() for p in emotion.parameters()) if isinstance(emotion,EmotionExpert) else 0)
        if total>settings.parameter_budget:raise ValueError('deployed student and experts exceed combined parameter budget')
        self.timeline=Timeline(World(definitions=definitions or builtin()),self.physics,settings)
    @staticmethod
    def find(world:World,ident:str)->Object:
        for o in world.objects:
            if o.id==ident:return o
        raise ValueError('unknown object ID')
    def validate(self,world:World)->None:
        if len(world.objects)>self.settings.object_budget:raise ValueError('world object budget exceeded')
        seen=set()
        for o in world.objects:
            for s in self.geometry.surfaces(o,world.definitions[o.kind]):
                for key in (s.material.texture,s.material.roughness_map,s.material.metallic_map,s.material.normal_map):
                    if key and key not in seen:
                        path=self.assets/key
                        if not path.is_file() or file_hash(path)!=path.stem:raise ValueError('missing or corrupted material asset '+key)
                        seen.add(key)
        if world.environment.hdri:
            path=self.assets/world.environment.hdri
            if not path.is_file() or file_hash(path)!=path.stem:raise ValueError('missing or corrupted HDRI')
        if getattr(self.physics,'backend_id','')=='mujoco-v1':
            from .world.mujoco_backend import compile_mjcf
            compile_mjcf(world,self.physics.substeps)
    def edit(self,world:World,cause:str='edit')->None:
        w=World.model_validate(world.model_dump());old={o.id:o for o in self.timeline.world.objects}
        for o in w.objects:
            p=old.get(o.id)
            if p is None:continue
            if p.material.texture and o.material.texture==p.material.texture and (o.material.prompt!=p.material.prompt or o.material.color!=p.material.color or o.kind!=p.kind):
                for k in ('texture','roughness_map','metallic_map','normal_map'):setattr(o.material,k,None)
        self.validate(w);self.timeline.edit(w,cause)
    def apply_draft(self,draft:Draft)->World:
        if len(draft.objects)>self.settings.object_budget:raise ValueError('object budget exceeded')
        w=instantiate(draft,self.timeline.world);self.edit(w,'draft');return w
    def apply_plan(self,plan:Plan)->World:
        w=compile_plan(plan,self.timeline.world,self.settings.object_budget);self.edit(w,'plan');self.last_plan=plan;return w
    def generate(self,prompt:str,bindings:dict[str,str]|None=None)->World:
        if self.planner is None:raise RuntimeError('select --student or explicitly use --reference-planner')
        # Registry aliases are data, not hard-coded class weights. Resolve them before committing.
        world=self.timeline.world.model_copy(deep=True)
        for alias,kind in (bindings or {}).items():
            if kind not in world.definitions or (alias in world.definitions and alias!=kind):raise ValueError('invalid registry alias')
            world.definitions={**world.definitions,alias:world.definitions[kind]}
        world=World.model_validate(world.model_dump());p=self.planner.plan(prompt,world,self.settings.object_budget)
        if bindings:p=Plan.model_validate({**p.model_dump(),'groups':[{**g.model_dump(),'kind':bindings.get(g.kind,g.kind)} for g in p.groups]})
        return self.apply_plan(p)
    def material(self,ident:str,seed:int=42,steps:int=20,force:bool=False,part:str|None=None,record:MaterialRecord|None=None,root:Path|None=None)->str:
        w=self.timeline.world.model_copy(deep=True);o=self.find(w,ident);definition=w.definitions[o.kind]
        if part is None:previous=o.material
        else:
            p=next((p for p in definition.parts if p.id==part),None)
            if p is None:raise ValueError('unknown part ID')
            previous=o.part_materials.get(part,p.material or o.material)
        if record is None and previous.texture and previous.roughness_map and previous.metallic_map and previous.normal_map and not force:
            self.validate(w);return previous.texture
        if record is not None:
            if root is None:raise ValueError('material dataset root required')
            size=self.native.cfg.size if self.native else 512
            maps=record.load(root,size)
        else:
            if self.native is None:raise RuntimeError('load trained --native-checkpoint or import measured PBR maps')
            m=self.native;c=m.cfg;estimate=m.count()*12+c.size**2*c.channels*64
            def run(d:torch.device)->torch.Tensor:
                with torch.inference_mode():
                    geo=torch.tensor([spatial_features(summary(definition))],device=d)
                    condition=m.condition([previous.prompt],geo,torch.tensor([previous.color],device=d));return m.material.sample(condition,c.size,steps,seed,c.latent,self.settings.material_integrator)[0].cpu()
            maps=self.manager.inference([m],estimate,run)
            if previous.color_lock:maps=lock_albedo_mean(maps,previous.color)
        committed=commit_maps(maps,self.assets,previous)
        if part is None:o.material=committed
        else:o.part_materials={**o.part_materials,part:committed}
        self.validate(w);self.timeline.edit(w,'material-commit');return committed.texture
    def commit_texture(self,object_id:str,seed:int=42,steps:int=20,force:bool=False)->str:return self.material(object_id,seed,steps,force)
    def event(self,ident:str,event:str)->Emotion:
        if self.emotion_model is None:raise RuntimeError('load trained independent --emotion-checkpoint')
        if not event.strip():raise ValueError('empty event')
        w=self.timeline.world.model_copy(deep=True);o=self.find(w,ident);o.emotion=self.emotion_model.predict(event,o.emotion,self.settings)
        if o.agent is not None:
            o.agent.remember(event);o.agent.next_decision=self.timeline.tick*w.dt;o.agent.internal_fear=o.emotion.fear
        self.edit(w,'agent-event');return o.emotion
    def ik(self,ident:str,part:str,target:tuple[float,float,float],tolerance:float=.005)->float:
        w=self.timeline.world.model_copy(deep=True);o=self.find(w,ident)
        result,error=Kinematics(self.geometry).solve_ik(o,w.definitions[o.kind],part,target,tolerance=tolerance)
        if error>tolerance:raise ValueError(f'IK residual {error:.6g} exceeds tolerance')
        w.objects=[result if x.id==ident else x for x in w.objects];self.edit(w,'ik');return error
    def save(self,path:Path)->None:
        if path.suffix.lower() in ('.db','.sqlite','.sqlite3'):
            from .world.journal import save_journal
            save_journal(path,self.timeline)
        else:atomic_bytes(path,json.dumps(self.timeline.dump(),ensure_ascii=False,indent=2).encode())
    def load_data(self,data:dict)->None:
        if data.get('version')==8:
            # Replaying an untrusted branch updates contact lists and solver
            # caches. Do not use the live built-in backend as scratch space.
            from .world.mujoco_backend import MujocoPhysics
            verifier = self.physics
            if type(verifier) is ArticulatedPhysics:
                verifier = ArticulatedPhysics(verifier.geometry, **verifier.options)
            elif type(verifier) is MujocoPhysics:
                verifier = MujocoPhysics(verifier.substeps, verifier.curve)
            t = Timeline.load(data, verifier, self.settings)
            self.validate(t.initial)
            for w in t.snapshots.values():self.validate(w)
            self.validate(t.world)
            t.physics = self.physics
            self.timeline = t
        else:
            w=World.model_validate(data);self.validate(w);self.timeline=Timeline(w,self.physics,self.settings)
    def render(self,width:int=640,height:int=360)->Image.Image:
        if min(width,height)<1:raise ValueError('invalid resolution')
        available=self.manager.report(torch.device('cpu'))['ram_available']
        if width*height*32+min(width,self.settings.tile_size)*min(height,self.settings.tile_size)*1024>available:raise MemoryError('render exceeds estimated host budget')
        return self.renderer.render(self.timeline.world,width,height)

from __future__ import annotations
from pathlib import Path
import json
import numpy as np
import torch
from .cinema import Storyboard,Shot,CameraKey,MotionTrack
from .detail import studio_catalog
from .world.contracts import World,Definition,Part,Object,Joint,Motor,Keyframe,Light,Environment
from .world.registry import builtin
from .schema import Camera,Material
from .materials import commit_maps
from .io import atomic_bytes


def make_demo(output: Path, *, segments: int=16) -> None:
    """Deterministic authored fixture, not an AI-generated character or real material dataset."""
    if output.exists():raise FileExistsError(output)
    output.mkdir(parents=True);assets=output/'assets';assets.mkdir()
    catalog=studio_catalog(segments);catalog.update(builtin())
    robot=Definition(description='tabletop articulated kinetic sculpture with independently controlled arm',joints=[Joint(id='pivot',offset=(0,0,.28),axis=(0,0,1),limits=(-1.3,1.3),stiffness=22,damping=8,inertia=.3)],parts=[Part(id='base',primitive='box',offset=(0,0,.08),half=(.18,.18,.08),mass=8,material=Material(color=(.15,.18,.22),metallic=.8,roughness=.3)),Part(id='column',offset=(0,0,.22),half=(.08,.08,.17),mass=2),Part(id='arm',joint='pivot',offset=(.23,0,.08),half=(.25,.055,.055),mass=.4),Part(id='tip',joint='pivot',offset=(.46,0,.08),half=(.075,.075,.075),mass=.2,material=Material(color=(.6,.2,.06),metallic=.8,roughness=.25))])
    catalog['kinetic']=robot
    # Explicit procedural PBR maps demonstrate relighting without a baked image.
    x,y=np.meshgrid(np.linspace(0,2*np.pi,128,endpoint=False),np.linspace(0,2*np.pi,128,endpoint=False));wave=np.sin(13*x+1.5*np.sin(y*2))+.25*np.sin(37*x+3*y)
    wood=np.clip(np.array([.23,.105,.045])[:,None,None]*(1+.18*wave[None]),0,1);rough=.47+.045*wave;metal=np.zeros_like(x);n=np.stack((.5+.04*np.cos(13*x+1.5*np.sin(y*2)),.5+.025*np.sin(3*y),np.ones_like(x)),0)
    maps=torch.tensor(np.concatenate((wood,rough[None],metal[None],n),0),dtype=torch.float32);mat=commit_maps(maps,assets,Material(prompt='procedural walnut grain',roughness=.47))
    for p in catalog['studio_table'].parts:p.material=mat
    w=World(definitions=catalog,objects=[Object(id='table',kind='studio_table',position=(0,0,0),dynamic=False),Object(id='vase',kind='studio_vase',position=(-.62,.02,.83),dynamic=False),Object(id='brass',kind='studio_brass',position=(.13,-.22,1.),dynamic=False),Object(id='sculpture',kind='kinetic',position=(.74,.14,.83),mass=12,motors={'pivot':Motor()})],environment=Environment(sky=(.15,.19,.24),ground=(.21,.23,.26),checker=False,ambient=.27),lights=[Light(id='key',vector=(-3,-4,6),intensity=3.4,color=(1,.88,.73)),Light(id='fill',type='point',vector=(3,-2,4),intensity=11,color=(.73,.86,1))],camera=Camera(eye=(3.1,-4.2,2.4),target=(0,0,.85),fov=40))
    story=Storyboard(stride_ticks=10,shots=[Shot(id='establish',start=0,end=80,cameras=[CameraKey(tick=0,eye=(3.1,-4.2,2.4),target=(0,0,.84),fov=40),CameraKey(tick=80,eye=(2.6,-4.0,2.1),target=(0,0,.86),fov=39)],subjects=['table','vase','brass','sculpture'],note='establish persistent objects'),Shot(id='detail',start=80,end=160,track='sculpture',cameras=[CameraKey(tick=0,eye=(1.35,-1.9,.85),target=(0,0,0),fov=35),CameraKey(tick=80,eye=(-.1,-2.1,.6),target=(0,0,0),fov=35)],subjects=['sculpture'],note='continuous physical gesture; tracked close-up'),Shot(id='reverse',start=160,end=240,cameras=[CameraKey(tick=0,eye=(-2.8,-3.9,2.2),target=(0,0,.86),fov=42),CameraKey(tick=80,eye=(-3.2,-4.1,2.5),target=(0,0,.86),fov=42)],subjects=['vase','brass','sculpture'],note='reverse observation, same material identity')],motions=[MotionTrack(actor='sculpture',loop=True,keys=[Keyframe(time=0,targets={'pivot':0}),Keyframe(time=.7,targets={'pivot':.95}),Keyframe(time=1.4,targets={'pivot':-.95}),Keyframe(time=2.,targets={'pivot':0})])])
    lights={'neutral':w.lights,'warm':[Light(id='warm',vector=(-4,-2,5),color=(1,.64,.35),intensity=3.6),Light(id='rim',type='point',vector=(2,3,3),color=(.6,.8,1),intensity=9)],'cool':[Light(id='cool',vector=(2,-4,5),color=(.58,.79,1),intensity=3.2),Light(id='rim',type='point',vector=(-2,2,3),color=(1,.75,.6),intensity=8)]}
    atomic_bytes(output/'world.json',w.model_dump_json(indent=2).encode());atomic_bytes(output/'storyboard.json',story.model_dump_json(indent=2).encode());atomic_bytes(output/'lights.json',json.dumps({k:[l.model_dump(mode='json') for l in v] for k,v in lights.items()},indent=2).encode())

from __future__ import annotations
import random
from typing import Literal
from .contracts import World, Definition, Part, Object, Environment, Material, Light


def populate(world: World, style: Literal['forest','studio','desert'], seed: int, count: int) -> World:
    """Seeded, independently editable environment; no learned layout claim."""
    if count<0:raise ValueError('negative environment count')
    w=world.model_copy(deep=True);rng=random.Random(seed)
    if style=='studio':
        w.environment=Environment(sky=(.16,.16,.18),ground=(.5,.5,.52),checker=False,ambient=.35,gravity=w.environment.gravity)
        w.lights=[Light(id='key',vector=(-3,-4,6),intensity=4),Light(id='fill',type='point',vector=(3,-2,4),intensity=7)]
        return w
    if style=='forest':
        w.environment=Environment(sky=(.4,.6,.8),ground=(.17,.29,.1),ambient=.35,checker=False,fog_density=.025,gravity=w.environment.gravity)
        definition=Definition(description='procedural tree',parts=[Part(id='trunk',primitive='box',offset=(0,0,.65),half=(.11,.11,.65),material=Material(color=(.3,.15,.06))),Part(id='crown',offset=(0,0,1.6),half=(.6,.6,.85),material=Material(color=(.13,.36,.08)))])
    elif style=='desert':
        w.environment=Environment(sky=(.57,.7,.88),ground=(.78,.55,.32),ambient=.35,checker=False,gravity=w.environment.gravity)
        definition=Definition(description='procedural desert rock',parts=[Part(id='rock',half=(.6,.5,.3),offset=(0,0,.3),material=Material(color=(.55,.37,.2)))])
    else:raise ValueError('unknown environment style')
    kind=f'genesis_env_{style}';i=1
    while kind in w.definitions:kind=f'genesis_env_{style}_{i}';i+=1
    w.definitions={**w.definitions,kind:definition};used={o.id for o in w.objects};objects=list(w.objects)
    for n in range(count):
        ident=f'{kind}_{n}';i=1
        while ident in used:ident=f'{kind}_{n}_{i}';i+=1
        used.add(ident);s=rng.uniform(.7,1.4);x=rng.uniform(-8,8);y=rng.uniform(3,15)
        objects.append(Object(id=ident,kind=kind,dynamic=False,position=(x,y,0),scale=(s,s,s),rotation=(0,0,rng.uniform(0,6.28))))
    w.objects=objects
    return World.model_validate(w.model_dump())

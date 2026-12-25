from __future__ import annotations
import math
from typing import Literal
import numpy as np
from pydantic import Field, ValidationInfo, field_validator, model_validator
from ..schema import Strict, Vec3

class AgentState(Strict):
    mode: Literal['idle','seek','patrol']='idle'
    waypoints: list[Vec3]=Field(default_factory=list)
    index: int=Field(default=0,ge=0)
    speed: float=Field(default=.5,ge=0)
    arrival_radius: float=Field(default=.2,gt=0)
    interval: float=Field(default=.25,gt=0)
    next_decision: float=Field(default=0,ge=0)
    desired: Vec3=(0,0,0)
    energy: float=Field(default=1,ge=0,le=1)
    drain_per_meter: float=Field(default=.01,ge=0)
    distance: float=Field(default=0,ge=0)
    decisions: int=Field(default=0,ge=0)
    memory: tuple[str, ...] = ()
    memory_budget: int = Field(default=32, ge=1, validate_default=True)
    intent: Literal['move','rest','avoid','idle']='idle'
    internal_fear: float=Field(default=0,ge=0,le=1)

    # Validate before assignment. An after-model error can leave a dirty instance.
    # On construction memory comes first, so the budget (even its default)
    # checks both fields. On reassignment the other field is already available.
    @field_validator('memory', 'memory_budget')
    @classmethod
    def check_memory_count(cls, value, info: ValidationInfo):
        memory = value if info.field_name == 'memory' else info.data.get('memory', ())
        budget = value if info.field_name == 'memory_budget' else info.data.get('memory_budget')
        if budget is not None and len(memory) > budget:
            raise ValueError('agent memory count exceeds declared budget')
        return value

    def remember(self, event: str) -> None:
        self.memory = (*self.memory, event)[-self.memory_budget:]

    @model_validator(mode='after')
    def validate_goal(self)->AgentState:
        if self.mode!='idle' and not self.waypoints:raise ValueError('agent needs waypoints')
        if self.waypoints and self.index>=len(self.waypoints):raise ValueError('agent waypoint index invalid')
        return self


def decide(agent: AgentState,position: Vec3,time: float,emotion=None,neighbors: list[Vec3] | None=None) -> Vec3:
    if agent.energy<=0:
        agent.intent='rest';agent.desired=(0.,0.,0.);return agent.desired
    if time+1e-10<agent.next_decision:return agent.desired
    agent.next_decision=time+agent.interval;agent.decisions+=1
    agent.internal_fear=float(emotion.fear if emotion is not None else agent.internal_fear)
    if agent.energy<.1:
        agent.intent='rest';agent.desired=(0.,0.,0.);return agent.desired
    if neighbors and agent.mode!='idle':
        delta=min((np.asarray(position)-np.asarray(p) for p in neighbors),key=lambda x:np.linalg.norm(x))
        delta[2]=0.;dist=float(np.linalg.norm(delta))
        if 1e-5<dist<.45:
            agent.intent='avoid';agent.desired=tuple(delta/dist*agent.speed*.5)
            agent.remember('nearby obstacle');return agent.desired
    if agent.mode=='idle':agent.intent='idle';agent.desired=(0.,0.,0.);return agent.desired
    delta=np.asarray(agent.waypoints[agent.index],dtype=float)-np.asarray(position);delta[2]=0.
    if np.linalg.norm(delta)<=agent.arrival_radius:
        if agent.mode=='seek' and agent.index==len(agent.waypoints)-1:agent.intent='idle';agent.desired=(0.,0.,0.);return agent.desired
        agent.index=(agent.index+1)%len(agent.waypoints);delta=np.asarray(agent.waypoints[agent.index])-np.asarray(position);delta[2]=0.
    length=float(np.linalg.norm(delta));agent.intent='avoid' if agent.internal_fear>.75 else 'move'
    direction=-1 if agent.intent=='avoid' else 1
    agent.desired=tuple(direction*delta*min(agent.speed*(.5+.5*agent.energy)/max(length,1e-12),1/agent.interval));return agent.desired


def account(agent: AgentState,start: Vec3,end: Vec3)->None:
    travel=math.hypot(end[0]-start[0],end[1]-start[1]);agent.distance+=travel;agent.energy=max(0.,agent.energy-travel*agent.drain_per_meter)

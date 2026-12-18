from __future__ import annotations

from pathlib import Path
from typing import Iterator, Literal
import hashlib
import json
import math
import os
import tempfile

import numpy as np
from pydantic import Field, model_validator

from .config import Settings
from .io import atomic_bytes
from .planning import object_bounds
from .schema import Camera, Strict, Vec3
from .world.contracts import Keyframe, Name, World
from .world.motion import sample_curve
from .world.physics import PhysicsBackend
from .world.timeline import digest


class CameraKey(Strict):
    tick: int = Field(ge=0)
    eye: Vec3
    target: Vec3
    fov: float = Field(default=45, ge=15, le=110)


class Shot(Strict):
    id: Name
    start: int = Field(ge=0)
    end: int = Field(gt=0)
    cameras: list[CameraKey] = Field(min_length=1)
    track: Name | None = None
    subjects: list[Name] = Field(default_factory=list)
    note: str = ''
    curve: Literal['linear', 'smooth'] = 'smooth'

    @model_validator(mode='after')
    def validate_shot(self) -> Shot:
        ticks = [k.tick for k in self.cameras]
        if self.end <= self.start or ticks != sorted(set(ticks)) or ticks[0] != 0 or ticks[-1] > self.end-self.start:
            raise ValueError('shot interval or camera track invalid')
        for k in self.cameras:
            Camera(eye=k.eye, target=k.target, fov=k.fov)
        if len(set(self.subjects)) != len(self.subjects):
            raise ValueError('duplicate shot subject')
        return self


class MotionTrack(Strict):
    actor: Name
    start_tick: int = Field(default=0, ge=0)
    keys: list[Keyframe] = Field(min_length=1)
    loop: bool = False

    @model_validator(mode='after')
    def validate_track(self) -> MotionTrack:
        times = [k.time for k in self.keys]
        if times[0] != 0 or times != sorted(set(times)):
            raise ValueError('motion track must start at zero and increase')
        if self.loop:
            # Sparse loop tracks must close individually, not merely at the root.
            channels = {name for k in self.keys for name in k.targets}
            for name in channels:
                entries = [(k.time, k.targets[name]) for k in self.keys if name in k.targets]
                if entries[0][0] != 0 or entries[-1][0] != times[-1] or not math.isclose(entries[0][1], entries[-1][1], abs_tol=1e-8):
                    raise ValueError(f'loop does not close joint {name}')
            velocities = [k for k in self.keys if k.velocity is not None]
            if times[-1] <= 0 or (velocities and (velocities[0].time != 0 or velocities[-1].time != times[-1] or velocities[0].velocity != velocities[-1].velocity)):
                raise ValueError('motion loop does not close velocity')
        return self


class Storyboard(Strict):
    shots: list[Shot] = Field(min_length=1)
    motions: list[MotionTrack] = Field(default_factory=list)
    stride_ticks: int = Field(default=4, ge=1)
    aspect: float = Field(default=16/9, gt=0, le=8)

    @model_validator(mode='after')
    def validate_story(self) -> Storyboard:
        if self.shots[0].start != 0 or any(a.end != b.start for a,b in zip(self.shots,self.shots[1:])):
            raise ValueError('shots must cover one contiguous timeline from zero')
        if len({s.id for s in self.shots}) != len(self.shots):
            raise ValueError('duplicate shot ID')
        if any(s.start % self.stride_ticks or s.end % self.stride_ticks for s in self.shots):
            raise ValueError('shot boundaries must align with sample stride')
        if len({m.actor for m in self.motions}) != len(self.motions):
            raise ValueError('one motion track per actor; concatenate clips explicitly')
        if any(m.start_tick >= self.shots[-1].end for m in self.motions):
            raise ValueError('motion starts outside storyboard')
        return self

    @property
    def duration_ticks(self) -> int:
        return self.shots[-1].end


def attach_motion(world: World, story: Storyboard, origin_tick: int=0) -> World:
    w = world.model_copy(deep=True)
    by_id = {o.id:o for o in w.objects}
    for shot in story.shots:
        if not set(shot.subjects + ([shot.track] if shot.track else [])) <= by_id.keys():
            raise ValueError('shot references unknown actor')
    for track in story.motions:
        if track.actor not in by_id:
            raise ValueError('unknown motion actor')
        o = by_id[track.actor]
        if not o.dynamic:
            raise ValueError('motion requires dynamic actor')
        if o.agent is not None and any(k.velocity is not None for k in track.keys):
            raise ValueError('script and autonomous root velocity cannot both own control')
        joints = {j.id:j for j in w.definitions[o.kind].joints}
        for k in track.keys:
            if any(name not in joints or not joints[name].limits[0] <= value <= joints[name].limits[1] for name,value in k.targets.items()):
                raise ValueError('motion references invalid joint target')
        o.motion = track.keys
        o.motion_start = (origin_tick+track.start_tick)*w.dt
        o.motion_loop = track.loop
    return World.model_validate(w.model_dump())


def camera_at(shot: Shot, tick: int, world: World) -> Camera:
    if not shot.start <= tick < shot.end:
        raise ValueError('tick outside shot')
    t = tick-shot.start
    times = [k.tick for k in shot.cameras]
    def vec(name: str) -> Vec3:
        return tuple(sample_curve(times,[getattr(k,name)[i] for k in shot.cameras],t,shot.curve) for i in range(3))  # type: ignore[return-value]
    eye,target = np.asarray(vec('eye')),np.asarray(vec('target'))
    if shot.track:
        o = next(o for o in world.objects if o.id==shot.track)
        center = object_bounds(o,world.definitions[o.kind]).center
        eye,target = eye+center,target+center
    return Camera(eye=tuple(eye),target=tuple(target),fov=sample_curve(times,[k.fov for k in shot.cameras],t,shot.curve))


def state_hash(world: World) -> str:
    """Camera changes are observations, not changes to physical history."""
    return digest(world.model_dump(mode='json',exclude={'camera'}))


def identity_hash(world: World) -> str:
    return digest({'definitions':world.model_dump(mode='json')['definitions'],'objects':[{k:v for k,v in o.model_dump(mode='json').items() if k in ('id','kind','scale','material','part_materials')} for o in world.objects]})


def framing(world: World, camera: Camera, subjects: list[str], aspect: float) -> dict[str, float]:
    eye = np.asarray(camera.eye)
    f = np.asarray(camera.target)-eye; f /= np.linalg.norm(f)
    right = np.cross(f,[0.,0.,1.]); right /= np.linalg.norm(right)
    up = np.cross(right,f); tan = math.tan(math.radians(camera.fov)/2)
    out: dict[str,float] = {}
    for o in world.objects:
        if o.id not in subjects:
            continue
        b = object_bounds(o,world.definitions[o.kind])
        corners = np.asarray([[x,y,z] for x in (b.low[0],b.high[0]) for y in (b.low[1],b.high[1]) for z in (b.low[2],b.high[2])])-eye
        depth = corners@f
        visible = (depth>1e-6)&(abs(corners@right)<=depth*tan*aspect)&(abs(corners@up)<=depth*tan)
        out[o.id] = float(visible.mean())
    return out


class MotionMetrics:
    def __init__(self, world: World) -> None:
        self.previous = world
        self.identity = identity_hash(world)
        self.max_speed = self.max_acceleration = self.max_joint_step = self.max_joint_speed = 0.
        self.max_ground_penetration = 0.
        self.limits_violations = 0
        self.ticks = 0

    def update(self, world: World) -> None:
        old = {o.id:o for o in self.previous.objects}
        if [(o.id,o.kind) for o in world.objects] != [(o.id,o.kind) for o in self.previous.objects]:
            raise ValueError('physics backend changed object identities')
        for o in world.objects:
            p = old[o.id]
            self.max_speed=max(self.max_speed,math.dist(o.position,p.position)/world.dt)
            self.max_acceleration=max(self.max_acceleration,math.dist(o.velocity,p.velocity)/world.dt)
            limits={j.id:j.limits for j in world.definitions[o.kind].joints}
            for k,m in o.motors.items():
                self.max_joint_step=max(self.max_joint_step,abs(m.angle-p.motors[k].angle) if k in p.motors else 0.)
                self.max_joint_speed=max(self.max_joint_speed,abs(m.speed))
                lo,hi=limits[k];self.limits_violations+=int(not lo-1e-8<=m.angle<=hi+1e-8)
            if o.dynamic and world.environment.ground_enabled:
                self.max_ground_penetration=max(self.max_ground_penetration,max(0.,-float(object_bounds(o,world.definitions[o.kind]).low[2])))
        self.previous=world;self.ticks+=1

    def report(self) -> dict:
        return {'simulation_ticks':self.ticks,'duration_seconds':self.ticks*self.previous.dt,'identity_unchanged':identity_hash(self.previous)==self.identity,'max_root_speed_m_s':self.max_speed,'max_velocity_acceleration_m_s2':self.max_acceleration,'max_joint_step_rad':self.max_joint_step,'max_joint_speed_rad_s':self.max_joint_speed,'joint_limit_violations':self.limits_violations,'max_visual_or_proxy_ground_penetration_m':self.max_ground_penetration,'final_state_hash':state_hash(self.previous)}


def capture(world: World, story: Storyboard, physics: PhysicsBackend, settings: Settings, output: Path, *, max_total_ticks: int = 36000, origin_tick: int=0) -> dict:
    """Track A produces immutable sampled states. Track B never advances physics."""
    if origin_tick<0 or story.duration_ticks > max_total_ticks or len(world.objects)>settings.object_budget:
        raise ValueError('capture exceeds configured resource budget')
    if output.exists():
        raise FileExistsError(output)
    w=attach_motion(world,story,origin_tick);metrics=MotionMetrics(w);shot_index=0;frames=0;subject_min={};ids=identity_hash(w)
    output.parent.mkdir(parents=True,exist_ok=True)
    fd,name=tempfile.mkstemp(dir=output.parent,suffix='.tmp');hash_=hashlib.sha256()
    try:
        with os.fdopen(fd,'wb') as stream:
            for tick in range(story.duration_ticks):
                if tick:
                    w=physics.step(w,(origin_tick+tick)*w.dt);metrics.update(w)
                if tick%story.stride_ticks:
                    continue
                while tick>=story.shots[shot_index].end:
                    shot_index+=1
                shot=story.shots[shot_index];cam=camera_at(shot,tick,w)
                if identity_hash(w)!=ids:
                    raise ValueError('physical rollout changed committed assets or object identity')
                f=framing(w,cam,shot.subjects,story.aspect)
                for k,v in f.items():
                    key=f'{shot.id}/{k}';subject_min[key]=min(subject_min.get(key,1.),v)
                image_world=w.model_copy(deep=True);image_world.camera=cam
                row={'index':frames,'tick':tick,'world_tick':origin_tick+tick,'shot':shot.id,'state_hash':state_hash(w),'identity_hash':ids,'world':image_world.model_dump(mode='json'),'framing':f}
                row['frame_hash']=digest(row)
                line=(json.dumps(row,ensure_ascii=False,separators=(',',':'),allow_nan=False)+'\n').encode();stream.write(line);hash_.update(line);frames+=1
            w=physics.step(w,(origin_tick+story.duration_ticks)*w.dt);metrics.update(w)
            if identity_hash(w)!=ids:raise ValueError('final rollout changed identity')
            stream.flush();os.fsync(stream.fileno())
        os.replace(name,output)
    finally:
        if os.path.exists(name):os.unlink(name)
    report={'track':'A','backend':getattr(physics,'backend_id','unknown'),'backend_options':getattr(physics,'options',{}),'capture_sha256':hash_.hexdigest(),'story_sha256':digest(story.model_dump(mode='json')),'frames':frames,'fps':1/(world.dt*story.stride_ticks),'shot_count':len(story.shots),'origin_tick':origin_tick,'aspect':story.aspect,'minimum_aabb_corner_visibility':subject_min,'metrics':metrics.report(),'note':'AABB corner visibility is not occlusion or semantic understanding; no render quality measured.'}
    atomic_bytes(output.with_suffix('.report.json'),json.dumps(report,ensure_ascii=False,indent=2).encode());return report


def read_capture(path: Path) -> Iterator[tuple[dict,World]]:
    expected=0;prev_tick=-1;identity=None
    with path.open(encoding='utf-8') as stream:
        for line in stream:
            row=json.loads(line);core={k:v for k,v in row.items() if k!='frame_hash'}
            if digest(core)!=row['frame_hash'] or row['index']!=expected or row['tick']<=prev_tick:
                raise ValueError('invalid capture frame integrity/order')
            w=World.model_validate(row['world']);current=identity_hash(w)
            if state_hash(w)!=row['state_hash'] or current!=row['identity_hash'] or (identity is not None and current!=identity):
                raise ValueError('capture state/identity mismatch')
            identity=current;prev_tick=row['tick'];expected+=1
            yield row,w
    if not expected:raise ValueError('empty capture')

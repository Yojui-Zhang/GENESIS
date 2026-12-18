from __future__ import annotations
from typing import Literal, Annotated
from pydantic import Field, model_validator
import math
from ..schema import Strict, Vec3, Color, Material, Camera, MemoryConfig
from .mesh import Mesh
from .sdf import SDFNode
from .autonomy import AgentState

Name = Annotated[str, Field(min_length=1, max_length=128, pattern=r'^[A-Za-z0-9_.-]+$')]

class Part(Strict):
    id: Name
    joint: Name | None = None
    primitive: Name = 'ellipsoid'
    offset: Vec3 = (0, 0, 0)
    rotation: Vec3 = (0, 0, 0)
    half: Vec3 = (.2, .2, .2)
    mass: float = Field(default=1, gt=0)
    material: Material | None = None
    mesh: Mesh | None = None
    sdf: SDFNode | None = None
    visible: bool = True
    collision: bool = True

    @model_validator(mode='after')
    def positive(self) -> Part:
        if min(self.half) <= 0:
            raise ValueError('half extents must be positive')
        if self.mesh is not None and self.mesh.skin is not None and (self.joint is not None or self.collision):
            raise ValueError('skinned mesh must be root-attached and visual-only; define separate collision proxies')
        if (self.primitive=='sdf') != (self.sdf is not None):raise ValueError('sdf primitive requires SDF node and vice versa')
        if (self.primitive=='mesh') != (self.mesh is not None):
            raise ValueError('mesh primitive requires mesh data and vice versa')
        return self

class Joint(Strict):
    id: Name
    parent: Name | None = None
    offset: Vec3 = (0, 0, 0)
    axis: Vec3 = (0, 1, 0)
    limits: tuple[float, float] = (-1.57, 1.57)
    stiffness: float = Field(default=20, ge=0)
    damping: float = Field(default=5, ge=0)
    inertia: float = Field(default=1, gt=0)
    torque_limit: float = Field(default=50, ge=0)

    @model_validator(mode='after')
    def valid_joint(self) -> Joint:
        if math.hypot(*self.axis) < 1e-8 or self.limits[0] > self.limits[1]:
            raise ValueError('invalid joint axis or limits')
        return self

class Definition(Strict):
    description: str = ''
    joints: list[Joint] = Field(default_factory=list)
    parts: list[Part] = Field(min_length=1)
    emotion_motors: dict[Name, dict[Name, float]] = Field(default_factory=dict)

    @model_validator(mode='after')
    def topology(self) -> Definition:
        ids = {j.id for j in self.joints}
        if len(ids) != len(self.joints) or len({p.id for p in self.parts}) != len(self.parts):
            raise ValueError('duplicate part/joint ID')
        parents = {j.id: j.parent for j in self.joints}
        for j in self.joints:
            seen = {j.id}
            parent = j.parent
            while parent is not None:
                if parent not in parents or parent in seen:
                    raise ValueError('unknown parent or cyclic rig')
                seen.add(parent)
                parent = parents[parent]
        if any(p.mesh is not None and p.mesh.skin is not None and any(not set(w)<=(ids|{'__root__'}) for w in p.mesh.skin) for p in self.parts):
            raise ValueError('skin refers to unknown joint')
        if '__root__' in ids:raise ValueError('reserved joint name __root__')
        if any(p.joint is not None and p.joint not in ids for p in self.parts):
            raise ValueError('part joint missing')
        for emotion, motors in self.emotion_motors.items():
            if emotion not in EMOTIONS or not set(motors) <= ids or not all(math.isfinite(v) for v in motors.values()):
                raise ValueError('invalid emotion motor mapping')
        return self

EMOTIONS = ('joy', 'sadness', 'anger', 'fear', 'surprise', 'stress', 'trust')

class Emotion(Strict):
    joy: float = Field(default=0, ge=0, le=1)
    sadness: float = Field(default=0, ge=0, le=1)
    anger: float = Field(default=0, ge=0, le=1)
    fear: float = Field(default=0, ge=0, le=1)
    surprise: float = Field(default=0, ge=0, le=1)
    stress: float = Field(default=0, ge=0, le=1)
    trust: float = Field(default=0, ge=0, le=1)

class Motor(Strict):
    angle: float = 0
    speed: float = 0
    target: float = 0

class Keyframe(Strict):
    time: float = Field(ge=0)
    targets: dict[Name, float] = Field(default_factory=dict)
    velocity: Vec3 | None = None

    @model_validator(mode='after')
    def finite_targets(self) -> Keyframe:
        if not all(math.isfinite(v) for v in self.targets.values()):
            raise ValueError('nonfinite motor target')
        return self

class Object(Strict):
    id: Name
    kind: Name
    position: Vec3 = (0, 0, 1)
    rotation: Vec3 = (0, 0, 0)
    scale: Vec3 = (1, 1, 1)
    velocity: Vec3 = (0, 0, 0)
    angular_velocity: Vec3 = (0, 0, 0)
    mass: float = Field(default=1, gt=0)
    dynamic: bool = True
    restitution: float = Field(default=.1, ge=0, le=1)
    friction: float = Field(default=.5, ge=0, le=1)
    material: Material = Field(default_factory=Material)
    part_materials: dict[Name, Material] = Field(default_factory=dict)
    motors: dict[Name, Motor] = Field(default_factory=dict)
    emotion: Emotion = Field(default_factory=Emotion)
    motion: list[Keyframe] = Field(default_factory=list)
    motion_start: float = Field(default=0, ge=0)
    motion_loop: bool = False
    drive_acceleration: float = Field(default=5, ge=0)
    agent: AgentState | None = None
    morph_weights: dict[Name, Annotated[float, Field(ge=0,le=1)]] = Field(default_factory=dict)

    @model_validator(mode='after')
    def valid_object(self) -> Object:
        if min(self.scale) <= 0:
            raise ValueError('scale must be positive')
        times = [k.time for k in self.motion]
        if times != sorted(set(times)):
            raise ValueError('motion times must strictly increase')
        return self

class DraftObject(Strict):
    kind: Name
    position: Vec3 = (0, 0, 1)
    scale: Vec3 = (1, 1, 1)
    color: Color = (.7, .5, .3)
    material: str = 'matte ceramic'
    dynamic: bool = True
    # Geometry and biology are deliberately excluded from learned targets.
    @model_validator(mode='after')
    def valid_scale(self) -> DraftObject:
        if min(self.scale) <= 0:
            raise ValueError('scale must be positive')
        return self

class Draft(Strict):
    objects: list[DraftObject] = Field(default_factory=list)

class Environment(Strict):
    sky: Color = (.13, .18, .24)
    ground: Color = (.52, .52, .52)
    ambient: float = Field(default=.28, ge=0)
    ground_enabled: bool = True
    checker: bool = True
    fog_density: float = Field(default=0, ge=0)
    fog_color: Color = (.6, .7, .8)
    gravity: Vec3 = (0, 0, -9.81)
    hdri: str | None = Field(default=None, pattern=r"^[a-f0-9]{64}\.npy$")
    hdri_strength: float = Field(default=1.,ge=0)

class Light(Strict):
    id: Name
    type: Literal['directional', 'point'] = 'directional'
    vector: Vec3 = (-3, -4, 6)
    color: Color = (1, 1, 1)
    intensity: float = Field(default=1, ge=0)

    @model_validator(mode='after')
    def valid_light(self) -> Light:
        if self.type == 'directional' and math.hypot(*self.vector) < 1e-8:
            raise ValueError('directional light must be nonzero')
        return self

class World(Strict):
    version: Literal[2] = 2
    definitions: dict[Name, Definition] = Field(default_factory=dict)
    objects: list[Object] = Field(default_factory=list)
    environment: Environment = Field(default_factory=Environment)
    lights: list[Light] = Field(default_factory=lambda: [Light(id='sun')])
    camera: Camera = Field(default_factory=Camera)
    dt: float = Field(default=1/60, gt=0, le=.05)

    @model_validator(mode='after')
    def references(self) -> World:
        if len({o.id for o in self.objects}) != len(self.objects) or len({l.id for l in self.lights}) != len(self.lights):
            raise ValueError('duplicate object/light ID')
        for o in self.objects:
            if o.kind not in self.definitions:
                raise ValueError(f'unknown definition: {o.kind}')
            if o.dynamic and not any(p.collision for p in self.definitions[o.kind].parts):raise ValueError('dynamic object requires collision proxy')
            if not set(o.part_materials)<={p.id for p in self.definitions[o.kind].parts}:raise ValueError('unknown part material')
            joints = {j.id: j for j in self.definitions[o.kind].joints}
            morphs={m for p in self.definitions[o.kind].parts if p.mesh is not None for m in p.mesh.morphs}
            if not set(o.morph_weights)<=morphs:raise ValueError('unknown morph weight')
            if not set(o.motors) <= joints.keys() or any(not set(k.targets) <= joints.keys() for k in o.motion):
                raise ValueError('unknown motion joint')
            for name, motor in o.motors.items():
                lo, hi = joints[name].limits
                if not lo <= motor.angle <= hi:
                    raise ValueError('joint angle outside limits')
        return self


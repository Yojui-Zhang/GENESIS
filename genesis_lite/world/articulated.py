from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from numpy.typing import NDArray
from .contracts import World, Object, Definition, Motor
from .geometry import ReferenceGeometry, Surface
from .physics import ReferencePhysics
from .autonomy import decide,account
from .motion import Curve, sample_curve

Array = NDArray[np.float64]

@dataclass(frozen=True)
class Contact:
    a: str
    b: str
    normal: tuple[float,float,float]
    normal_impulse: float
    friction_impulse: float


class Kinematics:
    def __init__(self, geometry: ReferenceGeometry | None = None) -> None:
        self.geometry=geometry or ReferenceGeometry()

    def jacobian(self,obj: Object,definition: Definition,joint: str|None,point: Array) -> Array:
        poses=self.geometry.joint_poses(obj,definition)
        parents={j.id:j.parent for j in definition.joints}
        ancestors=set()
        while joint is not None:
            ancestors.add(joint);joint=parents[joint]
        out=np.zeros((3,3+len(definition.joints)));out[:,:3]=np.eye(3)
        for i,j in enumerate(definition.joints):
            if j.id in ancestors:
                pose=poses[j.id]; axis=pose.rotation @ (np.asarray(j.axis)/np.linalg.norm(j.axis))
                out[:,3+i]=np.cross(axis,point-pose.center)
        return out

    def solve_ik(self,obj: Object,definition: Definition,part_id: str,target: tuple[float,float,float],*,iterations: int=80,tolerance: float=.005,damping: float=.03) -> tuple[Object,float]:
        if iterations<1 or damping<=0 or tolerance<=0 or not np.isfinite(target).all(): raise ValueError('invalid IK parameters')
        ids=[p.id for p in definition.parts]
        if part_id not in ids: raise ValueError('unknown IK part')
        index=ids.index(part_id); result=obj.model_copy(deep=True)
        for j in definition.joints:
            if j.id not in result.motors:
                initial=float(np.clip(0,*j.limits));result.motors[j.id]=Motor(angle=initial,target=initial)
        for _ in range(iterations):
            s=self.geometry.surfaces(result,definition)[index]; err=np.asarray(target)-s.center
            if np.linalg.norm(err)<=tolerance: break
            jac=self.jacobian(result,definition,s.joint,s.center)[:,3:]
            delta=jac.T @ np.linalg.solve(jac@jac.T+np.eye(3)*damping**2,err)
            for j,d in zip(definition.joints,delta):
                m=result.motors[j.id]; m.angle=float(np.clip(m.angle+np.clip(d,-.25,.25),*j.limits));m.target=m.angle;m.speed=0.
        error=float(np.linalg.norm(np.asarray(target)-self.geometry.surfaces(result,definition)[index].center))
        return result,error

@dataclass
class BodyState:
    obj: Object
    definition: Definition
    surfaces: list[Surface]
    inverse: Array
    velocity: Array
    initial: Array


class ArticulatedPhysics(ReferencePhysics):
    """Coupled translational/hinge mass matrix with discrete contact impulses.

    Root rotation, exact shape contact and self-collision are not solved here.
    """
    backend_id='articulated-v1'
    def __init__(self, geometry: ReferenceGeometry|None=None, substeps: int=2, iterations: int=4, curve: Curve='linear') -> None:
        super().__init__(geometry)
        if substeps<1 or iterations<1: raise ValueError('invalid solver configuration')
        self.substeps,self.iterations=substeps,iterations;self.options={'substeps':substeps,'iterations':iterations};self.kinematics=Kinematics(self.geometry)
        if curve not in ('linear','smooth'):raise ValueError('invalid motion curve')
        self.curve=curve
        if curve!='linear':self.options['curve']=curve
        self.contacts: list[Contact]=[]

    def _observe_drive(self, velocity: float, command: float) -> None:
        """Offline x-axis probe. Called before drive forces, without mutable state."""

    def _body(self,o: Object,w: World,time: float,dt: float) -> BodyState:
        d=w.definitions[o.kind];surfaces=[s for s in self.geometry.surfaces(o,d) if s.collision];n=3+len(d.joints)
        for j in d.joints:
            if j.id not in o.motors:
                initial=float(np.clip(0,*j.limits));o.motors[j.id]=Motor(angle=initial,target=initial)
        qd=np.asarray([*o.velocity,*[o.motors[j.id].speed for j in d.joints]],dtype=float)
        if not o.dynamic:return BodyState(o,d,surfaces,np.zeros((n,n)),np.zeros(n),np.asarray(o.position))
        M=np.zeros((n,n));force=np.zeros(n);g=np.asarray(w.environment.gravity);mass_sum=sum(s.mass for s in surfaces)
        for s in surfaces:
            J=self.kinematics.jacobian(o,d,s.joint,s.center);m=o.mass*s.mass/mass_sum
            M+=m*J.T@J;force+=m*J.T@g
        for i,j in enumerate(d.joints):
            M[3+i,3+i]+=j.inertia
        M+=np.eye(n)*1e-9;inverse=np.linalg.inv(M)
        elapsed=max(0.,time-o.motion_start)
        if o.motion_loop and o.motion and o.motion[-1].time>0:elapsed%=o.motion[-1].time
        active=time>=o.motion_start
        for i,j in enumerate(d.joints):
            motor=o.motors[j.id];target=motor.target
            keys=[(k.time,k.targets[j.id]) for k in o.motion if j.id in k.targets] if active else []
            if keys:target=sample_curve([k[0] for k in keys],[k[1] for k in keys],elapsed,self.curve)
            target+=sum(getattr(o.emotion,k)*v.get(j.id,0.) for k,v in d.emotion_motors.items());target=float(np.clip(target,*j.limits))
            force[3+i]+=np.clip(j.stiffness*(target-motor.angle)-j.damping*motor.speed,-j.torque_limit,j.torque_limit)
        tracks=[k for k in o.motion if k.velocity is not None] if active else []
        if o.agent is not None:
            desired=np.asarray(decide(o.agent,o.position,time,o.emotion,[x.position for x in w.objects if x.id!=o.id]))
            self._observe_drive(float(qd[0]), float(desired[0]))
            accel=(desired[:2]-qd[:2])/dt
            accel*=min(1.,o.drive_acceleration/max(np.linalg.norm(accel),1e-12))
            force[:2]+=accel*o.mass
        elif tracks:
            wanted=np.asarray([sample_curve([k.time for k in tracks],[k.velocity[i] for k in tracks],elapsed,self.curve) for i in range(3)])
            accel=(wanted-qd[:3])/dt;accel*=min(1.,o.drive_acceleration/max(np.linalg.norm(accel),1e-12));force[:3]+=accel*o.mass
        qd+=inverse@force*dt
        return BodyState(o,d,surfaces,inverse,qd,np.asarray(o.position))

    def _contact(self,a: BodyState,b: BodyState|None,sa: Surface,sb: Surface|None,point: Array,normal: Array,depth: float,dt: float) -> None:
        ja=self.kinematics.jacobian(a.obj,a.definition,sa.joint,point)
        jb=self.kinematics.jacobian(b.obj,b.definition,sb.joint,point) if b is not None and sb is not None else None
        def relative() -> Array:return ja@a.velocity-(jb@b.velocity if b is not None and jb is not None else 0.)
        def apply(direction: Array,amount: float) -> None:
            a.velocity+=a.inverse@ja.T@direction*amount
            if b is not None and jb is not None:b.velocity-=b.inverse@jb.T@direction*amount
        def effective(direction: Array) -> float:
            v=ja.T@direction;den=float(v@a.inverse@v)
            if b is not None and jb is not None:
                v=jb.T@direction;den+=float(v@b.inverse@v)
            return den
        vn=float(relative()@normal);den=effective(normal)
        if den<=1e-12:return
        restitution=min(a.obj.restitution,b.obj.restitution) if b is not None else a.obj.restitution
        bias=min(2.,max(0.,depth-.001)*.2/dt)
        impulse=max(0.,(bias-vn-(restitution*vn if vn<-.3 else 0.))/den)
        apply(normal,impulse)
        tangent=relative();tangent-=normal*float(tangent@normal);speed=float(np.linalg.norm(tangent));f=0.
        if speed>1e-9:
            tangent/=speed;den=effective(tangent)
            friction=min(a.obj.friction,b.obj.friction) if b is not None else a.obj.friction
            if den>1e-12:f=min(speed/den,friction*impulse);apply(tangent,-f)
        if impulse>0:self.contacts.append(Contact(a.obj.id,b.obj.id if b is not None else 'ground',tuple(normal.tolist()),impulse,f))

    def step(self, world: World, time: float) -> World:
        w=world.model_copy(deep=True);dt=w.dt/self.substeps;self.contacts=[]
        for sub in range(self.substeps):
            bodies=[self._body(o,w,time-w.dt+(sub+1)*dt,dt) for o in w.objects]
            for _ in range(self.iterations):
                for a in bodies:
                    if not a.obj.dynamic:continue
                    for s in a.surfaces:
                        lo,hi=s.bounds();point=s.center.copy();point[2]=lo[2]
                        if w.environment.ground_enabled and lo[2]+min(0.,a.velocity[2])*dt<=.002:
                            self._contact(a,None,s,None,point,np.array([0.,0.,1.]),max(0.,-lo[2]),dt)
                for i,a in enumerate(bodies):
                    for b in bodies[i+1:]:
                        if not (a.obj.dynamic or b.obj.dynamic):continue
                        for sa in a.surfaces:
                            alo,ahi=sa.bounds()
                            for sb in b.surfaces:
                                blo,bhi=sb.bounds();overlap=np.minimum(ahi,bhi)-np.maximum(alo,blo)
                                if np.any(overlap<=0):continue
                                axis=int(np.argmin(overlap));normal=np.zeros(3);normal[axis]=1. if sa.center[axis]>=sb.center[axis] else -1.
                                point=(np.maximum(alo,blo)+np.minimum(ahi,bhi))/2
                                self._contact(a,b,sa,sb,point,normal,float(overlap[axis]),dt)
            for a in bodies:
                o=a.obj
                if not o.dynamic:continue
                o.position=tuple(a.initial+a.velocity[:3]*dt);o.velocity=tuple(a.velocity[:3])
                for i,j in enumerate(a.definition.joints):
                    m=o.motors[j.id];speed=float(a.velocity[3+i]);angle=float(np.clip(m.angle+speed*dt,*j.limits))
                    if (angle<=j.limits[0] and speed<0) or (angle>=j.limits[1] and speed>0):speed=0.
                    o.motors[j.id]=Motor(angle=angle,speed=speed,target=m.target)
                if o.agent is not None:account(o.agent,tuple(a.initial),o.position)
                if w.environment.ground_enabled:
                    minimum=min(s.bounds()[0][2] for s in self.geometry.surfaces(o,a.definition) if s.collision)
                    if minimum<-.001:o.position=(o.position[0],o.position[1],o.position[2]-minimum);o.velocity=(o.velocity[0],o.velocity[1],max(0.,o.velocity[2]))
        return World.model_validate(w.model_dump())

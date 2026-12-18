from __future__ import annotations
from typing import Any
import math,xml.etree.ElementTree as ET
import numpy as np
from .contracts import World,Object,Motor
from .geometry import ReferenceGeometry,euler
from .autonomy import decide,account
from .timeline import digest
from .motion import Curve, sample_curve


def nums(values)->str:return ' '.join(f'{float(x):.16g}' for x in values)

def quaternion(rotation)->np.ndarray:
    x,y,z=np.asarray(rotation)/2;cx,cy,cz=np.cos([x,y,z]);sx,sy,sz=np.sin([x,y,z]);return np.array([cx*cy*cz+sx*sy*sz,sx*cy*cz-cx*sy*sz,cx*sy*cz+sx*cy*sz,cx*cy*sz-sx*sy*cz])

def angles(q:np.ndarray)->tuple[float,float,float]:
    w,x,y,z=q/np.linalg.norm(q)
    return (math.atan2(2*(w*x+y*z),1-2*(x*x+y*y)),math.asin(float(np.clip(2*(w*y-z*x),-1,1))),math.atan2(2*(w*z+x*y),1-2*(y*y+z*z)))


def compile_mjcf(world:World,substeps:int=2)->tuple[str,dict[str,dict]]:
    if substeps<1:raise ValueError('invalid substeps')
    root=ET.Element('mujoco',model='genesis-lite');ET.SubElement(root,'compiler',angle='radian',autolimits='true')
    option=ET.SubElement(root,'option',timestep=str(world.dt/substeps),gravity=nums(world.environment.gravity),integrator='implicitfast');ET.SubElement(option,'flag',warmstart='disable')
    assets=ET.SubElement(root,'asset');body=ET.SubElement(root,'worldbody');mapping={}
    if world.environment.ground_enabled:ET.SubElement(body,'geom',name='ground',type='plane',size='0 0 .1',friction='.8 .01 .001')
    for i,o in enumerate(world.objects):
        name=f'o{i}';d=world.definitions[o.kind];scale=np.asarray(o.scale);mapping[o.id]={'root':name+'_free' if o.dynamic else None,'joints':{}}
        collisions=[p for p in d.parts if p.collision]
        if not collisions:
            if o.dynamic:raise ValueError('dynamic body needs collision geometry')
            continue
        if not o.dynamic:
            # A static pose is exported as fixed world-space collision geometry; no hidden dynamic DOF.
            for j,s in enumerate(ReferenceGeometry().surfaces(o,d)):
                if not s.collision:continue
                if s.primitive not in ('box','ellipsoid'):raise ValueError('production collision needs explicit box/ellipsoid proxies for mesh or SDF')
                mat=s.rotation;from scipy.spatial.transform import Rotation
                q=Rotation.from_matrix(mat).as_quat();ET.SubElement(body,'geom',name=f'{name}_p{j}',type=s.primitive,pos=nums(s.center),quat=nums([q[3],*q[:3]]),size=nums(s.half),friction=nums([o.friction,.01,.001]))
            continue
        b=ET.SubElement(body,'body',name=name);ET.SubElement(b,'freejoint',name=name+'_free')
        joint_bodies={None:b};pending={j.id:j for j in d.joints}
        for j in d.joints:
            if j.limits[0]>=j.limits[1]:raise ValueError('locked hinges must be represented as fixed parts for MuJoCo')
        while pending:
            progress=False
            for key,j in list(pending.items()):
                if j.parent not in joint_bodies:continue
                jname=f'{name}_j{len(mapping[o.id]["joints"])}';child=ET.SubElement(joint_bodies[j.parent],'body',name=jname,pos=nums(np.asarray(j.offset)*scale));joint_bodies[key]=child
                ET.SubElement(child,'joint',name=jname,type='hinge',axis=nums(np.asarray(j.axis)/np.linalg.norm(j.axis)),range=nums(j.limits),armature=str(j.inertia),damping='0');mapping[o.id]['joints'][key]=jname
                del pending[key];progress=True
            if not progress:raise ValueError('invalid joint hierarchy')
        total=sum(p.mass for p in collisions)
        empty=[k for k in joint_bodies if not any(p.joint==k for p in collisions)]
        epsilon=o.mass*1e-5/(max(1,len(empty)))
        for k in empty:
            # Nonphysical tiny carrier inertia is disclosed; MuJoCo requires positive dynamic body inertia.
            ET.SubElement(joint_bodies[k],'inertial',pos='0 0 0',mass=str(epsilon),diaginertia=nums([max(1e-12,epsilon*1e-4)]*3))
        actual=o.mass-epsilon*len(empty)
        for j,p in enumerate(collisions):
            if p.primitive not in ('box','ellipsoid'):raise ValueError('production collision needs explicit box/ellipsoid proxies for mesh or SDF')
            ET.SubElement(joint_bodies[p.joint],'geom',name=f'{name}_p{j}',type=p.primitive,pos=nums(np.asarray(p.offset)*scale),quat=nums(quaternion(p.rotation)),size=nums(np.asarray(p.half)*scale),mass=str(actual*p.mass/total),friction=nums([o.friction,.01,.001]),solref=nums([max(.02,2*world.dt/substeps),max(.1,1-o.restitution)]))
    return ET.tostring(root,encoding='unicode'),mapping

class MujocoPhysics:
    backend_id='mujoco-v1'
    def __init__(self,substeps:int=2,curve:Curve='linear')->None:
        if substeps<1:raise ValueError('invalid substeps')
        try:import mujoco as mj
        except ImportError as exc:raise RuntimeError('install genesis-lite[physics] for production physics') from exc
        self.mj=mj;self.substeps=substeps;self.options={'substeps':substeps,'mujoco_version':mj.__version__};self._xml=None;self._model=None;self._data=None;self.contacts=[]
        if curve not in ('linear','smooth'):raise ValueError('invalid motion curve')
        self.curve=curve
        if curve!='linear':self.options['curve']=curve
    def step(self,world:World,time:float)->World:
        w=world.model_copy(deep=True);mj=self.mj;xml,mapping=compile_mjcf(w,self.substeps)
        if xml!=self._xml:
            self._model=mj.MjModel.from_xml_string(xml);self._data=mj.MjData(self._model);self._xml=xml
        m,d=self._model,self._data;mj.mj_resetData(m,d);d.time=time-w.dt;indices={};initial={o.id:o.position for o in w.objects}
        for o in w.objects:
            if not o.dynamic:continue
            mp=mapping[o.id];j=mj.mj_name2id(m,mj.mjtObj.mjOBJ_JOINT,mp['root']);q=int(m.jnt_qposadr[j]);v=int(m.jnt_dofadr[j]);joints={}
            d.qpos[q:q+7]=[*o.position,*quaternion(o.rotation)];d.qvel[v:v+6]=[*o.velocity,*o.angular_velocity]
            for joint in w.definitions[o.kind].joints:
                idx=mj.mj_name2id(m,mj.mjtObj.mjOBJ_JOINT,mp['joints'][joint.id]);a=int(m.jnt_qposadr[idx]);b=int(m.jnt_dofadr[idx]);motor=o.motors.get(joint.id,Motor(angle=float(np.clip(0,*joint.limits)),target=float(np.clip(0,*joint.limits))))
                o.motors[joint.id]=motor;d.qpos[a]=motor.angle;d.qvel[b]=motor.speed;joints[joint.id]=(a,b)
            indices[o.id]=(q,v,joints)
        mj.mj_forward(m,d)
        for sub in range(self.substeps):
            d.qfrc_applied[:]=0
            for o in w.objects:
                if not o.dynamic:continue
                q,v,js=indices[o.id];definition=w.definitions[o.kind];now=time-w.dt+(sub+1)*w.dt/self.substeps
                elapsed=max(0.,now-o.motion_start)
                if o.motion_loop and o.motion and o.motion[-1].time>0:elapsed%=o.motion[-1].time
                for j in definition.joints:
                    a,b=js[j.id];target=o.motors[j.id].target;keys=[(k.time,k.targets[j.id]) for k in o.motion if j.id in k.targets] if now>=o.motion_start else []
                    if keys:target=sample_curve([k[0] for k in keys],[k[1] for k in keys],elapsed,self.curve)
                    target+=sum(getattr(o.emotion,k)*v2.get(j.id,0.) for k,v2 in definition.emotion_motors.items());target=float(np.clip(target,*j.limits))
                    d.qfrc_applied[b]=np.clip(j.stiffness*(target-d.qpos[a])-j.damping*d.qvel[b],-j.torque_limit,j.torque_limit)
                desired=None
                if o.agent is not None:desired=np.asarray(decide(o.agent,tuple(d.qpos[q:q+3]),now,o.emotion,[x.position for x in w.objects if x.id!=o.id]))[:2]
                else:
                    tracks=[k for k in o.motion if k.velocity is not None] if now>=o.motion_start else []
                    if tracks:desired=np.asarray([sample_curve([k.time for k in tracks],[k.velocity[k2] for k in tracks],elapsed,self.curve) for k2 in range(3)])
                if desired is not None:
                    n=len(desired);a=(desired-d.qvel[v:v+n])/(w.dt/self.substeps);a*=min(1.,o.drive_acceleration/max(np.linalg.norm(a),1e-12));d.qfrc_applied[v:v+n]=a*o.mass
            mj.mj_step(m,d)
        self.contacts=[]
        for i in range(d.ncon):
            force=np.zeros(6);mj.mj_contactForce(m,d,i,force);self.contacts.append({'geom1':int(d.contact[i].geom1),'geom2':int(d.contact[i].geom2),'force':force.tolist()})
        for o in w.objects:
            if not o.dynamic:continue
            q,v,js=indices[o.id];o.position=tuple(d.qpos[q:q+3]);o.rotation=angles(d.qpos[q+3:q+7]);o.velocity=tuple(d.qvel[v:v+3]);o.angular_velocity=tuple(d.qvel[v+3:v+6]);definition=w.definitions[o.kind]
            for j in definition.joints:
                a,b=js[j.id];o.motors[j.id]=Motor(angle=float(np.clip(d.qpos[a],*j.limits)),speed=float(d.qvel[b]),target=o.motors[j.id].target)
            if o.agent is not None:account(o.agent,initial[o.id],o.position)
        return World.model_validate(w.model_dump())

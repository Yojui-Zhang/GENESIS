"""XMT01 single actual root-contact/hinge transfer experiment, assessor-only truth."""
import hashlib
import math
import os
from pathlib import Path
import stat
import struct
import sys
from fractions import Fraction as F

sys.path.insert(0,str(Path(__file__).resolve().parent))
from integrity import (ROOT,HERE,REFERENCE,BASE,PRE,SOURCE_KEYS,VENV_SITE,BASE_SITE,
                       canonical,verify_inputs,verify_environment,write_all)

DT=1/32
TOL=F(1,10**10)
TRACE_CAP=25936
RESULT_CAP=65536
PAIRS=((1.25,2.75),(2.75,1.25),(1.25,2.25),(2.25,1.25))
B=struct.Struct(">cBB")
E=struct.Struct(">cBB19s")
D=struct.Struct(">cBBHhhiiBB")
C=struct.Struct(">cBB19s96s24s49s32s")
R=struct.Struct(">cBB19s96s24s49s32shhhBB")
S=struct.Struct(">cBBH32s32s10d")
FORMATS={"b":B,"e":E,"d":D,"c":C,"r":R,"s":S}
COUNTS={"b":16,"e":64,"d":16,"c":48,"r":48,"s":16}
KEY=struct.Struct(">B6d")


class Trace:
    def __init__(self,fd):
        self.fd=fd;self.size=self.entered=self.returned=self.valid=self.delivered=0
        self.n=dict.fromkeys(COUNTS,0);self.pending=False

    def record(self,tag,case,arm,*args):
        raw=FORMATS[tag].pack(tag.encode("ascii"),case,arm,*args)
        assert self.n[tag]<COUNTS[tag] and self.size+len(raw)<=TRACE_CAP
        if tag=="r":assert self.pending
        else:assert not self.pending
        write_all(self.fd,raw)
        self.size+=len(raw);self.n[tag]+=1
        if tag=="c":self.pending=True
        if tag=="r":
            self.pending=False;self.valid+=int(args[-2])

    def summary(self):
        return {"commands_committed":self.n["c"],"solver_entered":self.entered,
                "solver_returned":self.returned,"valid_projections":self.valid,
                "receipts_delivered":self.delivered,"record_counts":self.n,
                "fully_written_record_bytes":self.size,"pending_command":self.pending}


def bits(vals,n):
    return struct.pack(">"+str(n)+"d",*vals)


def body_pair(world):
    assert len(world.objects)==2 and [o.id for o in world.objects]==["own","ballast"]
    return tuple(world.objects)


def roots(world):
    return tuple(q for o in body_pair(world) for q in (*o.position,*o.velocity))


def motor(world):
    o,_=body_pair(world)
    m=o.motors["hinge"]
    return m.angle,m.speed,m.target


def full_state(world):
    return bits(roots(world),12),bits(motor(world),3)


def key_bytes(world):
    o,_=body_pair(world)
    assert len(o.motion)==1
    key=o.motion[0]
    assert key.targets=={} or set(key.targets)=={"hinge"}
    mask=int(bool(key.targets))+2*int(key.velocity is not None)
    return KEY.pack(mask,key.time,o.motion_start,key.targets.get("hinge",0.),
                    *(key.velocity if key.velocity is not None else (0.,0.,0.)))


def intended_key(t,uq):
    if t==1:
        assert uq==4096
        return KEY.pack(2,0.,t*DT,0.,1.,0.,0.)
    return KEY.pack(1,0.,t*DT,uq/4096,0.,0.,0.)


def rig_digest(world):
    data=world.model_dump(mode="json")
    body=[{k:v for k,v in o.items() if k not in {"position","velocity","motors","motion","motion_start"}}
          for o in data["objects"]]
    kept={k:data[k] for k in ("version","dt","definitions","environment","lights","camera")}
    kept["body_static"]=body
    return hashlib.sha256(canonical(kept)).digest()


def static_check(world,params,g):
    assert world.version==2 and world.dt==DT and not world.environment.ground_enabled
    assert tuple(world.environment.gravity)==g and not world.lights
    assert set(world.definitions)=={"rig","ballast"}
    own,ballast=body_pair(world)
    assert own.kind=="rig" and ballast.kind=="ballast"
    for o in (own,ballast):
        assert o.dynamic and o.friction==o.restitution==0. and o.drive_acceleration==64.
        assert tuple(o.rotation)==tuple(o.angular_velocity)==(0.,)*3 and tuple(o.scale)==(1.,)*3
        assert o.agent is None and not o.motion_loop
        assert all(v==0. for v in o.emotion.model_dump().values())
    m,k=params
    assert own.mass==m and ballast.mass==1. and not ballast.motion and ballast.motion_start==0.
    assert set(own.motors)=={"hinge"} and not ballast.motors and own.motors["hinge"].target==0.
    rig=world.definitions["rig"];other=world.definitions["ballast"]
    assert len(rig.parts)==2 and len(rig.joints)==1 and not rig.emotion_motors
    assert len(other.parts)==1 and not other.joints and not other.emotion_motors
    j=rig.joints[0]
    assert j.id=="hinge" and j.parent is None and tuple(j.offset)==(0.,)*3 and tuple(j.axis)==(0.,1.,0.)
    assert (j.stiffness,j.damping,j.inertia,j.torque_limit,tuple(j.limits))==(k,0.,.125,.5,(-1.5,1.5))
    for p in (rig.parts[0],other.parts[0]):
        assert p.id=="shell" and p.joint is None and p.primitive=="box" and p.mass==1. and p.collision
        assert tuple(p.half)==(1.,)*3 and tuple(p.offset)==tuple(p.rotation)==(0.,)*3
    p=rig.parts[1]
    assert p.id=="tip" and p.joint=="hinge" and p.primitive=="box" and p.mass==1. and p.collision
    assert tuple(p.offset)==(.25,0.,0.) and tuple(p.rotation)==(0.,)*3 and tuple(p.half)==(.125,)*3
    return own


def setup(report):
    sys.path.insert(0,str(REFERENCE))
    from guard import restrict
    report["guard"]=restrict()
    sys.path.insert(0,str(ROOT));sys.path.insert(0,str(HERE))
    sys.path.extend((str(VENV_SITE),str(BASE_SITE)))
    import numpy
    import pydantic
    import pydantic_core
    from genesis_lite.world.contracts import World,Object,Definition,Part,Joint,Motor,Environment,Keyframe
    from genesis_lite.world.physics import ReferencePhysics
    import policy
    import verify
    expected=((numpy,BASE_SITE/"numpy/__init__.py","2.1.3"),
              (pydantic,VENV_SITE/"pydantic/__init__.py","2.14.4"),
              (pydantic_core,VENV_SITE/"pydantic_core/__init__.py","2.50.5"))
    for mod,origin,version in expected:
        assert Path(mod.__file__).resolve()==origin.resolve() and str(mod.__version__)==version
    helpers={"annotated_types":VENV_SITE/"annotated_types/__init__.py",
             "typing_extensions":VENV_SITE/"typing_extensions.py",
             "typing_inspection":VENV_SITE/"typing_inspection/__init__.py"}
    for name,origin in helpers.items():
        if name in sys.modules:
            assert Path(sys.modules[name].__file__).resolve()==origin.resolve()
    assert Path(sys.modules["guard"].__file__).resolve()==REFERENCE/"guard.py"
    assert Path(policy.__file__).resolve()==HERE/"policy.py" and Path(verify.__file__).resolve()==HERE/"verify.py"
    actual={Path(mod.__file__).resolve().relative_to(ROOT).as_posix()
            for name,mod in sys.modules.items() if name=="genesis_lite" or name.startswith("genesis_lite.")}
    assert actual==SOURCE_KEYS
    assert not any(name in sys.modules for name in ("torch","sqlite3","genesis_lite.runtime","actor","oracle"))
    report["verified_project_imports"]=sorted(actual)
    report["verified_dependencies"]={"numpy":"2.1.3","pydantic":"2.14.4","pydantic_core":"2.50.5"}
    report["cpu"]=sorted(os.sched_getaffinity(0))

    def scene(params):
        m,k=params
        def shell():
            return Part(id="shell",primitive="box",half=(1.,)*3,mass=1.,collision=True)
        definition=Definition(joints=[Joint(id="hinge",axis=(0.,1.,0.),offset=(0.,)*3,
                      limits=(-1.5,1.5),inertia=.125,stiffness=k,damping=0.,torque_limit=.5)],
                      parts=[shell(),Part(id="tip",joint="hinge",primitive="box",
                                          offset=(.25,0.,0.),half=(.125,)*3,mass=1.,collision=True)])
        def body(id,kind,pos,mass,motors):
            return Object(id=id,kind=kind,position=pos,rotation=(0.,)*3,scale=(1.,)*3,
                          velocity=(0.,)*3,angular_velocity=(0.,)*3,mass=mass,dynamic=True,
                          restitution=0.,friction=0.,drive_acceleration=64.,motors=motors,motion=[])
        own=body("own","rig",(0.,)*3,m,{"hinge":Motor(angle=0.,speed=0.,target=0.)})
        ballast=body("ballast","ballast",(2.+1/64,0.,0.),1.,{})
        return World(definitions={"rig":definition,"ballast":Definition(parts=[shell()])},
                     objects=[own,ballast],lights=[],dt=DT,
                     environment=Environment(ground_enabled=False,gravity=(0.,)*3))

    backend=ReferencePhysics()
    def step(world,t,u,trace,expected_key):
        own,_=body_pair(world)
        own.motion_start=t*DT
        own.motion=[Keyframe(time=0.,velocity=(1.,0.,0.),targets={}) if t==1
                    else Keyframe(time=0.,targets={"hinge":u/4096},velocity=None)]
        assert key_bytes(world)==expected_key
        assert max(0.,t*DT-own.motion_start)==0.
        trace.entered+=1
        returned=backend.step(world,t*DT)
        trace.returned+=1
        return returned

    return policy,verify,scene,step


def project(t,body_values,motor_values):
    if t==1:
        v=round(body_values[3]*4096)
        assert 2048<=v<=3072
        return 1,v,0,0
    x,w=(round(v*4096) for v in motor_values[:2])
    assert -32768<=x<=32767 and -32768<=w<=32767
    return 2,0,x,w


def exact(x):
    return F.from_float(x)


class Session:
    def __init__(self,case,arm,trace,policy,verify,scene,step,report):
        self.case,self.arm=case,arm;self.p,self.v=policy,verify
        self.trace,self.report=trace,report
        self.scene,self.step=scene,step
        self.params=PAIRS[case%4]
        self.g=(0.,0.,0.);self.domain=1
        self.actor=policy.Actor(arm==0);self.check=verify.Replay(arm==0)
        self.world=None;self.rig=None;self.last=None;self.tick=0
        self.goal=None;self.obs=None
        self.rows=[];self.before=None;self.command_prefix=None;self.local_prefix=None
        self.chosen=None;self.forecast=None

    def record(self,tag,*fields):
        self.trace.record(tag,self.case,self.arm,*fields)

    def check_replay(self):
        assert self.actor.mass==self.check.root and self.actor.state==self.check.state
        assert self.actor.tick==self.check.tick and self.actor.goal==self.check.goal

    def feed(self,raw):
        self.actor.consume(raw)
        self.check.feed(raw)
        self.check_replay()

    def event(self,kind,obs=None,goal=None):
        pkt=self.p.packet(kind,self.tick,self.domain,obs=obs,goal=goal)
        self.record("e",pkt);self.feed(pkt)

    def mount(self):
        self.world=self.scene(self.params)
        o=static_check(self.world,self.params,self.g)
        assert not o.motion and o.motion_start==0.
        assert motor(self.world)==(0.,)*3
        assert roots(self.world)==(0.,)*6+(2.+1/64,0.,0.,0.,0.,0.)
        self.last=full_state(self.world);self.rig=rig_digest(self.world)
        self.event(self.p.MOUNT)

    def transition(self):
        assert self.tick==1 and self.last==full_state(self.world)
        assert motor(self.world)==(0.,0.,0.)
        self.domain=2
        self.event(self.p.DOMAIN)
        pre=self.world.model_dump(mode="json")
        old=self.params;g_old=self.g;oldrig=rig_digest(self.world)
        assert oldrig==self.rig
        new=old[::-1] if self.case>=4 else old
        own,_=body_pair(self.world)
        j=self.world.definitions["rig"].joints[0]
        own.mass=new[0];j.stiffness=new[1]
        self.g=(0.,0.,-1.);self.world.environment.gravity=self.g
        post=self.world.model_dump(mode="json")
        pre["objects"][0]["mass"]=new[0]
        pre["definitions"]["rig"]["joints"][0]["stiffness"]=new[1]
        pre["environment"]["gravity"]=list(self.g)
        assert canonical(pre)==canonical(post) and self.last==full_state(self.world)
        self.params=new;self.rig=rig_digest(self.world)
        assert self.rig!=oldrig
        static_check(self.world,self.params,self.g)
        self.record("s",2,oldrig,self.rig,*old,*new,*g_old,*self.g)

    def advance(self,t,u):
        assert t==self.tick+1
        static_check(self.world,self.params,self.g)
        pre_r=roots(self.world);pre_h=motor(self.world)
        pre_rig=rig_digest(self.world)
        assert self.last==full_state(self.world) and pre_rig==self.rig
        if t==2:assert pre_h==(0.,)*3
        if t==3:
            assert self.obs==(2,0,*project(t,pre_r,pre_h)[2:])
        key=intended_key(t,u)
        self.tick=t
        packet=self.p.packet(self.p.COMMAND,t,self.domain,u,
                             self.obs if t==3 else None,self.goal if t==3 else None)
        current={"case":self.case,"arm":self.arm,"tick":t,"command_q":u,
                 "pre_roots":bits(pre_r,12).hex(),"pre_motor":bits(pre_h,3).hex(),
                 "intended_key":key.hex(),"pre_rig":pre_rig.hex(),
                 "post_roots":None,"post_motor":None,"returned_key":None,"post_rig":None,
                 "raw_unavailable":{name:"not yet returned" for name in
                                    ("post_roots","post_motor","returned_key","post_rig")}}
        self.report["current"]=current
        self.record("c",packet,bits(pre_r,12),bits(pre_h,3),key,pre_rig)
        self.feed(packet)
        if t==3:self.command_prefix=bytes(self.check.wire)
        self.world=self.step(self.world,t,u,self.trace,key)
        # Capture all accessible returned IEEE before static/projection gates.
        raw={}
        for name,fn,n in (("post_roots",lambda: roots(self.world),12),
                          ("post_motor",lambda: motor(self.world),3),
                          ("returned_key",lambda: key_bytes(self.world),None),
                          ("post_rig",lambda: rig_digest(self.world),None)):
            try:
                value=fn();raw[name]=value
                current[name]=(bits(value,n) if n is not None else value).hex()
                del current["raw_unavailable"][name]
            except Exception as exc:
                current["raw_unavailable"][name]="returned field unavailable: "+type(exc).__name__
        assert not current["raw_unavailable"]
        static_check(self.world,self.params,self.g)
        assert raw["post_rig"]==pre_rig==self.rig and raw["returned_key"]==key
        post_r,post_h=raw["post_roots"],raw["post_motor"]
        expected_r=self.v.root_oracle(t,pre_r,self.params[0])
        expected_h=self.v.motor_oracle(t,pre_h,*self.params,u)
        root_error=max(abs(exact(a)-b) for a,b in zip(post_r,expected_r))
        hinge_error=max(abs(exact(a)-b) for a,b in zip(post_h,expected_h))
        current["root_max_error"]=str(root_error);current["hinge_max_error"]=str(hinge_error)
        observed=project(t,post_r,post_h)
        independent=(1,self.v.quant(post_r[3]),0,0) if t==1 else (2,0,self.v.quant(post_h[0]),self.v.quant(post_h[1]))
        touching=abs(exact(post_r[6])-exact(post_r[0])-2)<=TOL
        same_v=all(abs(exact(post_r[i])-exact(post_r[i+6]))<=TOL for i in (3,4,5))
        same_yz=all(abs(exact(post_r[i])-exact(post_r[i+6]))<=TOL for i in (1,2))
        ok=(observed==independent and root_error<=TOL and hinge_error<=TOL and touching and same_v and same_yz)
        if t==1:
            ok=ok and abs((exact(pre_r[0])+F(1,32))-exact(pre_r[6])+2-F(1,64))<=TOL and post_h==(0.,)*3
        if t==2:
            # Exact q projection, not raw bit identity after floating geometry.
            s=sum(self.params)
            ok=ok and observed==(2,0,int(4*s),int(128*s))
        receipt=self.p.packet(self.p.RECEIPT,t,self.domain,u,observed,self.goal if t==3 else None)
        fields=(receipt,bits(post_r,12),bits(post_h,3),raw["returned_key"],raw["post_rig"],*independent[1:])
        current["actor_delivery"]="not delivered"
        if not ok:
            self.record("r",*fields,0,0)
            raise AssertionError("physical/quantized receipt mismatch, no actor delivery")
        # Successful delivery flag in raw r is literally a successful actor
        # consume, not just intended availability. Raw accessible post captured
        # above before any exposure. Complete r before independent replay and
        # any further command; retain partial evidence if actor/disk fails.
        try:
            self.actor.consume(receipt)
        except BaseException:
            self.record("r",*fields,1,0)
            raise
        self.trace.delivered+=1
        current["actor_delivery"]="actor consume returned"
        self.record("r",*fields,1,1)
        self.check.feed(receipt)
        self.check_replay()
        self.last=full_state(self.world)
        self.obs=observed
        self.rows.append({"root_pre":pre_r,"root_post":post_r,"motor_pre":pre_h,"motor_post":post_h,
                          "command_q":u,"obs":observed,"root_error":root_error,"hinge_error":hinge_error})
        return observed

    def run(self):
        self.record("b")
        self.mount()
        self.advance(1,4096)
        self.transition()
        self.advance(2,512)
        _,_,t,w=self.obs
        self.goal=(32*t+w,w)
        self.event(self.p.GOAL,self.obs,self.goal)
        self.before=bytes(self.check.wire)
        # MOUNT, first command/receipt precede public DOMAIN; only domain/local
        # W19 tape thereafter for the paired same-local comparison.
        self.local_prefix=self.before[3*19:]
        a,u,lo,hi=self.actor.choose()
        assert (a,u,lo,hi)==self.check.decide()
        self.chosen=(a,u);self.forecast=(lo,hi)
        l,h=self.p.outward(lo,hi)
        self.record("d",3,a,u,l,h,int(self.arm==0),0)
        self.advance(3,u)
        self.event(self.p.END,self.obs,self.goal)
        assert self.actor.ended and self.actor.tick==self.check.tick==3
        assert self.actor.shared==(self.actor.mass is not None)
        pre=self.rows[2]["motor_pre"];post=self.rows[2]["motor_post"]
        theta,w=map(exact,pre[:2]);nt,nw=map(exact,post[:2])
        residual=abs(nw-w);ballistic=abs(nt-(theta+w/32))
        tau=4*(nw-w)
        assert abs(ballistic-residual/32)<=TOL
        m,k=map(exact,self.params)
        prior=self.actor.mass
        actual_in_mass=prior is None or prior[0]<=m<=prior[1]
        rawt,raww=post[:2]
        clip_drive=k*(F(u,4096)-theta)
        movement=[sum((abs(exact(r["root_post"][i+j])-exact(r["root_pre"][i+j]))
                        for r in self.rows for j in range(3)),F(0)) for i in (0,6)]
        row={"case":self.case,"arm":self.arm,"ticks":3,"mounts":1,"action_q":u,"relative_q":a,
             "prior_interval":list(map(str,prior)) if prior is not None else None,
             "same_current_state_q":self.rows[1]["obs"][2:],
             "actual_delta_omega":str(residual),"actual_ballistic_theta_error":str(ballistic),
             "public_theta_error":str(abs(nt-F(self.goal[0],131072))),
             "public_omega_error":str(abs(nw-F(self.goal[1],4096))),
             "actual_tau":str(tau),"conditional_forecast_q20":[l,h],
             "conditional_exact_contains":lo<=tau<=hi,
             "actual_mass_in_prior":actual_in_mass,
             "drive_saturated":abs(clip_drive)>F(1,2),
             "root_l1_movement":list(map(str,movement)),
             "max_physics_root_error":float(max(r["root_error"] for r in self.rows)),
             "max_physics_hinge_error":float(max(r["hinge_error"] for r in self.rows)),
             "logical_peak_bytes":self.actor.max_bytes}
        assert len(canonical(row))<=1024,"row cap"
        return row


def research(report,trace,policy,verify,scene,step):
    sessions={}
    for case in range(8):
        for arm in range(2):
            report["stage"]="actual_step"
            session=Session(case,arm,trace,policy,verify,scene,step,report)
            row=session.run()
            report["rows"].append(row)
            sessions[case,arm]=session
    report["stage"]="independent_case_audit"
    for case in range(8):
        c,l=sessions[case,0],sessions[case,1]
        assert c.before==l.before and c.rows[:2]==l.rows[:2]
    same_history=[]
    for case in range(4):
        for arm in range(2):
            a,b=sessions[case,arm],sessions[case+4,arm]
            assert a.command_prefix==b.command_prefix and a.rows[0]==b.rows[0] and a.rows[1]["obs"]==b.rows[1]["obs"]
            assert a.chosen==b.chosen
            same_history.append({"stable":case,"swap":case+4,"arm":arm,
                                 "prefix_bytes":len(a.command_prefix),
                                 "final_receipt_differs":a.rows[2]["obs"]!=b.rows[2]["obs"]})
    distinct=[]
    for first in (0,2):
        for arm in range(2):
            a,b=sessions[first,arm],sessions[first+1,arm]
            assert a.local_prefix==b.local_prefix and a.rows[0]["obs"]!=b.rows[0]["obs"]
        distinct.append(sessions[first,0].chosen!=sessions[first+1,0].chosen)
        assert sessions[first,1].chosen==sessions[first+1,1].chosen
    rows=report["rows"]
    def diff(key,i):
        return F(rows[i*2][key])-F(rows[i*2+1][key])
    stable=[diff("actual_delta_omega",i) for i in range(4)]
    harm=[diff("actual_delta_omega",i) for i in range(4,8)]
    stable_theta=[diff("actual_ballistic_theta_error",i) for i in range(4)]
    harm_theta=[diff("actual_ballistic_theta_error",i) for i in range(4,8)]
    totals={key:[str(sum((F(rows[2*i+a][key]) for i in range(8)),F(0))) for a in range(2)] for key in
            ("actual_delta_omega","actual_ballistic_theta_error","public_theta_error","public_omega_error")}
    gates={"stableSharedStrictBetter":all(x<0 for x in stable),
           "stableBallisticConsistent":all(x<0 for x in stable_theta),
           "sharedSameLocalDifferentCommand":any(distinct),
           "falseLinkHarmWitness":any(x>0 for x in harm)}
    report["audit"]={"cross_arm_common_before_command3":8,"paired_stable_swap_same_history":same_history,
                     "paired_local_distinct_shared_commands":distinct,
                     "stable_shared_minus_local_omega":list(map(str,stable)),
                     "swap_shared_minus_local_omega":list(map(str,harm)),
                     "stable_shared_minus_local_theta":list(map(str,stable_theta)),
                     "swap_shared_minus_local_theta":list(map(str,harm_theta)),
                     "all_panel_totals":totals,"gates":gates,
                     "decision":"NARROW_TYPED_TRANSFER_ONLY_NO_ALGORITHM_ADOPTION_PENDING_AUDIT" if all(gates.values()) else "NO_ADOPTION",
                     "unconditional_status":"UNKNOWN"}
    assert trace.n==COUNTS and trace.size==TRACE_CAP and not trace.pending
    assert trace.n["c"]==trace.entered==trace.returned==trace.valid==trace.delivered==48
    report["stage"]="complete"


def main():
    assert len(sys.argv)==3 and os.environ.get("XMT01_BOUNDED_CHILD")=="1"
    fds=[int(x) for x in sys.argv[1:]]
    assert len(set(fds))==2 and all(fd>2 for fd in fds)
    for fd,name in zip(fds,("trace.bin","result.json")):
        st=os.fstat(fd)
        assert stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and st.st_nlink==1
        assert stat.S_IMODE(st.st_mode)==0o600 and st.st_size==0
        path=Path(os.readlink("/proc/self/fd/"+str(fd)))
        assert path.parent==Path(os.environ["HOME"]) and path.name==name
    trace=Trace(fds[0])
    report={"prereg":PRE,"base":BASE,"engineering_only":True,"status":"INVALID_INCOMPLETE",
            "stage":"environment","rows":[]}
    rc=1
    try:
        assert [FORMATS[k].size for k in COUNTS]==[3,22,19,223,231,149] and KEY.size==49
        report["verified_inputs"]=verify_inputs()
        report["environment_sha256"]=verify_environment()
        assert os.environ.get("CUDA_VISIBLE_DEVICES")==""
        report["stage"]="guard_import"
        policy,verify,scene,step=setup(report)
        assert policy.WIRE.size==19 and verify.W.size==19
        research(report,trace,policy,verify,scene,step)
        report["status"]="COMPLETE_XMT01_ENGINEERING_RECORD"
        rc=0
    except BaseException as exc:
        report["error"]={"type":type(exc).__name__,"detail":str(exc)[:512]}
    finally:
        report["trace"]=trace.summary()
        rows=report["rows"]
        header={k:v for k,v in report.items() if k!="rows"}
        doc=canonical(report)+b"\n"
        if (len(rows)>16 or any(len(canonical(r))>1024 for r in rows)
            or len(canonical(header))+len(rows)+2>16384 or len(doc)>RESULT_CAP):
            rc=1
            doc=canonical({"status":"INVALID_INCOMPLETE","stage":report["stage"],
                           "error":"result cap","trace":report["trace"],"current":report.get("current")})+b"\n"
        write_all(fds[1],doc)
        for fd in fds:os.fsync(fd)
    return rc

if __name__=="__main__":
    raise SystemExit(main())

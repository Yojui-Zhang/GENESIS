"""VAC01 sole paid actual servo experiment, assessor-only hidden world."""
import hashlib
import math
import os
from pathlib import Path
import stat
import struct
import sys
import time
from fractions import Fraction as F

sys.path.insert(0,str(Path(__file__).resolve().parent))
from integrity import (ROOT,HERE,REFERENCE,BASE,PRE,SOURCE_KEYS,VENV_SITE,BASE_SITE,
                       canonical,verify_inputs,verify_environment,write_all)

DT=1/32
TOL=F(1,10**10)
TRACE_CAP=477740
RESULT_CAP=65536
MODES="CERNDS"
INITIAL=((1.25,.125),(1.75,.625),(2.25,.375),(2.75,.875))
CHANGES=((2.75,.125),(1.25,.625),(2.25,.875),(2.75,.125))
TEACH=(512,0,-512,0,2048,-2048,512,0)
GOALS=(0,)*8+tuple(8*m for m in (1,3,6,10,14,17,19,20,20,19,17,14,10,6,3,1))
B_REC=struct.Struct(">cBB")
E_REC=struct.Struct(">cBB14s")
D_REC=struct.Struct(">cBBHhhBBhhBBB")
U_REC=struct.Struct(">cBBHHHBBBB")
C_REC=struct.Struct(">cBB14s24s48s16s32s")
R_REC=struct.Struct(">cBB14s24s48s16s32shhBB")
S_REC=struct.Struct(">cBBH32s32s4d")
FORMATS={"b":B_REC,"e":E_REC,"d":D_REC,"u":U_REC,"c":C_REC,"r":R_REC,"s":S_REC}
COUNTS={"b":60,"e":1570,"d":1440,"u":1440,"c":1440,"r":1440,"s":30}

class Trace:
    def __init__(self,fd):
        self.fd=fd;self.size=self.entered=self.returned=self.valid=self.delivered=self.missing=0
        self.n=dict.fromkeys(COUNTS,0)
        self.pending=False

    def record(self,tag,case,arm,*fields):
        raw=FORMATS[tag].pack(tag.encode("ascii"),case,arm,*fields)
        assert self.n[tag]<COUNTS[tag] and self.size+len(raw)<=TRACE_CAP
        if tag=="c": assert not self.pending
        elif tag=="r": assert self.pending
        else: assert not self.pending
        write_all(self.fd,raw)
        self.n[tag]+=1;self.size+=len(raw)
        if tag=="c": self.pending=True
        if tag=="r":
            self.pending=False
            self.valid+=int(fields[-2])

    def counts(self):
        return {"commands_committed":self.n["c"],"solver_entered":self.entered,
                "solver_returned":self.returned,"valid_projections":self.valid,
                "fresh_receipts_delivered":self.delivered,"missing_markers_delivered":self.missing,
                "record_counts":self.n,"fully_written_record_bytes":self.size,"pending_command":self.pending}


def project(theta,omega):
    assert math.isfinite(theta) and math.isfinite(omega)
    t,w=round(theta*4096),round(omega*4096)
    assert -4800<=t<=4800 and -12288<=w<=12288
    return t,w

def motor_values(body):
    m=body.motors["hinge"]
    return (m.angle,m.speed,m.target)


def root_values(body):
    return tuple(body.position)+tuple(body.velocity)


def motion_values(body):
    assert len(body.motion)==1
    return body.motion[0].targets["hinge"],body.motion_start


def bits(values,n):
    return struct.pack(">"+str(n)+"d",*values)


def rig_digest(world):
    data=world.model_dump(mode="json")
    assert len(data["objects"])==1
    body={k:v for k,v in data["objects"][0].items()
          if k not in {"position","velocity","motors","motion","motion_start"}}
    kept={k:data[k] for k in ("version","dt","definitions","environment","lights","camera")}
    kept["body_static"]=body
    return hashlib.sha256(canonical(kept)).digest()


def static_check(world,parameters):
    assert len(world.objects)==1 and set(world.definitions)=={"rig"} and world.version==2
    assert world.dt==DT and not world.environment.ground_enabled and tuple(world.environment.gravity)==(0.,0.,0.)
    assert not world.lights
    o=world.objects[0]
    assert o.id=="body" and o.kind=="rig" and o.dynamic and o.mass==1. and o.restitution==0. and o.friction==0.
    assert root_values(o)==(0.,)*6 and tuple(o.rotation)==tuple(o.angular_velocity)==(0.,)*3 and tuple(o.scale)==(1.,)*3
    assert set(o.motors)=={"hinge"} and o.motors["hinge"].target==0.
    rig=world.definitions["rig"]
    assert len(rig.joints)==len(rig.parts)==1 and not rig.emotion_motors
    j=rig.joints[0];p=rig.parts[0]
    k,d=parameters;t=.5
    assert j.id=="hinge" and j.parent is None and tuple(j.axis)==(0.,0.,1.) and tuple(j.offset)==(0.,)*3
    assert (j.stiffness,j.torque_limit,j.damping,j.inertia,tuple(j.limits))==(k,t,d,1/8,(-1.5,1.5))
    assert p.id=="tip" and p.joint=="hinge" and p.primitive=="box" and tuple(p.offset)==(.25,0.,0.)
    assert tuple(p.half)==(.125,)*3 and tuple(p.rotation)==(0.,)*3 and p.mass==1. and p.collision
    return o


def setup(report):
    sys.path.insert(0,str(REFERENCE))
    from guard import restrict
    report["guard"]=restrict()
    sys.path.insert(0,str(ROOT))
    sys.path.insert(0,str(HERE))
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

    def scene(parameters):
        k,d=parameters;t=.5
        definition=Definition(joints=[Joint(id="hinge",axis=(0.,0.,1.),offset=(0.,0.,0.),
                                           limits=(-1.5,1.5),inertia=1/8,stiffness=k,damping=d,torque_limit=t)],
                              parts=[Part(id="tip",joint="hinge",primitive="box",offset=(.25,0.,0.),
                                          half=(.125,.125,.125),mass=1.,collision=True)])
        body=Object(id="body",kind="rig",position=(0.,0.,0.),rotation=(0.,0.,0.),
                    scale=(1.,1.,1.),velocity=(0.,0.,0.),angular_velocity=(0.,0.,0.),
                    mass=1.,dynamic=True,restitution=0.,friction=0.,
                    motors={"hinge":Motor(angle=0.,speed=0.,target=0.)},motion=[])
        return World(definitions={"rig":definition},objects=[body],lights=[],
                     environment=Environment(ground_enabled=False,gravity=(0.,0.,0.)),dt=DT)

    backend=ReferencePhysics()

    def step(world,u,tick,trace):
        body=world.objects[0]
        t=tick*DT
        actual_u=u/4096
        body.motion_start=t
        body.motion=[Keyframe(time=0.,targets={"hinge":actual_u})]
        # Actual keyframe command check before the sole backend call.
        key=body.motion[0]
        assert len(body.motion)==1 and key.time==0. and key.velocity is None
        assert key.targets=={"hinge":actual_u} and body.motion_start==t
        assert max(0.,t-body.motion_start)==0.
        trace.entered+=1
        returned=backend.step(world,t)
        trace.returned+=1
        return returned

    return policy,verify,scene,step


def exact(v):
    return F.from_float(v)


def initial(case):
    return INITIAL[case%4] if case<8 else INITIAL[0]


def changed(case):
    return CHANGES[case-4] if 4<=case<8 else (1.25,.75) if case==9 else None


def full_state(world):
    o=world.objects[0]
    return bits(motor_values(o),3),bits(root_values(o),6)


def xyz(v):
    return str(v)


class Session:
    def __init__(self,case,arm,trace,policy,verify,scene,step,report):
        self.case,self.arm=case,arm
        self.trace,self.p,self.v,self.report=trace,policy,verify,report
        self.scene,self.step=scene,step
        self.actor=policy.Actor(MODES[arm])
        self.check=verify.Replay(MODES[arm])
        self.params=initial(case)
        self.tick=0;self.goal=0
        self.world=None;self.rig=None
        self.actual=[]
        self.loss=F(0);self.post_loss=F(0);self.velocity_loss=F(0);self.travel=F(0)
        self.speed=F(0)
        self.forecast=[0]*5 # exact point inside/outside, interval inside/outside, drift/unknown separate below
        self.unknown=self.drift=self.cert=self.no_pre=self.updates=0
        self.last_state=None
        self.prefix8=None;self.prefix12=None;self.prefix15=None;self.preclear=None
        self.u9=None;self.u15=None
        self.start=time.monotonic()

    def record(self,tag,*args):
        self.trace.record(tag,self.case,self.arm,*args)

    def feed(self,raw,delivery=None):
        a=self.actor.consume(raw)
        # Count successful actor receipt delivery even if independent replay later fails.
        if delivery=="fresh": self.trace.delivered+=1
        if delivery=="missing": self.trace.missing+=1
        b=self.check.feed(raw)
        assert a==b and self.actor.counts()==self.check.counts() and self.actor.drops==self.check.drops
        return a

    def event(self,kind):
        raw=self.p.packet(kind,self.tick,self.goal,0,self.actor.state)
        self.record("e",raw)
        assert self.feed(raw) is None

    def mount(self):
        self.world=self.scene(self.params)
        o=static_check(self.world,self.params)
        assert motor_values(o)==(0.,0.,0.) and not o.motion and o.motion_start==0.
        self.rig=rig_digest(self.world)
        raw=self.p.packet(self.p.MOUNT,0,0,0,(0,0))
        self.record("e",raw)
        assert self.feed(raw) is None
        self.last_state=full_state(self.world)

    def switch(self,new):
        # Never create/reinitialize body: only assessor changes two joint definition fields.
        assert self.tick==12 and self.last_state==full_state(self.world)
        pre=self.world.model_dump(mode="json")
        old=self.params;oldrig=rig_digest(self.world)
        j=self.world.definitions["rig"].joints[0]
        assert (j.stiffness,j.damping)==old and oldrig==self.rig
        j.stiffness,j.damping=new
        post=self.world.model_dump(mode="json")
        pre["definitions"]["rig"]["joints"][0]["stiffness"]=new[0]
        pre["definitions"]["rig"]["joints"][0]["damping"]=new[1]
        assert canonical(pre)==canonical(post) and self.last_state==full_state(self.world)
        self.params=new;self.rig=rig_digest(self.world)
        assert self.rig!=oldrig
        static_check(self.world,self.params)
        self.record("s",13,oldrig,self.rig,*old,*new)

    def advance(self,t):
        assert t==self.tick+1
        self.goal=GOALS[t-1]
        self.event(self.p.GOAL)
        if t==13 and changed(self.case) is not None: self.switch(changed(self.case))
        assert self.actor.state==self.check.obs and self.actor.tick==self.check.tick==self.tick
        fixed=TEACH[t-1] if t<=8 else None
        got=self.actor.decide(fixed)
        expected,forecast=self.check.decide(fixed)
        assert got==expected and self.actor.cert==self.check.cert
        u,kind,lo,hi=got
        self.cert+=int(self.actor.cert)
        fit_count,window_count,rank=self.actor.counts()
        fresh=int(self.actor.state is not None)
        self.no_pre+=1-fresh
        assert (kind==0)==(not fresh)
        self.record("d",t,self.goal,u,fresh,kind,lo,hi,fit_count,window_count,rank)
        body=static_check(self.world,self.params)
        pre_motor=motor_values(body)
        pre_root=root_values(body)
        assert self.last_state==full_state(self.world)
        if fresh: assert project(*pre_motor[:2])==self.actor.state
        pre_rig=rig_digest(self.world)
        assert pre_rig==self.rig
        self.tick=t
        cmd_tuple=(u/4096,t*DT)
        packet=self.p.packet(self.p.COMMAND,t,self.goal,u,self.actor.state)
        current={"case":self.case,"arm":self.arm,"tick":t,"target_q":u,"goal_q":self.goal,
                 "pre_motor":bits(pre_motor,3).hex(),"pre_root":bits(pre_root,6).hex(),
                 "committed_target_time":bits(cmd_tuple,2).hex(),"pre_rig":pre_rig.hex(),
                 "post_motor":None,"post_root":None,"returned_target_time":None,"post_rig":None,
                 "raw_unavailable":{k:"not yet returned" for k in
                                    ("post_motor","post_root","returned_target_time","post_rig")}}
        self.report["current"]=current
        self.record("c",packet,bits(pre_motor,3),bits(pre_root,6),bits(cmd_tuple,2),pre_rig)
        assert self.feed(packet) is None
        if t==9: self.u9=u
        if t==15:
            self.prefix15=bytes(self.check.wire);self.u15=u
        expected_physical=self.v.physical(pre_motor,u,*self.params)
        current["expected_theta_omega"]=[str(x) for x in expected_physical]
        self.world=self.step(self.world,u,t,self.trace)
        # Retain actual accessible IEEE raw fields even if a later gate fails.
        raw={}
        for key,fn,n in (("post_motor",lambda: motor_values(self.world.objects[0]),3),
                         ("post_root",lambda: root_values(self.world.objects[0]),6),
                         ("returned_target_time",lambda: motion_values(self.world.objects[0]),2),
                         ("post_rig",lambda: rig_digest(self.world),None)):
            try:
                val=fn()
                current[key]=(bits(val,n) if n is not None else val).hex()
                raw[key]=val
                del current["raw_unavailable"][key]
            except Exception as exc:
                current["raw_unavailable"][key]="returned field unavailable: "+type(exc).__name__
        assert not current["raw_unavailable"]
        body=static_check(self.world,self.params)
        assert body.motion[0].time==0. and body.motion[0].velocity is None
        assert body.motion[0].targets=={"hinge":u/4096} and raw["returned_target_time"]==cmd_tuple
        assert raw["post_rig"]==pre_rig==self.rig
        post_motor,post_root=raw["post_motor"],raw["post_root"]
        assert bits(post_root,6)==bits(pre_root,6)
        observed=project(*post_motor[:2])
        independent=tuple(self.v.quant(v) for v in post_motor[:2])
        theta,omega=map(exact,post_motor[:2])
        ok=(observed==independent and all(abs(x-y)<=TOL for x,y in zip((theta,omega),expected_physical))
            and abs(theta)<=F(t*(t+1),512)+TOL and abs(omega)<=F(t,8)+TOL)
        withheld=self.case>=8 and t in (13,14)
        receipt=self.p.packet(self.p.MISSING if withheld else self.p.RECEIPT,t,self.goal,u,
                              None if withheld else observed)
        self.record("r",receipt,bits(post_motor,3),bits(post_root,6),
                    bits(raw["returned_target_time"],2),raw["post_rig"],*independent,int(ok),
                    int(ok and not withheld))
        assert ok,"independent actual pose/projection mismatch; receipt withheld"
        update=self.feed(receipt,"missing" if withheld else "fresh")
        assert update is not None
        self.record("u",*update)
        self.updates+=int(bool(update[4]))
        if self.case>=8 and t in (13,14,15):
            assert update[3]==(0 if t<15 else 1) and update[4]==0
            if t>=14: assert u==0 and kind==0
        self.last_state=full_state(self.world)
        self.actual.append((bits(post_motor,3),bits(post_root,6),pre_rig,u))
        goal=F(self.goal,4096)
        if t>=9:
            loss=abs(theta-goal);self.loss+=loss
            if t>=13: self.post_loss+=loss
            self.velocity_loss+=abs(omega/32-(goal-F(GOALS[t-2],4096)))
        self.travel+=abs(theta-exact(pre_motor[0]))
        self.speed=max(self.speed,abs(omega))
        if kind in (1,2):
            l,h=forecast
            inside=l<=theta<=h
            self.forecast[2*(kind-1)+int(not inside)]+=1
        elif kind==3: self.drift+=1
        else: self.unknown+=1
        if kind in (1,2) and F(lo,4096)<=theta<=F(hi,4096):
            self.forecast[4]+=1 # outward storage containment separately from exact
        if t==8:
            assert self.v.rank_snr(self.check.rows)[:2]==(1,1),"paid prefix rank/SNR gate failed"
            self.prefix8=bytes(self.check.wire)
            self.preclear=self.last_state
            if self.arm==1:
                before=self.last_state
                self.event(self.p.CLEAR)
                assert self.actor.n==0 and self.actor.g==(0,)*5 and self.last_state==full_state(self.world)==before
        if t==12: self.prefix12=bytes(self.check.wire)

    def run(self):
        self.record("b")
        self.mount()
        for t in range(1,25): self.advance(t)
        self.event(self.p.END)
        assert self.actor.ended and self.actor.tick==self.check.tick==24
        prefix=self.v.rank_snr([r for r in self.check.rows if r[3]<=8])
        post=self.v.rank_snr([r for r in self.check.rows if r[3]>=13])
        assert prefix[:2]==(1,1),"paid common prefix rank/SNR gate failed"
        n,w,r=self.actor.counts();mass,ess=self.actor.weight_summary()
        theta,omega=map(exact,motor_values(self.world.objects[0])[:2])
        # Short keys and arrays preserve exact loss, all metrics and row cap.
        row={"c":self.case,"a":self.arm,"t":24,"m":1,
             "L":xyz(self.loss),"Lp":xyz(self.post_loss),"V":xyz(self.velocity_loss),
             "travel":xyz(self.travel),"speed":xyz(self.speed),"root":0,
             "terminal":[xyz(theta),xyz(omega),xyz(abs(theta-F(GOALS[-1],4096)))],
             "status":self.check.status,"noPre":self.no_pre,"updates":self.updates,
             "fit":[n,w,r],"weight":[float(mass),float(ess)],
             "mem":self.actor.max_bytes,"drops":self.actor.drops,"pairs":self.actor.max_intersections,
             "rankPre":prefix,"rankPost":post,"pred":self.forecast+[self.drift,self.unknown,self.cert],
             "u9":self.u9,"wall":round(time.monotonic()-self.start,6)}
        assert len(canonical(row))<=768,"row cap"
        return row

def summarize(report,sessions,trace):
    rows=report["rows"]
    assert len(rows)==len(sessions)==60
    teach=0;paired=0;clear_diffs=[];controls=[]
    for case in range(10):
        c=sessions[case,0]
        for arm in range(1,6):
            other=sessions[case,arm]
            assert c.prefix8==other.prefix8 and c.actual[:8]==other.actual[:8]
            teach+=1
        e=sessions[case,1]
        assert c.preclear==e.preclear
        if c.u9!=e.u9: clear_diffs.append(case)
    for case in range(4):
        for arm in range(6):
            a,b=sessions[case,arm],sessions[case+4,arm]
            assert a.prefix12==b.prefix12 and a.actual[:12]==b.actual[:12]
            paired+=1
    for arm in range(6):
        a,b=sessions[8,arm],sessions[9,arm]
        assert a.prefix15==b.prefix15 and a.actual[:12]==b.actual[:12] and a.u15==b.u15==0
        assert a.check.status[:2]==b.check.status[:2]==[2,1]
        w1=bytes(a.check.wire);w2=bytes(b.check.wire)
        first=next((i for i in range(0,len(w1),14) if w1[i:i+14]!=w2[i:i+14]),None)
        assert first is None or first>=len(a.prefix15)
        if first is not None:
            p,q=a.p.WIRE.unpack_from(w1,first),a.p.WIRE.unpack_from(w2,first)
            assert p[0]==q[0]==a.p.RECEIPT and p[1]>=15 and p[:5]==q[:5]
        controls.append({"a":arm,"bytesThroughCommand15":len(a.prefix15),"firstDifferentByte":first,
                         "firstDifferentTick":None if first is None else p[1]})
    def totals(key,cases):
        return [sum((F(rows[c*6+a][key]) for c in cases),F(0)) for a in range(6)]
    all_loss=totals("L",range(8))
    changed_loss=totals("Lp",range(4,8))
    c,e,r,n,d,s=all_loss
    harm_stable=[F(rows[i*6]["L"])-F(rows[i*6+1]["L"]) for i in range(4)]
    harm_change=[F(rows[i*6]["Lp"])-F(rows[i*6+2]["Lp"]) for i in range(4,8)]
    adequate=sum(rows[i*6]["rankPost"][:2]==(1,1) for i in range(4,8))
    gates={"fivePercentVsClear":e>0 and 20*c<=19*e,
           "fivePercentVsNominal":n>0 and 20*c<=19*n,
           "notWorseRecent":c<=r,"notWorseIncremental":c<=d,
           "changedBetterClear":changed_loss[0]<changed_loss[1],
           "changedNotWorseRecent":changed_loss[0]<=changed_loss[2],
           "stableHarm":all(x<=F(1,128) for x in harm_stable),
           "changedHarm":all(x<=F(1,128) for x in harm_change),
           "postChangeAdequate":adequate>=3,"exactCutDivergence":any(i<8 for i in clear_diffs)}
    report["audit"]={"teachPairChecks":teach,"stableChangePrefixChecks":paired,"blackoutControls":controls,
                     "clearDivergenceCases":clear_diffs,"postAdequateCount":adequate,
                     "efficacyTotalL":list(map(xyz,all_loss)),"changedPostL":list(map(xyz,changed_loss)),
                     "stableHarm":list(map(xyz,harm_stable)),"changedHarm":list(map(xyz,harm_change)),
                     "gates":gates,"CminusStrong":xyz(c-s),
                     "decision":"NO_ADOPTION" if not all(gates.values()) else
                       "MEMORY_BENEFIT_ONLY_NO_ALGORITHM_ADOPTION" if s<=c else
                       "BOUNDED_PANEL_POSITIVE_PENDING_INDEPENDENT_AUDIT",
                     "noFormalAdoption":True}
    assert trace.n==COUNTS and trace.size==TRACE_CAP and not trace.pending
    assert trace.n["c"]==trace.entered==trace.returned==trace.valid==1440
    assert (trace.delivered,trace.missing)==(1416,24)
    assert sum(r["noPre"] for r in rows)==24 and sum(r["status"][0] for r in rows)==24
    assert sum(r["status"][1] for r in rows)==12

def research(report,trace,policy,verify,scene,step):
    sessions={}
    for case in range(10):
        for arm in range(6):
            report["stage"]="actual_step"
            session=Session(case,arm,trace,policy,verify,scene,step,report)
            row=session.run()
            report["rows"].append(row)
            sessions[case,arm]=session
    report["stage"]="independent_case_audit"
    summarize(report,sessions,trace)
    report["stage"]="complete"

def main():
    assert len(sys.argv)==3 and os.environ.get("VAC01_BOUNDED_CHILD")=="1"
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
        assert [FORMATS[k].size for k in COUNTS]==[3,17,18,13,137,143,101]
        report["verified_inputs"]=verify_inputs()
        report["environment_sha256"]=verify_environment()
        assert os.environ.get("CUDA_VISIBLE_DEVICES")==""
        report["stage"]="guard_import"
        policy,verify,scene,step=setup(report)
        assert policy.WIRE.size==14 and policy.MODES==MODES
        research(report,trace,policy,verify,scene,step)
        report["status"]="COMPLETE_VAC01_ENGINEERING_RECORD"
        rc=0
    except BaseException as exc:
        report["error"]={"type":type(exc).__name__,"detail":str(exc)[:512]}
    finally:
        report["trace"]=trace.counts()
        rows=report["rows"]
        header={key:value for key,value in report.items() if key!="rows"}
        doc=canonical(report)+b"\n"
        if (len(rows)>60 or any(len(canonical(row))>768 for row in rows)
            or len(canonical(header))+len(rows)+2>16384 or len(doc)>RESULT_CAP):
            rc=1
            doc=canonical({"status":"INVALID_INCOMPLETE","stage":report["stage"],
                           "error":"result cap","trace":report["trace"],"current":report.get("current")})+b"\n"
        write_all(fds[1],doc)
        for fd in fds: os.fsync(fd)
    return rc

if __name__=="__main__":
    raise SystemExit(main())

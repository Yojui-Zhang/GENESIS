"""JCO01 one actual hidden serial joint experiment, evaluator-only scene."""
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
TRACE_CAP=233280
RESULT_CAP=65536
MODES=("C","AB","AC","BC","N")
NAMES=("A","B","C")
B=struct.Struct(">cBB")
E=struct.Struct(">cBB24s")
D=struct.Struct(">cBBHBIBBBB")
C=struct.Struct(">cBB24s48s72s24s41s32s")
R=struct.Struct(">cBB24s48s72s24s41s32shhhBB")
KEY=struct.Struct(">B5d")
FORMATS={"b":B,"e":E,"d":D,"c":C,"r":R}
COUNTS={"b":90,"e":270,"d":180,"c":450,"r":450}


class Trace:
    def __init__(self,fd):
        self.fd=fd;self.size=self.entered=self.returned=self.valid=self.delivered=0
        self.wire_written=self.wire_consumed=0
        self.n=dict.fromkeys(COUNTS,0);self.pending=False

    def record(self,tag,case,arm,*args):
        raw=FORMATS[tag].pack(tag.encode("ascii"),case,arm,*args)
        assert self.n[tag]<COUNTS[tag] and self.size+len(raw)<=TRACE_CAP
        if tag=="r":assert self.pending
        else:assert not self.pending
        write_all(self.fd,raw)
        self.size+=len(raw);self.n[tag]+=1
        if tag in ("e","c","r"):self.wire_written+=1
        if tag=="c":self.pending=True
        if tag=="r":
            self.pending=False;self.valid+=int(args[-2])

    def summary(self):
        return {"commands_committed":self.n["c"],"solver_entered":self.entered,
                "solver_returned":self.returned,"valid_projections":self.valid,
                "receipts_delivered":self.delivered,"wire_written":self.wire_written,
                "wire_consumed":self.wire_consumed,"record_counts":self.n,
                "fully_written_record_bytes":self.size,"pending_command":self.pending}


def bits(vals,n):
    return struct.pack(">"+str(n)+"d",*vals)


def obj(world):
    assert len(world.objects)==1
    return world.objects[0]


def root(world):
    o=obj(world)
    return tuple(o.position)+tuple(o.velocity)


def motors(world):
    return tuple(x for n in NAMES for x in (obj(world).motors[n].angle,obj(world).motors[n].speed,obj(world).motors[n].target))


def marker(world,geometry):
    surfaces=geometry.surfaces(obj(world),world.definitions["rig"])
    assert len(surfaces)==1 and surfaces[0].collision
    p=tuple(float(v) for v in surfaces[0].center)
    assert len(p)==3 and all(math.isfinite(v) for v in p)
    return p


def key_bytes(world):
    o=obj(world)
    assert len(o.motion)==1
    k=o.motion[0]
    assert set(k.targets)==set(NAMES) and k.velocity is None
    return KEY.pack(7,k.time,o.motion_start,*(k.targets[n] for n in NAMES))


def intended_key(t,command):
    return KEY.pack(7,0.,t*DT,*(u/4096 for u in command))


def rig_digest(world):
    data=world.model_dump(mode="json")
    body=[{k:v for k,v in o.items() if k not in {"position","velocity","motors","motion","motion_start"}}
          for o in data["objects"]]
    kept={k:data[k] for k in ("version","dt","definitions","environment","lights","camera")}
    kept["body_static"]=body
    return hashlib.sha256(canonical(kept)).digest()


def static_check(world,graph):
    assert world.version==2 and world.dt==DT and not world.environment.ground_enabled
    assert tuple(world.environment.gravity)==(0.,)*3 and not world.lights
    assert set(world.definitions)=={"rig"}
    o=obj(world)
    assert o.id=="body" and o.kind=="rig" and o.dynamic and o.mass==1.
    assert o.friction==o.restitution==0. and o.agent is None and not o.motion_loop
    assert tuple(o.rotation)==tuple(o.angular_velocity)==(0.,)*3 and tuple(o.scale)==(1.,)*3
    assert root(world)==(0.,)*6 and all(v==0. for v in o.emotion.model_dump().values())
    assert set(o.motors)==set(NAMES) and all(o.motors[n].target==0. for n in NAMES)
    d=world.definitions["rig"]
    assert len(d.joints)==3 and len(d.parts)==1 and not d.emotion_motors
    y,order=graph
    assert [j.id for j in d.joints]==[NAMES[i] for i in order]
    for pos,j in enumerate(d.joints):
        idx=order[pos]
        assert j.parent==(None if pos==0 else NAMES[order[pos-1]])
        assert tuple(j.offset)==(0.,)*3
        assert tuple(j.axis)==((0.,1.,0.) if idx==y else (1.,0.,0.))
        assert j.inertia==1/1024 and j.stiffness==1. and j.damping==1/32 and j.torque_limit==4.
        assert tuple(j.limits)==(-1.5,1.5)
    p=d.parts[0]
    assert p.id=="marker" and p.joint==NAMES[order[-1]] and p.primitive=="box"
    assert p.mass==1. and p.collision and tuple(p.offset)==(0.,0.,.25)
    assert tuple(p.half)==(1/64,)*3 and tuple(p.rotation)==(0.,)*3
    return o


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
    from genesis_lite.world.geometry import ReferenceGeometry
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

    def scene(graph):
        y,order=graph
        joints=[Joint(id=NAMES[j],parent=None if i==0 else NAMES[order[i-1]],offset=(0.,)*3,
                      axis=(0.,1.,0.) if j==y else (1.,0.,0.),limits=(-1.5,1.5),
                      inertia=1/1024,stiffness=1.,damping=1/32,torque_limit=4.)
                for i,j in enumerate(order)]
        definition=Definition(joints=joints,parts=[Part(id="marker",joint=NAMES[order[-1]],
                         primitive="box",offset=(0.,0.,.25),half=(1/64,)*3,mass=1.,collision=True)])
        o=Object(id="body",kind="rig",position=(0.,)*3,rotation=(0.,)*3,scale=(1.,)*3,
                 velocity=(0.,)*3,angular_velocity=(0.,)*3,mass=1.,dynamic=True,
                 restitution=0.,friction=0.,motors={n:Motor(angle=0.,speed=0.,target=0.) for n in NAMES},
                 motion=[])
        return World(definitions={"rig":definition},objects=[o],lights=[],dt=DT,
                     environment=Environment(ground_enabled=False,gravity=(0.,)*3))

    geometry=ReferenceGeometry()
    backend=ReferencePhysics(geometry)
    def step(world,t,command,trace,expected_key):
        o=obj(world);o.motion_start=t*DT
        o.motion=[Keyframe(time=0.,targets={n:u/4096 for n,u in zip(NAMES,command)},velocity=None)]
        assert key_bytes(world)==expected_key
        assert max(0.,t*DT-o.motion_start)==0.
        trace.entered+=1
        returned=backend.step(world,t*DT)
        trace.returned+=1
        return returned

    return policy,verify,scene,step,geometry


def project(marker_values):
    q=tuple(round(v*4096) for v in marker_values)
    assert len(q)==3 and all(-32768<=v<=32767 for v in q)
    return q


def exact(x):
    return F.from_float(x)


def max_error(a,b):
    assert len(a)==len(b)
    return max(abs(exact(x)-y) for x,y in zip(a,b))


class Session:
    def __init__(self,case,arm,trace,policy,verify,scene,step,geometry,ref,report):
        self.case,self.arm=case,arm;self.p,self.v=policy,verify
        self.trace,self.report=trace,report
        self.graph=verify.GRAPHS[case]
        self.scene,self.step,self.geo=scene,step,geometry
        self.actor=policy.Actor(MODES[arm])
        self.check=verify.Replay(ref)
        self.world=None;self.rig=None;self.last=None
        self.tick=0;self.goal=(0,0,0);self.obs=None
        self.prequery=None;self.teach_prefix=None;self.final_prefix=None
        self.query_mask=None;self.final_mask=None;self.certainty=None
        self.rows=[]

    def record(self,tag,*fields):
        self.trace.record(tag,self.case,self.arm,*fields)

    def check_replay(self):
        assert self.actor.tick==self.check.tick and self.actor.goal==self.check.goal
        assert self.actor.marker==self.check.marker and self.actor.query_mask==self.check.query_mask

    def feed(self,raw):
        self.actor.consume(raw)
        self.trace.wire_consumed+=1
        self.check.feed(raw)
        self.check_replay()

    def event(self,kind):
        packet=self.p.packet(kind,self.tick,(0,0,0),self.obs,self.goal)
        self.record("e",packet);self.feed(packet)

    def full(self):
        return bits(root(self.world),6),bits(motors(self.world),9),bits(marker(self.world,self.geo),3)

    def mount(self):
        self.world=self.scene(self.graph)
        o=static_check(self.world,self.graph)
        assert not o.motion and o.motion_start==0. and motors(self.world)==(0.,)*9
        p=marker(self.world,self.geo)
        assert max_error(p,tuple(map(exact,self.v.marker_oracle(self.graph,motors(self.world)))))<=TOL
        self.obs=project(p)
        assert self.obs==self.v.quant(p)==(0,0,1024)
        self.rig=rig_digest(self.world);self.last=self.full()
        self.event(self.p.MOUNT)

    def advance(self,t,command):
        assert t==self.tick+1 and len(command)==3
        static_check(self.world,self.graph)
        pre_r=root(self.world);pre_h=motors(self.world);pre_p=marker(self.world,self.geo)
        pre_rig=rig_digest(self.world)
        assert self.last==self.full() and pre_rig==self.rig
        assert self.obs==project(pre_p)==self.v.quant(pre_p)
        key=intended_key(t,command)
        self.tick=t
        packet=self.p.packet(self.p.COMMAND,t,command,self.obs,self.goal)
        current={"case":self.case,"arm":self.arm,"tick":t,"command_q":command,
                 "pre_root":bits(pre_r,6).hex(),"pre_motors":bits(pre_h,9).hex(),
                 "pre_marker":bits(pre_p,3).hex(),"intended_key":key.hex(),"pre_rig":pre_rig.hex(),
                 "post_root":None,"post_motors":None,"post_marker":None,"returned_key":None,"post_rig":None,
                 "raw_unavailable":{name:"not yet returned" for name in
                                    ("post_root","post_motors","post_marker","returned_key","post_rig")}}
        self.report["current"]=current
        self.record("c",packet,bits(pre_r,6),bits(pre_h,9),bits(pre_p,3),key,pre_rig)
        self.feed(packet)
        if t==5:self.final_prefix=bytes(self.check.wire)
        self.world=self.step(self.world,t,command,self.trace,key)
        raw={}
        for name,fn,n in (("post_root",lambda: root(self.world),6),
                          ("post_motors",lambda: motors(self.world),9),
                          ("post_marker",lambda: marker(self.world,self.geo),3),
                          ("returned_key",lambda: key_bytes(self.world),None),
                          ("post_rig",lambda: rig_digest(self.world),None)):
            try:
                value=fn();raw[name]=value
                current[name]=(bits(value,n) if n is not None else value).hex()
                del current["raw_unavailable"][name]
            except Exception as exc:
                current["raw_unavailable"][name]="returned field unavailable: "+type(exc).__name__
        assert not current["raw_unavailable"]
        static_check(self.world,self.graph)
        assert raw["post_rig"]==pre_rig==self.rig and raw["returned_key"]==key
        post_r,post_h,post_p=raw["post_root"],raw["post_motors"],raw["post_marker"]
        expected_h=tuple(v for j,u in enumerate(command) for v in self.v.physical_motor(pre_h[3*j:3*j+3],u))
        expected_p=tuple(map(exact,self.v.marker_oracle(self.graph,post_h)))
        motor_error=max_error(post_h,expected_h);marker_error=max_error(post_p,expected_p)
        current["motor_max_error"]=str(motor_error);current["marker_max_error"]=str(marker_error)
        observed=project(post_p);independent=self.v.quant(post_p)
        ok=(observed==independent and motor_error<=TOL and marker_error<=TOL and post_r==pre_r)
        receipt=self.p.packet(self.p.RECEIPT,t,command,observed,self.goal)
        fields=(receipt,bits(post_r,6),bits(post_h,9),bits(post_p,3),raw["returned_key"],raw["post_rig"],*independent)
        current["actor_delivery"]="not delivered"
        if not ok:
            self.record("r",*fields,0,0)
            raise AssertionError("physical/projection disagreement")
        try:
            self.actor.consume(receipt)
        except BaseException:
            self.record("r",*fields,1,0)
            raise
        self.trace.wire_consumed+=1;self.trace.delivered+=1
        current["actor_delivery"]="actor consume returned"
        self.record("r",*fields,1,1)
        self.check.feed(receipt);self.check_replay()
        self.last=self.full();self.obs=observed
        self.rows.append({"root_pre":pre_r,"motor_pre":pre_h,"marker_pre":pre_p,
                          "root_post":post_r,"motor_post":post_h,"marker_post":post_p,
                          "command":command,"obs":observed,"motor_error":motor_error,"marker_error":marker_error})
        if t==3:self.teach_prefix=bytes(self.check.wire)

    def run(self,ref):
        self.record("b");self.mount()
        for t in range(1,4):
            self.advance(t,self.p.targets(1<<(t-1),1024))
        assert len(self.check.support)==6
        assert self.actor.measured_y()==self.graph[0] # assessor-only after legal teaching
        self.goal=self.p.TARGET
        self.event(self.p.GOAL)
        self.prequery=bytes(self.check.wire)
        assert self.check.tick==3
        self.query_mask=self.actor.choose_query()
        strong=self.check.best_query()
        if self.arm==0:assert self.query_mask==strong
        else:assert self.query_mask==self.p.FIXED[MODES[self.arm]]
        qscore=self.check.query_scores(self.query_mask)
        self.record("d",4,self.query_mask,self.check.support_mask(),*qscore,0)
        self.advance(4,self.p.targets(self.query_mask,2048))
        self.final_mask,self.certainty=self.actor.choose_final()
        selected,score,certainty=self.check.final()
        assert self.final_mask==selected and self.certainty==certainty
        self.record("d",5,self.final_mask,self.check.support_mask(),*score,certainty)
        self.advance(5,self.p.targets(self.final_mask,3072))
        self.event(self.p.END)
        assert self.actor.ended and self.actor.tick==self.check.tick==5
        assert len(self.check.wire)==13*24
        target=self.v.ideal_goal()
        actual=self.rows[-1]["marker_post"]
        diff=tuple(abs(exact(x)-exact(y)) for x,y in zip(actual,target))
        linf=max(diff)
        success=int(linf<=F(2,4096))
        assert success==ref.success[self.case,self.final_mask],"actual terminal/analytic reachability mismatch"
        if self.certainty==1:assert success==1
        if self.certainty==2:assert success==0
        movement=[sum((abs(exact(r["motor_post"][3*j])-exact(r["motor_pre"][3*j])) for r in self.rows),F(0))
                  for j in range(3)]
        commands=[sum((abs(self.rows[t]["command"][j]-(self.rows[t-1]["command"][j] if t else 0))
                       for t in range(5))) for j in range(3)]
        row={"c":self.case,"a":self.arm,"t":5,"m":1,"query":self.query_mask,"final":self.final_mask,
             "cert":self.certainty,"success":success,"marker_q":self.obs,
             "linf":float(linf),"distance":math.sqrt(sum(float(x*x) for x in diff)),
             "move":[str(x) for x in movement],"cmd_move_q":commands,
             "maxspeed":max(abs(r["motor_post"][j]) for r in self.rows for j in (1,4,7)),
             "root":0,"motorerr":float(max(r["motor_error"] for r in self.rows)),
             "markererr":float(max(r["marker_error"] for r in self.rows)),
             "mem":self.actor.peak_bytes,"support":len(self.check.support)}
        assert len(canonical(row))<=512,"row cap"
        return row


def research(report,trace,policy,verify,scene,step,geometry):
    # Pure public analytic graph reference, built once; no true world or solver calls.
    ref=verify.PublicReference()
    sessions={}
    for case in range(18):
        for arm in range(5):
            report["stage"]="actual_step"
            s=Session(case,arm,trace,policy,verify,scene,step,geometry,ref,report)
            row=s.run(ref)
            report["rows"].append(row);sessions[case,arm]=s
    report["stage"]="independent_case_audit"
    common=0
    for case in range(18):
        for arm in range(1,5):
            a,b=sessions[case,0],sessions[case,arm]
            assert a.teach_prefix==b.teach_prefix and a.prequery==b.prequery and a.rows[:3]==b.rows[:3]
            common+=1
    same=[]
    for y in range(3):
        xs=tuple(i for i in range(3) if i!=y)
        for arm in range(4):
            mask=(1<<xs[0])|(1<<y) if arm==0 else policy.FIXED[MODES[arm]]
            if not mask&(1<<y):continue
            xa=next(i for i in xs if mask&(1<<i))
            xb=next(i for i in xs if i!=xa)
            c1=verify.GRAPHS.index((y,(y,xa,xb)))
            c2=verify.GRAPHS.index((y,(xb,y,xa)))
            a,b=sessions[c1,arm],sessions[c2,arm]
            assert a.final_prefix==b.final_prefix and a.final_mask==b.final_mask==((1<<xb)|(1<<y))
            assert a.certainty==b.certainty==0
            ra,rb=report["rows"][c1*5+arm],report["rows"][c2*5+arm]
            assert ra["success"]==0 and rb["success"]==1 and a.rows[-1]["obs"]!=b.rows[-1]["obs"]
            same.append({"a":arm,"cases":[c1,c2],"bytes":len(a.final_prefix),"success":[0,1]})
    assert len(same)==9 and common==72
    rows=report["rows"]
    counts=[sum(r["success"] for r in rows if r["a"]==a) for a in range(5)]
    unreachable=[i for i in range(18) if ref.best[i]==0]
    assert len(unreachable)==6
    impossible_success=sum(r["success"] for r in rows if r["c"] in unreachable)
    summary=[]
    for arm in range(5):
        rs=[r for r in rows if r["a"]==arm]
        summary.append({"a":arm,"success":counts[arm],"known_success":sum(r["cert"]==1 for r in rs),
                        "unknown":sum(r["cert"]==0 for r in rs),"known_failure":sum(r["cert"]==2 for r in rs),
                        "paid":sum(r["t"] for r in rs),"dist":sum(r["distance"] for r in rs),
                        "linf_sum":sum(r["linf"] for r in rs),
                        "move":[str(sum((F(r["move"][j]) for r in rs),F(0))) for j in range(3)],
                        "cmd_move_q":[sum(r["cmd_move_q"][j] for r in rs) for j in range(3)]})
    gates={"expected_actual_panel":counts==[12,11,11,11,9],
           "adaptive_strict_better":all(counts[0]>x for x in counts[1:]),
           "unreachable_none":impossible_success==0,
           "same_history_negative_all":len(same)==9}
    report["audit"]={"teaching_common":common,"same_history_controls":same,"unreachable_cases":unreachable,
                     "counts_by_arm":counts,"summary":summary,"gates":gates,
                     "uniform_fixed_exact_success_numerator":sum(counts[1:4]),"uniform_fixed_denominator":3,
                     "decision":"NARROW_ACTUAL_CAUSAL_COMPOSITION_ONLY_NO_ALGORITHM_ADOPTION_PENDING_AUDIT"
                                if all(gates.values()) else "NO_ADOPTION"}
    assert trace.n==COUNTS and trace.size==TRACE_CAP and not trace.pending
    assert trace.n["c"]==trace.entered==trace.returned==trace.valid==trace.delivered==450
    assert trace.wire_written==trace.wire_consumed==1170
    report["stage"]="complete"


def main():
    assert len(sys.argv)==3 and os.environ.get("JCO01_BOUNDED_CHILD")=="1"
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
        assert [FORMATS[k].size for k in COUNTS]==[3,27,14,244,252] and KEY.size==41
        report["verified_inputs"]=verify_inputs()
        report["environment_sha256"]=verify_environment()
        assert os.environ.get("CUDA_VISIBLE_DEVICES")==""
        report["stage"]="guard_import"
        policy,verify,scene,step,geometry=setup(report)
        assert policy.WIRE.size==24 and verify.W.size==24
        research(report,trace,policy,verify,scene,step,geometry)
        report["status"]="COMPLETE_JCO01_ENGINEERING_RECORD"
        rc=0
    except BaseException as exc:
        report["error"]={"type":type(exc).__name__,"detail":str(exc)[:512]}
    finally:
        report["trace"]=trace.summary()
        rows=report["rows"]
        header={k:v for k,v in report.items() if k!="rows"}
        doc=canonical(report)+b"\n"
        if (len(rows)>90 or any(len(canonical(r))>512 for r in rows)
            or len(canonical(header))+len(rows)+2>16384 or len(doc)>RESULT_CAP):
            rc=1
            doc=canonical({"status":"INVALID_INCOMPLETE","stage":report["stage"],
                           "error":"result cap","trace":report["trace"],"current":report.get("current")})+b"\n"
        write_all(fds[1],doc)
        for fd in fds:os.fsync(fd)
    return rc

if __name__=="__main__":
    raise SystemExit(main())

"""VSI01 sole prospective virtual-servo experiment, assessor-only truth."""
import hashlib
import math
import os
from pathlib import Path
import stat
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from integrity import (ROOT,HERE,REFERENCE,BASE,PRE,SOURCE_KEYS,VENV_SITE,BASE_SITE,
                       canonical,verify_inputs,verify_environment,write_all)

DT=1/32
TOL=1e-10
TRACE_CAP=56748
RESULT_CAP=65536
B_REC=struct.Struct(">cBB")
E_REC=struct.Struct(">cBB14s")
D_REC=struct.Struct(">cBBBBBBh")
F_REC=struct.Struct(">cBBBB")
C_REC=struct.Struct(">cBB14s24s48s16s32s")
R_REC=struct.Struct(">cBB14s24s48s16s32shhB")
RIGS=((4.,2.,0.),(8.,2.,0.),(2.,1.5,0.),(2.,2.,0.),(6.,3.,0.),(6.,3.,.5))
MODES=("C","L","H","N")


class Trace:
    def __init__(self,fd):
        self.fd=fd
        self.size=self.steps=self.entered=self.returned=self.valid=self.delivered=0
        self.b=self.e=self.d=self.f=0
        self.pending=False

    def record(self,raw):
        assert self.size+len(raw)<=TRACE_CAP
        write_all(self.fd,raw)
        self.size+=len(raw)

    def begin(self,case,arm):
        assert not self.pending and self.b<48
        self.record(B_REC.pack(b"b",case,arm))
        self.b+=1

    def event(self,case,arm,packet):
        assert not self.pending and self.e<336
        self.record(E_REC.pack(b"e",case,arm,packet))
        self.e+=1

    def decision(self,case,arm,values):
        assert not self.pending and self.d<48
        self.record(D_REC.pack(b"d",case,arm,*values))
        self.d+=1

    def forecast(self,case,arm,mask,full):
        assert not self.pending and self.f<48
        self.record(F_REC.pack(b"f",case,arm,mask,full))
        self.f+=1

    def command(self,case,arm,packet,motor,root,command,rig):
        assert not self.pending and self.steps<180
        self.record(C_REC.pack(b"c",case,arm,packet,motor,root,command,rig))
        self.steps+=1
        self.pending=True

    def response(self,case,arm,packet,motor,root,command,rig,expected,ok):
        assert self.pending
        self.record(R_REC.pack(b"r",case,arm,packet,motor,root,command,rig,*expected,int(ok)))
        self.pending=False
        self.valid+=int(ok)

    def counts(self):
        return {"commands_committed":self.steps,"solver_entered":self.entered,
                "solver_returned":self.returned,"valid_projections":self.valid,
                "receipts_delivered":self.delivered,"begins":self.b,"events":self.e,
                "decision_precommits":self.d,"forecast_precommits":self.f,
                "fully_written_record_bytes":self.size,"pending_command":self.pending}


def project(theta,omega):
    assert math.isfinite(theta) and math.isfinite(omega)
    t,w=round(theta*512),round(omega*16)
    assert -32768<=t<=32767 and -32768<=w<=32767
    assert abs(theta-t/512)<=TOL and abs(omega-w/16)<=TOL
    return (t,w)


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


def static_check(world,mode):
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
    k,t,d=RIGS[mode]
    assert j.id=="hinge" and j.parent is None and tuple(j.axis)==(0.,0.,1.) and tuple(j.offset)==(0.,)*3
    assert (j.stiffness,j.torque_limit,j.damping,j.inertia,tuple(j.limits))==(k,t,d,1/64,(-1.5,1.5))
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

    def scene(mode):
        k,t,d=RIGS[mode]
        definition=Definition(joints=[Joint(id="hinge",axis=(0.,0.,1.),offset=(0.,0.,0.),
                                           limits=(-1.5,1.5),inertia=1/64,stiffness=k,damping=d,torque_limit=t)],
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
        actual_u=u/512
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


class Session:
    def __init__(self,case,arm,trace,policy,verify,scene,step,report):
        self.case,self.arm=case,arm
        self.mode=case%6
        self.sign=1 if case<6 else -1
        self.trace,self.p,self.verify,self.scene,self.step=trace,policy,verify,scene,step
        self.report=report
        self.actor=policy.Actor(MODES[arm],self.sign)
        # Separate assessor model support derived only from delivered observations.
        self.support=tuple(range(6))
        self.phase=-1
        self.tick=0
        self.wire=bytearray()
        self.mounts=0
        self.rig=None
        self.abs_delta_theta=0.
        self.max_abs_speed=0.
        self.root_disp=0.
        self.speeds=[]

    def event(self,kind,u,state,known=1):
        packet=self.p.packet(kind,self.tick,self.sign,self.phase,u,state,known)
        self.trace.event(self.case,self.arm,packet)
        self.wire.extend(packet)
        self.actor.consume(packet)

    def reset(self,phase):
        assert phase==self.phase+1 and phase in (0,1,2)
        self.phase=phase
        self.world=self.scene(self.mode)
        body=static_check(self.world,self.mode)
        assert motor_values(body)==(0.,0.,0.) and not body.motion and body.motion_start==0.
        rig=rig_digest(self.world)
        if self.rig is None:
            self.rig=rig
        else:
            assert self.rig==rig
        self.mounts+=1
        self.event(self.p.RESET,0,(0,0))

    def advance(self,u):
        body=static_check(self.world,self.mode)
        pre_motor=motor_values(body)
        pre_root=root_values(body)
        state=project(*pre_motor[:2])
        pre_rig=rig_digest(self.world)
        assert pre_rig==self.rig and state==self.actor.state and self.tick==self.actor.tick
        self.tick+=1
        t=self.tick*DT
        cmd_tuple=(u/512,t)
        packet=self.p.packet(self.p.COMMAND,self.tick,self.sign,self.phase,u,state)
        current={"case":self.case,"arm":self.arm,"phase":self.phase,"tick":self.tick,"target512":u,
                 "pre_motor":bits(pre_motor,3).hex(),"pre_root":bits(pre_root,6).hex(),
                 "committed_target_time":bits(cmd_tuple,2).hex(),"pre_rig":pre_rig.hex(),
                 "post_motor":None,"post_root":None,"returned_target_time":None,"post_rig":None,
                 "raw_unavailable":{k:"not yet returned" for k in
                                    ("post_motor","post_root","returned_target_time","post_rig")}}
        self.report["current"]=current
        self.trace.command(self.case,self.arm,packet,bits(pre_motor,3),bits(pre_root,6),bits(cmd_tuple,2),pre_rig)
        self.wire.extend(packet)
        self.actor.consume(packet)
        expected=self.verify.step(self.mode,state,u)
        current["expected_theta512_omega16"]=list(expected)
        self.world=self.step(self.world,u,self.tick,self.trace)
        # Capture independent accessible raw fields prior to body/rig/static/projection gates.
        raw={}
        for key,fn,n in (("post_motor",lambda: motor_values(self.world.objects[0]),3),
                         ("post_root",lambda: root_values(self.world.objects[0]),6),
                         ("returned_target_time",lambda: motion_values(self.world.objects[0]),2),
                         ("post_rig",lambda: rig_digest(self.world),None)):
            try:
                values=fn()
                current[key]=(bits(values,n) if n is not None else values).hex()
                raw[key]=values
                del current["raw_unavailable"][key]
            except Exception as exc:
                current["raw_unavailable"][key]="returned field unavailable: "+type(exc).__name__
        assert not current["raw_unavailable"],"incomplete returned motor/world fields"
        body=static_check(self.world,self.mode)
        assert body.motion[0].time==0. and body.motion[0].velocity is None
        assert body.motion[0].targets=={"hinge":u/512} and raw["returned_target_time"]==cmd_tuple
        assert raw["post_rig"]==pre_rig==self.rig
        post_motor,post_root=raw["post_motor"],raw["post_root"]
        actual=project(*post_motor[:2])
        ok=actual==expected
        receipt=self.p.packet(self.p.RECEIPT,self.tick,self.sign,self.phase,u,actual)
        self.trace.response(self.case,self.arm,receipt,bits(post_motor,3),bits(post_root,6),
                            bits(raw["returned_target_time"],2),raw["post_rig"],expected,ok)
        assert ok,"independent actual servo receipt mismatch; withheld"
        self.wire.extend(receipt)
        self.actor.consume(receipt)
        self.trace.delivered+=1
        self.abs_delta_theta+=abs(post_motor[0]-pre_motor[0])
        self.max_abs_speed=max(self.max_abs_speed,abs(post_motor[1]))
        self.root_disp+=math.dist(pre_root[:3],post_root[:3])
        self.speeds.append(post_motor[1])
        if self.phase in (0,1):
            self.support=self.verify.compatible(self.support,state,u,actual)
            assert self.actor.support==self.support
        return actual

    def run(self):
        self.trace.begin(self.case,self.arm)
        self.reset(0)
        self.advance(self.sign*256)
        teach_mask=self.verify.mask(self.support)
        teach_wire=bytes(self.wire)
        self.reset(1)
        self.report["stage"]="query_precommit"
        got=self.actor.choose()
        low,high=self.verify.choices(self.support,self.sign)
        chosen=(128 if low>=high else 512) if self.arm==0 else (128,512,0)[self.arm-1]
        expected=(self.verify.mask(self.support),len(self.support),low,high,self.sign*chosen)
        assert got==expected
        self.trace.decision(self.case,self.arm,got)
        self.event(self.p.CHOICE,got[-1],(0,0))
        if chosen:
            self.report["stage"]="actual_step"
            self.advance(self.sign*chosen)
        self.reset(2)
        self.report["stage"]="forecast_precommit"
        support,full,pred=self.actor.predict()
        expected_pred=self.verify.predict(self.support,self.sign)
        assert support==self.verify.mask(self.support) and pred==expected_pred
        assert full==int(all(known for known,_ in expected_pred))
        self.trace.forecast(self.case,self.arm,support,full)
        self.event(self.p.FORECAST1,self.sign*192,pred[0][1],pred[0][0])
        self.event(self.p.FORECAST2,self.sign*448,pred[1][1],pred[1][0])
        precommit_wire=bytes(self.wire)
        locked=pred
        prior_support=self.support
        self.report["stage"]="actual_step"
        actual=[]
        for target in (192,448):
            actual.append(self.advance(target*self.sign))
            assert self.actor.predictions==locked and self.actor.support==self.support==prior_support
        self.event(self.p.END,0,self.actor.state)
        assert self.actor.ended and self.mounts==3 and self.tick==(4 if chosen else 3)
        scores=[]
        for (known,state),observed in zip(locked,actual):
            scores.append("UNKNOWN" if not known else "CORRECT" if state==observed else "WRONG")
        full_score="UNKNOWN" if not full else "CORRECT" if all(x=="CORRECT" for x in scores) else "WRONG"
        row={"case":self.case,"arm":self.arm,"sign":self.sign,"ticks":self.tick,"mounts":self.mounts,
             "teach_mask":teach_mask,"probe_u512":got[-1],"query_scores_num":[low,high],
             "query_scores_den":got[1],"support_after":support,"predicted":pred,"actual_heldout":actual,
             "endpoint_scores":scores,"full_score":full_score,"abs_delta_theta":self.abs_delta_theta,
             "max_abs_speed":self.max_abs_speed,"post_speeds":self.speeds,"root_displacement":self.root_disp,
             "rig_sha256":self.rig.hex()}
        assert len(canonical(row))<=1024
        return row,teach_wire,precommit_wire,bytes(self.wire)


def first_difference(policy,a,b):
    assert len(a)==len(b) and len(a)%policy.WIRE.size==0
    for off in range(0,len(a),policy.WIRE.size):
        x,y=a[off:off+policy.WIRE.size],b[off:off+policy.WIRE.size]
        if x!=y:
            return off,policy.WIRE.unpack(x),policy.WIRE.unpack(y)
    raise AssertionError("expected actual differing receipt absent")


def research(report,trace,policy,verify,scene,step):
    results={}
    for case in range(12):
        for arm in range(4):
            report["stage"]="actual_step"
            item=Session(case,arm,trace,policy,verify,scene,step,report).run()
            report["rows"].append(item[0])
            results[(case,arm)]=item
    report["stage"]="independent_case_audit"
    # Same hidden rig and genuine teaching, separate arms; all resets counted.
    for case in range(12):
        for arm in range(1,4):
            assert results[(case,0)][0]["rig_sha256"]==results[(case,arm)][0]["rig_sha256"]
            assert results[(case,0)][1]==results[(case,arm)][1]
    mirror_checks=0
    for case in range(6):
        for arm in range(4):
            a,b=results[(case,arm)][3],results[(case+6,arm)][3]
            assert len(a)==len(b)
            for off in range(0,len(a),policy.WIRE.size):
                kind,tick,cost,sign,phase,u,theta,omega,known=policy.WIRE.unpack_from(a,off)
                assert sign==1 and policy.WIRE.unpack_from(b,off)==(kind,tick,cost,-1,phase,-u,-theta,-omega,known)
            mirror_checks+=1
    controls=[]
    for off in (0,6):
        # Uninformative queried arm and the no-query reference; C damping pair
        # remains indistinguishable after any allowed paid query, all arms.
        for i,j,arms,first_step in ((0,1,(2,3),1),(2,3,(1,3),2),(4,5,(0,1,2,3),2)):
            for arm in arms:
                a,b=results[(i+off,arm)],results[(j+off,arm)]
                assert a[2]==b[2],"same-history pair forecasts or commitment differ"
                byte_off,p,q=first_difference(policy,a[3],b[3])
                tick=1+int(arm!=3)+first_step
                target=(192 if first_step==1 else 448)*(1 if off==0 else -1)
                assert p[:6]==q[:6]==(policy.RECEIPT,tick,tick,1 if off==0 else -1,policy.HELDOUT,target)
                assert p[-1]==q[-1]==1 and p[6:8]!=q[6:8]
                # Prediction for the indistinguishable endpoint is UNKNOWN.
                assert a[0]["predicted"][first_step-1]==b[0]["predicted"][first_step-1]==(0,(0,0))
                if i==4:
                    assert a[0]["predicted"][0][0]==b[0]["predicted"][0][0]==1
                    assert a[0]["full_score"]==b[0]["full_score"]=="UNKNOWN"
                controls.append({"cases":[i+off,j+off],"arm":arm,"identical_prefix_bytes":byte_off,
                                 "first_different_tick":tick,"first_heldout_step_difference":first_step})
    rows=report["rows"]
    assert len(rows)==48 and sum(r["mounts"] for r in rows)==144 and sum(r["ticks"] for r in rows)==180
    summary={}
    for sign in (1,-1):
        table=[]
        for arm in range(4):
            subset=[r for r in rows if r["arm"]==arm and r["sign"]==sign]
            f=[sum(r["full_score"]==tag for r in subset) for tag in ("CORRECT","WRONG","UNKNOWN")]
            e=[sum(s==tag for r in subset for s in r["endpoint_scores"]) for tag in ("CORRECT","WRONG","UNKNOWN")]
            table.append({"arm":arm,"full_correct_wrong_unknown":f,"endpoint_correct_wrong_unknown":e,
                          "ticks":sum(r["ticks"] for r in subset)})
        summary[str(sign)]=table
    # Preserve exact numerator/denominator even if a negative result is odd.
    random_expected={}
    for sign,table in summary.items():
        random_expected[sign]={
            "full_correct_wrong_unknown_num":[a+b for a,b in zip(table[1]["full_correct_wrong_unknown"],
                                                                  table[2]["full_correct_wrong_unknown"])],
            "endpoint_correct_wrong_unknown_num":[a+b for a,b in zip(table[1]["endpoint_correct_wrong_unknown"],
                                                                      table[2]["endpoint_correct_wrong_unknown"])],
            "ticks_num":table[1]["ticks"]+table[2]["ticks"],"denominator":2,
            "not_executed_random_arm":True}
    report["audit"]={"teaching_across_arms":36,"mirror_full_wire_checks":mirror_checks,
                     "same_history_controls":controls,"by_sign":summary,
                     "random_exact_uniform_expectation_by_sign":random_expected,
                     "policy":"NO_ADOPTION"}
    expected_full=((4,0,2),(2,0,4),(2,0,4),(0,0,6))
    expected_end=((10,0,2),(8,0,4),(6,0,6),(4,0,8))
    for table in summary.values():
        assert [tuple(r["full_correct_wrong_unknown"]) for r in table]==list(expected_full)
        assert [tuple(r["endpoint_correct_wrong_unknown"]) for r in table]==list(expected_end)
        assert [r["ticks"] for r in table]==[24,24,24,18]
    assert trace.steps==trace.entered==trace.returned==trace.valid==trace.delivered==180
    assert (trace.b,trace.e,trace.d,trace.f,trace.size)==(48,336,48,48,TRACE_CAP) and not trace.pending
    report["stage"]="complete"


def main():
    assert len(sys.argv)==3 and os.environ.get("VSI01_BOUNDED_CHILD")=="1"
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
        assert [B_REC.size,E_REC.size,D_REC.size,F_REC.size,C_REC.size,R_REC.size]==[3,17,9,5,137,142]
        report["verified_inputs"]=verify_inputs()
        report["environment_sha256"]=verify_environment()
        assert os.environ.get("CUDA_VISIBLE_DEVICES")==""
        report["stage"]="guard_import"
        policy,verify,scene,step=setup(report)
        assert policy.WIRE.size==14
        research(report,trace,policy,verify,scene,step)
        report["status"]="COMPLETE_VSI01_ENGINEERING_RECORD"
        rc=0
    except BaseException as exc:
        report["error"]={"type":type(exc).__name__,"detail":str(exc)[:512]}
    finally:
        report["trace"]=trace.counts()
        rows=report["rows"]
        header={key:value for key,value in report.items() if key!="rows"}
        doc=canonical(report)+b"\n"
        if (len(rows)>48 or any(len(canonical(row))>1024 for row in rows)
            or len(canonical(header))+len(rows)+2>8192 or len(doc)>RESULT_CAP):
            rc=1
            doc=canonical({"status":"INVALID_INCOMPLETE","stage":report["stage"],
                           "error":"result cap","trace":report["trace"],"current":report.get("current")})+b"\n"
        write_all(fds[1],doc)
        for fd in fds:
            os.fsync(fd)
    return rc

if __name__=="__main__":
    raise SystemExit(main())

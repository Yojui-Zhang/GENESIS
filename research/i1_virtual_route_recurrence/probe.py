"""VRD02 one-shot virtual feedback study. Evaluator-only schedule and traces."""
import hashlib
import math
import os
from pathlib import Path
import stat
import struct
import sys

sys.path.insert(0,str(Path(__file__).resolve().parent))
from integrity import (ROOT,HERE,REFERENCE,BASE,PRE,SEED_SHA,SOURCE_KEYS,
                       VENV_SITE,BASE_SITE,canonical,verify_inputs,verify_environment,
                       seed_snapshot,write_all)

UNIT=1/32
TOL=1e-10
MAX_STEPS=8770
TRACE_CAP=923160
RESULT_CAP=65536
B_REC=struct.Struct(">cBB")
E_REC=struct.Struct(">cBB10s")
D_REC=struct.Struct(">cBBBBBBBQQQ")
C_REC=struct.Struct(">cBB10s24s")
R_REC=struct.Struct(">cBB10s24s24sbbbBB")
PANEL=((-1,70,5,0),(1,70,5,1),(-1,5,70,1),(1,5,70,0),
       (-1,70,70,0),(1,70,70,1),(-1,5,5,1),(1,5,5,0),
       (-1,70,5,0),(-1,5,5,1))
MODES=("C","P","Q","D")


class Trace:
    def __init__(self,fd):
        self.fd=fd
        self.size=self.steps=self.solver_entered=self.solver_returned=0
        self.valid=self.delivered=self.b=self.e=self.d=0
        self.pending=False

    def record(self,data):
        assert self.size+len(data)<=TRACE_CAP
        write_all(self.fd,data)
        self.size+=len(data)

    def begin(self,ri,ai):
        assert not self.pending and self.b<17
        self.record(B_REC.pack(b"b",ri,ai))
        self.b+=1

    def event(self,ri,ai,packet):
        assert not self.pending and self.e<1043
        self.record(E_REC.pack(b"e",ri,ai,packet))
        self.e+=1

    def decision(self,ri,ai,cue,result):
        assert not self.pending and self.d<195
        self.record(D_REC.pack(b"d",ri,ai,cue,*result))
        self.d+=1

    def command(self,ri,ai,packet,raw_pre):
        assert not self.pending and self.steps<MAX_STEPS
        self.record(C_REC.pack(b"c",ri,ai,packet,raw_pre))
        self.steps+=1
        self.pending=True

    def response(self,ri,ai,packet,raw_post,raw_vel,target,blocked,ok):
        assert self.pending
        self.record(R_REC.pack(b"r",ri,ai,packet,raw_post,raw_vel,*target,int(blocked),int(ok)))
        self.pending=False
        self.valid+=int(ok)

    def counts(self):
        return {"commands_committed":self.steps,"solver_entered":self.solver_entered,
                "solver_returned":self.solver_returned,"valid_projections":self.valid,
                "receipts_delivered":self.delivered,"begins":self.b,"events":self.e,
                "decision_precommits":self.d,"fully_written_record_bytes":self.size,
                "pending_command":self.pending}


def pose_bits(v):
    return struct.pack(">3d",*v)


def project(v):
    assert len(v)==3 and all(math.isfinite(x) for x in v)
    p=tuple(round(x/UNIT) for x in v)
    assert all(abs(x-y*UNIT)<=TOL and -128<=y<=127 for x,y in zip(v,p))
    return p


def schedule(seed):
    """Assessor-only, invoked exactly once following approved launch."""
    assert len(seed)==32
    plans={}
    for ri,(_,px,py,_) in enumerate(PANEL[:8]):
        draws=[]
        for i in range(12):
            raw=hashlib.sha256(b"VRD02-U-v1\x00"+seed+bytes((ri,i))).digest()
            draws.append(int.from_bytes(raw,"big")<((px if i%2==0 else py)*(1<<256))//100)
        plans[ri]=tuple(draws)
    # Conditioned controls outside efficacy; fixed u=.01/.95/.50.
    for ri in (8,9):
        _,px,py,_=PANEL[ri]
        plans[ri]=tuple(u<p for u,p in zip((1,95,50),(px,py,px)))
    return plans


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
    from genesis_lite.world.contracts import World,Object,Definition,Part,Environment,Keyframe
    from genesis_lite.world.physics import ReferencePhysics
    import policy
    import verify_dp
    import oracle
    expected=((numpy,BASE_SITE/"numpy/__init__.py","2.1.3"),
              (pydantic,VENV_SITE/"pydantic/__init__.py","2.14.4"),
              (pydantic_core,VENV_SITE/"pydantic_core/__init__.py","2.50.5"))
    for module,origin,version in expected:
        assert Path(module.__file__).resolve()==origin.resolve() and str(module.__version__)==version
    helpers={"annotated_types":VENV_SITE/"annotated_types/__init__.py",
             "typing_extensions":VENV_SITE/"typing_extensions.py",
             "typing_inspection":VENV_SITE/"typing_inspection/__init__.py"}
    for name,origin in helpers.items():
        if name in sys.modules:
            assert Path(sys.modules[name].__file__).resolve()==origin.resolve()
    assert Path(sys.modules["guard"].__file__).resolve()==REFERENCE/"guard.py"
    assert Path(oracle.__file__).resolve()==REFERENCE/"oracle.py"
    assert Path(policy.__file__).resolve()==HERE/"policy.py"
    assert Path(verify_dp.__file__).resolve()==HERE/"verify_dp.py"
    actual={Path(module.__file__).resolve().relative_to(ROOT).as_posix()
            for name,module in sys.modules.items() if name=="genesis_lite" or name.startswith("genesis_lite.")}
    assert actual==SOURCE_KEYS
    assert not any(name in sys.modules for name in ("torch","sqlite3","genesis_lite.runtime","actor"))
    report["verified_project_imports"]=sorted(actual)
    report["verified_dependencies"]={"numpy":"2.1.3","pydantic":"2.14.4","pydantic_core":"2.50.5"}
    report["cpu"]=sorted(os.sched_getaffinity(0))

    def scene(preferred,phase_A):
        # Identical VRD01 near family (depth=8), no different mechanics.
        actor_def=Definition(parts=[Part(id="body",primitive="box",half=(UNIT,UNIT,UNIT))])
        definitions={"body":actor_def}
        objects=[Object(id="body",kind="body",dynamic=True,restitution=0.,
                        mass=1.,position=(0.,0.,0.),velocity=(0.,0.,0.),
                        drive_acceleration=64.)]
        def wall(label,x,y,hx):
            definitions[label]=Definition(parts=[Part(id="wall",primitive="box",half=(hx*UNIT,UNIT,UNIT))])
            objects.append(Object(id=label,kind=label,position=(x*UNIT,y*UNIT,0.),
                                  dynamic=False,restitution=0.,mass=1.,velocity=(0.,0.,0.)))
        wall("center",0,8,4)
        wall("one",-preferred*6,8,2)
        if not phase_A:
            wall("two",preferred*6,8,2)
        return World(definitions=definitions,objects=objects,lights=[],
                     environment=Environment(ground_enabled=False,gravity=(0.,0.,0.)),dt=UNIT)

    backend=ReferencePhysics()

    def step(world,command,next_tick,trace):
        body=world.objects[0]
        assert body.id=="body" and body.dynamic
        t=next_tick*UNIT
        body.motion_start=t
        body.motion=[Keyframe(time=0.,velocity=policy.VECTORS[command])]
        trace.solver_entered+=1
        result=backend.step(world,t)
        trace.solver_returned+=1
        return result

    return policy,verify_dp,oracle,scene,step


class Session:
    def __init__(self,ri,ai,preferred,plan,trace,policy,verifier,oracle,scene,step,report,seen):
        self.ri,self.ai,self.preferred,self.plan=ri,ai,preferred,plan
        self.tr,self.p,self.verifier,self.oracle,self.scene,self.step=trace,policy,verifier,oracle,scene,step
        self.report,self.seen=report,seen
        self.mode=MODES[ai]
        self.actor=policy.Actor(self.mode,len(plan))  # no root/seed/truth passed
        self.wire=bytearray()
        # Assessor reconstructs only legally chosen Q outcomes from delivered wire.
        self.audit={policy.X:[1,1],policy.Y:[1,1]} if ai==0 else {0:[1,1]} if ai==1 else {}
        self.episode=-1
        self.tick=0
        self.dist=0.
        self.blocks=0
        self.ends=[]
        self.returns=[]
        self.decisions=[]

    def emit(self,kind,value=0):
        raw=self.p.packet(kind,self.tick,self.cue,self.actor.pose,value)
        if kind==self.p.RESET:
            raw=self.p.packet(kind,self.tick,self.cue,(0,0,0),0)
        self.tr.event(self.ri,self.ai,raw)
        self.wire.extend(raw)
        self.actor.consume(raw)

    def reset(self,cue,phase_A):
        self.episode+=1
        self.world=self.scene(self.preferred,phase_A)
        self.rects=self.oracle.walls(self.preferred,8,phase_A)
        self.cue=cue
        assert project(self.world.objects[0].position)==(0,0,0)
        self.emit(self.p.RESET)

    def advance(self,command):
        pre=tuple(self.world.objects[0].position)
        p=project(pre)
        assert p==self.actor.pose and self.tick==self.actor.tick and command in self.p.VECTORS
        self.tick+=1
        cmd=self.p.packet(self.p.COMMAND,self.tick,self.cue,p,command)
        current={"root":self.ri,"arm":self.ai,"tick":self.tick,"episode":self.episode,
                 "command":command,"pre_bits":pose_bits(pre).hex(),"post_bits":None,"velocity_bits":None,
                 "raw_unavailable":{"post_bits":"not yet returned","velocity_bits":"not yet returned"}}
        self.report["current"]=current
        self.tr.command(self.ri,self.ai,cmd,pose_bits(pre))
        self.wire.extend(cmd)
        self.actor.consume(cmd)
        target,expected_v,blocked=self.oracle.step(p,command,self.rects)
        current["expected"]=list(target)
        self.world=self.step(self.world,command,self.tick,self.tr)
        # Preserve accessible raw fields prior to all static/body/projection gates.
        try:
            body=self.world.objects[0]
        except Exception as exc:
            why="returned body unavailable: "+type(exc).__name__
            current["raw_unavailable"]={"post_bits":why,"velocity_bits":why}
            raise
        raw={}
        for key,attr in (("post_bits","position"),("velocity_bits","velocity")):
            try:
                vector=tuple(getattr(body,attr))
                current[key]=pose_bits(vector).hex()
                raw[attr]=vector
                del current["raw_unavailable"][key]
            except Exception as exc:
                current["raw_unavailable"][key]="returned field unavailable: "+type(exc).__name__
        assert not current["raw_unavailable"]
        post,vel=raw["position"],raw["velocity"]
        assert body.id=="body" and body.dynamic and len(self.world.objects)==1+len(self.rects)
        assert all(not o.dynamic and project(o.position)==(r[0],r[1],0) and tuple(o.velocity)==(0.,0.,0.)
                   for o,r in zip(self.world.objects[1:],self.rects))
        actual=project(post)
        vel_ok=len(vel)==3 and all(math.isfinite(v) and abs(v-e)<=TOL for v,e in zip(vel,expected_v))
        ok=actual==target and vel_ok
        record=self.p.packet(self.p.RECEIPT,self.tick,self.cue,actual,command)
        self.tr.response(self.ri,self.ai,record,pose_bits(post),pose_bits(vel),target,blocked,ok)
        assert ok,"independent geometry receipt mismatch, withheld"
        self.wire.extend(record)
        self.actor.consume(record)
        self.tr.delivered+=1
        self.dist+=math.dist(pre,post)/UNIT
        self.blocks+=int(blocked)

    def do(self,commands):
        for cmd in commands:
            self.advance(cmd)

    def run(self):
        self.tr.begin(self.ri,self.ai)
        for i,cue in enumerate((self.p.A,self.p.A,self.p.B,self.p.B)):
            self.reset(cue,cue==self.p.A)
            cmds=self.actor.teaching()
            assert len(cmds)==20
            self.do(cmds)
            self.ends.append(self.actor.pose[1])
        side=self.p.LEFT if self.preferred<0 else self.p.RIGHT
        assert self.ends==([14,6,6,6] if side==self.p.LEFT else [6,14,6,6])
        assert self.tick==80 and abs(self.dist-56)<TOL and self.blocks==24
        teach_dist,teach_blocks=self.dist,self.blocks
        teaching=bytes(self.wire)
        # Assessor-known schedule is used solely for actual physical reset.
        coverage={self.p.X:[0,0,0],self.p.Y:[0,0,0]} # Q open, Q blocked, D unknown
        for i,truth in enumerate(self.plan):
            start=len(self.wire)
            old_tick,old_dist,old_blocks=self.tick,self.dist,self.blocks
            cue=(self.p.X,self.p.Y)[i%2]
            self.reset(cue,truth)
            assert self.actor.preferred==side
            self.emit(self.p.PRE,self.p.UNKNOWN)
            self.report["stage"]="decision_precommit"
            result=self.actor.decide()
            a,b,n,action,den,d,q=result
            if self.ai<2:
                left=len(self.plan)-i
                expected_n=(left+1)//2 if self.ai==0 else left
                aa,bb=self.audit[cue if self.ai==0 else 0]
                self.verifier.verify(result,expected_n,aa,bb)
            else:
                assert result==(0,0,0,int(self.ai==2),0,0,0)
            # The complete committed decision follows PRE, before PROBE/first command.
            self.tr.decision(self.ri,self.ai,cue,result)
            key=(self.mode,len(self.plan),bytes(self.wire))
            chosen_wire=side if action else 0
            if key in self.seen:
                assert self.seen[key]==(result,chosen_wire),"same prefix different decision"
            else:
                self.seen[key]=(result,chosen_wire)
            self.decisions.append((i,cue,a,b,n,action))
            self.emit(self.p.PROBE,chosen_wire)
            first=self.actor.initial()
            self.report["stage"]="actual_step"
            if action:
                assert len(first)==14
                self.do(first)
                forecast,tail=self.actor.postplan()
                assert forecast in (self.p.OPEN,self.p.BLOCKED)
                # Only actual selected-side receipt can authorize outcome.
                strong,_=self.oracle.infer(self.ends,side,self.actor.pose[1])
                assert strong==forecast and tuple(tail)==self.oracle.plan(side,self.actor.pose,strong)
                self.emit(self.p.POST,forecast)
                coverage[cue][0 if forecast==self.p.OPEN else 1]+=1
                if self.ai<2:
                    self.audit[cue if self.ai==0 else 0][0 if forecast==self.p.OPEN else 1]+=1
                    assert self.actor.counts==self.audit
                self.do(tail)
                expected=(28,28,0,self.p.OPEN) if truth else (38,36,2,self.p.BLOCKED)
            else:
                assert len(first)==36
                forecast,tail=self.actor.postplan()
                assert forecast==self.p.UNKNOWN and not tail
                assert tuple(first)==self.oracle.plan(0,self.actor.pose,self.p.UNKNOWN)
                self.emit(self.p.POST,self.p.UNKNOWN)
                coverage[cue][2]+=1
                assert self.actor.counts==self.audit
                self.do(first)
                expected=(36,36,0,self.p.UNKNOWN)
            got=(self.tick-old_tick,self.dist-old_dist,self.blocks-old_blocks,forecast)
            assert (got[0],got[2],got[3])==(expected[0],expected[2],expected[3])
            assert abs(got[1]-expected[1])<TOL and self.actor.pose==(0,16,0)
            self.emit(self.p.TERMINAL,1)
            self.returns.append((bytes(self.wire[start:]),got,action))
        summary={"root":self.ri,"arm":self.ai,"horizon":len(self.plan),
                 "preferred":self.preferred,"teach_ticks":80,"teach_distance_L":teach_dist,"teach_blocks":teach_blocks,
                 "total_ticks":self.tick,"total_distance_L":self.dist,"total_blocks":self.blocks,
                 "return_ticks":self.tick-80,"return_distance_L":self.dist-teach_dist,"return_blocks":self.blocks-teach_blocks,
                 "coverage_X_open_blocked_unknown":coverage[self.p.X],
                 "coverage_Y_open_blocked_unknown":coverage[self.p.Y],
                 "final_posterior":{str(k):v for k,v in self.audit.items()},
                 "terminal_count":len(self.returns)}
        assert len(canonical(summary))<=1024
        return summary,teaching,bytes(self.wire),self.returns,self.decisions


def research(report,traces,plan,policy,verifier,oracle,scene,step):
    results={}
    seen={}
    for shard in range(2):
        for ri,(preferred,_,_,which) in enumerate(PANEL):
            if which!=shard:
                continue
            for ai in range(4 if ri<8 else 1):
                report["stage"]="actual_step"
                item=Session(ri,ai,preferred,plan[ri],traces[shard],policy,verifier,oracle,scene,step,report,seen).run()
                report["rows"].append(item[0])
                results[(ri,ai)]=item
    report["stage"]="independent_case_audit"
    assert len(results)==34 and sum(row["terminal_count"] for row in report["rows"])==390
    for r in range(8):
        for a in range(1,4):
            assert results[(r,0)][1]==results[(r,a)][1], "teaching prefix changed by arm"
    for i in range(12):
        base=results[(0,3)][3][i][0]
        assert all(results[(r,3)][3][i][0]==base for r in range(1,8)),"D public suffix differs"
    d_truth_indices=[i for i in range(12) if len({plan[r][i] for r in range(8)})==2]
    # Actual conditioned C-only control: no forced choices, compare full prefixes.
    ca,cb=results[(8,0)],results[(9,0)]
    aa=[x[2] for x in ca[3]]
    ab=[x[2] for x in cb[3]]
    first=None
    for off in range(0,min(len(ca[2]),len(cb[2])),10):
        pa,pb=ca[2][off:off+10],cb[2][off:off+10]
        if pa!=pb:
            first=(policy.WIRE.unpack(pa),policy.WIRE.unpack(pb))
            break
    prefix_ok=(aa==ab==[1,1,1] and ca[1]==cb[1] and ca[3][0][0]==cb[3][0][0]
               and ca[3][1][0]==cb[3][1][0] and first is not None
               and first[0]==(policy.RECEIPT,159,159,policy.X,-6,7,0,policy.UP)
               and first[1]==(policy.RECEIPT,159,159,policy.X,-6,6,0,policy.UP)
               and ca[3][2][1][3]==policy.OPEN and cb[3][2][1][3]==policy.BLOCKED)
    # Exact actual history-dependent Q vs D differences, not side or horizon.
    comparable={}
    same_state={}
    divergence=None
    for r in range(8):
        preferred=PANEL[r][0]
        for i,cue,a,b,n,act in results[(r,0)][4]:
            state=(a,b,cue,n)
            if state in same_state:
                assert same_state[state]==act
            else:
                same_state[state]=act
            key=(preferred,cue,n)
            for r0,i0,a0,b0,act0 in comparable.get(key,[]):
                if (a,b)==(a0,b0):
                    assert act==act0,"same C state/horizon different action"
                elif act!=act0 and divergence is None:
                    divergence={"root0":r0,"root1":r,"episode0":i0,"episode1":i,"cue":cue,"n":n,
                                "counts0":[a0,b0],"counts1":[a,b],"actions":[act0,act]}
            comparable.setdefault(key,[]).append((r,i,a,b,act))
    delta={str(r):[results[(r,a)][0]["total_ticks"]-results[(r,0)][0]["total_ticks"] for a in (1,2,3)]
           for r in range(8)}
    all_delta=[sum(delta[str(r)][j] for r in range(8)) for j in range(3)]
    hetero=[sum(delta[str(r)][j] for r in range(4)) for j in range(3)]
    mirror=[sum(delta[str(r)][0] for r in pair) for pair in ((0,1),(2,3))]
    homo_loss=[-delta[str(r)][0] for r in range(4,8)]
    gates={"overall_strict":all(d>0 for d in all_delta),
           "heterogeneous_strict":all(d>0 for d in hetero),
           "mirror_pair_strict":all(d>0 for d in mirror),
           "homogeneous_no_harm":all(x<=2 for x in homo_loss) and sum(homo_loss)<=4,
           "history_action_divergence":divergence is not None,
           "D_same_wire_opposite_truth":bool(d_truth_indices),
           "conditioned_prefix_control":prefix_ok}
    totals=[sum(row["total_ticks"] for row in report["rows"] if PANEL[row["root"]][3]==s) for s in range(2)]
    for s,tr in enumerate(traces):
        assert tr.steps==tr.solver_entered==tr.solver_returned==tr.valid==tr.delivered==totals[s]
        assert tr.b==17 and tr.e==1043 and tr.d==195 and not tr.pending
        assert tr.size==103*tr.steps+19850 and tr.size<=TRACE_CAP
    report["audit"]={"same_root_teaching_checks":24,"D_suffix_indexes_equal":12,"D_truth_contrast_indexes":d_truth_indices,
                     "conditioned_choices":[aa,ab],"first_control_difference":first,
                     "history_divergence_witness":divergence,"unique_decision_prefixes":len(seen),
                     "root_cost_deltas_P_Q_D_vs_C":delta,"overall_deltas":all_delta,
                     "hetero_deltas":hetero,"mirror_P_deltas":mirror,"homo_C_loss_vs_P":homo_loss,
                     "gates":gates,"shard_actual_steps":totals,
                     "selection":"DISTINCT_RESEARCH_CANDIDATE_ONLY" if all(gates.values()) else "NO_ADOPTION"}
    # Conditional negative controls/efficacy outcomes cannot determine run completion.
    # Their failed/unknown gates are preserved for independent decision.
    report["stage"]="complete"


def main():
    assert len(sys.argv)==5 and os.environ.get("VRD02_BOUNDED_CHILD")=="1"
    fds=[int(x) for x in sys.argv[1:]]
    assert len(set(fds))==4 and all(fd>2 for fd in fds)
    for fd,name in zip(fds[:3],("trace0.bin","trace1.bin","result.json")):
        s=os.fstat(fd)
        assert stat.S_ISREG(s.st_mode) and s.st_uid==os.getuid() and s.st_nlink==1
        assert stat.S_IMODE(s.st_mode)==0o600 and s.st_size==0
        path=Path(os.readlink("/proc/self/fd/"+str(fd)))
        assert path.parent==Path(os.environ["HOME"]) and path.name==name
    traces=[Trace(fd) for fd in fds[:2]]
    report={"prereg":PRE,"base":BASE,"status":"INVALID_INCOMPLETE","stage":"environment",
            "engineering_only":True,"rows":[]}
    rc=1
    try:
        assert [B_REC.size,E_REC.size,D_REC.size,C_REC.size,R_REC.size]==[3,13,32,37,66]
        report["verified_inputs"]=verify_inputs()
        report["environment_sha256"]=verify_environment()
        assert os.environ.get("CUDA_VISIBLE_DEVICES")==""
        report["stage"]="seed_custody"
        seed,info=seed_snapshot(fds[3])
        os.close(fds[3])  # closed before importing actor or native deps
        report["seed_input"]=info
        plan=schedule(seed)
        del seed
        report["evaluator_only_schedule"]={str(k):"".join("A" if x else "B" for x in v) for k,v in plan.items()}
        report["stage"]="guard_import"
        policy,verifier,oracle,scene,step=setup(report)
        research(report,traces,plan,policy,verifier,oracle,scene,step)
        report["status"]="COMPLETE_VRD02_ENGINEERING_RECORD"
        rc=0
    except BaseException as exc:
        report["error"]={"type":type(exc).__name__,"detail":str(exc)[:512]}
    finally:
        report["trace"]=[tr.counts() for tr in traces]
        # Strict canonical row/header accounting; cannot replace partial with PASS.
        rows=report["rows"]
        header={key:value for key,value in report.items() if key!="rows"}
        doc=canonical(report)+b"\n"
        if (len(rows)>34 or any(len(canonical(row))>1024 for row in rows)
            or len(canonical(header))>16384 or len(doc)>RESULT_CAP):
            rc=1
            doc=canonical({"status":"INVALID_INCOMPLETE","stage":report["stage"],
                           "error":"result cap","trace":report["trace"],"current":report.get("current")})+b"\n"
        write_all(fds[2],doc)
        for fd in fds[:3]:
            os.fsync(fd)
    return rc

if __name__=="__main__":
    raise SystemExit(main())

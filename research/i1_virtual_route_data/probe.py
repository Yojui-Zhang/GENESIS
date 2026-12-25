"""VRD01 once-only data-generator qualification; no external source/DB/Runtime."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import struct
import sys

HERE = Path(__file__).resolve().parent
ROOT = Path("/tmp/genesis-dot-i1-virtual-route-data-01")
BASE = "ccdd559c661a4bd24fcab58331e2239a6bc91c30"
PRE = "65d6f17f66af762a5f064c135a5074fd5a9a3a1c"
PYTHON = Path("/home/es912/miniconda3/bin/python3.12")
VENV_SITE = Path("/home/6T_HDD/GENESIS_Model/.venv/lib/python3.12/site-packages")
BASE_SITE = Path("/home/es912/miniconda3/lib/python3.12/site-packages")
SOURCE_KEYS = {"genesis_lite/__init__.py", "genesis_lite/schema.py",
               "genesis_lite/world/__init__.py", "genesis_lite/world/autonomy.py",
               "genesis_lite/world/contracts.py", "genesis_lite/world/geometry.py",
               "genesis_lite/world/mesh.py", "genesis_lite/world/physics.py",
               "genesis_lite/world/sdf.py"}
TRACE_CAP = 1048576
RESULT_CAP = 65536
MAX_STEPS = 3776
MAX_EXTRA = 320
TOL = 1e-10
UNIT = 1/32


def unique_dict(items):
    out = {}
    for key, value in items:
        assert key not in out, "duplicate manifest key"
        out[key] = value
    return out


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode("ascii")


def load_json(path):
    return json.loads(path.read_bytes(), object_pairs_hook=unique_dict)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def verify_sources():
    assert HERE == ROOT / "research/i1_virtual_route_data"
    m = load_json(HERE / "SOURCE_MANIFEST.json")
    assert set(m) == {"base", "sha256"} and m["base"] == BASE
    hashes = m["sha256"]
    assert len(hashes) == 9 and set(hashes) == SOURCE_KEYS
    for key, value in hashes.items():
        assert isinstance(value, str) and re.fullmatch(r"[0-9a-f]{64}", value)
        assert sha(ROOT / key) == value, "source mismatch"
    return hashes


def verify_environment():
    assert sys.version_info[:3] == (3, 12, 2) and Path(sys.executable).resolve() == PYTHON
    assert sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
    assert len(os.sched_getaffinity(0)) == 1
    assert os.environ.get("CUDA_VISIBLE_DEVICES") == ""
    paths = {
        "python": PYTHON,
        "numpy": BASE_SITE/"numpy-2.1.3.dist-info/METADATA",
        "pydantic": VENV_SITE/"pydantic-2.14.4.dist-info/METADATA",
        "pydantic_core": VENV_SITE/"pydantic_core-2.50.5.dist-info/METADATA",
        "annotated_types": VENV_SITE/"annotated_types-0.8.0.dist-info/METADATA",
        "typing_extensions": VENV_SITE/"typing_extensions-4.16.0.dist-info/METADATA",
        "typing_inspection": VENV_SITE/"typing_inspection-0.4.5.dist-info/METADATA",
    }
    env = load_json(HERE/"ENV_MANIFEST.json")
    assert set(env) == {"sha256"} and set(env["sha256"]) == set(paths) and len(paths) == 7
    for key, path in paths.items():
        expected = env["sha256"][key]
        assert isinstance(expected, str) and re.fullmatch(r"[0-9a-f]{64}", expected)
        assert sha(path) == expected, "dependency metadata mismatch"
    return env["sha256"]


def write_all(fd, data):
    view = memoryview(data)
    while view:
        count = os.write(fd, view)
        if count <= 0:
            raise OSError("zero write")
        view = view[count:]


class Trace:
    def __init__(self, fd):
        self.fd, self.size, self.steps, self.receipts, self.extra = fd, 0, 0, 0, 0
        self.solver_entered = self.solver_returned = 0
        self.valid_projections = 0
        self.command_bytes = None

    def line(self, record):
        raw = canonical(record) + b"\n"
        assert len(raw) <= 256
        assert self.size + len(raw) <= TRACE_CAP
        write_all(self.fd, raw)
        self.size += len(raw)
        return len(raw)

    def event(self, record):
        assert self.command_bytes is None
        assert self.extra < MAX_EXTRA
        self.line(record)
        self.extra += 1

    def command(self, record):
        assert self.command_bytes is None and self.steps < MAX_STEPS
        self.command_bytes = self.line(record)
        self.steps += 1  # one complete committed c row, not necessarily a solver call

    def response(self, record, delivered):
        raw_size = len(canonical(record)) + 1
        assert self.command_bytes is not None and self.command_bytes + raw_size <= 256
        self.line(record)
        self.command_bytes = None
        if delivered:
            self.valid_projections += 1


def pose_bits(vector):
    return struct.pack(">3d", *vector).hex()


def project(vector):
    assert len(vector) == 3 and all(math.isfinite(x) for x in vector)
    projected = tuple(round(x/UNIT) for x in vector)
    assert all(abs(x-p*UNIT) <= TOL and -128 <= p <= 127 for x, p in zip(vector, projected))
    return projected


def setup(report):
    # No dependency/site import until write guard has been installed.
    sys.path.insert(0, str(HERE))
    from guard import restrict
    report["guard"] = restrict()
    sys.path.insert(0, str(ROOT))
    sys.path.extend((str(VENV_SITE), str(BASE_SITE)))  # -S no .pth/user-site hooks
    import numpy
    import pydantic
    import pydantic_core
    from genesis_lite.world.contracts import World, Object, Definition, Part, Environment, Keyframe
    from genesis_lite.world.physics import ReferencePhysics
    import actor
    import oracle
    expected = ((numpy, BASE_SITE/"numpy/__init__.py", "2.1.3"),
                (pydantic, VENV_SITE/"pydantic/__init__.py", "2.14.4"),
                (pydantic_core, VENV_SITE/"pydantic_core/__init__.py", "2.50.5"))
    for module, origin, version in expected:
        assert Path(module.__file__).resolve() == origin.resolve() and str(module.__version__) == version
    extra_origins = {"annotated_types":VENV_SITE/"annotated_types/__init__.py",
                     "typing_extensions":VENV_SITE/"typing_extensions.py",
                     "typing_inspection":VENV_SITE/"typing_inspection/__init__.py"}
    for name, origin in extra_origins.items():
        # Pydantic's lazily loaded helper modules may not all be loaded at this cut.
        if name in sys.modules:
            assert Path(sys.modules[name].__file__).resolve()==origin.resolve()
    assert Path(actor.__file__).resolve()==HERE/"actor.py" and Path(oracle.__file__).resolve()==HERE/"oracle.py"
    actual = {Path(module.__file__).resolve().relative_to(ROOT).as_posix()
              for name, module in sys.modules.items()
              if name == "genesis_lite" or name.startswith("genesis_lite.")}
    assert actual == SOURCE_KEYS, "unexpected or missing local import"
    assert not any(name in sys.modules for name in ("torch", "sqlite3", "genesis_lite.runtime"))
    report["verified_project_imports"] = sorted(actual)
    report["verified_dependencies"] = {"numpy": "2.1.3", "pydantic": "2.14.4", "pydantic_core": "2.50.5"}
    report["cpu"] = sorted(os.sched_getaffinity(0))

    def scene(preferred, depth, phase_A):
        # Actual world builder is deliberately independent of oracle rectangle solver.
        actor_def = Definition(parts=[Part(id="body", primitive="box", half=(UNIT, UNIT, UNIT))])
        definitions = {"body": actor_def}
        objects = [Object(id="body", kind="body", dynamic=True, restitution=0.,
                          mass=1., position=(0., 0., 0.), velocity=(0., 0., 0.),
                          drive_acceleration=64.)]
        def wall(label, x, y, hx):
            definitions[label] = Definition(parts=[Part(id="wall", primitive="box",
                                                       half=(hx*UNIT, UNIT, UNIT))])
            objects.append(Object(id=label, kind=label, position=(x*UNIT,y*UNIT,0.),
                                  dynamic=False, restitution=0., mass=1.,
                                  velocity=(0.,0.,0.)))
        wall("center", 0, 8, 4)
        wall("one", -preferred*6, 8, 2)
        if not phase_A:
            wall("two", preferred*6, depth, 2)
        return World(definitions=definitions, objects=objects, lights=[],
                     environment=Environment(ground_enabled=False, gravity=(0.,0.,0.)),
                     dt=UNIT)

    backend = ReferencePhysics()

    def step(world, command, next_tick, trace):
        # The sole world effect is the EXISTING integrator. Actuator changes its
        # command target only, never pose/actual velocity or geometry.
        body = world.objects[0]
        assert body.id == "body" and body.dynamic
        t = next_tick * UNIT
        body.motion_start = t
        body.motion = [Keyframe(time=0., velocity=actor.VECTORS[command])]
        trace.solver_entered += 1
        result = backend.step(world, t)
        trace.solver_returned += 1
        return result

    return actor, oracle, scene, step


class Session:
    def __init__(self, ci, ai, trace, actor, oracle, scene, step, report, preferred, depth, truth_A):
        self.ci, self.ai, self.trace = ci, ai, trace
        self.actor, self.oracle, self.scene, self.step = actor, oracle, scene, step
        self.report, self.preferred, self.depth, self.truth_A = report, preferred, depth, truth_A
        self.policy = actor.Actor(("C", "F_L", "F_R", "D")[ai])
        self.wire = bytearray()
        self.world, self.rects, self.cue = None, None, None
        self.tick = 0
        self.episode = -1
        self.dist = 0.
        self.blocks = 0
        self.first_block = None
        self.return_path = []

    def emit(self, kind, pose, value=0):
        raw = self.actor.packet(kind, self.tick, self.cue, pose, value)
        self.trace.event(["e", self.ci, self.ai, raw.hex()])
        self.wire.extend(raw)
        self.policy.consume(raw)

    def reset(self, cue, phase_A):
        self.episode += 1
        assert 0 <= self.episode <= 4
        if self.episode < 4:
            assert phase_A == (self.episode < 2) and self.tick == self.episode * 20
        else:
            assert cue == self.actor.A and self.tick == 80
        self.world = self.scene(self.preferred, self.depth, phase_A)
        self.rects = self.oracle.walls(self.preferred, self.depth, phase_A)
        self.cue = cue
        assert project(self.world.objects[0].position) == (0,0,0)
        self.emit(self.actor.RESET, (0,0,0))

    def advance(self, command):
        assert self.world is not None and command in self.actor.VECTORS
        pre = tuple(self.world.objects[0].position)
        p = project(pre)
        assert p == self.policy.pose and self.tick == self.policy.tick
        self.tick += 1
        cmd = self.actor.packet(self.actor.COMMAND, self.tick, self.cue, p, command)
        current = {"case": self.ci, "arm": self.ai, "tick": self.tick,
                   "episode": self.episode, "command": command, "pre_bits": pose_bits(pre),
                   "post_bits": None, "velocity_bits": None,
                   "raw_unavailable": {"post_bits": "not yet returned", "velocity_bits": "not yet returned"}}
        self.report["current"] = current
        self.trace.command(["c", self.ci, self.ai, cmd.hex(), pose_bits(pre)])
        self.wire.extend(cmd)
        self.policy.consume(cmd)  # commit before solving
        target, expected_v, blocked = self.oracle.step(p, command, self.rects)
        current["expected"] = list(target)
        self.world = self.step(self.world, command, self.tick, self.trace)
        # Preserve accessible returned body raw bits BEFORE identity, object/wall,
        # static and projection gates. A malformed return is not an r row.
        try:
            body = self.world.objects[0]
        except Exception as exc:
            reason = "returned body unavailable: " + type(exc).__name__
            current["raw_unavailable"] = {"post_bits": reason, "velocity_bits": reason}
            raise
        raw = {}
        for key, attr in (("post_bits", "position"), ("velocity_bits", "velocity")):
            try:
                vector = tuple(getattr(body, attr))
                current[key] = pose_bits(vector)
                raw[attr] = vector
                del current["raw_unavailable"][key]
            except Exception as exc:
                current["raw_unavailable"][key] = "returned field unavailable: " + type(exc).__name__
        assert not current["raw_unavailable"], "returned body raw fields malformed"
        post, vel = raw["position"], raw["velocity"]
        assert body.id == "body" and body.dynamic and len(self.world.objects)==1+len(self.rects)
        assert all(not o.dynamic and project(o.position)==(r[0],r[1],0) and tuple(o.velocity)==(0.,0.,0.)
                   for o,r in zip(self.world.objects[1:],self.rects))
        actual = project(post)
        vel_ok = len(vel)==3 and all(math.isfinite(v) and abs(v-e)<=TOL for v,e in zip(vel,expected_v))
        ok = actual == target and vel_ok
        record = self.actor.packet(self.actor.RECEIPT, self.tick, self.cue, actual, command)
        row = ["r", self.ci, self.ai, record.hex(), pose_bits(post), pose_bits(vel),
               list(target), int(blocked), int(ok)]
        self.trace.response(row, ok)
        assert ok, "independent geometric receipt mismatch; withheld"
        self.wire.extend(record)
        self.policy.consume(record)
        self.trace.receipts += 1
        self.dist += math.dist(pre, post)/UNIT
        self.blocks += int(blocked)
        if blocked and self.first_block is None:
            self.first_block = self.tick
        if self.episode == 4:
            self.return_path.append(actual)

    def do(self, sequence):
        for command in sequence:
            self.advance(command)

    def run(self):
        # Hidden fixture and arm metadata live in assessor-only rows, never wire.
        self.trace.event(["b",self.ci,self.ai,self.preferred,self.depth,int(self.truth_A)])
        ends = []
        for cue in (self.actor.A,self.actor.A,self.actor.B,self.actor.B):
            self.reset(cue, cue==self.actor.A)
            commands = self.policy.teaching()
            assert len(commands)==20
            self.do(commands)
            ends.append(self.policy.pose[1])
        expected_ends = [14 if s==self.preferred else 6 for s in (-1,1)] + [
            (6 if self.depth==8 else 10) if s==self.preferred else 6 for s in (-1,1)]
        assert ends == expected_ends and self.tick == 80 and self.episode == 3
        early_wire = bytes(self.wire)
        early_dist, early_blocks = self.dist, self.blocks
        expected_early = 56 if self.depth==8 else 60
        assert abs(early_dist-expected_early)<TOL and early_blocks==80-expected_early
        self.reset(self.actor.A, self.truth_A)
        self.first_block = None
        pre = self.policy.predict_before()
        assert pre==0
        self.emit(self.actor.PRE,self.policy.pose,pre)
        prequery_wire = bytes(self.wire)
        chosen, initial_commands = self.policy.begin()
        self.emit(self.actor.PROBE,self.policy.pose,chosen)
        cutoff = None
        if chosen:
            assert len(initial_commands)==14
            self.do(initial_commands)
            assert self.tick==94 and self.episode==4
            cutoff = bytes(self.wire)  # full legal prefix before postquery decision
            observed_y = self.policy.pose[1]
            forecast, tail = self.policy.after_probe()
            self.emit(self.actor.POST,self.policy.pose,forecast)
            strong, support = self.oracle.infer(ends, chosen, observed_y)
            assert forecast==strong and tuple(tail)==self.oracle.plan(chosen,self.policy.pose,strong)
            self.do(tail)
        else:
            assert self.ai==3 and len(initial_commands)==36
            observed_y = None
            forecast = pre
            self.emit(self.actor.POST,self.policy.pose,forecast)
            strong, support = self.oracle.infer(ends, 0, None)
            assert forecast==strong==0 and tuple(initial_commands)==self.oracle.plan(0,self.policy.pose,strong)
            self.do(initial_commands)
        late_ticks = self.tick-80
        late_dist = self.dist-early_dist
        late_blocks = self.blocks-early_blocks
        assert self.policy.pose==(0,16,0) and self.episode==4
        preferred_cmd = 1 if self.preferred<0 else 2
        if chosen==0:
            expect=(36,36,0)
        elif chosen!=preferred_cmd:
            expect=(38,36,0)
        elif self.depth==12:
            expect=(36,36,0)
        elif self.truth_A:
            expect=(28,28,1)
        else:
            expect=(38,36,2)
        assert late_ticks==expect[0] and abs(late_dist-expect[1])<TOL and forecast==expect[2]
        assert late_blocks==late_ticks-expect[1]
        assert (self.first_block is not None)==bool(late_blocks)
        if late_blocks:
            assert self.first_block==93  # 80 teaching + six x + seventh +y command
        self.emit(self.actor.TERMINAL,self.policy.pose,1)
        # Scorer-only counterfactual truth about unchosen current preferred y14:
        # inference from locked family and actual *earlier* traversals, not a new receipt.
        assert (ends[preferred_cmd-1]==14) and ends[preferred_cmd+1] in (6,10)
        row = dict(case=self.ci, arm=self.ai, preferred=self.preferred, depth=self.depth,
                   returned_A=self.truth_A, early_ends=ends, early_ticks=80, early_distance_L=early_dist,
                   early_blocks=early_blocks, resets=5, pre=pre, selected=chosen,
                   observed_y=observed_y, probe_cutoff_paid_tick=94 if chosen else None, post=forecast, strong_same_info=strong,
                   support=list(support), late_ticks=late_ticks, late_distance_L=late_dist,
                   late_blocks=late_blocks, first_late_block_tick=self.first_block,
                   goal=list(self.policy.pose), scorer_only_preferred_open=self.truth_A,
                   truth_oracle_ticks=28 if self.truth_A else 36)
        return row, early_wire, prequery_wire, cutoff, bytes(self.wire), tuple(self.return_path)


def research(report, trace, actor, oracle, scene, step):
    # Exact declared order; no randomness nor actor-side case seed.
    panels = [(side,depth,truth) for side in (-1,1) for depth in (8,12) for truth in (True,False)]
    all_runs = {}
    rows = report["rows"]
    for ci, (side,depth,truth) in enumerate(panels):
        for ai in range(4):
            report["stage"] = "actual_step"
            result = Session(ci,ai,trace,actor,oracle,scene,step,report,side,depth,truth).run()
            row = result[0]
            rows.append(row)
            all_runs[(ci,ai)] = result
    # Byte equality—not digest-only. Full legal prefix from actual individual worlds.
    report["stage"] = "independent_case_audit"
    counts = {"early_across_arms":0,"truth_pair_early":0,"truth_pair_prequery":0,
              "late_pair_cutoff":0,"D_pair_full":0,"mirror":0,"late_truth_unknown":0}
    for ci in range(8):
        for ai in range(1,4):
            assert all_runs[(ci,0)][1]==all_runs[(ci,ai)][1]
            assert all_runs[(ci,0)][2]==all_runs[(ci,ai)][2]
            counts["early_across_arms"]+=1
    for ci in (0,2,4,6):
        for ai in range(4):
            ra,ea,pa,ca,fa,xa = all_runs[(ci,ai)]
            rb,eb,pb,cb,fb,xb = all_runs[(ci+1,ai)]
            assert ea==eb
            counts["truth_pair_early"]+=1
            assert pa==pb
            counts["truth_pair_prequery"]+=1
            assert ra["scorer_only_preferred_open"] and not rb["scorer_only_preferred_open"]
            if panels[ci][1]==12:
                assert ra["post"]==rb["post"]==0
                counts["late_truth_unknown"]+=1
                if ai!=3:
                    assert ca is not None and ca==cb  # same chosen paid probe's entire wire
                    counts["late_pair_cutoff"]+=1
            if ai==3:
                assert ca is cb is None
                assert fa==fb
                counts["D_pair_full"]+=1
    for ci in range(4):
        # Mirror the actual return paths of C and swapped fixed probes. D is fixed-left.
        for ai,aj in ((0,0),(1,2),(2,1)):
            l,r=all_runs[(ci,ai)],all_runs[(ci+4,aj)]
            assert [(-x,y,z) for x,y,z in l[5]]==list(r[5])
            assert l[0]["post"]==r[0]["post"] and l[0]["late_ticks"]==r[0]["late_ticks"]
            counts["mirror"]+=1
    assert counts=={"early_across_arms":24,"truth_pair_early":16,"truth_pair_prequery":16,
                    "late_pair_cutoff":6,"D_pair_full":4,"mirror":12,"late_truth_unknown":8}
    report["checks"] = counts
    totals = [sum(r["late_ticks"] for r in rows if r["arm"]==a) for a in range(4)]
    assert totals==[276,290,290,288]
    assert trace.steps==trace.solver_entered==trace.solver_returned==trace.valid_projections==trace.receipts==3704
    assert trace.extra==320 and len(rows)==32
    posts = [[sum(r["post"]==p for r in rows if r["arm"]==a) for p in (0,1,2)] for a in range(4)]
    assert posts==[[4,2,2],[6,1,1],[6,1,1],[8,0,0]]
    assert all(r["pre"]==0 and r["strong_same_info"]==r["post"] for r in rows)
    report["nominal_verified"] = {"late_ticks":totals,"post_unknown_open_blocked":posts,
                                   "pre_unknown":32,"early_ticks":2560,"actual_goal_hits":32,
                                   "scorer_only_unchosen_not_observed":True}
    report["stage"] = "complete"


def main():
    # No-arg standalone invocation cannot run anything; launcher passes exactly
    # two existing owned regular descriptors, no caller-provided output path.
    assert len(sys.argv)==3 and os.environ.get("VRD01_BOUNDED_CHILD")=="1"
    fds = [int(x) for x in sys.argv[1:]]
    assert len(set(fds))==2 and all(fd>2 for fd in fds)
    for fd in fds:
        st=os.fstat(fd)
        assert stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and st.st_nlink==1
        assert stat.S_IMODE(st.st_mode)==0o600 and st.st_size==0
        path=Path(os.readlink("/proc/self/fd/"+str(fd)))
        assert path.parent==Path(os.environ["HOME"]) and path.name in ("trace.jsonl","result.json")
    assert os.readlink("/proc/self/fd/"+str(fds[0])).endswith("/trace.jsonl")
    assert os.readlink("/proc/self/fd/"+str(fds[1])).endswith("/result.json")
    trace = Trace(fds[0])
    report = {"prereg":PRE,"base":BASE,"engineering_only":True,"status":"INVALID_INCOMPLETE",
              "stage":"environment","rows":[]}
    rc=1
    try:
        report["source_sha256"]=verify_sources()
        report["environment_sha256"]=verify_environment()
        report["stage"]="guard_import"
        actor,oracle,scene,step=setup(report)
        research(report,trace,actor,oracle,scene,step)
        report["status"]="PASS_VIRTUAL_DATA_ENGINEERING_ONLY"
        rc=0
    except BaseException as exc:
        report["error"]={"type":type(exc).__name__,"detail":str(exc)[:512]}
    finally:
        report["trace"]={"commands_committed":trace.steps,"solver_entered":trace.solver_entered,
                         "solver_returned":trace.solver_returned,"valid_projections":trace.valid_projections,
                         "receipts_delivered":trace.receipts,"extra_records_committed":trace.extra,
                         "fully_written_record_bytes":trace.size}
        document=canonical(report)+b"\n"
        if len(document)>RESULT_CAP:
            # Preserve stage/counters, never substitute a pass.
            rc=1
            document=canonical({"status":"INVALID_INCOMPLETE","stage":report["stage"],
                                "error":"result cap","trace":report["trace"]})+b"\n"
        write_all(fds[1],document)
        os.fsync(fds[0])
        os.fsync(fds[1])
    return rc

if __name__ == "__main__":
    raise SystemExit(main())

"""RSC01 actual independent trajectories and evaluator-only raw observations."""
from collections import Counter
import json
import math
import sys

from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Definition, Environment, Keyframe, Object, Part, World
from genesis_lite.world.physics import ReferencePhysics
from ledger import Ledger
from policy import A,B,Actor,GOAL,HORIZON,MODES,Own

DT=1/32
HALF=(1/8,)*3
ZERO=(0.,0.,0.)
CMDS={"H":ZERO,"C":ZERO,"M+":(2.,0.,0.),"M-":(-2.,0.,0.)}
ROOTS=(("SH",7,None,None),("TH",7,B,A),("PH",7,B,None),
       ("TL",5,B,A),("PL",5,B,None))
CAP=491520
LOG_BYTES=0


def emit(kind,**fields):
    global LOG_BYTES
    data=json.dumps(dict(k=kind,**fields),sort_keys=True,separators=(",",":"),allow_nan=False)
    size=len(data.encode("ascii"))+1
    assert size<=8192 and LOG_BYTES+size<=CAP
    LOG_BYTES+=size
    print(data,flush=True)


def q64(v):
    assert math.isfinite(v)
    q=round(v*64)
    assert abs(v*64-q)<=1e-9
    return q


def world_for():
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
                 objects=[Object(id="self",kind="box",position=(0.,0.,1.),mass=1,
                                 restitution=0,drive_acceleration=64,agent=AgentState(mode="idle"))],
                 dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))


def physical(w):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",) and len(w.objects)==1
    d=w.definitions["box"]
    assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.id=="body" and p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.joint is None and p.mesh is None and p.sdf is None
    o=w.objects[0]
    assert o.id=="self" and o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0
    assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3
    assert o.position[1:]==(0.,1.) and o.velocity[1:]==(0.,0.)
    assert o.agent is not None and o.agent.mode=="idle" and not o.agent.memory
    assert o.drive_acceleration==64 and not o.motion_loop
    assert not o.motors and not o.part_materials and not o.morph_weights
    state=tuple(q64(v) for v in (*o.position,*o.velocity))
    assert (state[0],state[3]) in ((A,0),(B,0),(B,128),(A,-128))
    return state


def raw(w):
    o=w.objects[0]
    return tuple(float(v).hex() for v in (*o.position,*o.velocity))


def own(w,l,t,previous,collection):
    s=physical(w)
    return Own(t,l.reserve,l.alive,s[0],s[3],l.stock[int(s[0]==B)],previous,collection)


def step(physics,w,t,command):
    s=physical(w)
    old=w.model_dump_json()
    target=w.model_copy(deep=True)
    o=target.objects[0]
    if command is None:
        assert s[3:]==(0,0,0)
        o.motion=[]
        goal=0
    else:
        assert command in CMDS
        if command=="M+":
            assert (s[0],s[3])==(A,0)
        if command=="M-":
            assert (s[0],s[3])==(B,0)
        o.motion_start=(t-1)*DT
        o.motion=[Keyframe(time=0,velocity=CMDS[command])]
        goal=q64(CMDS[command][0])
    expect_v=s[3]+max(-128,min(128,goal-s[3]))
    result=physics.step(target,(t-1)*DT)
    assert w.model_dump_json()==old
    assert expect_v%32==0
    expect=(s[0]+expect_v//32,0,64,expect_v,0,0)
    return result,expect


def run():
    c=Counter()
    paths={}
    ends={}
    prefixes={}
    out=[]
    emit("law",goal=GOAL,horizon=HORIZON,dt_hex=float(DT).hex(),half=HALF,
         gravity=ZERO,ground=False,mass=1,drive_acceleration=64,stock_sites_q=[A,B],
         public_family="single-site stock; no changes after second receipt; no mint",
         command_velocities=CMDS,upkeep=1,movement_debit=1,max_grant=1,total=13)
    for root,e,t1,t2 in ROOTS:
        for mode in MODES:
            w,l=world_for(),Ledger(e)
            physics=ReferencePhysics()
            p=own(w,l,0,"INIT","NONE")
            paths[root,mode]=[]
            trace=[]
            brain=Actor(mode,p)
            c["mounts"]+=1
            emit("mount",r=root,m=mode,p=p._asdict(),l=l.snapshot(),s=physical(w),hx=raw(w))
            trace.append(p)
            for t in range(1,HORIZON+1):
                live=l.alive
                if live:
                    assert brain.current==p and p.tick==t-1
                    cmd,f=brain.propose()
                    # The input/forecast is committed verbatim before any
                    # hidden relocation or solver call for this step.
                    emit("precommit",r=root,m=mode,t=t,p=p._asdict(),a=cmd,f=f)
                    c["live_precommits"]+=1
                    if t<=2:
                        trace.append((cmd,f))
                    c[cmd]+=1
                    if mode=="cue" and cmd in ("M+","M-"):
                        # No cue arm travels after stock depletion or a false
                        # inference. Check actual own previous grant count
                        # only here in the evaluator, never in cue_only().
                        assert sum(x=="C+" for x in paths[root,mode])==0
                else:
                    assert brain.finished and not brain.current.alive and t>l.death_tick
                    cmd=None
                    emit("world_only",r=root,m=mode,t=t,a=None,p=None)
                    c["world_only"]+=1
                if t in (1,2):
                    prior=l.snapshot()
                    after,event=l.relocate(t1 if t==1 else t2)
                    assert l.snapshot()==prior
                    l=after
                    emit("relocation",r=root,m=mode,t=t,before=prior,**event)
                    c["relocation_stages"]+=1
                    c["relocation_units"]+=event["moved"]
                    c["relocation_transfers"]+=int(event["moved"]!=0)
                s,hx=physical(w),raw(w)
                prior=l.snapshot()
                next_w,expected=step(physics,w,t,cmd)
                returned=physical(next_w)
                assert returned==expected
                next_l,events,collection=l.tick(t,cmd,s,returned)
                assert l.snapshot()==prior
                w,l=next_w,next_l
                p=own(w,l,t,cmd,collection) if live else None
                # Log actual consequences FIRST, before checks by actor.
                emit("return",r=root,m=mode,t=t,s=s,rstate=returned,hx=(hx,raw(w)),
                     before=prior,events=events,l=l.snapshot(),p=p._asdict() if live else None)
                c["steps"]+=1
                if live:
                    c["live_receipts"]+=1
                    brain.consume(p)
                    if t==1:
                        trace.append(p)
                    c["grant"]+=int(collection=="GRANTED")
                    c["denial"]+=int(cmd=="C" and collection!="GRANTED")
                    c["expiry"]+=int(not l.alive)
                    c["upkeep"]+=1
                    c["movement_debits"]+=int(returned[0]!=s[0])
                    c["travel_q"]+=abs(returned[0]-s[0])
                else:
                    assert not events and prior==l.snapshot()
                paths[root,mode].append("d" if not live else
                                        "C+" if collection=="GRANTED" else
                                        "C0" if cmd=="C" else
                                        "M" if cmd in ("M+","M-") else "H")
            assert brain.finished
            ends[root,mode]=l.snapshot()
            prefixes[root,mode]=trace
            out.append(dict(r=root,m=mode,actions=paths[root,mode],alive=l.alive,
                            ledger=l.snapshot()))
            emit("close",**out[-1])
    # Check the prospective independent table only after all trajectories.
    expected_paths={
        "SH":("C+ C+ H H H H H H","C+ C+ H H H H H H","C+ C+ H H H H H H","H H C+ C+ H H H H"),
        "TH":("C0 C+ C+ H H H H H","C0 M H H H H d d","C0 H C+ C+ H H H H","H H C+ C+ H H H H"),
        "PH":("C0 C0 M H C+ C+ C+ H","C0 M H C+ C+ C+ H H","C0 H H H H H H d","H H M H C+ C+ C+ H"),
        "TL":("C0 C+ C+ C+ C+ H H H","C0 M H H d d d d","C0 H C+ C+ C+ C+ H H","H H C+ C+ C+ C+ H H"),
        "PL":("C0 C0 H H H d d d","C0 M H H d d d d","C0 H H H H d d d","H H H H H d d d"),
    }
    expected={k:v.split() for root,rows in expected_paths.items()
              for k,v in zip(((root,m) for m in MODES),rows)}
    prefix_equal={}
    for a,b in (("TH","PH"),("TL","PL")):
        for mode in MODES:
            prefix_equal[a+b+mode]=prefixes[a,mode]==prefixes[b,mode]
    totals={m:sum(ends[r,m]["death_tick"] is None for r,*_ in ROOTS) for m in MODES}
    c["total_debit"]=c["upkeep"]+c["movement_debits"]
    expected_counts=Counter(mounts=20,live_precommits=140,world_only=20,
        relocation_stages=40,relocation_units=96,relocation_transfers=24,steps=160,
        live_receipts=140,grant=35,denial=14,expiry=7,upkeep=140,
        movement_debits=6,travel_q=24,total_debit=146,C=49,H=85,**{"M+":6,"M-":0})
    assert "torch" not in sys.modules
    final_ok=True
    for k,path in expected.items():
        l=ends[k]
        grants=path.count("C+")
        moves=path.count("M")
        initial_e=5 if k[0] in ("TL","PL") else 7
        expected_spent=7-initial_e+len(path)-path.count("d")+moves
        expected_alive="d" not in path
        final_ok &= (l["reserve"]==(1 if expected_alive else 0) and
            l["body"]==(2 if expected_alive else 0) and l["corpse"]==(0 if expected_alive else 2)
            and sum(l["stock"])==4-grants and l["spent"]==expected_spent
            and l["death_tick"]==(None if expected_alive else path.index("d")))
    gates=dict(paths=paths==expected,counts=c==expected_counts,
               prefix_twins=all(prefix_equal.values()),ledger_ends=bool(final_ok),
               totals=totals==dict(candidate=4,immediate=2,stay=3,cue=4))
    emit("summary",counts=dict(c),totals=totals,prefix_equal=prefix_equal,gates=gates,
         survivor_count=sum(totals.values()),strong_cue_ties=totals["candidate"]==totals["cue"],
         result="COMPATIBLE_WITH_PREREG" if all(gates.values()) else "MISMATCH_RETAIN")
    assert all(gates.values())

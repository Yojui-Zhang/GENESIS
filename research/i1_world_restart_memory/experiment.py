"""Actual WRM01 bounded producer and continuation, adapting PRH01 physics seam."""
from collections import Counter
from copy import deepcopy
from fractions import Fraction as F
import sys

from codec import canonical, frame, LOCATORS, pack
from encounter import DT, HALF, ZERO, q64
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Definition, Environment, Keyframe, Object, Part, World
from genesis_lite.world.physics import ReferencePhysics
from ledger import Ledger, AXES
from policy import Actor, Own, Prefix, QueryReceipt, analytic

CMDS = {"H":ZERO,"C":ZERO,"MX":(2.,0.,0.),"MY":(0.,2.,0.)}
MODES = ("retain","reset")
# All traces, including frame, bounded separately from fixed boundary/timing lines.
LOG_BYTES = 0
CAP = 491520


def line(data, cap):
    global LOG_BYTES
    length = len(data)+1
    assert length <= cap and LOG_BYTES+length <= CAP
    LOG_BYTES += length
    print(data.decode("ascii"),flush=True)


def emit(kind, **row):
    line(canonical({"k":kind,**row}),8192)


def world_for():
    return World(definitions={"box":Definition(parts=[Part(id="body",primitive="box",half=HALF)])},
                 objects=[Object(id="A",kind="box",position=(0.,0.,1.),mass=1,restitution=0,
                                 drive_acceleration=64,agent=AgentState(mode="idle"))],
                 dt=DT,environment=Environment(gravity=ZERO,ground_enabled=False))


def physical(w):
    assert w.version == 2 and w.dt == DT and w.environment.gravity == ZERO and not w.environment.ground_enabled
    assert tuple(w.definitions)==("box",) and len(w.objects)==1
    d=w.definitions["box"]; assert len(d.parts)==1 and not d.joints and not d.emotion_motors
    p=d.parts[0]
    assert p.id=="body" and p.primitive=="box" and p.visible and p.collision and p.half==HALF
    assert p.offset==p.rotation==ZERO and p.joint is None and p.mesh is None and p.sdf is None
    o=w.objects[0]
    assert o.id=="A" and o.kind=="box" and o.dynamic and o.mass==1 and o.restitution==0
    assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3 and o.position[2]==1 and o.velocity[2]==0
    assert o.agent is not None and o.agent.mode=="idle" and o.drive_acceleration==64
    assert not o.motion_loop and not o.motors and not o.part_materials and not o.morph_weights
    state=tuple(q64(k) for k in (*o.position,*o.velocity))
    assert state[:3] in ((0,0,64),(4,0,64),(0,4,64)) and state[3:] in ((0,0,0),(128,0,0),(0,128,0))
    return state


def raw(w):
    o=w.objects[0]
    return tuple(float(k).hex() for k in (*o.position,*o.velocity))


def own(w,ledger,t,prior):
    s=physical(w)
    axis="X" if s[0]==4 else "Y" if s[1]==4 else None
    local=ledger.stock[AXES.index(axis)] if axis is not None else None
    return Own(w.objects[0].id,t,ledger.reserve,ledger.alive,s[:3],s[3:],prior,axis,local,7-t)


def step(w,t,cmd):
    s=physical(w)
    unchanged=w.model_dump_json()
    target=w.model_copy(deep=True)
    if cmd is None:
        assert s[3:]==(0,0,0)
        target.objects[0].motion=[]
        nv=(0,0,0)
    else:
        assert cmd in CMDS
        if cmd in ("MX","MY"):
            assert s==(0,0,64,0,0,0)
        target.objects[0].motion_start=(t-1)*DT
        target.objects[0].motion=[Keyframe(time=0,velocity=CMDS[cmd])]
        nv=tuple(q64(v) for v in CMDS[cmd])
        assert sum((a-b)**2 for a,b in zip(nv,s[3:]))<=128**2
    result=ReferencePhysics().step(target,(t-1)*DT)
    assert w.model_dump_json()==unchanged
    assert all(v%32==0 for v in nv)
    expect=tuple(a+b//32 for a,b in zip(s[:3],nv))+nv
    assert physical(result)==expect
    return result


def tally(c,events):
    for event in events:
        c[event[0]]+=1
        if event[0]=="debit":
            c["upkeep"]+=1
            c["movement_debits"]+=event[1]-1
            c["travel_q"]+=event[2]
        elif event[0]=="relocate":
            c["stock_relocated"]+=event[2]


def produce():
    c=Counter()
    records=[]
    for locator,site in zip(LOCATORS,("X","Y","Y")):
        w,ledger=world_for(),Ledger(site)
        actor=Prefix(own(w,ledger,0,"INIT"))
        c["mounts"]+=1
        emit("mount",root=locator,p=actor.last._asdict(),l=ledger.snapshot(),s=physical(w),hx=raw(w))
        # Addressed real selected read on evaluator-owned stock.
        axis=actor.selected_query()
        assert physical(w)==(0,0,64,0,0,0)
        c["query_precommits"]+=1
        emit("query_precommit",root=locator,p=actor.last._asdict(),axis=axis)
        pre=ledger.snapshot()
        candidate,event,observed=ledger.query(axis)
        assert ledger.snapshot()==pre
        ledger=candidate
        q=QueryReceipt(actor.id,1,axis,observed,ledger.reserve,ledger.alive)
        actor.consume_query(q)
        tally(c,[event]); c["paid_reads"]+=1
        emit("query",root=locator,old=pre,event=event,q=q._asdict(),l=ledger.snapshot())
        cmd=actor.hold()
        c["live_precommits"]+=1
        emit("precommit",root=locator,t=1,p=actor.last._asdict(),q=q._asdict(),a=cmd)
        pre=ledger.snapshot(); s=physical(w); hx=raw(w)
        candidate_w=step(w,1,cmd)
        returned=physical(candidate_w)
        candidate_l,events=ledger.tick(1,cmd,s,returned)
        assert ledger.snapshot()==pre
        w,ledger=candidate_w,candidate_l
        p=own(w,ledger,1,cmd)
        actor.consume(p)
        tally(c,events); c["steps"]+=1; c["live_receipts"]+=1
        emit("return",root=locator,t=1,s=s,r=returned,hx=(hx,raw(w)),old=pre,
             events=events,l=ledger.snapshot(),p=p._asdict())
        assert ledger.reserve==5 and ledger.spent==2
        # These are the actual returned objects, not expected source fixtures.
        records.append(dict(locator=locator,world=w.model_dump(mode="json"),
                            ledger=ledger.snapshot(),private=actor.private()))
    assert c == Counter(mounts=3,query_precommits=3,query_debit=3,paid_reads=3,
                        live_precommits=3,debit=3,upkeep=3,movement_debits=0,
                        travel_q=0,steps=3,live_receipts=3)
    emit("producer_summary",counts=dict(c))
    payload,digest=pack(dict(schema="WRM01-v1",cut=1,roots=records))
    line(frame(payload,digest),4*((65536+2)//3)+256)


def typed_private(record):
    private=record["private"]
    packet=deepcopy(private["current"])
    for field in ("pose_q","velocity_q"):
        packet[field]=tuple(packet[field])
    return private["id"], private["goal"], Own(**packet), QueryReceipt(**private["recent"])


def load_records(data):
    """Complete post-import validation of EVERY root before any solver call."""
    roots=[]
    for record in data["roots"]:
        w=World.model_validate(record["world"])
        assert canonical(w.model_dump(mode="json"))==canonical(record["world"])
        assert physical(w)==(0,0,64,0,0,0)
        o=w.objects[0]
        assert not o.agent.memory and len(o.motion)==1 and o.motion_start==0
        assert o.motion[0].time==0 and o.motion[0].velocity==ZERO and not o.motion[0].targets
        l=Ledger.restore(record["ledger"])
        identity,goal,current,recent=typed_private(record)
        assert identity==o.id==current.id==recent.id
        assert own(w,l,1,"H")==current
        roots.append((record["locator"],w,l,identity,goal,current,recent))
        emit("restored_root",root=record["locator"],l=l.snapshot(),s=physical(w),hx=raw(w),
             current=current._asdict(),recent=recent._asdict(),identity=identity,goal=goal)
    return roots


def consume(data):
    c=Counter()
    results={}
    decision_inputs={}
    roots=load_records(data)
    for locator,w,l,identity,goal,current,recent in roots:
        # Hidden evaluator event after restoration; no new query or private read.
        cut_w=canonical(w.model_dump(mode="json"))
        cut_l=l.snapshot()
        target="X" if locator=="R2" else "X" if l.stock[0] else "Y"
        after,event=l.relocate(target)
        assert l.snapshot()==cut_l
        tally(c,[event])
        emit("target",root=locator,old=cut_l,event=event,l=after.snapshot())
        results[locator]={}
        decision_inputs[locator]={}
        for mode in MODES:
            b,bl=w.model_copy(deep=True),deepcopy(after)
            assert canonical(b.model_dump(mode="json"))==cut_w and bl.snapshot()==after.snapshot()
            r=recent if mode=="retain" else None
            brain=Actor(identity,goal,current,r)
            px,selected=brain.forecast()
            bc=analytic(r)
            assert (px,selected)==bc
            c["restored_mounts"]+=1
            emit("restored_mount",root=locator,m=mode,id=brain.id,goal=brain.goal,
                 p=brain.last._asdict(),recent=r._asdict() if r else None,
                 l=bl.snapshot(),s=physical(b),f=[str(px),str(1-px),"0","0"],
                 a=selected,analytic=[str(bc[0]),bc[1]],status="UNKNOWN")
            decision_inputs[locator][mode]=(brain.last,brain.recent,px,selected)
            actions=[]
            arrival=None
            for t in range(2,8):
                was_alive=bl.alive
                if was_alive:
                    cmd,fc=brain.propose()
                    assert brain.last.tick==t-1
                    emit("precommit",root=locator,m=mode,t=t,p=brain.last._asdict(),a=cmd,f=fc)
                    c["live_precommits"]+=1
                else:
                    assert brain.terminal
                    cmd=None
                    emit("world_only",root=locator,m=mode,t=t,p=None,a=None)
                    c["world_only"]+=1
                s=physical(b); hx=raw(b); pre=bl.snapshot()
                candidate_w=step(b,t,cmd)
                returned=physical(candidate_w)
                candidate_l,events=bl.tick(t,cmd,s,returned)
                assert bl.snapshot()==pre
                b,bl=candidate_w,candidate_l
                p=own(b,bl,t,cmd) if was_alive else None
                if t==2:
                    assert p is not None and p.local_axis==selected and p.local_stock in (0,4)
                    arrival=p.local_stock
                if was_alive:
                    brain.consume(p)
                    c["live_receipts"]+=1
                tally(c,events); c["steps"]+=1
                actions.append(cmd)
                emit("return",root=locator,m=mode,t=t,s=s,r=returned,hx=(hx,raw(b)),old=pre,
                     events=events,l=bl.snapshot(),p=p._asdict() if p is not None else None)
            survived=bl.alive
            assert brain.terminal and survived==(arrival==4)==(selected==target)
            if survived:
                assert actions==["M"+selected,"H","C","C","C","H"] and bl.reserve==1
                assert bl.body==2 and bl.spent==9 and sum(bl.stock)==1 and not bl.corpse
            else:
                assert actions==["M"+selected,"H","H","H",None,None] and bl.death_tick==5
                assert bl.reserve==bl.body==0 and bl.spent==7 and bl.corpse==2 and sum(bl.stock)==4
            results[locator][mode]=int(survived)
            # Score only actual chosen continuation, pre-action probability retained.
            forecast=px if selected=="X" else 1-px
            emit("close",root=locator,m=mode,selected=selected,arrival=arrival,alive=survived,
                 actions=actions,ledger=bl.snapshot(),chosen_forecast=str(forecast),
                 brier=str((forecast-F(int(survived)))**2),pre_status="UNKNOWN")
            assert canonical(w.model_dump(mode="json"))==cut_w and l.snapshot()==cut_l
    assert decision_inputs["R1"]==decision_inputs["R2"]
    assert results == {"R0":{"retain":1,"reset":1},"R1":{"retain":1,"reset":0},
                       "R2":{"retain":0,"reset":1}}
    assert c == Counter(relocate=3,stock_relocated=4,restored_mounts=6,
                        live_precommits=32,live_receipts=32,steps=36,
                        debit=32,upkeep=32,movement_debits=6,travel_q=24,
                        grant=12,expiry=2,world_only=4)
    totals={m:sum(r[m] for r in results.values()) for m in MODES}
    differences=[r["retain"]-r["reset"] for r in results.values()]
    paired=dict(wins=differences.count(1),losses=differences.count(-1),ties=differences.count(0))
    assert totals=={"retain":2,"reset":2} and paired=={"wins":1,"losses":1,"ties":1}
    assert "torch" not in sys.modules
    emit("consumer_summary",counts=dict(c),results=results,totals=totals,paired=paired,
         history_twins_equal=True,same_info_comparator_ties=True)

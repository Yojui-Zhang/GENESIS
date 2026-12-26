"""One real shared paid prefix/root, then three actual counterfactual world continuations."""
import hashlib
import hmac
import json
import math
import sys
from collections import Counter
from copy import deepcopy
from fractions import Fraction as F

from encounter import DT, HALF, ZERO, q64
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Definition, Environment, Keyframe, Object, Part, World
from genesis_lite.world.physics import ReferencePhysics
from ledger import Ledger, AXES
from policy import Own, Prefix, QueryReceipt, bit, full_analytic

SEED_HEX = "5858b1835975174d0315ca3292466fc979eaa8c48295676b55af9cdfe8b858fc"
SEED_HASH = "024526a952453257f7d99c0a59f63da3e7cf464d994eb5ab5a26598bdb4651b1"
SEED_SOURCE = b"GENESIS-PRH01-v1:2066d3335c966bb5d36f6dc19d23484e79585d5c"
DIAGNOSTICS = ("XXXYX","YYYYY","XXXYY","YYYYX")
MODES = ("retain","last","reset")
CMDS = {"H":ZERO,"C":ZERO,"MX":(2.,0.,0.),"MY":(0.,2.,0.)}
# Fixed row and total bounds; no truncation. Boundary/timing lines stay separate.
ROW_CAP = {"root":700,"relq":350,"query":450,"ph":250,"pr":700,"target":350,
           "fork":700,"dp":300,"dr":850,"close":400,"summary":8192}
TOTAL_CAP = 491520
LOG_BYTES = 0
LOG_ROWS = 0


def emit(kind, **row):
    global LOG_BYTES, LOG_ROWS
    data = json.dumps({"k":kind, **row},sort_keys=True,separators=(",",":"),allow_nan=False)
    size = len(data.encode("ascii"))+1
    assert size <= ROW_CAP[kind], ("row cap",kind,size)
    assert LOG_BYTES+size <= TOTAL_CAP
    LOG_BYTES += size
    LOG_ROWS += 1
    print(data, flush=True)


def choose_layout(i,t,seed):
    """Evaluator-only; called during the actual run, not module import."""
    assert 0 <= i < 12 and 1 <= t <= 5
    if i >= 8:
        return DIAGNOSTICS[i-8][t-1],None
    draw = hmac.new(seed, f"PRH01:{i}:{t}".encode("ascii"), hashlib.sha256).digest()[0] >> 6
    return ("X" if draw < (1 if i<4 else 3) else "Y"),draw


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
    return Own(t,ledger.reserve,ledger.alive,s[:3],s[3:],prior,axis,local,10-t)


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
            c["upkeep"]+=1; c["movement_debits"]+=event[1]-1; c["travel_q"]+=event[2]
        elif event[0]=="relocate":
            c["stock_relocated"]+=event[2]


def relocate(i,t,seed,ledger):
    layout,draw=choose_layout(i,t,seed)
    before=ledger.snapshot()
    candidate,event=ledger.relocate(layout)
    assert ledger.snapshot()==before
    return candidate, before, event, draw


def run():
    seed=bytes.fromhex(SEED_HEX)
    assert hashlib.sha256(SEED_SOURCE).digest()==seed and hashlib.sha256(seed).hexdigest()==SEED_HASH
    c=Counter()
    results={}
    full_histories={}
    global_current=None
    diag={}
    for i in range(12):
        w,ledger=world_for(),Ledger()
        mount=own(w,ledger,0,"INIT")
        actor=Prefix(mount)
        c["mounts"]+=1
        emit("root",i=i,case="stable" if i<8 else "diagnostic",p_min=(1 if i<4 else 3) if i<8 else None,
             seed_hash=SEED_HASH,p=mount,l=ledger.snapshot(),s=physical(w),hx=raw(w))
        for t in range(1,5):
            # Actual evaluator relocation before private query. No actor observation of this event.
            next_ledger,prior,rel,draw=relocate(i,t,seed,ledger)
            ledger=next_ledger
            axis=actor.selected_query()
            assert axis=="X" and physical(w)==(0,0,64,0,0,0)
            emit("relq",i=i,t=t,draw=draw,old=prior,rel=rel,p=actor.last,axis=axis)
            tally(c,[rel]); c["paid_precommits"]+=1
            pre=ledger.snapshot()
            candidate,debit,observed=ledger.query(axis)
            assert ledger.snapshot()==pre
            ledger=candidate
            q=QueryReceipt(t,axis,observed,ledger.reserve,ledger.alive)
            actor.query_receipt(q)
            tally(c,[debit]); c["paid_reads"]+=1
            emit("query",i=i,t=t,old=pre,ev=debit,q=q,l=ledger.snapshot())
            cmd=actor.hold()
            emit("ph",i=i,t=t,p=actor.last,q=q,a=cmd)
            c["live_precommits"]+=1
            pre=ledger.snapshot(); s=physical(w); hx=raw(w)
            candidate_w=step(w,t,cmd)
            returned=physical(candidate_w)
            candidate_l,events=ledger.tick(t,cmd,s,returned)
            assert ledger.snapshot()==pre
            w,ledger=candidate_w,candidate_l
            p=own(w,ledger,t,cmd)
            actor.consume(p)
            tally(c,events); c["world_steps"]+=1; c["live_receipts"]+=1
            emit("pr",i=i,t=t,s=s,r=returned,hx=(hx,raw(w)),old=pre,ev=events,l=ledger.snapshot(),p=p)
            assert p.reserve==13-2*t and ledger.spent==2*t
        assert len(actor.history)==4 and ledger.reserve==5 and ledger.spent==8
        if global_current is None:
            global_current=actor.last
        assert actor.last==global_current
        # Actual hidden fifth relocation, no new lawful stock observation.
        next_ledger,prior,rel,draw=relocate(i,5,seed,ledger)
        ledger=next_ledger
        tally(c,[rel])
        emit("target",i=i,t=5,draw=draw,old=prior,rel=rel,l=ledger.snapshot())
        target=rel[1]
        full_histories[i]=(actor.last,actor.history)
        original_w=w.model_dump_json()
        original_ledger=ledger.snapshot()
        original_history=actor.history
        bayes,analytic=full_analytic(actor.history)
        results[i]={}
        for mode in MODES:
            # Branch-local continuation; shared prefix is not executed again.
            b,bl,brain=w.model_copy(deep=True),deepcopy(ledger),actor.fork(mode)
            assert bl.snapshot()==original_ledger and b.model_dump_json()==original_w and brain.last==global_current
            px,selected=brain.forecast()
            if mode=="retain":
                assert selected==analytic
            forecast=(str(px),str(1-px),"0","0") # MX, MY, H, paid inquiry under E5
            bc=(str(bayes),analytic) if mode=="retain" else None
            emit("fork",i=i,m=mode,p=brain.last,h=brain.history,l=bl.snapshot(),f=forecast,
                 a=selected,b=bc,u="UNKNOWN")
            c["deployments"]+=1
            actions=[]
            arrival=None
            for t in range(5,11):
                was_alive=bl.alive
                if was_alive:
                    cmd,fc=brain.propose()
                    assert brain.last.tick==t-1
                    emit("dp",i=i,m=mode,t=t,p=brain.last,a=cmd,f=fc)
                    c["live_precommits"]+=1
                else:
                    assert brain.terminal
                    cmd=None
                    emit("dp",i=i,m=mode,t=t,p=None,a=None)
                    c["world_only"]+=1
                s=physical(b); hx=raw(b); pre=bl.snapshot()
                candidate_w=step(b,t,cmd)
                returned=physical(candidate_w)
                candidate_l,events=bl.tick(t,cmd,s,returned)
                assert bl.snapshot()==pre
                b,bl=candidate_w,candidate_l
                p=own(b,bl,t,cmd) if was_alive else None
                if t==5:
                    assert p is not None and p.local_axis==selected and p.local_stock in (0,4)
                    arrival=p.local_stock
                if was_alive:
                    brain.consume(p)
                    c["live_receipts"]+=1
                tally(c,events); c["world_steps"]+=1
                actions.append(cmd)
                emit("dr",i=i,m=mode,t=t,s=s,r=returned,hx=(hx,raw(b)),old=pre,ev=events,l=bl.snapshot(),p=p)
            survived=bl.alive
            assert brain.terminal and survived==(selected==target)
            if survived:
                assert actions==["M"+selected,"H","C","C","C","H"] and bl.reserve==1 and bl.body==2 and bl.spent==15 and sum(bl.stock)==1 and not bl.corpse
            else:
                assert actions==["M"+selected,"H","H","H",None,None] and bl.death_tick==8
                assert bl.reserve==bl.body==0 and bl.spent==13 and bl.corpse==2 and sum(bl.stock)==4
            # Score the actual chosen physical outcome and its own arrival receipt.
            # The public exactly-one law maps this observed outcome back to X/Y.
            chosen_y=int(bl.alive)
            assert arrival in (0,4) and chosen_y==int(arrival==4)
            y=chosen_y if selected=="X" else 1-chosen_y
            assert y==int(target=="X")  # separate evaluator-only truth cross-check
            chosen_p=px if selected=="X" else 1-px
            chosen_brier=(chosen_p-chosen_y)**2
            assert (px-y)**2 == chosen_brier
            results[i][mode]=(px,selected,chosen_y,y)
            c["success"]+=chosen_y
            emit("close",i=i,m=mode,a=actions,l=bl.snapshot(),selection=selected,actual=target,alive=survived,
                 arrival=arrival,chosen_y=chosen_y,bx=str(chosen_brier),chosen_p=str(chosen_p))
            assert w.model_dump_json()==original_w and ledger.snapshot()==original_ledger and actor.history==original_history
        if i>=8:
            diag[i]=tuple(bit(q) for q in actor.history),target
    assert diag=={i+8:(tuple(k[:4]),k[4]) for i,k in enumerate(DIAGNOSTICS)}
    assert full_histories[8]==full_histories[10] and full_histories[9]==full_histories[11]
    assert full_histories[8][0]==full_histories[9][0] and bit(full_histories[8][1][-1])==bit(full_histories[9][1][-1])=="Y"
    assert results[8]["retain"][:2]!=results[9]["retain"][:2]
    for a,b in ((8,10),(9,11)):
        for mode in MODES:
            assert results[a][mode][:2]==results[b][mode][:2]
            assert results[a][mode][2]+results[b][mode][2]==1
    S=c["success"]
    assert c["mounts"]==12 and c["paid_precommits"]==c["paid_reads"]==48
    assert c["query_debit"]==48 and c["relocate"]==60 and c["deployments"]==36
    assert c["world_steps"]==264 and c["live_precommits"]==c["live_receipts"]==192+2*S
    assert c["upkeep"]==192+2*S and c["movement_debits"]==36 and c["travel_q"]==144
    assert c["grant"]==3*S and c["expiry"]==36-S and c["world_only"]==2*(36-S) and c["denial"]==0
    assert LOG_ROWS==720 and "torch" not in sys.modules
    reports={}
    def metrics(items):
        pairs=[(p,y) for p,_,_,y in items]
        n=len(items)
        return {"n":n,"success":sum(s for _,_,s,_ in items),
                "brier":str(sum((p-y)**2 for p,y in pairs)/n),
                "logloss":sum(-math.log(float(p if y else 1-p)) for p,y in pairs)/n}
    for label,ix in (("stable",range(8)),("diagnostic",range(8,12))):
        reports[label]={m:metrics([results[i][m] for i in ix]) for m in MODES}
        baselines=[]
        for i in ix:
            bp,ba=full_analytic(full_histories[i][1])
            p,a,s,y=results[i]["retain"]
            assert ba==a
            baselines.append((bp,ba,s,y))
        reports[label]["same_info_Bayes"]=metrics(baselines)
        for m in ("last","reset"):
            diffs=[results[i]["retain"][2]-results[i][m][2] for i in ix]
            reports[label]["retain_vs_"+m]={"wins":diffs.count(1),"losses":diffs.count(-1),"ties":diffs.count(0)}
    emit("summary",counters=dict(c),reports=reports,
         results={i:{m:(str(p),a,s,y) for m,(p,a,s,y) in r.items()} for i,r in results.items()},
         row_count_before_summary=LOG_ROWS,bytes_before_summary=LOG_BYTES,
         interpretation="retention conditional on forced paid acquisition; UNKNOWN before local stock; Bayes same action; no formal I1")

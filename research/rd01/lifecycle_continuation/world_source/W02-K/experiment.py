"""W02-K unrun joint world provider; no B selector or runner."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys
import time

D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
D_PATH = Path(__file__).resolve().parent.parent / "W02-D" / "experiment.py"
with D_PATH.open("rb") as f:
    raw = f.read(65537)
assert len(raw) <= 65536 and sha256(raw).hexdigest() == D_SHA
spec = spec_from_file_location("_genesis_rd02_w02k_frozen_w02d", D_PATH)
assert spec is not None and spec.loader is not None and spec.name not in sys.modules
D = module_from_spec(spec)
sys.modules[spec.name] = D
spec.loader.exec_module(D)
from typing import NamedTuple
import numpy as np
from genesis_lite.world.render import ReferenceRenderer

IDS=('B','D')
REGIONS, REGION_IDS=D.REGIONS,D.REGION_IDS
REST,MOVING,ZERO,DT,HALF=D.REST,D.MOVING,D.ZERO,D.DT,D.HALF
emit,Rejected,q64,now=D.emit,D.Rejected,D.q64,time.perf_counter_ns
COMMANDS=('H','MOVE+','COLLECT')
HIT=('HIT',8)
CLEAR=('CLEAR_TO_RANGE',64)

class Own(NamedTuple):
    id: str
    tick: int
    reserve: int
    alive: bool
    pose: tuple
    velocity: tuple
    local_stock: tuple
    ray: tuple | None
    previous: str
    outcome: str
    amount: int


class Proposal(NamedTuple):
    id: str
    tick: int
    command: str
    source: Own


class Ledger(NamedTuple):
    reserve: tuple
    body: tuple
    left: int
    right: int
    locked: int
    spent: int
    registry: tuple

LIVE=(("B",0,None),("D",0,None))
DEAD=(("B",0,None),("D",0,1))

def ledger_ok(l):
    assert type(l) is Ledger and type(l.reserve) is type(l.body) is tuple and len(l.reserve)==len(l.body)==2
    cells=(*l.reserve,*l.body,l.left,l.right,l.locked,l.spent)
    assert all(type(v) is int and v>=0 for v in cells) and sum(cells)==13
    assert l.registry in (LIVE,DEAD) and l.left==0 and l.right+l.locked<=2 and l.reserve[0]>0 and l.body[0]==2
    assert (l.reserve[1],l.body[1])==((1,2) if l.registry==LIVE else (0,0))
    return l

def check_own(p):
    if not (type(p) is Own and type(p.id) is str and p.id in IDS and type(p.tick) is int and 0<=p.tick<=7 and type(p.reserve) is int and type(p.alive) is bool and D.int_tuple(p.pose,3) and p.pose[1:]==(0,64) and D.int_tuple(p.velocity,3) and type(p.local_stock) is tuple and len(p.local_stock)==2 and all(v is None or type(v) is int and 0<=v<=2 for v in p.local_stock) and type(p.previous) is type(p.outcome) is str and type(p.amount) is int):
        raise Rejected('SCHEMA')
    t,x,v,s,ray=p.tick,p.pose[0],p.velocity,p.local_stock,p.ray
    k=(p.previous,p.outcome,p.amount)
    init=('INIT','NONE',0); held=('H','HELD',0)
    if p.id=='D':
        ok=(x==16 and v==REST and s==(None,None) and ray is None and ((t==0 and p.alive and p.reserve==1 and k==init) or (t==1 and not p.alive and p.reserve==0 and k==('H','EXPIRED',0))))
    else:
        if not(p.alive and type(ray) is tuple and len(ray)==2 and type(ray[0]) is str and type(ray[1]) is int and ray in (HIT,CLEAR)):
            raise Rejected('RAY_OR_LIFE')
        if x==0 and v==REST and s==(0,None):
            ok=(p.reserve==8-t and k==(init if t==0 else held) and (ray==HIT if t<=2 else ray==CLEAR if t==7 else True))
        elif x==2 and v==MOVING and s==(None,None):
            ok=(t in (4,5) and ray==CLEAR and p.reserve==8-t and k==('MOVE+','MOVED',0))
        elif x==2 and v==REST and s[0] is None and s[1] is not None:
            r=s[1]; ok=(ray==CLEAR and p.reserve==8-t+2-r and ((t in (5,6) and r==2 and k==('H','BRAKED',0)) or (t in (6,7) and r==2 and k==held) or (t==7 and r==1 and k==held) or (t in (6,7) and r==1 and k==('COLLECT','COLLECT_GRANTED',1)) or (t==7 and r==0 and k==('COLLECT','COLLECT_GRANTED',1))))
        else: ok=False
    if not ok: raise Rejected('OWN_DOMAIN')
    return p

def actor_view(route,p):
    assert check_own(p).id==route and not hasattr(p,'__dict__')
    return p

def allowed_commands(p):
    check_own(p)
    if not p.alive or p.tick==7: raise Rejected('TERMINAL')
    if p.id=='B' and p.velocity==REST:
        if p.pose[0]==0 and p.ray==CLEAR and p.reserve>=4: return ('H','MOVE+')
        if p.pose[0]==2 and p.local_stock[1] is not None and p.local_stock[1]>0: return ('H','COLLECT')
    return ('H',)

def hold_d(p):
    assert check_own(p).id=='D' and allowed_commands(p)==('H',)
    return 'H'

class Gate:
    """K active-set admission; closed and dead routes cannot submit."""
    def __init__(self, root, t, sources):
        self.root, self.t = root, t
        self.sources = dict(sources)
        assert 1 <= t <= 7 and tuple(self.sources) == (IDS if t == 1 else ("B",))
        assert all(check_own(p).id == i and p.tick == t-1 for i, p in self.sources.items())
        self.accepted = {}
        self.sealed = self.settled = False

    def state(self):
        return (self.root, self.t, tuple(self.sources[i] for i in self.sources),
                tuple(self.accepted[i] for i in self.sources if i in self.accepted), self.sealed, self.settled)

    def seal(self):
        assert not self.sealed and not self.settled and set(self.accepted) == set(self.sources)
        self.sealed = True
        return tuple(self.accepted[i] for i in self.sources)

    def view(self, route):
        return actor_view(route, self.sources[route])

    def submit(self, route, p):
        if self.sealed or self.settled:
            raise Rejected("CLOSED")
        if not (type(p) is Proposal and type(p.id) is type(p.command) is str and type(p.tick) is int):
            raise Rejected("SCHEMA")
        if route not in self.sources or p.id != route:
            raise Rejected("WRONG_ACTOR")
        if p.tick != self.t-1:
            raise Rejected("WRONG_TICK")
        source = check_own(p.source)
        if source.id != route or source.tick != p.tick:
            raise Rejected("WRONG_SOURCE")
        if source is not self.view(route):
            raise Rejected("SOURCE_MISMATCH")
        if p.command not in allowed_commands(source):
            raise Rejected("ILLEGAL_COMMAND")
        if route in self.accepted:
            raise Rejected("DUPLICATE")
        self.accepted[route] = p
        return p

    def finish(self, fresh):
        assert self.sealed and not self.settled and set(fresh) == set(self.sources)
        for i in self.sources:
            p = self.accepted[i]
            f = check_own(fresh[i])
            assert f.id == i and f.tick == p.tick+1 and f.previous == p.command
            assert f.reserve == p.source.reserve-1+f.amount
        self.settled = True


def world_for():
    slots = {"B":(0,0,64), "D":(16,0,64)}
    objects = [D.Object(id=i, kind="box", position=tuple(v/64 for v in slots[i]),
                      velocity=ZERO, angular_velocity=ZERO, mass=1, restitution=0,
                      drive_acceleration=64, agent=D.AgentState(mode="idle", memory=())) for i in IDS]
    return D.World(definitions={"box": D.Definition(parts=[D.Part(id="body", primitive="box", half=HALF)])},
                 objects=objects, dt=DT, environment=D.Environment(gravity=ZERO, ground_enabled=False))


def geometry_cut(w, geometry):
    assert w.version == 2 and w.dt == DT and w.environment.gravity == ZERO
    assert not w.environment.ground_enabled and tuple(w.definitions) == ("box",)
    assert tuple(o.id for o in w.objects) in (IDS, ("B",))
    d = w.definitions["box"]
    p, = d.parts
    assert not d.joints and not d.emotion_motors and p.id == "body" and p.primitive == "box"
    assert p.visible and p.collision and p.half == HALF and p.offset == p.rotation == ZERO
    assert p.joint is None and p.mesh is None and p.sdf is None
    out = {}
    for o in w.objects:
        assert o.kind == "box" and o.mass == 1 and o.restitution == 0 and o.drive_acceleration == 64
        assert o.rotation == o.angular_velocity == ZERO and o.scale == (1.,)*3
        assert not o.motion_loop and not o.motors and not o.part_materials and not o.morph_weights
        if not o.dynamic:
            assert o.id=="D" and o.agent is None and not o.motion
        else:
            assert o.agent is not None and o.agent.mode == "idle" and not o.agent.memory and o.agent.decisions == 0
        pose, vel = tuple(map(q64, o.position)), tuple(map(q64, o.velocity))
        assert pose[1:] == (0, 64) and vel[1:] == (0, 0)
        surf, = geometry.surfaces(o, d)
        assert surf.visible and surf.collision and surf.primitive == "box"
        lo, hi = (tuple(map(q64, b)) for b in surf.bounds())
        assert (lo, hi) == tuple(tuple(v+n for v in pose) for n in (-8, 8))
        margins = tuple((min(hi[0], b[0])-max(lo[0], a[0]), min(hi[2], b[2])-max(lo[2], a[2]), lo[1]-b[1])
                        for a, b in REGIONS)
        geo = tuple(x > 0 and z > 0 and 0 <= y <= 8 for x, z, y in margins)
        reach = tuple(v and vel == REST for v in geo)
        assert sum(geo) <= 1 and sum(reach) <= 1, "ambiguous region"
        out[o.id] = dict(dynamic=o.dynamic, pose=pose, vel=vel, aabb=(lo, hi), margins=margins, geo=geo, reach=reach,
                         hex=tuple(float(v).hex() for v in (*o.position, *o.velocity)))
    assert out["B"]["dynamic"]
    if "D" in out:
        assert out["D"]["pose"]==(16,0,64) and out["D"]["vel"]==REST and out["B"]["aabb"][1][0]<=out["D"]["aabb"][0][0]
    return out


def ray_value(w,g,root,t,c):
    audit=[]
    try:
        b,=tuple(o for o in w.objects if o.id=='B'); origin=np.array(b.position,dtype=float); direction=np.array([[1.,0.,0.]])
        assert origin.shape==(3,) and np.isfinite(origin).all() and not w.environment.ground_enabled
        best=float('inf'); surface_count=0
        for o in w.objects:
            if o is b: continue
            surfaces=g.surfaces(o,w.definitions[o.kind]); assert len(surfaces)==len(w.definitions[o.kind].parts)==1
            for s in surfaces:
                assert s.collision and s.primitive=='box' and np.isfinite(s.center).all() and np.isfinite(s.rotation).all() and np.isfinite(s.half).all() and (s.half>0).all()
                lo,hi=s.bounds(); assert np.isfinite(lo).all() and np.isfinite(hi).all() and np.all(hi>lo) and np.any((origin<lo)|(origin>hi))
                c['box_call']+=1; surface_count+=1
                hit=ReferenceRenderer.hit(s,origin,direction)[0]; assert hit.shape==(1,)
                dist=float(hit[0]); assert np.isposinf(dist) or (np.isfinite(dist) and dist>1e-5)
                audit.append((o.id,o.dynamic,tuple(map(q64,lo)),tuple(map(q64,hi)),dist.hex()))
                if 0<dist<=1.: best=min(best,dist)
        value=('HIT',q64(best)) if np.isfinite(best) else CLEAR
        assert value in (HIT,CLEAR)
        c['ray_scan']+=1; c['ray_hit' if value[0]=='HIT' else 'ray_clear']+=1
        emit('ray_scan',root=root,tick=t,source='INIT' if t==0 else 'committed_world',origin_hex=tuple(float(v).hex() for v in origin),direction=(1,0,0),range_q=64,census=tuple(o.id for o in w.objects),surfaces=surface_count,witnesses=audit,value=value)
        return value
    except Exception:
        emit('ray_invalid',root=root,tick=t,raw=D.raw_hex(w),partial=audit,next='UNKNOWN'); raise

def own(i,t,cut,l,cmd,report,ray):
    k=IDS.index(i); a=cut[i]
    stocks=tuple(v if r else None for v,r in zip((l.left,l.right),a['reach'],strict=True)) if i=='B' else (None,None)
    return check_own(Own(i,t,l.reserve[k],l.registry[k][2] is None,a['pose'],a['vel'],stocks,ray if i=='B' else None,cmd,*report))

def settle(l,accepted,src,after,t,delay):
    s=ledger_ok(l); events=[]; reports={}; assert tuple(p.id for p in accepted)==(IDS if l.registry==LIVE else ('B',))
    for p in accepted:
        i=p.id; a,b=src[i],after[i]
        assert a['dynamic'] and b['dynamic'] and (p.source.pose,p.source.velocity)==(a['pose'],a['vel'])
        if p.command=='MOVE+':
            assert i=='B' and a['pose']==(0,0,64) and a['vel']==REST and b['pose']==(2,0,64) and b['vel']==MOVING and b['reach']==(False,False)
            reports[i]=('MOVED',0)
        elif p.command=='H':
            assert a['pose']==b['pose'] and b['vel']==REST
            reports[i]=('HELD' if a['vel']==REST else 'BRAKED',0)
        else:
            assert i=='B' and p.command=='COLLECT' and a['pose']==b['pose'] and a['vel']==b['vel']==REST and a['reach']==b['reach']==(False,True) and p.source.local_stock==(None,l.right) and l.right>0
    for p in accepted:
        i=p.id
        if i=='B':
            s=ledger_ok(s._replace(reserve=(s.reserve[0]-1,s.reserve[1]),spent=s.spent+1))
        else:
            assert t==1 and s.registry==LIVE and s.reserve[1]-1==0 and s.locked==0 and s.body[1]==2 and p.command=='H' and reports[i]==('HELD',0)
            s=ledger_ok(s._replace(reserve=(s.reserve[0],0),body=(s.body[0],0),locked=s.body[1],spent=s.spent+1,registry=DEAD))
            reports[i]=('EXPIRED',0)
        events.append(('upkeep',i,1,s))
        if i=='D': events.append(('expiry',i,2,s))
    for p in accepted:
        if p.command=='COLLECT':
            assert p.id=='B' and s.right>0
            s=ledger_ok(s._replace(reserve=(s.reserve[0]+1,s.reserve[1]),right=s.right-1))
            reports['B']=('COLLECT_GRANTED',1); events.append(('collection','B','R',1,s))
    death=s.registry[1][2]
    if s.locked and death is not None and t-death>=delay:
        assert 'D' in after and not after['D']['dynamic'] and after['D']['reach']==(False,True) and src['D']==after['D']
        s=ledger_ok(s._replace(locked=s.locked-1,right=s.right+1)); events.append(('release','D','R',1,s))
    assert set(reports)=={p.id for p in accepted} and s.spent-l.spent==len(accepted)
    return s,events,reports

def topology(returned,l,s):
    before=returned.model_dump_json(); change=None; payload=returned.model_dump()
    if l.registry==LIVE and s.registry==DEAD:
        assert s.locked==2 and tuple(o.id for o in returned.objects)==IDS
        marker=payload['objects'][1]; assert marker['dynamic'] and marker['agent'] is not None
        marker.update(dynamic=False,agent=None,motion=[]); change='convert'
    elif l.locked>0 and s.locked==0:
        assert s.registry==DEAD and tuple(o.id for o in returned.objects)==IDS and not returned.objects[1].dynamic and returned.objects[1].agent is None and not returned.objects[1].motion
        payload['objects']=payload['objects'][:1]; change='remove'
    result=D.World.model_validate(payload) if change else returned
    assert returned.model_dump_json()==before and result.model_dump()==payload and result.objects[0].model_dump()==returned.objects[0].model_dump()
    assert tuple(o.id for o in result.objects)==(IDS if s.registry==LIVE or s.locked else ('B',))
    if len(result.objects)==2: assert result.objects[1].dynamic==(s.registry==LIVE)
    return result,change

def invoke_hook(kind, hook, packet, gate, route, counts, times):
    """One exact typed argument, after caller's actual acceptance or commit."""
    if hook is None:
        return
    before = gate.state()
    counts[kind] += 1
    start = now()
    try:
        assert hook(packet) is None
    except Exception:
        emit(kind+"_failure", root=gate.root, tick=gate.t, route=route, packet=packet)
        raise
    elapsed = now()-start
    times["hook_ns"] += elapsed
    assert gate.state() == before
    emit(kind, root=gate.root, tick=gate.t, route=route, packet=packet,
         invocation=counts[kind], hook_ns=elapsed)


def invoke(gate, route, selector, accepted_hook, counts, times):
    start = now()
    packet = gate.view(route)
    before = gate.state()
    assert route not in gate.accepted and not gate.sealed and not gate.settled
    times["admit_ns"] += now()-start
    counts["callback"] += 1
    counts["callback_"+route] += 1
    start = now()
    try:
        command = selector(packet)
    except Exception:
        emit("callback_failure", root=gate.root, tick=gate.t, route=route, source=packet)
        raise
    elapsed = now()-start
    times["callback_ns"] += elapsed
    start = now()
    assert gate.state() == before and packet is gate.view(route)
    if type(command) is not str or command not in COMMANDS:
        emit("callback_invalid", root=gate.root, tick=gate.t, route=route, source=packet)
        raise Rejected("ILLEGAL_COMMAND")
    proposal = Proposal(route, packet.tick, command, packet)
    emit("callback", root=gate.root, tick=gate.t, route=route, source=packet,
         returned_command=command, invocation=counts["callback"], callback_ns=elapsed)
    admitted = gate.submit(route, proposal)
    assert admitted is proposal is gate.accepted[route]
    counts["proposal"] += 1
    counts["init_source" if gate.t == 1 else "continuity"] += 1
    times["admit_ns"] += now()-start
    emit("accepted", root=gate.root, tick=gate.t, route=route, proposal=admitted)
    invoke_hook("bind", accepted_hook, admitted, gate, route, counts, times)


def run_world(scenario,actor_b,*,label,actor_d=hold_d,on_accepted,on_commit):
    assert scenario in ('early','late') and type(label) is str and 1<=len(label)<=32
    root=(scenario,label); delay={'early':1,'late':5}[scenario]
    selectors={'B':actor_b,'D':actor_d}; accepts=dict(on_accepted); receives=dict(on_commit)
    for table in (selectors,accepts,receives): assert set(table)==set(IDS) and all(callable(h) for h in table.values())
    c,tm=Counter(init=2),Counter(); wall=now(); w,g=world_for(),D.ReferenceGeometry(); physics=D.ReferencePhysics(g)
    l=ledger_ok(Ledger((8,1),(2,2),0,0,0,0,LIVE)); cut=geometry_cut(w,g)
    assert cut['B']['pose']==(0,0,64) and cut['B']['vel']==REST and cut['D']['dynamic'] and cut['D']['reach']==(False,True)
    c['physical_appearance']+=len(cut); c['ledger_appearance']+=1
    emit('init_world',stage='W02-K',root=root,physical=cut,ledger=l)
    ray=ray_value(w,g,root,0,c); current={i:own(i,0,cut,l,'INIT',('NONE',0),ray) for i in IDS}
    init=dict(current); history=[]; emit('init_packets',root=root,own=tuple(current.values()))
    for t in range(1,8):
        try:
            source_dump=w.model_dump_json(); source=geometry_cut(w,g); assert source==cut
            active=tuple(i for i,_,death in l.registry if death is None); assert tuple(current)==active
            gate=Gate(root,t,current)
            for i in active:
                f=current[i]; assert f is (init[i] if t==1 else history[-1][1][0]) and f==own(i,t-1,source,l,f.previous,(f.outcome,f.amount),ray)
                invoke(gate,i,selectors[i],accepts[i],c,tm)
            accepted=gate.seal(); assert tuple(p.id for p in accepted)==active and all(p.source is current[p.id] for p in accepted)
            commands={p.id:p.command for p in accepted}
            c['precommit']+=1; c['physical_appearance']+=len(source); c['ledger_appearance']+=1
            emit('precommit',root=root,tick=t,physical=source,ledger=l,proposals=accepted)
            target=w.model_copy(deep=True)
            for o in target.objects:
                if o.id in commands:
                    assert o.dynamic; o.motion_start=(t-1)*DT
                    o.motion=[D.Keyframe(time=0,velocity=(1.,0.,0.) if commands[o.id]=='MOVE+' else ZERO)]
                else: assert o.id=='D' and not o.dynamic and o.agent is None and not o.motion
            target_dump=target.model_dump_json(); c['solver_call']+=1
            emit('solver_start',root=root,tick=t,commands=commands,call=c['solver_call'])
            start=now(); returned=physics.step(target,(t-1)*DT); solver_ns=now()-start; tm['solver_ns']+=solver_ns; c['solver']+=1
            assert w.model_dump_json()==source_dump and target.model_dump_json()==target_dump
            try: after=geometry_cut(returned,g)
            except Exception:
                emit('invalid_solver_return',root=root,tick=t,raw=D.raw_hex(returned),next='UNKNOWN'); raise
            assert tuple(source)==tuple(after)
            if 'D' in source and not source['D']['dynamic']: assert w.objects[1].model_dump()==returned.objects[1].model_dump()
            c['object_step']+=len(after); c['inert_step']+=len(after)-len(active); c['physical_appearance']+=len(after)
            emit('solver_return',root=root,tick=t,physical=after,solver_ns=solver_ns)
            staged,events,reports=settle(l,accepted,source,after,t,delay)
            candidate,change=topology(returned,l,staged); nextcut=geometry_cut(candidate,g)
            assert source_dump==w.model_dump_json() and nextcut['B']==after['B']
            if change=='convert': assert {**after['D'],'dynamic':False}==nextcut['D']
            if change=='remove': assert 'D' in after and 'D' not in nextcut
            for e in events: c[e[0]]+=1; c['ledger_appearance']+=1
            emit('settlement',root=root,tick=t,events=events,reports=reports)
            w,l,cut=candidate,staged,nextcut
            c['world_commit']+=1; c['physical_appearance']+=len(cut); c['ledger_appearance']+=1
            if change: c[change]+=1
            emit('world_commit',root=root,tick=t,physical=cut,ledger=l,topology=change)
            ray=ray_value(w,g,root,t,c)
            fresh={i:own(i,t,cut if i=='B' else after,l,commands[i],reports[i],ray) for i in active}
            gate.finish(fresh); assert gate.settled
            delivered=tuple(actor_view(i,fresh[i]) for i in active)
            current={i:fresh[i] for i in active if fresh[i].alive}
            history.append((accepted,delivered)); c['commit']+=1; c['fresh']+=len(delivered)
            emit('commit',root=root,tick=t,fresh=delivered,active_next=tuple(current))
            for i,f in zip(active,delivered,strict=True):
                assert f is fresh[i]; invoke_hook('receive',receives[i],f,gate,i,c,tm)
                c['terminal_receive']+=int(t==7 or not f.alive); c[commands[i]]+=1; c[f.outcome]+=1
        except Exception:
            emit('incomplete',root=root,tick=t,actual_world_commits=c['world_commit'],actor_commits=c['commit'],next='UNKNOWN'); raise
    assert c['callback']==c['proposal']==c['bind']==c['receive']==c['fresh']==8 and c['callback_B']==7 and c['callback_D']==1
    assert c['solver_call']==c['solver']==c['world_commit']==c['commit']==c['precommit']==7 and c['init_source']==2 and c['continuity']==6 and c['terminal_receive']==2
    tm['residual_ns']=now()-wall-sum(tm.values()); assert tm['residual_ns']>=0
    emit('close',root=root,ledger=l,counts=c,cost=tm,next='UNKNOWN')
    return dict(init_b=init['B'],init_d=init['D'],history=history,ledger=l,counts=c,times=tm)

def assess_arm(arm,result):
    assert arm in ('early','late'); early=arm=='early'; rows=result['history']; assert len(rows)==7
    prev={'B':result['init_b'],'D':result['init_d']}; bseq=[]; cmds=[]; travel=0; dterm=None
    for t,(accepted,fresh) in enumerate(rows,1):
        ids=IDS if t==1 else ('B',); assert tuple(p.id for p in accepted)==tuple(f.id for f in fresh)==ids
        for p,f in zip(accepted,fresh,strict=True):
            assert p.source is prev[p.id] and check_own(p.source).tick==p.tick==t-1 and check_own(f).tick==t and f.previous==p.command and p.command in allowed_commands(p.source) and f.reserve==p.source.reserve-1+f.amount
            if f.id=='B':
                bseq.append(f); cmds.append(p.command); travel+=abs(f.pose[0]-p.source.pose[0])
            else: dterm=f
        prev={f.id:f for f in fresh if f.alive}
    l=ledger_ok(result['ledger']); c=result['counts']; grant=sum(f.amount for f in bseq); rays=tuple(f.ray for f in bseq)
    actual=(tuple(cmds),tuple(f.outcome for f in bseq),tuple(f.local_stock for f in bseq),tuple(f.pose[0] for f in bseq),tuple(f.velocity for f in bseq),tuple(f.reserve for f in bseq),rays,travel,grant,l)
    held=('HELD',); stock=((0,None),); h=('H',)
    expected=(h*3+('MOVE+','H','COLLECT','COLLECT') if early else h*7,
      held*3+('MOVED','BRAKED','COLLECT_GRANTED','COLLECT_GRANTED') if early else held*7,
      stock*3+((None,None),(None,2),(None,1),(None,0)) if early else stock*7,
      (0,0,0,2,2,2,2) if early else (0,)*7,
      (REST,REST,REST,MOVING,REST,REST,REST) if early else (REST,)*7,
      (7,6,5,4,3,3,3) if early else (7,6,5,4,3,2,1),
      (HIT,)*2+(CLEAR,)*5 if early else (HIT,)*6+(CLEAR,),2 if early else 0,2 if early else 0,
      Ledger((3 if early else 1,0),(2,0),0,0 if early else 2,0,8,DEAD))
    counts=dict(callback=8,callback_B=7,callback_D=1,proposal=8,bind=8,fresh=8,receive=8,commit=7,world_commit=7,precommit=7,solver=7,solver_call=7,init=2,init_source=2,continuity=6,terminal_receive=2,object_step=10 if early else 14,inert_step=2 if early else 6,physical_appearance=31 if early else 43,ledger_appearance=28 if early else 26,ray_scan=8,ray_hit=3 if early else 7,ray_clear=5 if early else 1,box_call=3 if early else 7,upkeep=8,expiry=1,release=2,collection=2 if early else 0,convert=1,remove=1,H=5 if early else 8,HELD=3 if early else 7,BRAKED=int(early),MOVED=int(early),EXPIRED=1,COLLECT=2 if early else 0,COLLECT_GRANTED=2 if early else 0)
    counts['MOVE+']=int(early)
    matched=actual==expected and not dterm.alive and dterm.tick==1 and dterm.outcome=='EXPIRED' and dterm.ray is None and all(c[k]==v for k,v in counts.items()) and result['init_b'].ray==HIT and all(f.alive for f in bseq)
    return dict(arm=arm,predicted_match=matched,commands=tuple(cmds),outcomes=actual[1],stocks=actual[2],rays=rays,travel_q=travel,grant=grant,final_ledger=l,counts=c)

def assess_pair(early,late):
    a,b=early['history'],late['history']; assert len(a)==len(b)==7
    x,y=a[2][1][0],b[2][1][0]
    return (early['init_b']==late['init_b'] and all(a[j][0][0]==b[j][0][0] for j in range(3)) and all(a[j][1][0]==b[j][1][0] for j in range(2)) and x.ray==CLEAR and y.ray==HIT and x._replace(ray=HIT)==y and a[3][0][0].source is x and b[3][0][0].source is y)

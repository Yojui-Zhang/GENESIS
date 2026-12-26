"""W02-L unrun joint world provider; no child policy or runner."""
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
spec = spec_from_file_location("_genesis_rd02_w02l_frozen_w02d", D_PATH)
assert spec is not None and spec.loader is not None and spec.name not in sys.modules
D = module_from_spec(spec)
sys.modules[spec.name] = D
spec.loader.exec_module(D)
from typing import NamedTuple
REST,MOVING,ZERO,DT,HALF=D.REST,D.MOVING,D.ZERO,D.DT,D.HALF
emit,Rejected,q64,now=D.emit,D.Rejected,D.q64,time.perf_counter_ns

PARENTS=('A','B')
IDS=PARENTS+('C',)
POS={'A':(0,0,64),'B':(22,0,64),'C':(11,20,64)}
REGIONS=(((-19,-8,56),(5,8,72)),((19,-8,56),(41,8,72)))
REGION_IDS=('L','R')
COMMANDS=('H','BIRTH','MOVE+','COLLECT')
BASE_REGISTRY=(('A',0,()),('B',0,()))
BORN_REGISTRY=BASE_REGISTRY+(('C',1,PARENTS),)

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
    spent: int
    registry: tuple

def ledger_ok(l):
    assert type(l) is Ledger and type(l.reserve) is type(l.body) is tuple and len(l.reserve)==len(l.body)==3
    cells=(*l.reserve,*l.body,l.left,l.right,l.spent)
    assert all(type(v) is int and v>=0 for v in cells) and sum(cells)==22
    assert l.registry in (BASE_REGISTRY,BORN_REGISTRY) and l.left+l.right<=2
    active=PARENTS if l.registry==BASE_REGISTRY else IDS
    assert tuple(r[0] for r in l.registry)==active
    assert all(l.reserve[IDS.index(i)]>0 and l.body[IDS.index(i)]==2 for i in active)
    if 'C' not in active: assert (l.reserve[2],l.body[2])==(0,0)
    return l

def check_own(p):
    if not (type(p) is Own and type(p.id) is str and p.id in IDS and type(p.tick) is int and 0<=p.tick<=4 and type(p.reserve) is int and p.reserve>0 and p.alive is True and D.int_tuple(p.pose,3) and D.int_tuple(p.velocity,3) and type(p.local_stock) is tuple and len(p.local_stock)==2 and all(v is None or type(v) is int and 0<=v<=2 for v in p.local_stock) and p.ray is None and type(p.previous) is type(p.outcome) is str and type(p.amount) is int):
        raise Rejected('SCHEMA')
    t,x,v,s=p.tick,p.pose[0],p.velocity,p.local_stock
    k=p.previous,p.outcome,p.amount
    init=('INIT','NONE',0); held=('H','HELD',0)
    if p.id in PARENTS:
        ok=(p.pose==POS[p.id] and v==REST and s==(None,None) and ((t==0 and p.reserve==8 and k==init) or (t==1 and ((p.reserve==4 and k==('BIRTH','CREATED',3)) or (p.reserve==7 and k in (held,('BIRTH','UNMATCHED',0))))) or (2<=t<=4 and p.reserve==5-t and k==held)))
    elif p.pose[1:]!=(20,64) or not 1<=t<=4 or not 5-t<=p.reserve<=4:
        ok=False
    elif t==1:
        ok=x==11 and v==REST and s in ((2,None),(0,None)) and p.reserve==4 and k==init
    elif x==11 and v==REST and s[0] is not None and s[1] is None:
        ok=k==held or (k==('COLLECT','COLLECT_GRANTED',1) and s[0]<=1)
    elif x==13 and v==MOVING:
        ok=t==2 and s==(None,None) and p.reserve==3 and k==('MOVE+','MOVED',0)
    elif x==13 and v==REST and s[0] is None and s[1] is not None:
        ok=(t==3 and s[1] in (0,2) and p.reserve==2 and k==('H','BRAKED',0)) or (t==4 and ((p.reserve==1 and k==held) or (p.reserve==2 and s[1]<=1 and k==('COLLECT','COLLECT_GRANTED',1))))
    else: ok=False
    if not ok: raise Rejected('OWN_DOMAIN')
    return p

def actor_view(route,p):
    assert check_own(p).id==route and not hasattr(p,'__dict__')
    return p

def allowed_commands(p):
    check_own(p)
    if p.tick==4: raise Rejected('TERMINAL')
    if p.id in PARENTS:
        if p.tick==0: return ('H','BIRTH')
        if p.tick==1 and p.outcome!='CREATED': raise Rejected('NONCONSENT_STOP')
        return ('H',)
    commands=['H']
    if p.velocity==REST:
        if p.pose[0]==11 and p.reserve>=4 and 4-p.tick>=3: commands.append('MOVE+')
        if any(v is not None and v>0 for v in p.local_stock): commands.append('COLLECT')
    return tuple(commands)

class Gate:
    """L active-set admission; no unborn or closed route."""
    def __init__(self, root, t, sources):
        self.root, self.t = root, t
        self.sources = dict(sources)
        assert 1 <= t <= 4 and tuple(self.sources) == (PARENTS if t == 1 else IDS)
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
            assert f.reserve == p.source.reserve-1+(-f.amount if f.outcome=='CREATED' else f.amount)
        self.settled = True


def create_box(i):
    return D.Object(id=i,kind='box',position=tuple(v/64 for v in POS[i]),velocity=ZERO,angular_velocity=ZERO,mass=1,restitution=0,drive_acceleration=64,agent=D.AgentState(mode='idle',memory=()))

def world_for():
    return D.World(definitions={'box':D.Definition(parts=[D.Part(id='body',primitive='box',half=HALF)])},objects=[create_box(i) for i in PARENTS],dt=DT,environment=D.Environment(gravity=ZERO,ground_enabled=False))

def geometry_cut(w,geometry):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO
    assert not w.environment.ground_enabled and tuple(w.definitions)==('box',)
    assert tuple(o.id for o in w.objects) in (PARENTS,IDS)
    d=w.definitions['box']; p,=d.parts
    assert not d.joints and not d.emotion_motors and p.id=='body' and p.primitive=='box'
    assert p.visible and p.collision and p.half==HALF and p.offset==p.rotation==ZERO
    assert p.joint is None and p.mesh is None and p.sdf is None
    out={}
    for o in w.objects:
        assert o.kind=='box' and o.dynamic and o.mass==1 and o.restitution==0 and o.drive_acceleration==64
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3
        assert not o.motion_loop and not o.motors and not o.part_materials and not o.morph_weights
        assert o.agent is not None and o.agent.mode=='idle' and not o.agent.memory and o.agent.decisions==0
        pose,vel=tuple(map(q64,o.position)),tuple(map(q64,o.velocity))
        if o.id in PARENTS: assert pose==POS[o.id] and vel==REST
        else: assert pose[1:]==(20,64) and pose[0] in (11,13) and vel in (REST,MOVING)
        surf,=geometry.surfaces(o,d)
        assert surf.visible and surf.collision and surf.primitive=='box'
        lo,hi=(tuple(map(q64,b)) for b in surf.bounds())
        assert (lo,hi)==tuple(tuple(v+n for v in pose) for n in (-8,8))
        margins=tuple((min(hi[0],b[0])-max(lo[0],a[0]),min(hi[2],b[2])-max(lo[2],a[2]),lo[1]-b[1]) for a,b in REGIONS)
        geo=tuple(x>0 and z>0 and 0<=y<=8 for x,z,y in margins)
        reach=tuple(v and vel==REST for v in geo)
        assert sum(geo)<=1 and sum(reach)<=1
        if o.id in PARENTS: assert reach==(False,False) and all(m[2]==-16 for m in margins)
        else: assert geo==((True,False) if pose[0]==11 else (False,True)) and all(m[2]==4 for m in margins)
        out[o.id]=dict(dynamic=o.dynamic,pose=pose,vel=vel,aabb=(lo,hi),margins=margins,geo=geo,reach=reach,hex=tuple(float(v).hex() for v in (*o.position,*o.velocity)))
    assert out['B']['aabb'][0][0]-out['A']['aabb'][1][0]==6
    if 'C' in out:
        assert all(out['C']['aabb'][0][1]-out[i]['aabb'][1][1]==4 for i in PARENTS)
    return out

def own(i,t,cut,l,cmd,report):
    a=cut[i]; stock=tuple(v if r else None for v,r in zip((l.left,l.right),a['reach'],strict=True))
    assert any(r[0]==i for r in l.registry)
    return check_own(Own(i,t,l.reserve[IDS.index(i)],True,a['pose'],a['vel'],stock,None,cmd,*report))

def pair_eligible(src,after):
    for cut in (src,after):
        alo,ahi=cut['A']['aabb']; blo,bhi=cut['B']['aabb']
        if not(0<=blo[0]-ahi[0]<=8 and all(min(ahi[j],bhi[j])-max(alo[j],blo[j])>0 for j in (1,2))): return False
    return all(src[i]['pose']==after[i]['pose'] and src[i]['vel']==after[i]['vel']==REST for i in PARENTS)

def debit(l,i,delta,**kw):
    reserve=list(l.reserve); reserve[IDS.index(i)]+=delta
    return ledger_ok(l._replace(reserve=tuple(reserve),**kw))

def settle(l,accepted,src,after,t):
    s=ledger_ok(l); events=[]; reports={}; target=None
    assert tuple(p.id for p in accepted)==tuple(r[0] for r in l.registry)==tuple(src)==tuple(after)
    for p in accepted:
        i=p.id; a,b=src[i],after[i]
        assert a['dynamic'] and b['dynamic'] and (p.source.pose,p.source.velocity)==(a['pose'],a['vel'])
        assert p.source==own(i,t-1,src,l,p.source.previous,(p.source.outcome,p.source.amount))
        if p.command=='MOVE+':
            assert i=='C' and a['pose']==POS['C'] and a['vel']==REST and b['pose']==(13,20,64) and b['vel']==MOVING and b['reach']==(False,False)
            assert all(cut['C']['aabb'][0][1]-cut[j]['aabb'][1][1]==4 for cut in (src,after) for j in PARENTS)
            reports[i]=('MOVED',0)
        elif p.command in ('H','BIRTH'):
            assert a['pose']==b['pose'] and b['vel']==REST
            if p.command=='BIRTH': assert i in PARENTS and t==1 and a['vel']==REST
            reports[i]=('HELD' if a['vel']==REST else 'BRAKED',0)
        else:
            assert i=='C' and p.command=='COLLECT' and a['pose']==b['pose'] and a['vel']==b['vel']==REST
            regions=tuple(r for r,u,v in zip(REGION_IDS,a['reach'],b['reach'],strict=True) if u and v)
            assert len(regions)==1 and target is None; target=regions[0]
            assert (l.left if target=='L' else l.right)>0
    for p in accepted:
        s=debit(s,p.id,-1,spent=s.spent+1); events.append(('upkeep',p.id,1,s))
    if target is not None:
        field='left' if target=='L' else 'right'
        assert getattr(s,field)>0
        s=debit(s,'C',1,**{field:getattr(s,field)-1})
        reports['C']=('COLLECT_GRANTED',1); events.append(('collection','C',target,1,s))
    offers=tuple(p.id for p in accepted if p.command=='BIRTH')
    if offers:
        assert t==1 and s.registry==BASE_REGISTRY and all(r[0]!='C' for r in s.registry)
        if offers==PARENTS:
            assert pair_eligible(src,after) and all(s.reserve[IDS.index(i)]>3 for i in offers)
            assert s.reserve[2]==s.body[2]==0 and 'C' not in src and 'C' not in after
            s=ledger_ok(s._replace(reserve=(s.reserve[0]-3,s.reserve[1]-3,4),body=(2,2,2),registry=BORN_REGISTRY))
            reports.update({i:('CREATED',3) for i in offers}); events.append(('birth',offers,'CREATED','C',(3,3),s))
        else:
            assert len(offers)==1
            reports[offers[0]]=('UNMATCHED',0); events.append(('birth',offers,'UNMATCHED',None,(0,0),s))
    assert set(reports)=={p.id for p in accepted} and s.spent-l.spent==len(accepted)
    return s,events,reports

def topology(returned,l,s):
    before=returned.model_dump_json(); payload=returned.model_dump(); change=None
    if s.registry!=l.registry:
        assert l.registry==BASE_REGISTRY and s.registry==BORN_REGISTRY and tuple(o.id for o in returned.objects)==PARENTS
        child=create_box('C'); assert child.agent.memory==() and child.agent.decisions==0 and not child.motion
        payload['objects'].append(child.model_dump()); change='birth_add'
    result=D.World.model_validate(payload) if change else returned
    assert returned.model_dump_json()==before and result.model_dump()==payload
    assert [o.model_dump_json() for o in result.objects[:len(returned.objects)]]==[o.model_dump_json() for o in returned.objects]
    assert tuple(o.id for o in result.objects)==tuple(r[0] for r in s.registry)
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
    counts["init_source" if packet.previous=="INIT" else "continuity"] += 1
    times["admit_ns"] += now()-start
    emit("accepted", root=gate.root, tick=gate.t, route=route, proposal=admitted)
    invoke_hook("bind", accepted_hook, admitted, gate, route, counts, times)


def run_world(scenario,actor_a,actor_b,*,label,on_init,on_accepted,on_commit,mount_c):
    assert scenario in ('local','remote') and type(label) is str and 1<=len(label)<=32 and callable(mount_c)
    root=(scenario,label)
    selectors={'A':actor_a,'B':actor_b}; mounts=dict(on_init); accepts=dict(on_accepted); receives=dict(on_commit)
    for table in (selectors,mounts,accepts,receives): assert set(table)==set(PARENTS) and all(callable(h) for h in table.values())
    c,tm=Counter(),Counter(); wall=now(); w,g=world_for(),D.ReferenceGeometry(); physics=D.ReferencePhysics(g)
    l=ledger_ok(Ledger((8,8,0),(2,2,0),2 if scenario=='local' else 0,0 if scenario=='local' else 2,0,BASE_REGISTRY)); cut=geometry_cut(w,g)
    assert tuple(cut)==PARENTS and all(cut[i]['pose']==POS[i] and cut[i]['vel']==REST and cut[i]['reach']==(False,False) for i in PARENTS)
    c['physical_appearance']+=len(cut); c['ledger_appearance']+=1
    emit('init_world',stage='W02-L',root=root,physical=cut,ledger=l)
    current={i:own(i,0,cut,l,'INIT',('NONE',0)) for i in PARENTS}
    init=dict(current); history=[]
    for i in PARENTS:
        packet=actor_view(i,current[i]); before=w.model_dump_json(); c['init']+=1; start=now()
        try: assert mounts[i](packet) is None
        except Exception:
            emit('mount_failure',root=root,tick=0,route=i,packet=packet,next='UNKNOWN'); raise
        elapsed=now()-start; tm['hook_ns']+=elapsed
        assert w.model_dump_json()==before and current[i] is init[i] is packet
        emit('mount',root=root,tick=0,route=i,packet=packet,invocation=c['init'],hook_ns=elapsed)
    nonconsent=False
    for t in range(1,5):
        try:
            source_dump=w.model_dump_json(); source=geometry_cut(w,g); assert source==cut
            active=tuple(r[0] for r in l.registry); assert tuple(current)==tuple(source)==active
            assert set(selectors)==set(accepts)==set(receives)==set(active)
            gate=Gate(root,t,current)
            prior={f.id:f for f in history[-1][1]} if history else {}
            for i in active:
                f=current[i]; expected=init[i] if f.previous=='INIT' else prior[i]
                assert f is expected and f==own(i,t-1,source,l,f.previous,(f.outcome,f.amount))
                invoke(gate,i,selectors[i],accepts[i],c,tm)
            accepted=gate.seal(); assert tuple(p.id for p in accepted)==active and all(p.source is current[p.id] for p in accepted)
            commands={p.id:p.command for p in accepted}
            c['precommit']+=1; c['physical_appearance']+=len(source); c['ledger_appearance']+=1
            emit('precommit',root=root,tick=t,physical=source,ledger=l,proposals=accepted)
            target=w.model_copy(deep=True)
            for o in target.objects:
                assert o.id in commands and o.dynamic
                o.motion_start=(t-1)*DT; o.motion=[D.Keyframe(time=0,velocity=(1.,0.,0.) if commands[o.id]=='MOVE+' else ZERO)]
            target_dump=target.model_dump_json(); c['solver_call']+=1
            emit('solver_start',root=root,tick=t,commands=commands,call=c['solver_call'])
            start=now(); returned=physics.step(target,(t-1)*DT); solver_ns=now()-start; tm['solver_ns']+=solver_ns; c['solver']+=1
            assert w.model_dump_json()==source_dump and target.model_dump_json()==target_dump
            try: after=geometry_cut(returned,g)
            except Exception:
                emit('invalid_solver_return',root=root,tick=t,raw=D.raw_hex(returned),next='UNKNOWN'); raise
            assert tuple(source)==tuple(after)
            c['object_step']+=len(after); c['physical_appearance']+=len(after)
            emit('solver_return',root=root,tick=t,physical=after,solver_ns=solver_ns)
            staged,events,reports=settle(l,accepted,source,after,t)
            candidate,change=topology(returned,l,staged); nextcut=geometry_cut(candidate,g)
            assert source_dump==w.model_dump_json() and all(nextcut[i]==after[i] for i in active)
            if change: assert t==1 and change=='birth_add' and active==PARENTS and tuple(nextcut)==IDS and nextcut['C']['pose']==POS['C'] and nextcut['C']['vel']==REST
            else: assert tuple(nextcut)==active
            for e in events: c[e[0]]+=1; c['ledger_appearance']+=1
            emit('settlement',root=root,tick=t,events=events,reports=reports,pair_gate=pair_eligible(source,after) if t==1 else None)
            fresh={i:own(i,t,nextcut,staged,commands[i],reports[i]) for i in active}
            gate.finish(fresh); assert gate.settled
            w,l,cut=candidate,staged,nextcut
            c['world_commit']+=1; c['physical_appearance']+=len(cut); c['ledger_appearance']+=1
            if change: c[change]+=1
            emit('world_commit',root=root,tick=t,physical=cut,ledger=l,topology=change)
            delivered=tuple(actor_view(i,fresh[i]) for i in active)
            current=dict(fresh); history.append((accepted,delivered)); c['commit']+=1; c['fresh']+=len(delivered)
            emit('commit',root=root,tick=t,fresh=delivered,active_next=tuple(r[0] for r in l.registry),mounted_current=tuple(current),new_mount_pending=bool(change))
            for i,f in zip(active,delivered,strict=True):
                assert f is fresh[i]; invoke_hook('receive',receives[i],f,gate,i,c,tm)
                c['terminal_receive']+=int(t==4); c[commands[i]]+=1; c[f.outcome]+=1
            if change:
                assert 'C' not in init and 'C' not in current and 'C' not in selectors and gate.settled
                packet=actor_view('C',own('C',t,cut,l,'INIT',('NONE',0)))
                before=w.model_dump_json(); sealed=gate.state(); c['init']+=1; start=now()
                try:
                    routes=mount_c(packet)
                    assert type(routes) is tuple and len(routes)==3 and all(callable(h) for h in routes)
                except Exception:
                    emit('mount_failure',root=root,tick=t,route='C',packet=packet,next='UNKNOWN'); raise
                elapsed=now()-start; tm['hook_ns']+=elapsed
                assert w.model_dump_json()==before and gate.state()==sealed
                selectors['C'],accepts['C'],receives['C']=routes
                current['C']=init['C']=packet
                emit('mount',root=root,tick=t,route='C',packet=packet,invocation=c['init'],hook_ns=elapsed)
            elif t==1:
                assert l.registry==BASE_REGISTRY and tuple(current)==PARENTS
                nonconsent=True
                emit('nonconsent_stop',root=root,tick=t,commands=commands,ledger=l,next='UNKNOWN'); break
            assert tuple(current)==tuple(o.id for o in w.objects)==tuple(r[0] for r in l.registry)
        except Exception:
            emit('incomplete',root=root,tick=t,actual_world_commits=c['world_commit'],actor_commits=c['commit'],next='UNKNOWN'); raise
    if not nonconsent:
        assert c['callback']==c['proposal']==c['bind']==c['receive']==c['fresh']==11 and c['callback_A']==c['callback_B']==4 and c['callback_C']==3
        assert c['solver_call']==c['solver']==c['world_commit']==c['commit']==c['precommit']==4 and c['init']==c['init_source']==3 and c['continuity']==8 and c['terminal_receive']==3 and c['object_step']==11 and c['physical_appearance']==36
    else:
        assert len(history)==1 and c['init']==c['init_source']==2 and c['receive']==2 and c['world_commit']==c['commit']==1
    tm['residual_ns']=now()-wall-sum(tm.values()); assert tm['residual_ns']>=0
    emit('close',root=root,ledger=l,counts=c,cost=tm,next='UNKNOWN',nonconsent=nonconsent)
    return dict(init=init,history=history,ledger=l,counts=c,times=tm)


def assess_arm(arm, result):
    assert arm in ('local', 'remote')
    local = arm == 'local'
    init, rows = result['init'], result['history']
    l, counts = ledger_ok(result['ledger']), result['counts']
    assert tuple(init) in (('A', 'B'), ('A', 'B', 'C'))
    assert len(rows) == (4 if 'C' in init else 1)
    prev = {i: init[i] for i in ('A', 'B')}
    for i, f in init.items():
        assert check_own(f).id == i and f.tick == (1 if i == 'C' else 0)
        assert f.alive and (f.previous, f.outcome, f.amount) == ('INIT', 'NONE', 0)
    seq = {i: [] for i in ('A', 'B', 'C')}
    cmds = {i: [] for i in seq}
    travel = 0
    for t, (accepted, fresh) in enumerate(rows, 1):
        active = ('A', 'B') if t == 1 else ('A', 'B', 'C')
        assert tuple(prev) == tuple(p.id for p in accepted) == tuple(f.id for f in fresh) == active
        for p, f in zip(accepted, fresh, strict=True):
            assert p.source is prev[p.id] and check_own(p.source).tick == p.tick == t-1
            assert check_own(f).tick == t and f.id == p.id and f.previous == p.command
            assert f.alive and p.command in allowed_commands(p.source)
            d = -f.amount if f.outcome == 'CREATED' else f.amount if f.outcome == 'COLLECT_GRANTED' else 0
            assert f.reserve == p.source.reserve-1+d
            cmds[f.id].append(p.command)
            seq[f.id].append(f)
            if f.id == 'C':
                travel += abs(f.pose[0]-p.source.pose[0])
        prev = {f.id: f for f in fresh}
        if t == 1 and 'C' in init:
            assert all(f.outcome == 'CREATED' and f.amount == 3 for f in fresh)
            prev['C'] = init['C']
        elif t == 1:
            assert all(f.outcome != 'CREATED' and f.amount == 0 for f in fresh)
    cseq = seq['C']
    grant = sum(f.amount for f in cseq if f.outcome == 'COLLECT_GRANTED')
    report = dict(arm=arm, predicted_match=False, commands=tuple(cmds['C']),
                  outcomes=tuple(f.outcome for f in cseq), stocks=tuple(f.local_stock for f in cseq),
                  positions=tuple(f.pose for f in cseq), velocities=tuple(f.velocity for f in cseq),
                  reserves=tuple(f.reserve for f in cseq), travel_q=travel, grant=grant,
                  parent_commands={i: tuple(cmds[i]) for i in ('A', 'B')}, final_ledger=l, counts=counts)
    if 'C' not in init:
        return report  # real nonconsent t1 close; no C or t2 fabricated
    expected_c = (('COLLECT', 'COLLECT', 'H'), ('COLLECT_GRANTED', 'COLLECT_GRANTED', 'HELD'),
                  ((1,None), (0,None), (0,None)), ((11,20,64),)*3, (REST,)*3, (4,4,3), 0, 2) if local else (
                  ('MOVE+', 'H', 'COLLECT'), ('MOVED', 'BRAKED', 'COLLECT_GRANTED'),
                  ((None,None), (None,2), (None,1)), ((13,20,64),)*3, (MOVING,REST,REST), (3,2,2), 2, 1)
    actual_c = tuple(report[k] for k in ('commands','outcomes','stocks','positions','velocities','reserves','travel_q','grant'))
    parent_ok = all(tuple(cmds[i]) == ('BIRTH','H','H','H') and
                    tuple((f.outcome,f.amount) for f in seq[i]) == (('CREATED',3), ('HELD',0), ('HELD',0), ('HELD',0)) and
                    tuple(f.reserve for f in seq[i]) == (4,3,2,1) and
                    init[i].reserve == 8 and all(f.pose == init[i].pose and f.velocity == REST and f.local_stock == (None,None) and f.ray is None for f in [init[i], *seq[i]])
                    for i in ('A','B'))
    newborn = init['C']
    init_ok = (newborn.reserve == 4 and newborn.pose == (11,20,64) and newborn.velocity == REST and
               newborn.local_stock == ((2,None) if local else (0,None)) and newborn.ray is None)
    expected_ledger = Ledger((1,1,3 if local else 2),(2,2,2),0,0 if local else 1,11,BORN_REGISTRY)
    expected_counts = dict(callback=11,callback_A=4,callback_B=4,callback_C=3,proposal=11,
                           bind=11,fresh=11,receive=11,commit=4,world_commit=4,precommit=4,
                           solver=4,solver_call=4,init=3,init_source=3,continuity=8,terminal_receive=3,
                           object_step=11,physical_appearance=36,ledger_appearance=23 if local else 22,
                           upkeep=11,birth=1,collection=2 if local else 1,birth_add=1,
                           BIRTH=2,CREATED=2,H=7,HELD=7 if local else 6,BRAKED=0 if local else 1,
                           MOVED=0 if local else 1,COLLECT=2 if local else 1,
                           COLLECT_GRANTED=2 if local else 1,UNMATCHED=0)
    expected_counts['MOVE+'] = 0 if local else 1
    report['predicted_match'] = (actual_c == expected_c and parent_ok and init_ok and
                                 all(f.ray is None for f in cseq) and l == expected_ledger and
                                 all(counts[k] == v for k,v in expected_counts.items()))
    return report


def assess_pair(local, remote):
    a,b = local['history'],remote['history']
    if len(a) != 4 or len(b) != 4:
        return False
    ia,ib=local['init'],remote['init']
    if 'C' not in ia or 'C' not in ib:
        return False
    x,y=ia['C'],ib['C']
    return (x is not y and x.tick == y.tick == 1 and x.local_stock == (2,None) and y.local_stock == (0,None) and
            x._replace(local_stock=(0,None)) == y and all(ia[i] == ib[i] and ia[i] is not ib[i] for i in ('A','B')) and
            all(a[t][k][:2] == b[t][k][:2] for t in range(4) for k in (0,1)) and
            a[1][0][2].id == b[1][0][2].id == 'C' and a[1][0][2].source is x and b[1][0][2].source is y)

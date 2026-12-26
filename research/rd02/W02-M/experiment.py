"""W02-M unrun lifecycle checkpoint world provider; no policy or host runner."""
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
spec = spec_from_file_location("_genesis_rd02_w02m_frozen_w02d", D_PATH)
assert spec is not None and spec.loader is not None and spec.name not in sys.modules
D = module_from_spec(spec)
sys.modules[spec.name] = D
spec.loader.exec_module(D)
from typing import NamedTuple
REST,MOVING,ZERO,DT,HALF=D.REST,D.MOVING,D.ZERO,D.DT,D.HALF
emit,Rejected,q64,now=D.emit,D.Rejected,D.q64,time.perf_counter_ns

import json
codec_path=Path(__file__).resolve().with_name('codec.py')
codec_spec=spec_from_file_location('_genesis_rd02_w02m_codec',codec_path)
assert codec_spec is not None and codec_spec.loader is not None
codec=module_from_spec(codec_spec); codec_spec.loader.exec_module(codec)

PARENTS=('A','B')
IDS=PARENTS+('C',)
POS={'A':(0,0,64),'B':(22,0,64),'C':(11,0,84)}
REGIONS=(((-19,-28,68),(5,-12,80)),((19,-28,68),(41,-12,80)))
REGION_IDS=('L','R')
COMMANDS=('H','BIRTH','MOVE+','COLLECT')
BASE_REGISTRY=(('A',0,(),None),('B',0,(),None))
BORN_REGISTRY=BASE_REGISTRY+(('C',1,PARENTS,None),)
RELEASE={'A':'L','B':'R'}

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
    locked: tuple
    pending: tuple

def active_ids(l):
    return tuple(i for i,_,_,d in l.registry if d is None)

def object_ids(l):
    return tuple(i for i,_,_,d in l.registry if d is None or l.locked[IDS.index(i)])

def ledger_ok(l):
    assert type(l) is Ledger and all(type(v) is tuple and len(v)==3 for v in (l.reserve,l.body,l.locked))
    assert type(l.registry) is type(l.pending) is tuple
    cells=(*l.reserve,*l.body,*l.locked,l.left,l.right,l.spent)
    assert all(type(v) is int and v>=0 for v in cells) and sum(cells)==18
    assert 0<=l.left<=1 and 0<=l.right<=2
    assert tuple(r[:3] for r in l.registry) in (tuple(r[:3] for r in BASE_REGISTRY),tuple(r[:3] for r in BORN_REGISTRY))
    expected=[]
    for i in IDS:
        k=IDS.index(i); r=next((r for r in l.registry if r[0]==i),None)
        if r is None:
            assert i=='C' and l.reserve[k]==l.body[k]==l.locked[k]==0
        elif r[3] is None:
            assert l.reserve[k]>0 and l.body[k]==2 and l.locked[k]==0
        else:
            d=r[3]; assert i in PARENTS and type(d) is int and d=={'A':5,'B':2}[i]
            assert l.reserve[k]==l.body[k]==0 and 0<=l.locked[k]<=2
            if l.locked[k]: expected.append((i,RELEASE[i],d+3-l.locked[k]))
    assert l.pending==tuple(expected)
    return l

def check_own(p):
    if not (type(p) is Own and type(p.id) is str and p.id in IDS and type(p.tick) is int and 0<=p.tick<=5 and type(p.reserve) is int and p.reserve>=0 and type(p.alive) is bool and p.alive==(p.reserve>0) and D.int_tuple(p.pose,3) and D.int_tuple(p.velocity,3) and type(p.local_stock) is tuple and len(p.local_stock)==2 and all(v is None or type(v) is int and 0<=v<=2 for v in p.local_stock) and p.ray is None and type(p.previous) is type(p.outcome) is str and type(p.amount) is int):
        raise Rejected('SCHEMA')
    t,x,v,s=p.tick,p.pose[0],p.velocity,p.local_stock; k=p.previous,p.outcome,p.amount
    init=('INIT','NONE',0); held=('H','HELD',0)
    if p.id in PARENTS:
        initial={'A':8,'B':5}[p.id]; death={'A':5,'B':2}[p.id]
        valid_stock=(s[0] in (0,1) and s[1] is None) if p.id=='A' else (s[0] is None and s[1]==0)
        if p.alive:
            ok=(valid_stock and ((t==0 and p.reserve==initial and k==init and s==((1,None) if p.id=='A' else (None,0))) or (t==1 and ((p.reserve==initial-4 and k==('BIRTH','CREATED',3)) or (p.reserve==initial-1 and k in (held,('BIRTH','UNMATCHED',0))))) or (2<=t<death and p.reserve==death-t and k==held)))
        else: ok=t==death and s==(None,None) and k==('H','EXPIRED',0)
        ok=ok and p.pose==POS[p.id] and v==REST
    elif not (p.alive and p.pose[1:]==(0,84) and 1<=t<=5 and max(1,5-t)<=p.reserve<=4): ok=False
    elif t==1: ok=x==11 and v==REST and s==(1,None) and p.reserve==4 and k==init
    elif x==11 and v==REST and s[0] in (0,1) and s[1] is None:
        ok=k==held or (k==('COLLECT','COLLECT_GRANTED',1) and s==(0,None))
    elif x==13 and v==MOVING:
        ok=t in (2,3) and s==(None,None) and p.reserve==3 and k==('MOVE+','MOVED',0)
    elif x==13 and v==REST and s[0] is None and s[1] is not None:
        ok=(k==('H','BRAKED',0) and t in (3,4) and p.reserve==2) or k==held or k==('COLLECT','COLLECT_GRANTED',1)
    else: ok=False
    if not ok: raise Rejected('OWN_DOMAIN')
    return p

def actor_view(route,p):
    assert check_own(p).id==route and not hasattr(p,'__dict__')
    return p

def allowed_commands(p):
    check_own(p)
    if not p.alive or p.tick==5: raise Rejected('TERMINAL')
    if p.id in PARENTS:
        if p.tick==0: return ('H','BIRTH')
        if p.tick==1 and p.outcome!='CREATED': raise Rejected('NONCONSENT_STOP')
        return ('H',)
    commands=['H']
    if p.velocity==REST:
        if p.pose[0]==11 and p.reserve>=4 and 5-p.tick>=3: commands.append('MOVE+')
        if p.reserve>1 and any(v is not None and v>0 for v in p.local_stock): commands.append('COLLECT')
    return tuple(commands)

class Gate:
    """M active-set admission; no unborn, dead or closed route."""
    def __init__(self, root, t, sources):
        self.root, self.t = root, t
        self.sources = dict(sources)
        assert 1 <= t <= 5 and tuple(self.sources) == (PARENTS if t==1 else IDS if t==2 else ('A','C'))
        assert all(check_own(p).id == i and p.alive and p.tick == t-1 for i, p in self.sources.items())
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
    assert tuple(o.id for o in w.objects) in (PARENTS,IDS,('A','C'))
    d=w.definitions['box']; p,=d.parts
    assert not d.joints and not d.emotion_motors and p.id=='body' and p.primitive=='box'
    assert p.visible and p.collision and p.half==HALF and p.offset==p.rotation==ZERO
    assert p.joint is None and p.mesh is None and p.sdf is None
    out={}
    for o in w.objects:
        assert o.kind=='box' and o.mass==1 and o.restitution==0 and o.drive_acceleration==64
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3
        assert not o.motion_loop and not o.motors and not o.part_materials and not o.morph_weights
        if o.dynamic:
            assert o.agent is not None and o.agent.mode=='idle' and not o.agent.memory and o.agent.decisions==0
        else: assert o.id in PARENTS and o.agent is None and not o.motion
        pose,vel=tuple(map(q64,o.position)),tuple(map(q64,o.velocity))
        if o.id in PARENTS: assert pose==POS[o.id] and vel==REST
        else: assert o.dynamic and pose[1:]==(0,84) and pose[0] in (11,13) and vel in (REST,MOVING)
        surf,=geometry.surfaces(o,d)
        assert surf.visible and surf.collision and surf.primitive=='box'
        lo,hi=(tuple(map(q64,b)) for b in surf.bounds())
        assert (lo,hi)==tuple(tuple(v+n for v in pose) for n in (-8,8))
        margins=tuple((min(hi[0],b[0])-max(lo[0],a[0]),min(hi[2],b[2])-max(lo[2],a[2]),lo[1]-b[1]) for a,b in REGIONS)
        geo=tuple(x>0 and z>0 and 0<=y<=8 for x,z,y in margins)
        reach=tuple(v and vel==REST for v in geo)
        assert sum(geo)<=1 and sum(reach)<=1 and all(m[1:]==(4,4) for m in margins)
        if o.id in PARENTS: assert reach==((True,False) if o.id=='A' else (False,True))
        else: assert geo==((True,False) if pose[0]==11 else (False,True))
        out[o.id]=dict(dynamic=o.dynamic,pose=pose,vel=vel,aabb=(lo,hi),margins=margins,geo=geo,reach=reach,hex=tuple(float(v).hex() for v in (*o.position,*o.velocity)))
    if 'B' in out: assert out['B']['aabb'][0][0]-out['A']['aabb'][1][0]==6
    if 'C' in out: assert all(out['C']['aabb'][0][2]-out[i]['aabb'][1][2]==4 for i in PARENTS if i in out)
    return out

def check_roster(cut,l):
    ledger_ok(l)
    assert tuple(cut)==object_ids(l) and tuple(i for i,row in cut.items() if row['dynamic'])==active_ids(l)

def own(i,t,cut,l,cmd,report):
    a=cut[i]; alive=i in active_ids(l); assert a['dynamic']==alive
    stock=tuple(v if r else None for v,r in zip((l.left,l.right),a['reach'],strict=True)) if alive else (None,None)
    return check_own(Own(i,t,l.reserve[IDS.index(i)],alive,a['pose'],a['vel'],stock,None,cmd,*report))

def pair_eligible(src,after):
    for cut in (src,after):
        alo,ahi=cut['A']['aabb']; blo,bhi=cut['B']['aabb']
        if not(0<=blo[0]-ahi[0]<=8 and all(min(ahi[j],bhi[j])-max(alo[j],blo[j])>0 for j in (1,2))): return False
    return all(src[i]['pose']==after[i]['pose'] and src[i]['vel']==after[i]['vel']==REST for i in PARENTS)

def debit(l,i,delta,**kw):
    reserve=list(l.reserve); reserve[IDS.index(i)]+=delta
    return ledger_ok(l._replace(reserve=tuple(reserve),**kw))

def cell_update(values,index,value):
    return tuple(value if j==index else v for j,v in enumerate(values))

def settle(l,accepted,src,after,t):
    s=ledger_ok(l); check_roster(src,l); check_roster(after,l)
    events=[]; reports={}; target=None
    assert tuple(p.id for p in accepted)==active_ids(l)
    for p in accepted:
        i=p.id; a,b=src[i],after[i]
        assert a['dynamic'] and b['dynamic'] and (p.source.pose,p.source.velocity)==(a['pose'],a['vel'])
        assert p.source==own(i,t-1,src,l,p.source.previous,(p.source.outcome,p.source.amount))
        if p.command=='MOVE+':
            assert i=='C' and a['pose']==POS['C'] and a['vel']==REST and b['pose']==(13,0,84) and b['vel']==MOVING and b['reach']==(False,False)
            assert all(cut['C']['aabb'][0][2]-cut[j]['aabb'][1][2]==4 for cut in (src,after) for j in PARENTS if j in cut)
            reports[i]=('MOVED',0)
        elif p.command in ('H','BIRTH'):
            assert a['pose']==b['pose'] and b['vel']==REST
            if p.command=='BIRTH': assert i in PARENTS and t==1 and a['vel']==REST
            reports[i]=('HELD' if a['vel']==REST else 'BRAKED',0)
        else:
            assert i=='C' and p.command=='COLLECT' and a['pose']==b['pose'] and a['vel']==b['vel']==REST and p.source.reserve>1
            regions=tuple(r for r,u,v in zip(REGION_IDS,a['reach'],b['reach'],strict=True) if u and v)
            assert len(regions)==1 and target is None; target=regions[0]
            assert (l.left if target=='L' else l.right)>0
    for p in accepted:
        i=p.id; k=IDS.index(i)
        if s.reserve[k]>1:
            s=debit(s,i,-1,spent=s.spent+1)
        else:
            assert i in PARENTS and p.command=='H' and reports[i]==('HELD',0) and s.body[k]==2 and s.locked[k]==0
            assert t=={'A':5,'B':2}[i] and i in active_ids(s)
            registry=tuple((name,born,parents,t if name==i else d) for name,born,parents,d in s.registry)
            pending=tuple(sorted((*s.pending,(i,RELEASE[i],t+1))))
            s=ledger_ok(s._replace(reserve=cell_update(s.reserve,k,0),body=cell_update(s.body,k,0),locked=cell_update(s.locked,k,2),spent=s.spent+1,registry=registry,pending=pending))
            reports[i]=('EXPIRED',0)
        events.append(('upkeep',i,1,s))
        if reports.get(i)==('EXPIRED',0): events.append(('expiry',i,2,s))
    if target is not None:
        field='left' if target=='L' else 'right'
        assert 'C' in active_ids(s) and getattr(s,field)>0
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
            assert len(offers)==1; reports[offers[0]]=('UNMATCHED',0); events.append(('birth',offers,'UNMATCHED',None,(0,0),s))
    for event in tuple(s.pending):
        i,region,due=event
        if due>t: continue
        assert due==t and i in src and i in after and not after[i]['dynamic'] and src[i]==after[i]
        k=IDS.index(i); idx=REGION_IDS.index(region); field='left' if region=='L' else 'right'
        assert after[i]['reach'][idx] and s.locked[k]>0
        pending=tuple(e for e in s.pending if e!=event)
        if s.locked[k]>1: pending=tuple(sorted((*pending,(i,region,t+1))))
        s=ledger_ok(s._replace(locked=cell_update(s.locked,k,s.locked[k]-1),pending=pending,**{field:getattr(s,field)+1}))
        events.append(('release',i,region,1,s))
    assert set(reports)=={p.id for p in accepted} and s.spent-l.spent==len(accepted)
    return s,events,reports

def topology(returned,l,s):
    before=returned.model_dump_json(); payload=returned.model_dump(); changes=[]; old={o.id:o for o in returned.objects}
    assert tuple(old)==object_ids(l)
    for i in active_ids(l):
        if i not in active_ids(s):
            obj=next(o for o in payload['objects'] if o['id']==i)
            assert old[i].dynamic and obj['agent'] is not None and s.locked[IDS.index(i)]==2
            obj.update(dynamic=False,agent=None,motion=[]); changes.append(('marker_convert',i))
    for i in object_ids(l):
        if i not in object_ids(s):
            assert not old[i].dynamic and l.locked[IDS.index(i)]==1 and s.locked[IDS.index(i)]==0
            payload['objects']=[o for o in payload['objects'] if o['id']!=i]; changes.append(('marker_remove',i))
    if 'C' not in old and 'C' in active_ids(s):
        assert l.registry==BASE_REGISTRY and s.registry==BORN_REGISTRY
        child=create_box('C'); assert child.agent.memory==() and child.agent.decisions==0 and not child.motion
        payload['objects'].append(child.model_dump()); changes.append(('birth_add','C'))
    result=D.World.model_validate(payload) if changes else returned
    assert returned.model_dump_json()==before and result.model_dump()==payload
    assert tuple(o.id for o in result.objects)==object_ids(s)
    for o in result.objects:
        if o.id in old and ('marker_convert',o.id) not in changes: assert o.model_dump_json()==old[o.id].model_dump_json()
        elif o.id in old: assert o.model_dump()=={**old[o.id].model_dump(),'dynamic':False,'agent':None,'motion':[]}
    return result,tuple(changes)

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
    counts['init_source' if packet.previous=='INIT' else 'restore_source' if gate.t==4 else 'continuity'] += 1
    times["admit_ns"] += now()-start
    emit("accepted", root=gate.root, tick=gate.t, route=route, proposal=admitted)
    invoke_hook("bind", accepted_hook, admitted, gate, route, counts, times)


def ticks(root,start_tick,end_tick,w,l,g,physics,current,retired,last_ack,initial,history,selectors,accepts,receives,c,tm,mount_c=None):
    assert (start_tick,end_tick) in ((1,3),(4,5))
    cut=geometry_cut(w,g); check_roster(cut,l)
    for t in range(start_tick,end_tick+1):
        try:
            source_dump=w.model_dump_json(); source=geometry_cut(w,g); assert source==cut
            check_roster(source,l); active=active_ids(l)
            assert tuple(current)==active and set(selectors)==set(accepts)==set(receives)==set(active)
            gate=Gate(root,t,current)
            prior={f.id:f for f in history[-1][1]} if history else {}
            for i in active:
                f=current[i]; expected=initial[i] if f.previous=='INIT' or t==start_tick else prior[i]
                assert f is expected and f==own(i,t-1,source,l,f.previous,(f.outcome,f.amount))
                invoke(gate,i,selectors[i],accepts[i],c,tm)
            accepted=gate.seal(); assert tuple(p.id for p in accepted)==active and all(p.source is current[p.id] for p in accepted)
            commands={p.id:p.command for p in accepted}
            c['precommit']+=1; c['physical_appearance']+=len(source); c['ledger_appearance']+=1
            emit('precommit',root=root,tick=t,physical=source,ledger=l,proposals=accepted)
            target=w.model_copy(deep=True)
            for o in target.objects:
                if o.id in commands:
                    assert o.dynamic
                    o.motion_start=(t-1)*DT; o.motion=[D.Keyframe(time=0,velocity=(1.,0.,0.) if commands[o.id]=='MOVE+' else ZERO)]
                else: assert not o.dynamic and o.agent is None and not o.motion
            target_dump=target.model_dump_json(); c['solver_call']+=1
            emit('solver_start',root=root,tick=t,commands=commands,call=c['solver_call'])
            start=now(); returned=physics.step(target,(t-1)*DT); solver_ns=now()-start; tm['solver_ns']+=solver_ns; c['solver']+=1
            assert w.model_dump_json()==source_dump and target.model_dump_json()==target_dump
            try: after=geometry_cut(returned,g); check_roster(after,l)
            except Exception:
                emit('invalid_solver_return',root=root,tick=t,raw=D.raw_hex(returned),next='UNKNOWN'); raise
            assert tuple(source)==tuple(after)
            prior_objects={o.id:o for o in w.objects}
            for o in returned.objects:
                if not o.dynamic: assert o.model_dump_json()==prior_objects[o.id].model_dump_json() and after[o.id]==source[o.id]
            c['object_step']+=len(after); c['inert_step']+=len(after)-len(active); c['physical_appearance']+=len(after)
            emit('solver_return',root=root,tick=t,physical=after,solver_ns=solver_ns)
            staged,events,reports=settle(l,accepted,source,after,t)
            candidate,changes=topology(returned,l,staged); nextcut=geometry_cut(candidate,g); check_roster(nextcut,staged)
            assert source_dump==w.model_dump_json()
            for i in active:
                assert i in nextcut
                if i in active_ids(staged): assert nextcut[i]==after[i]
                else: assert nextcut[i]=={**after[i],'dynamic':False}
            born=('birth_add','C') in changes
            if born: assert t==1 and active==PARENTS and nextcut['C']['pose']==POS['C'] and nextcut['C']['vel']==REST
            for e in events: c[e[0]]+=1; c['ledger_appearance']+=1
            emit('settlement',root=root,tick=t,events=events,reports=reports,pair_gate=pair_eligible(source,after) if t==1 else None)
            fresh={i:own(i,t,nextcut,staged,commands[i],reports[i]) for i in active}
            gate.finish(fresh); assert gate.settled
            w,l,cut=candidate,staged,nextcut
            c['world_commit']+=1; c['physical_appearance']+=len(cut); c['ledger_appearance']+=1
            for change,i in changes: c[change]+=1
            emit('world_commit',root=root,tick=t,physical=cut,ledger=l,topology=changes)
            delivered=tuple(actor_view(i,fresh[i]) for i in active)
            history.append((accepted,delivered)); c['commit']+=1; c['fresh']+=len(delivered)
            following={i:fresh[i] for i in active if fresh[i].alive}
            emit('commit',root=root,tick=t,fresh=delivered,active_next=active_ids(l),mounted_current=tuple(following),new_mount_pending=born)
            for i,f in zip(active,delivered,strict=True):
                assert f is fresh[i]; invoke_hook('receive',receives[i],f,gate,i,c,tm)
                last_ack[i]=t
                c['terminal_receive']+=int(not f.alive or t==5); c[commands[i]]+=1; c[f.outcome]+=1
                if not f.alive:
                    assert i not in retired
                    retired[i]=f
                    del selectors[i],accepts[i],receives[i]
            current=following
            if born:
                assert mount_c is not None and 'C' not in initial and 'C' not in current and 'C' not in selectors and gate.settled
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
                current['C']=initial['C']=packet
                emit('mount',root=root,tick=t,route='C',packet=packet,invocation=c['init'],hook_ns=elapsed)
            elif t==1:
                assert l.registry==BASE_REGISTRY and tuple(current)==PARENTS
                emit('nonconsent_stop',root=root,tick=t,commands=commands,ledger=l,next='UNKNOWN'); break
            assert tuple(current)==active_ids(l) and set(selectors)==set(accepts)==set(receives)==set(current)
        except Exception:
            emit('incomplete',root=root,tick=t,actual_world_commits=c['world_commit'],actor_commits=c['commit'],next='UNKNOWN'); raise
    return w,l,current

def make_snapshot(w,l,current,retired,last_ack):
    snapshot=dict(schema='W02-M-world-v1',cut=3,next=4,settled=True,pending_proposal=None,last_ack=last_ack,active=list(current),world=w.model_dump(mode='json'),ledger=l._asdict(),current={i:current[i]._asdict() for i in current},retired={i:retired[i]._asdict() for i in retired})
    snapshot=json.loads(codec.canonical(snapshot))
    return codec.validate_snapshot(snapshot)

def own_from_json(row):
    return check_own(Own(row['id'],row['tick'],row['reserve'],row['alive'],tuple(row['pose']),tuple(row['velocity']),tuple(row['local_stock']),row['ray'],row['previous'],row['outcome'],row['amount']))

def ledger_from_json(row):
    registry=tuple((i,b,tuple(p),d) for i,b,p,d in row['registry'])
    return ledger_ok(Ledger(tuple(row['reserve']),tuple(row['body']),row['left'],row['right'],row['spent'],registry,tuple(row['locked']),tuple(tuple(e) for e in row['pending'])))

def phase_cost(tm,wall):
    tm['residual_ns']=now()-wall-sum(tm.values()); assert tm['residual_ns']>=0

def run_producer(actor_a,actor_b,*,label,on_init,on_accepted,on_commit,mount_c):
    assert type(label) is str and 1<=len(label)<=32 and callable(mount_c)
    root=('producer',label)
    selectors={'A':actor_a,'B':actor_b}; mounts=dict(on_init); accepts=dict(on_accepted); receives=dict(on_commit)
    for table in (selectors,mounts,accepts,receives): assert set(table)==set(PARENTS) and all(callable(h) for h in table.values())
    c,tm=Counter(),Counter(); wall=now(); w,g=world_for(),D.ReferenceGeometry(); physics=D.ReferencePhysics(g)
    l=ledger_ok(Ledger((8,5,0),(2,2,0),1,0,0,BASE_REGISTRY,(0,0,0),())); cut=geometry_cut(w,g); check_roster(cut,l)
    assert tuple(cut)==PARENTS
    c['physical_appearance']+=len(cut); c['ledger_appearance']+=1
    emit('init_world',stage='W02-M',root=root,physical=cut,ledger=l)
    current={i:own(i,0,cut,l,'INIT',('NONE',0)) for i in PARENTS}
    init=dict(current); history=[]; retired={}; last_ack={}
    for i in PARENTS:
        packet=actor_view(i,current[i]); before=w.model_dump_json(); c['init']+=1; start=now()
        try: assert mounts[i](packet) is None
        except Exception:
            emit('mount_failure',root=root,tick=0,route=i,packet=packet,next='UNKNOWN'); raise
        elapsed=now()-start; tm['hook_ns']+=elapsed
        assert w.model_dump_json()==before and current[i] is init[i] is packet
        emit('mount',root=root,tick=0,route=i,packet=packet,invocation=c['init'],hook_ns=elapsed)
    w,l,current=ticks(root,1,3,w,l,g,physics,current,retired,last_ack,init,history,selectors,accepts,receives,c,tm,mount_c)
    matched=assess_producer(init,history,l,c,current,retired,last_ack)
    snapshot=make_snapshot(w,l,current,retired,last_ack) if matched else None
    phase_cost(tm,wall)
    emit('phase_close',root=root,cut=len(history),ledger=l,counts=c,cost=tm,predicted_match=matched,
         checkpoint_ready=snapshot is not None,next='UNEXECUTED_SUFFIX' if matched else 'UNKNOWN')
    return dict(init=init,history=history,ledger=l,counts=c,times=tm,current=current,retired=retired,last_ack=last_ack,snapshot=snapshot,predicted_match=matched)

def run_consumer(snapshot,*,label,mount_restore):
    assert type(label) is str and 1<=len(label)<=32
    root=('consumer',label); c,tm=Counter(),Counter(); wall=now()
    codec.validate_snapshot(snapshot)
    frozen=codec.canonical(snapshot)
    w=D.World.model_validate(snapshot['world'])
    assert codec.canonical(w.model_dump(mode='json'))==codec.canonical(snapshot['world'])
    l=ledger_from_json(snapshot['ledger']); g=D.ReferenceGeometry(); physics=D.ReferencePhysics(g)
    cut=geometry_cut(w,g); check_roster(cut,l)
    current={i:own_from_json(snapshot['current'][i]) for i in active_ids(l)}
    retired={i:own_from_json(v) for i,v in snapshot['retired'].items()}; last_ack=dict(snapshot['last_ack'])
    assert tuple(current)==('A','C') and set(retired)=={'B'} and last_ack=={'A':3,'B':2,'C':3}
    for i,f in current.items(): assert f==own(i,3,cut,l,f.previous,(f.outcome,f.amount))
    f=retired['B']; assert f==own('B',2,cut,l,f.previous,(f.outcome,f.amount)) and not f.alive
    restore=dict(current); history=[]; selectors={}; accepts={}; receives={}
    mounts=dict(mount_restore); assert set(mounts)==set(current) and all(callable(h) for h in mounts.values())
    emit('world_restore',root=root,tick=3,physical=cut,ledger=l,current=tuple(current.values()),retired=tuple(retired.values()),last_ack=last_ack,copy_not_new_cut=True)
    for i in current:
        packet=actor_view(i,current[i]); before=w.model_dump_json(); c['restore']+=1; start=now()
        try:
            routes=mounts[i](packet)
            assert type(routes) is tuple and len(routes)==3 and all(callable(h) for h in routes)
        except Exception:
            emit('restore_failure',root=root,tick=3,route=i,packet=packet,next='UNKNOWN'); raise
        elapsed=now()-start; tm['hook_ns']+=elapsed
        assert w.model_dump_json()==before and current[i] is restore[i] is packet and codec.canonical(snapshot)==frozen
        selectors[i],accepts[i],receives[i]=routes
        emit('restore_mount',root=root,tick=3,route=i,packet=packet,invocation=c['restore'],hook_ns=elapsed,not_fresh=True)
    w,l,current=ticks(root,4,5,w,l,g,physics,current,retired,last_ack,restore,history,selectors,accepts,receives,c,tm)
    assert codec.canonical(snapshot)==frozen
    matched=assess_consumer(restore,history,l,c,current,retired,last_ack)
    phase_cost(tm,wall)
    emit('phase_close',root=root,cut=5,ledger=l,counts=c,cost=tm,predicted_match=matched,next='UNKNOWN')
    return dict(restore=restore,history=history,ledger=l,counts=c,times=tm,current=current,retired=retired,last_ack=last_ack,predicted_match=matched)


def _same_refs(actual, expected):
    return set(actual)==set(expected) and all(actual[i] is p for i,p in expected.items())


def _assessment_links(start,history,current,retired,last_ack,*,first,child=None,archived=None):
    live=dict(start); dead=dict(archived or {}); ack={i:p.tick for i,p in dead.items()}
    if set(live)&set(dead): return False
    for t,(accepted,fresh) in enumerate(history,first):
        if tuple(p.id for p in accepted)!=tuple(live) or tuple(f.id for f in fresh)!=tuple(live): return False
        new={}
        for p,f in zip(accepted,fresh,strict=True):
            if p.source is not live[p.id] or check_own(p.source).tick!=t-1 or p.tick!=t-1: return False
            if check_own(f).tick!=t or f.id!=p.id or f.previous!=p.command or p.command not in allowed_commands(p.source): return False
            delta=-f.amount if f.outcome=='CREATED' else f.amount if f.outcome=='COLLECT_GRANTED' else 0
            if f.reserve!=p.source.reserve-1+delta or f.alive!=(f.reserve>0) or (delta==0 and f.amount!=0): return False
            ack[f.id]=t
            if f.alive: new[f.id]=f
            elif f.outcome=='EXPIRED' and f.id not in dead: dead[f.id]=f
            else: return False
        if t==1 and child is not None:
            if tuple(new)!=('A','B') or not all(f.outcome=='CREATED' and f.amount==3 for f in fresh): return False
            if check_own(child).id!='C' or child.tick!=1 or child.previous!='INIT' or not child.alive: return False
            new['C']=child
        live=new
    return _same_refs(current,live) and _same_refs(retired,dead) and last_ack==ack


def _m_expect(i,t,r,stock,cmd,outcome,amount=0,*,x=None,moving=False):
    # Prospective comparison values only; never used as reconstructed actual source.
    pose={'A':(0,0,64),'B':(22,0,64),'C':(11 if x is None else x,0,84)}[i]
    return Own(i,t,r,r>0,pose,MOVING if moving else REST,stock,None,cmd,outcome,amount)


def _m_counts(counts,expected):
    return all(counts.get(k,0)==v for k,v in expected.items())


def assess_producer(init,history,ledger,counts,current,retired,last_ack):
    if tuple(init) not in (('A','B'),('A','B','C')): return False
    if not _assessment_links({i:init[i] for i in ('A','B')},history,current,retired,last_ack,first=1,child=init.get('C')): return False
    if len(history)!=3 or tuple(init)!=('A','B','C'): return False
    E=_m_expect
    expected_init={'A':E('A',0,8,(1,None),'INIT','NONE'), 'B':E('B',0,5,(None,0),'INIT','NONE'), 'C':E('C',1,4,(1,None),'INIT','NONE')}
    expected_fresh=(
        (E('A',1,4,(1,None),'BIRTH','CREATED',3),E('B',1,1,(None,0),'BIRTH','CREATED',3)),
        (E('A',2,3,(0,None),'H','HELD'),E('B',2,0,(None,None),'H','EXPIRED'),E('C',2,4,(0,None),'COLLECT','COLLECT_GRANTED',1)),
        (E('A',3,2,(0,None),'H','HELD'),E('C',3,3,(None,None),'MOVE+','MOVED',x=13,moving=True)),
    )
    exp_registry=(('A',0,(),None),('B',0,(),2),('C',1,('A','B'),None))
    exp_ledger=Ledger((2,0,3),(2,0,2),0,1,7,exp_registry,(0,1,0),(('B','R',4),))
    ec=dict(callback=7,callback_A=3,callback_B=2,callback_C=2,proposal=7,bind=7,receive=7,fresh=7,precommit=3,solver_call=3,solver=3,world_commit=3,commit=3,object_step=8,inert_step=1,physical_appearance=27,ledger_appearance=18,init=3,init_source=3,continuity=4,restore=0,restore_source=0,terminal_receive=1,upkeep=7,birth=1,expiry=1,collection=1,release=1,birth_add=1,marker_convert=1,marker_remove=0,BIRTH=2,CREATED=2,H=3,HELD=2,EXPIRED=1,COLLECT=1,COLLECT_GRANTED=1,BRAKED=0,MOVED=1,UNMATCHED=0)
    ec['MOVE+']=1
    return init==expected_init and tuple(tuple(fresh) for _,fresh in history)==expected_fresh and ledger==exp_ledger and _m_counts(counts,ec)


def assess_consumer(restored,history,ledger,counts,current,retired,last_ack):
    if tuple(restored)!=('A','C') or 'B' not in retired or len(history)!=2: return False
    if not _assessment_links(restored,history,current,retired,last_ack,first=4,archived={'B':retired['B']}): return False
    E=_m_expect
    expected_restore={'A':E('A',3,2,(0,None),'H','HELD'),'C':E('C',3,3,(None,None),'MOVE+','MOVED',x=13,moving=True)}
    expected_B=E('B',2,0,(None,None),'H','EXPIRED')
    expected_fresh=(
        (E('A',4,1,(0,None),'H','HELD'),E('C',4,2,(None,2),'H','BRAKED',x=13)),
        (E('A',5,0,(None,None),'H','EXPIRED'),E('C',5,2,(None,1),'COLLECT','COLLECT_GRANTED',1,x=13)),
    )
    exp_registry=(('A',0,(),5),('B',0,(),2),('C',1,('A','B'),None))
    exp_ledger=Ledger((0,0,2),(0,0,2),0,1,11,exp_registry,(2,0,0),(('A','L',6),))
    ec=dict(callback=4,callback_A=2,callback_B=0,callback_C=2,proposal=4,bind=4,receive=4,fresh=4,precommit=2,solver_call=2,solver=2,world_commit=2,commit=2,object_step=5,inert_step=1,physical_appearance=14,ledger_appearance=11,init=0,init_source=0,continuity=2,restore=2,restore_source=2,terminal_receive=2,upkeep=4,birth=0,expiry=1,collection=1,release=1,birth_add=0,marker_convert=1,marker_remove=1,BIRTH=0,CREATED=0,H=3,HELD=1,EXPIRED=1,COLLECT=1,COLLECT_GRANTED=1,BRAKED=1,MOVED=0,UNMATCHED=0)
    ec['MOVE+']=0
    return restored==expected_restore and retired['B']==expected_B and tuple(tuple(fresh) for _,fresh in history)==expected_fresh and ledger==exp_ledger and _m_counts(counts,ec)

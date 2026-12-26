"""W02-N UNRUN bounded shared-demand provider; no actor policy or runner."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import NamedTuple
import json
import sys
import time

D_SHA = 'ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e'
D_PATH = Path(__file__).resolve().parent.parent / 'W02-D' / 'experiment.py'
with D_PATH.open('rb') as f:
    raw = f.read(65537)
assert len(raw) <= 65536 and sha256(raw).hexdigest() == D_SHA
spec = spec_from_file_location('_genesis_rd02_w02n_frozen_w02d', D_PATH)
assert spec is not None and spec.loader is not None and spec.name not in sys.modules
D = module_from_spec(spec)
sys.modules[spec.name] = D
spec.loader.exec_module(D)
REST, ZERO, DT, HALF = D.REST, D.ZERO, D.DT, D.HALF
Rejected, q64, now = D.Rejected, D.q64, time.perf_counter_ns
N_CAP = 96*1024
N_BYTES = 0

def emit(kind, **fields):
    global N_BYTES
    line = json.dumps(dict(kind=kind, **fields), sort_keys=True, separators=(',', ':'), allow_nan=False)
    size = len(line.encode('ascii'))+1
    assert size <= 8192 and N_BYTES+size <= N_CAP, 'N world trace cap'
    D.emit(kind, **fields)
    N_BYTES += size

PARENTS = ('A','B')
IDS = PARENTS+('C',)
POS = {'A':(0,0,64), 'B':(22,0,64), 'C':(11,0,84)}
P_REGION = ((-19,-28,68),(41,-12,80))
RULES = ('small','id')
COMMANDS = ('H','BIRTH','REQUEST1','REQUEST2')
DEMANDS = {'H':0,'BIRTH':0,'REQUEST1':1,'REQUEST2':2}
BASE_REGISTRY = (('A',0,(),None),('B',0,(),None))
BORN_REGISTRY = BASE_REGISTRY+(('C',2,PARENTS,None),)

class Own(NamedTuple):
    id: str
    tick: int
    reserve: int
    alive: bool
    pose: tuple
    velocity: tuple
    local_stock: int | None
    previous: str
    outcome: str
    requested: int
    granted: int
    contribution: int
    stock_version: int | None

class Proposal(NamedTuple):
    id: str
    tick: int
    command: str
    requested: int
    source: Own

class Ledger(NamedTuple):
    reserve: tuple
    body: tuple
    stock: int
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
    cells=(*l.reserve,*l.body,*l.locked,l.stock,l.spent)
    assert all(type(v) is int and v>=0 for v in cells) and sum(cells)==20
    assert all(type(row) is tuple and len(row)==4 for row in l.registry)
    assert tuple(r[:3] for r in l.registry) in (tuple(r[:3] for r in BASE_REGISTRY),tuple(r[:3] for r in BORN_REGISTRY))
    expected=[]
    for i in IDS:
        k=IDS.index(i); row=next((r for r in l.registry if r[0]==i),None)
        if row is None:
            assert i=='C' and l.reserve[k]==l.body[k]==l.locked[k]==0
        elif row[3] is None:
            assert l.reserve[k]>0 and l.body[k]==2 and l.locked[k]==0
        else:
            d=row[3]; assert type(d) is int and row[1]<d<=7
            assert l.reserve[k]==l.body[k]==0 and 0<=l.locked[k]<=2
            if l.locked[k]: expected.append((i,'P',d+3-l.locked[k]))
    assert l.pending==tuple(expected)
    return l

def check_own(p):
    if not (type(p) is Own and type(p.id) is str and p.id in IDS and type(p.tick) is int and 0<=p.tick<=7 and type(p.reserve) is int and 0<=p.reserve<=20 and type(p.alive) is bool and p.alive==(p.reserve>0) and D.int_tuple(p.pose,3) and p.pose==POS[p.id] and D.int_tuple(p.velocity,3) and p.velocity==REST and type(p.previous) is type(p.outcome) is str and all(type(v) is int for v in (p.requested,p.granted,p.contribution))):
        raise Rejected('SCHEMA')
    if p.alive:
        if not (type(p.local_stock) is int and 0<=p.local_stock<=20 and type(p.stock_version) is int and p.stock_version==p.tick): raise Rejected('STOCK')
    elif p.local_stock is not None or p.stock_version is not None: raise Rejected('TERMINAL_STOCK')
    if p.id=='C' and (p.tick<2 or (p.tick==2 and p.previous!='INIT')): raise Rejected('UNBORN')
    z=(p.requested,p.granted,p.contribution)
    if p.previous=='INIT':
        ok=p.alive and p.outcome=='NONE' and z==(0,0,0) and ((p.id in PARENTS and p.tick==0 and p.reserve=={'A':6,'B':5}[p.id] and p.local_stock==5) or (p.id=='C' and p.tick==2 and p.reserve==4))
    elif p.previous=='H': ok=p.tick>0 and z==(0,0,0) and p.outcome==('HELD' if p.alive else 'EXPIRED')
    elif p.previous=='BIRTH': ok=p.id in PARENTS and p.tick==2 and p.alive and ((p.outcome=='CREATED' and z==(0,0,3)) or (p.outcome=='UNMATCHED' and z==(0,0,0)))
    elif p.previous in ('REQUEST1','REQUEST2'):
        req=DEMANDS[p.previous]; g=p.granted
        ok=p.tick>0 and p.tick!=2 and p.alive and p.requested==req and 0<=g<=req and p.contribution==0 and p.outcome==('FULL' if g==req else 'PARTIAL' if g else 'NO_STOCK')
    else: ok=False
    if not ok: raise Rejected('OWN_DOMAIN')
    return p

def actor_view(route,p):
    assert check_own(p).id==route and not hasattr(p,'__dict__')
    return p

def allowed_commands(p):
    check_own(p)
    if not p.alive or p.tick==7: raise Rejected('TERMINAL')
    if p.tick==1:
        assert p.id in PARENTS
        return ('H','BIRTH') if p.reserve>=5 else ('H',)
    if p.reserve>1 and p.local_stock>0:
        return ('H','REQUEST1','REQUEST2')
    return ('H',)

class Gate:
    def __init__(self,root,t,sources):
        self.root,self.t=root,t
        self.sources=dict(sources)
        assert 1<=t<=7 and self.sources and tuple(self.sources)==tuple(i for i in IDS if i in self.sources)
        assert all(check_own(p).id==i and p.alive and p.tick==t-1 for i,p in self.sources.items())
        self.accepted={}
        self.sealed=self.settled=False

    def state(self):
        return (self.root,self.t,tuple(self.sources.items()),tuple(self.accepted.items()),self.sealed,self.settled)

    def seal(self):
        assert not self.sealed and not self.settled and set(self.accepted)==set(self.sources)
        self.sealed=True
        return tuple(self.accepted[i] for i in self.sources)

    def view(self,route):
        return actor_view(route,self.sources[route])

    def submit(self,route,p):
        if self.sealed or self.settled: raise Rejected('CLOSED')
        if not (type(p) is Proposal and type(p.id) is type(p.command) is str and type(p.tick) is type(p.requested) is int): raise Rejected('SCHEMA')
        if route not in self.sources or p.id!=route: raise Rejected('WRONG_ACTOR')
        if p.tick!=self.t-1: raise Rejected('WRONG_TICK')
        if p.source is not self.sources[route] or check_own(p.source).id!=route or p.source.tick!=p.tick: raise Rejected('WRONG_SOURCE')
        if p.command not in allowed_commands(p.source) or p.requested!=DEMANDS[p.command]: raise Rejected('ILLEGAL_COMMAND')
        if route in self.accepted: raise Rejected('DUPLICATE')
        self.accepted[route]=p
        return p

    def finish(self,fresh):
        assert self.sealed and not self.settled and tuple(fresh)==tuple(self.sources)
        for i in self.sources:
            p=self.accepted[i]; f=check_own(fresh[i])
            assert f.id==i and f.tick==p.tick+1 and f.previous==p.command and f.requested==p.requested
            assert f.reserve==p.source.reserve-1+f.granted-f.contribution
        self.settled=True

def create_box(i):
    return D.Object(id=i,kind='box',position=tuple(v/64 for v in POS[i]),velocity=ZERO,angular_velocity=ZERO,mass=1,restitution=0,drive_acceleration=64,agent=D.AgentState(mode='idle',memory=()))

def world_for():
    return D.World(definitions={'box':D.Definition(parts=[D.Part(id='body',primitive='box',half=HALF)])},objects=[create_box(i) for i in PARENTS],dt=DT,environment=D.Environment(gravity=ZERO,ground_enabled=False))

def geometry_cut(w,geometry):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO
    assert not w.environment.ground_enabled and tuple(w.definitions)==('box',)
    roster=tuple(o.id for o in w.objects)
    assert roster==tuple(i for i in IDS if i in roster)
    d=w.definitions['box']; p,=d.parts
    assert not d.joints and not d.emotion_motors and p.id=='body' and p.primitive=='box'
    assert p.visible and p.collision and p.half==HALF and p.offset==p.rotation==ZERO
    assert p.joint is None and p.mesh is None and p.sdf is None
    out={}; a,b=P_REGION
    for o in w.objects:
        assert o.kind=='box' and o.mass==1 and o.restitution==0 and o.drive_acceleration==64
        assert o.rotation==o.angular_velocity==ZERO and o.scale==(1.,)*3
        assert not o.motion_loop and not o.motors and not o.part_materials and not o.morph_weights
        if o.dynamic:
            assert o.agent is not None and o.agent.mode=='idle' and not o.agent.memory and o.agent.decisions==0
        else: assert o.agent is None and not o.motion
        pose,vel=tuple(map(q64,o.position)),tuple(map(q64,o.velocity))
        assert pose==POS[o.id] and vel==REST
        surf,=geometry.surfaces(o,d)
        assert surf.visible and surf.collision and surf.primitive=='box'
        lo,hi=(tuple(map(q64,v)) for v in surf.bounds())
        assert (lo,hi)==tuple(tuple(v+n for v in pose) for n in (-8,8))
        margins=(min(hi[0],b[0])-max(lo[0],a[0]), min(hi[2],b[2])-max(lo[2],a[2]), lo[1]-b[1])
        x,z,y=margins; reach=x>0 and z>0 and 0<=y<=8 and vel==REST
        assert margins==(16,4,4) and reach
        out[o.id]=dict(dynamic=o.dynamic,pose=pose,vel=vel,aabb=(lo,hi),margins=margins,reach=reach,hex=tuple(float(v).hex() for v in (*o.position,*o.velocity)))
    if all(i in out for i in PARENTS): assert out['B']['aabb'][0][0]-out['A']['aabb'][1][0]==6
    if 'C' in out: assert all(out['C']['aabb'][0][2]-out[i]['aabb'][1][2]==4 for i in PARENTS if i in out)
    return out

def check_roster(cut,l):
    ledger_ok(l)
    assert tuple(cut)==object_ids(l) and tuple(i for i,row in cut.items() if row['dynamic'])==active_ids(l)

def own(i,t,cut,l,cmd,report):
    a=cut[i]; alive=i in active_ids(l); assert a['dynamic']==alive and a['reach']
    return check_own(Own(i,t,l.reserve[IDS.index(i)],alive,a['pose'],a['vel'],l.stock if alive else None,cmd,*report,t if alive else None))

def pair_eligible(src,after):
    for cut in (src,after):
        if not all(i in cut and cut[i]['dynamic'] for i in PARENTS): return False
        alo,ahi=cut['A']['aabb']; blo,bhi=cut['B']['aabb']
        if not (0<=blo[0]-ahi[0]<=8 and all(min(ahi[j],bhi[j])-max(alo[j],blo[j])>0 for j in (1,2))): return False
    return all(src[i]['pose']==after[i]['pose'] and src[i]['vel']==after[i]['vel']==REST for i in PARENTS)

def invoke_hook(kind,hook,packet,gate,route,counts,times):
    assert kind in ('bind','receive') and callable(hook)
    if kind=='bind': assert packet is gate.accepted[route] and not gate.settled
    else: assert packet.id==route and packet.tick==gate.t and gate.settled
    before=gate.state(); counts[kind]+=1; start=now()
    try: assert hook(packet) is None
    except Exception:
        emit(kind+'_failure',root=gate.root,tick=gate.t,route=route,invocation=counts[kind],next='UNKNOWN'); raise
    elapsed=now()-start; times['hook_ns']+=elapsed
    assert gate.state()==before
    if kind=='bind': assert packet is gate.accepted[route]
    emit(kind,root=gate.root,tick=gate.t,route=route,invocation=counts[kind],hook_ns=elapsed,exact_packet=True)

def invoke(gate,route,selector,accepted_hook,counts,times):
    start=now(); packet=gate.view(route); before=gate.state()
    assert route not in gate.accepted and not gate.sealed and not gate.settled
    menu=allowed_commands(packet); times['admit_ns']+=now()-start
    counts['callback']+=1; counts['callback_'+route]+=1; start=now()
    try: command=selector(packet)
    except Exception:
        emit('callback_failure',root=gate.root,tick=gate.t,route=route,source=packet,next='UNKNOWN'); raise
    elapsed=now()-start; times['callback_ns']+=elapsed; start=now()
    assert gate.state()==before and packet is gate.view(route)
    if type(command) is not str or command not in COMMANDS:
        emit('callback_invalid',root=gate.root,tick=gate.t,route=route,source=packet,next='UNKNOWN'); raise Rejected('ILLEGAL_COMMAND')
    emit('callback',root=gate.root,tick=gate.t,route=route,returned_command=command,invocation=counts['callback'],callback_ns=elapsed)
    proposal=Proposal(route,packet.tick,command,DEMANDS[command],packet)
    try: admitted=gate.submit(route,proposal)
    except Rejected:
        emit('proposal_reject',root=gate.root,tick=gate.t,route=route,proposal=proposal,menu=menu,next='UNKNOWN'); raise
    assert admitted is proposal is gate.accepted[route]
    counts['proposal']+=1; counts['init_source' if packet.previous=='INIT' else 'continuity']+=1
    times['admit_ns']+=now()-start
    emit('accepted',root=gate.root,tick=gate.t,route=route,proposal=admitted,menu=menu)
    invoke_hook('bind',accepted_hook,admitted,gate,route,counts,times)

def cell_update(values,index,value):
    assert 0<=index<len(values)
    return tuple(value if j==index else v for j,v in enumerate(values))

def settle(rule,l,accepted,src,after,t):
    assert rule in ('small','id') and type(t) is int and 1<=t<=7
    s=ledger_ok(l)
    active=active_ids(l)
    assert tuple(p.id for p in accepted)==active
    assert tuple(src)==tuple(after)==object_ids(l)
    assert tuple(i for i in src if src[i]['dynamic'])==active
    # All actions use actual H physics; any invalid returned real geometry stops.
    assert all(src[i]==after[i] for i in src)
    requests=[]; offers=[]; events=[]; reports={}
    for p in accepted:
        i=p.id; k=IDS.index(i)
        assert p.tick==t-1 and p.source.id==i and p.source.tick==t-1
        assert p.source.alive and p.source.reserve==l.reserve[k] and p.source.stock_version==t-1
        assert p.source.local_stock==l.stock and src[i]['reach'] and after[i]['reach']
        assert p.source.pose==src[i]['pose'] and p.source.velocity==src[i]['vel']==REST
        assert p.command in ('H','BIRTH','REQUEST1','REQUEST2')
        assert p.requested=={'H':0,'BIRTH':0,'REQUEST1':1,'REQUEST2':2}[p.command]
        if p.command=='BIRTH':
            assert t==2 and i in PARENTS and l.reserve[k]>=5 and l.registry==BASE_REGISTRY
            offers.append(i)
        elif p.requested:
            assert t!=2 and l.reserve[k]>1 and l.stock>0
            requests.append(p)
        reports[i]=('HELD',0,0,0) if p.command=='H' else ('UNMATCHED',0,0,0) if p.command=='BIRTH' else ('NO_STOCK',p.requested,0,0)
    # Same-cut upkeep for every actual live proposal, irrespective of denial.
    for p in accepted:
        i=p.id; k=IDS.index(i)
        assert i in active_ids(s) and s.reserve[k]>0
        if s.reserve[k]==1:
            assert p.command=='H' and s.body[k]==2 and s.locked[k]==0
            registry=tuple((name,born,parents,t if name==i else d) for name,born,parents,d in s.registry)
            pending=tuple(sorted((*s.pending,(i,'P',t+1))))
            s=ledger_ok(s._replace(reserve=cell_update(s.reserve,k,0),body=cell_update(s.body,k,0),locked=cell_update(s.locked,k,2),spent=s.spent+1,registry=registry,pending=pending))
            reports[i]=('EXPIRED',0,0,0)
        else:
            s=ledger_ok(s._replace(reserve=cell_update(s.reserve,k,s.reserve[k]-1),spent=s.spent+1))
        events.append(('upkeep',i,1,s))
        if reports[i][0]=='EXPIRED': events.append(('expiry',i,2,s))
    # Allocation by actual immutable claimant's requested amount, never guessed from target.
    order=sorted(requests,key=(lambda p:(p.requested,p.id)) if rule=='small' else (lambda p:p.id))
    for p in order:
        i=p.id; k=IDS.index(i)
        assert i in active_ids(s) and src[i]['reach'] and after[i]['reach']
        before=s.stock; grant=min(p.requested,before)
        outcome='FULL' if grant==p.requested else 'PARTIAL' if grant>0 else 'NO_STOCK'
        s=ledger_ok(s._replace(reserve=cell_update(s.reserve,k,s.reserve[k]+grant),stock=before-grant))
        reports[i]=(outcome,p.requested,grant,0)
        events.append(('request',i,'P',p.requested,grant,outcome,before,s.stock,s))
    # At t2 real unmatched remains zero contribution. Actual pair must meet true geometry.
    if offers:
        assert t==2 and s.registry==BASE_REGISTRY
        if tuple(offers)==PARENTS:
            assert pair_eligible(src,after) and all(s.reserve[IDS.index(i)]>3 for i in offers)
            assert s.reserve[2]==s.body[2]==s.locked[2]==0 and 'C' not in src and 'C' not in after
            s=ledger_ok(s._replace(reserve=(s.reserve[0]-3,s.reserve[1]-3,4),body=(2,2,2),registry=BORN_REGISTRY))
            reports.update({i:('CREATED',0,0,3) for i in offers})
            events.append(('birth',tuple(offers),'CREATED','C',(3,3),s))
        else:
            assert len(offers)==1
            events.append(('birth',tuple(offers),'UNMATCHED',None,(0,0),s))
    # Snapshot iterable; each due marker eligible from its own real death+1.
    # Newly expired markers only due t+1, never processed on the death cut.
    for event in tuple(s.pending):
        i,region,due=event
        if due>t: continue
        assert due==t and region=='P' and i in src and i in after
        assert not src[i]['dynamic'] and not after[i]['dynamic'] and src[i]==after[i] and after[i]['reach']
        k=IDS.index(i); assert i not in active_ids(s) and s.locked[k]>0
        pending=tuple(e for e in s.pending if e!=event)
        if s.locked[k]>1: pending=tuple(sorted((*pending,(i,'P',t+1))))
        s=ledger_ok(s._replace(locked=cell_update(s.locked,k,s.locked[k]-1),pending=pending,stock=s.stock+1))
        events.append(('release',i,'P',1,s))
    assert set(reports)==set(active) and s.spent-l.spent==len(active)
    return s,events,reports

def topology(returned,l,s):
    before=returned.model_dump_json(); payload=returned.model_dump(); changes=[]
    old={o.id:o for o in returned.objects}
    assert tuple(old)==object_ids(l)
    # Every newly expired actor converted based on ledger, including real C death.
    for i in active_ids(l):
        if i not in active_ids(s):
            obj=next(o for o in payload['objects'] if o['id']==i)
            assert old[i].dynamic and obj['agent'] is not None and s.locked[IDS.index(i)]==2
            obj.update(dynamic=False,agent=None,motion=[])
            changes.append(('marker_convert',i))
    for i in object_ids(l):
        if i not in object_ids(s):
            assert not old[i].dynamic and l.locked[IDS.index(i)]==1 and s.locked[IDS.index(i)]==0
            payload['objects']=[o for o in payload['objects'] if o['id']!=i]
            changes.append(('marker_remove',i))
    if 'C' not in old and 'C' in active_ids(s):
        assert l.registry==BASE_REGISTRY and s.registry==BORN_REGISTRY
        child=create_box('C'); assert child.dynamic and child.agent is not None
        assert child.agent.memory==() and child.agent.decisions==0 and not child.motion
        payload['objects'].append(child.model_dump()); changes.append(('birth_add','C'))
    result=D.World.model_validate(payload) if changes else returned
    assert returned.model_dump_json()==before and result.model_dump()==payload
    assert tuple(o.id for o in result.objects)==object_ids(s)
    for o in result.objects:
        if o.id in old and ('marker_convert',o.id) not in changes:
            assert o.model_dump_json()==old[o.id].model_dump_json()
        elif o.id in old:
            assert o.model_dump()=={**old[o.id].model_dump(),'dynamic':False,'agent':None,'motion':[]}
    return result,tuple(changes)

def run_world(rule,actor_a,actor_b,*,label,on_init,on_accepted,on_commit,mount_c):
    assert type(rule) is str and rule in RULES and type(label) is str and 1<=len(label)<=16 and all(v in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for v in label)
    assert callable(mount_c)
    root=('W02-N',rule,label)
    selectors={'A':actor_a,'B':actor_b}; mounts=dict(on_init); accepts=dict(on_accepted); receives=dict(on_commit)
    for table in (selectors,mounts,accepts,receives): assert set(table)==set(PARENTS) and all(callable(h) for h in table.values())
    c,tm=Counter(),Counter(); wall=now(); w,g=world_for(),D.ReferenceGeometry(); physics=D.ReferencePhysics(g)
    l=ledger_ok(Ledger((6,5,0),(2,2,0),5,0,BASE_REGISTRY,(0,0,0),())); cut=geometry_cut(w,g); check_roster(cut,l)
    assert tuple(cut)==PARENTS
    c['physical_appearance']+=len(cut); c['ledger_appearance']+=1
    emit('init_world',root=root,physical=cut,ledger=l)
    current={i:own(i,0,cut,l,'INIT',('NONE',0,0,0)) for i in PARENTS}
    initial=dict(current); history=[]; retired={}; last_ack={}
    for i in PARENTS:
        packet=actor_view(i,current[i]); before=w.model_dump_json(); c['init']+=1; start=now()
        try: assert mounts[i](packet) is None
        except Exception:
            emit('mount_failure',root=root,tick=0,route=i,packet=packet,next='UNKNOWN'); raise
        elapsed=now()-start; tm['hook_ns']+=elapsed
        assert w.model_dump_json()==before and current[i] is initial[i] is packet
        emit('mount',root=root,tick=0,route=i,packet=packet,invocation=c['init'],hook_ns=elapsed)
    matched=False
    for t in range(1,8):
        try:
            source_dump=w.model_dump_json(); source=geometry_cut(w,g); assert source==cut
            check_roster(source,l); active=active_ids(l)
            assert active and tuple(current)==active and set(selectors)==set(accepts)==set(receives)==set(active)
            gate=Gate(root,t,current)
            prior={f.id:f for f in history[-1][1]} if history else {}
            for i in active:
                f=current[i]; expected=initial[i] if f.previous=='INIT' else prior[i]
                assert f is expected and f==own(i,t-1,source,l,f.previous,(f.outcome,f.requested,f.granted,f.contribution))
                invoke(gate,i,selectors[i],accepts[i],c,tm)
            accepted=gate.seal(); assert tuple(p.id for p in accepted)==active and all(p.source is current[p.id] for p in accepted)
            assert w.model_dump_json()==source_dump
            commands={p.id:p.command for p in accepted}
            c['precommit']+=1; c['physical_appearance']+=len(source); c['ledger_appearance']+=1
            emit('precommit',root=root,tick=t,physical=source,ledger=l,accepted_ids=active,sealed=True)
            target=w.model_copy(deep=True)
            for o in target.objects:
                if o.id in commands:
                    assert o.dynamic; o.motion_start=(t-1)*DT; o.motion=[D.Keyframe(time=0,velocity=ZERO)]
                else: assert not o.dynamic and o.agent is None and not o.motion
            target_dump=target.model_dump_json(); c['solver_call']+=1
            emit('solver_start',root=root,tick=t,commands=commands,physical_intent='H',call=c['solver_call'])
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
            start=now()
            staged,events,reports=settle(rule,l,accepted,source,after,t)
            candidate,changes=topology(returned,l,staged); nextcut=geometry_cut(candidate,g); check_roster(nextcut,staged)
            assert source_dump==w.model_dump_json()
            for i in active:
                assert i in nextcut
                if i in active_ids(staged): assert nextcut[i]==after[i]
                else: assert nextcut[i]=={**after[i],'dynamic':False}
            born=('birth_add','C') in changes
            if born: assert t==2 and active==PARENTS and nextcut['C']['pose']==POS['C'] and nextcut['C']['vel']==REST
            assert set(reports)==set(active)
            for e in events: c[e[0]]+=1; c['ledger_appearance']+=1
            emit('settlement',root=root,tick=t,events=events,reports=reports,pair_gate=pair_eligible(source,after) if t==2 else None)
            fresh={i:own(i,t,nextcut,staged,commands[i],reports[i]) for i in active}
            gate.finish(fresh); assert gate.settled
            tm['settlement_ns']+=now()-start
            w,l,cut=candidate,staged,nextcut
            c['world_commit']+=1; c['physical_appearance']+=len(cut); c['ledger_appearance']+=1
            for change,i in changes: c[change]+=1
            emit('world_commit',root=root,tick=t,physical=cut,ledger=l,topology=changes)
            delivered=tuple(actor_view(i,fresh[i]) for i in active)
            history.append((accepted,delivered)); c['commit']+=1; c['fresh']+=len(delivered)
            following={i:fresh[i] for i in active if fresh[i].alive}
            emit('commit',root=root,tick=t,fresh=delivered,active_next=active_ids(l),mounted_current=tuple(following),new_mount_pending=born)
            world_dump=w.model_dump_json()
            for i,f in zip(active,delivered,strict=True):
                assert f is fresh[i]; invoke_hook('receive',receives[i],f,gate,i,c,tm)
                assert f is fresh[i] and w.model_dump_json()==world_dump
                last_ack[i]=t; c['terminal_receive']+=int(not f.alive or t==7)
                c[commands[i]]+=1; c[f.outcome]+=1
                c['requested_units']+=f.requested; c['granted_units']+=f.granted; c['contributions']+=f.contribution
                if not f.alive:
                    assert i not in retired; retired[i]=f
                    del selectors[i],accepts[i],receives[i]
            current=following
            if born:
                assert 'C' not in initial and 'C' not in current and 'C' not in selectors and gate.settled
                assert all(last_ack[i]==t for i in PARENTS)
                packet=actor_view('C',own('C',t,cut,l,'INIT',('NONE',0,0,0)))
                sealed=gate.state(); c['init']+=1; start=now()
                try:
                    routes=mount_c(packet)
                    assert type(routes) is tuple and len(routes)==3 and all(callable(h) for h in routes)
                except Exception:
                    emit('mount_failure',root=root,tick=t,route='C',packet=packet,next='UNKNOWN'); raise
                elapsed=now()-start; tm['hook_ns']+=elapsed
                assert w.model_dump_json()==world_dump and gate.state()==sealed
                selectors['C'],accepts['C'],receives['C']=routes
                current['C']=initial['C']=packet
                emit('mount',root=root,tick=t,route='C',packet=packet,invocation=c['init'],hook_ns=elapsed)
            assert tuple(current)==active_ids(l) and set(selectors)==set(accepts)==set(receives)==set(current)
            matched=assess_cut(rule,t,history,l,c,current,retired,last_ack,initial)
            assert type(matched) is bool
            emit('cut_assessment',root=root,tick=t,predicted_match=matched,next='UNKNOWN' if not matched else 'HORIZON' if not current or t==7 else 'CONTINUE')
            if not matched or not current: break
        except Exception:
            emit('incomplete',root=root,tick=t,actual_world_commits=c['world_commit'],actor_commits=c['commit'],actual_receives=c['receive'],next='UNKNOWN'); raise
    result=dict(init=initial,history=history,ledger=l,counts=c,times=tm,current=current,retired=retired,last_ack=last_ack,predicted_match=matched)
    if matched:
        matched=assess_arm(rule,result); assert type(matched) is bool
    result['predicted_match']=matched
    tm['wall_ns']=now()-wall
    emit('close',root=root,cut=len(history),ledger=l,close_ledger_repeat=True,counts=c,cost=tm,predicted_match=matched,world_bytes_before_close=N_BYTES,next='CLOSED' if matched else 'UNKNOWN')
    result['world_trace_bytes']=N_BYTES
    return result


# Pure prospective checks; never used for source projection, menus, settlement,
# actor input or choosing an action. Rows: settled P, spent, locked, owner receipts
# (ID, reserve, actual command/outcome, explicit requested/granted/contribution).
_N_COMMON = (
    (2, 2, (0,0,0), (('A',6,'REQUEST1','FULL',1,1,0), ('B',6,'REQUEST2','FULL',2,2,0))),
    (2, 4, (0,0,0), (('A',2,'BIRTH','CREATED',0,0,3), ('B',2,'BIRTH','CREATED',0,0,3))),
)
_N_PATH = {
    'small': _N_COMMON + (
        (0, 7, (0,0,0), (('A',2,'REQUEST2','PARTIAL',2,1,0), ('B',1,'REQUEST2','NO_STOCK',2,0,0), ('C',4,'REQUEST1','FULL',1,1,0))),
        (0,10, (0,2,0), (('A',1,'H','HELD',0,0,0), ('B',0,'H','EXPIRED',0,0,0), ('C',3,'H','HELD',0,0,0))),
        (1,12, (2,1,0), (('A',0,'H','EXPIRED',0,0,0), ('C',2,'H','HELD',0,0,0))),
        (2,13, (1,0,0), (('C',2,'REQUEST2','PARTIAL',2,1,0),)),
        (1,14, (0,0,0), (('C',3,'REQUEST2','FULL',2,2,0),)),
    ),
    'id': _N_COMMON + (
        (0, 7, (0,0,0), (('A',3,'REQUEST2','FULL',2,2,0), ('B',1,'REQUEST2','NO_STOCK',2,0,0), ('C',3,'REQUEST1','NO_STOCK',1,0,0))),
        (0,10, (0,2,0), (('A',2,'H','HELD',0,0,0), ('B',0,'H','EXPIRED',0,0,0), ('C',2,'H','HELD',0,0,0))),
        (1,12, (0,1,0), (('A',1,'H','HELD',0,0,0), ('C',1,'H','HELD',0,0,0))),
        (2,14, (2,0,2), (('A',0,'H','EXPIRED',0,0,0), ('C',0,'H','EXPIRED',0,0,0))),
    ),
}

def _n_expected(t, stock, row):
    i,r,command,outcome,requested,granted,contribution = row
    pose={'A':(0,0,64),'B':(22,0,64),'C':(11,0,84)}[i]
    return Own(i,t,r,r>0,pose,(0,0,0),stock if r else None,command,outcome,
               requested,granted,contribution,t if r else None)

def _n_refmap(actual, expected):
    return set(actual)==set(expected) and all(actual[i] is f for i,f in expected.items())

def assess_cut(rule,t,history,l,counts,current,retired,last_ack,initial):
    if rule not in _N_PATH or type(t) is not int or not 1<=t<=len(_N_PATH[rule]) or len(history)!=t:
        return False
    ids=('A','B','C')
    expected_init={i:_n_expected(0,5,(i,r,'INIT','NONE',0,0,0)) for i,r in (('A',6),('B',5))}
    if t>=2:
        expected_init['C']=_n_expected(2,2,('C',4,'INIT','NONE',0,0,0))
    if initial!=expected_init:
        return False
    live={i:initial[i] for i in ('A','B')}; dead={}; ack={}; prior=(0,0,0)
    ec=Counter(init=2,physical_appearance=2,ledger_appearance=1)
    for k,((accepted,fresh),(stock,spent,locked,rows)) in enumerate(zip(history,_N_PATH[rule][:t],strict=True),1):
        expected=tuple(_n_expected(k,stock,row) for row in rows)
        ids_k=tuple(f.id for f in expected)
        if tuple(live)!=ids_k or tuple(p.id for p in accepted)!=ids_k or tuple(fresh)!=expected:
            return False
        n=len(rows); expiring=sum(not f.alive for f in expected); born=int(k==2)
        nreq=sum(f.requested>0 for f in expected)
        releases=sum(prior)+2*expiring-sum(locked)
        removed=sum(a>0 and b==0 for a,b in zip(prior,locked,strict=True))
        before_inert=sum(v>0 for v in prior); before=n+before_inert
        after=n-expiring+born+sum(v>0 for v in locked)
        events=n+expiring+born+nreq+releases
        for name in ('solver_call','solver','precommit','world_commit','commit'):
            ec[name]+=1
        for name in ('callback','proposal','bind','fresh','receive','upkeep'):
            ec[name]+=n
        ec.update(object_step=before,inert_step=before_inert,physical_appearance=2*before+after,
                  ledger_appearance=events+2,init=born,init_source=2 if k==1 else int(k==3),
                  continuity=n-(2 if k==1 else int(k==3)),expiry=expiring,birth=born,
                  request=nreq,release=releases,birth_add=born,marker_convert=expiring,marker_remove=removed,
                  terminal_receive=expiring+int(rule=='small' and k==7))
        following={}
        for p,f,e in zip(accepted,fresh,expected,strict=True):
            if (type(p) is not Proposal or type(f) is not Own or p.source is not live[e.id]
                or p.tick!=k-1 or p.source.tick!=k-1 or p.command!=e.previous or p.requested!=e.requested):
                return False
            if f.reserve!=p.source.reserve-1+e.granted-e.contribution:
                return False
            ec.update({e.previous:1,e.outcome:1,'callback_'+e.id:1,
                       'requested_units':e.requested,'granted_units':e.granted,'contributions':e.contribution})
            ack[e.id]=k
            if e.alive:
                following[e.id]=f
            else:
                if e.id in dead: return False
                dead[e.id]=f
        if born:
            following['C']=initial['C']
        live=following; prior=locked
    registry=tuple((i,2 if i=='C' else 0,('A','B') if i=='C' else (),dead[i].tick if i in dead else None)
                   for i in ids if i in live or i in dead)
    pending=tuple((i,'P',dead[i].tick+3-v) for i,v in zip(ids,locked,strict=True) if v)
    expected_l=Ledger(tuple(live[i].reserve if i in live else 0 for i in ids),
                      tuple(2 if i in live else 0 for i in ids),stock,spent,registry,locked,pending)
    keys=('FULL','PARTIAL','NO_STOCK','HELD','EXPIRED','CREATED','UNMATCHED','H','BIRTH','REQUEST1','REQUEST2',
          'callback_A','callback_B','callback_C','requested_units','granted_units','contributions',
          'request','release','birth','expiry','birth_add','marker_convert','marker_remove',
          'terminal_receive','inert_step','continuity','init_source')
    return (l==expected_l and _n_refmap(current,live) and _n_refmap(retired,dead) and last_ack==ack
            and all(counts.get(key,0)==ec.get(key,0) for key in set(ec)|set(keys)))

def assess_arm(rule,result):
    if rule not in _N_PATH: return False
    return assess_cut(rule,len(_N_PATH[rule]),result['history'],result['ledger'],result['counts'],
                      result['current'],result['retired'],result['last_ack'],result['init'])

def assess_pair(first,second):
    # First and second are completed independent small and fixed-ID roots, not
    # a simulated counterfactual. Compare full lawful prefix and shared t6.
    if not (assess_arm('small',first) and assess_arm('id',second)):
        return False
    a,b=first['history'],second['history']
    if first['init']!=second['init'] or any(first['init'][i] is second['init'][i] for i in ('A','B','C')):
        return False
    if a[:2]!=b[:2] or a[2][0]!=b[2][0]:
        return False
    if any(p.source is q.source for (ap,_),(bp,_) in zip(a[:3],b[:3],strict=True) for p,q in zip(ap,bp,strict=True)):
        return False
    if tuple((f.id,f.local_stock,f.granted) for f in a[2][1]) != (('A',0,1),('B',0,0),('C',0,1)):
        return False
    if tuple((f.id,f.local_stock,f.granted) for f in b[2][1]) != (('A',0,2),('B',0,0),('C',0,0)):
        return False
    # The matched elapsed cut 6 contains C's actual partial receipt (P1->2
    # despite own grant1), against A/C actual expiry and already retired B.
    c6=a[5][1][0]; cs=a[5][0][0].source
    if (c6.id,c6.alive,c6.reserve,cs.local_stock,c6.local_stock,c6.granted)!=('C',True,2,1,2,1):
        return False
    if tuple((f.id,f.alive,f.outcome) for f in b[5][1])!=(('A',False,'EXPIRED'),('C',False,'EXPIRED')) or second['current']:
        return False
    # Small-only final cut7; no ID t7 outcome.
    c7=a[6][1][0]
    return (c7.id,c7.alive,c7.reserve,c7.granted)==('C',True,3,2) and first['current']['C'] is c7

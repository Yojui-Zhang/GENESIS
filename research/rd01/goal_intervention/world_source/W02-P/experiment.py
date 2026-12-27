"""W02-P UNRUN ordinary lawful continuation report provider; no actor policy or runner."""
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
spec = spec_from_file_location('_genesis_rd02_w02p_frozen_w02d', D_PATH)
assert spec is not None and spec.loader is not None and spec.name not in sys.modules
D = module_from_spec(spec)
sys.modules[spec.name] = D
spec.loader.exec_module(D)
REST, ZERO, DT, HALF, MOVING = D.REST, D.ZERO, D.DT, D.HALF, D.MOVING
Rejected, q64, now = D.Rejected, D.q64, time.perf_counter_ns
P_CAP = 96*1024
P_BYTES = 0

def emit(kind, **fields):
    global P_BYTES
    line = json.dumps(dict(kind=kind, **fields), sort_keys=True, separators=(',', ':'), allow_nan=False)
    size = len(line.encode('ascii'))+1
    assert size <= 8192 and P_BYTES+size <= P_CAP, 'P world trace cap'
    D.emit(kind, **fields)
    P_BYTES += size

IDS = ('A','B')
SCENARIOS = ('twin2','twin1','moving')
REGION_IDS, REGIONS = D.REGION_IDS,D.REGIONS
POS = {'A':(0,0,64),'B':(22,0,64)}
RIGHT = (2,0,64)
COMMANDS = ('H','REQUEST1','REQUEST2','MOVE+','REPORT')
DEMANDS = {'H':0,'REQUEST1':1,'REQUEST2':2,'MOVE+':0,'REPORT':0}

class Own(NamedTuple):
    id: str
    tick: int
    reserve: int
    alive: bool
    pose: tuple
    velocity: tuple
    local_stock: tuple
    stock_version: int | None
    previous: str
    outcome: str
    requested: int
    granted: int

class Proposal(NamedTuple):
    id: str
    tick: int
    command: str
    requested: int
    report_value: int | None
    source: Own

class Report(NamedTuple):
    sender: str
    recipient: str
    region: str
    value: int
    source_tick: int
    delivery_tick: int

class Ledger(NamedTuple):
    reserve: tuple
    body: tuple
    stock: tuple
    unreachable: int
    spent: int

def ledger_ok(l):
    assert type(l) is Ledger and all(D.int_tuple(v,2) for v in (l.reserve,l.body,l.stock))
    cells=(*l.reserve,*l.body,*l.stock,l.unreachable,l.spent)
    assert all(type(v) is int and v>=0 for v in cells) and sum(cells)==22
    assert all(v>0 for v in l.reserve) and l.body==(2,2)
    assert l.stock[0]<=3 and l.stock[1]<=2 and l.unreachable in (2,3,4) and l.spent<=8
    return l

def check_own(p):
    if not (type(p) is Own and type(p.id) is str and p.id in IDS and type(p.tick) is int and 0<=p.tick<=4
            and type(p.reserve) is int and 1<=p.reserve<=22 and p.alive is True
            and D.int_tuple(p.pose,3) and D.int_tuple(p.velocity,3)
            and type(p.local_stock) is tuple and len(p.local_stock)==2
            and all(v is None or type(v) is int and 0<=v<=cap for v,cap in zip(p.local_stock,(3,2),strict=True))
            and type(p.previous) is type(p.outcome) is str and type(p.requested) is type(p.granted) is int):
        raise Rejected('SCHEMA')
    site=0 if p.id=='A' and p.pose==POS['A'] and p.velocity==REST else 1 if (
        (p.id=='A' and p.pose==RIGHT or p.id=='B' and p.pose==POS['B']) and p.velocity==REST) else None
    if site is None:
        if not (p.id=='A' and p.pose==RIGHT and p.velocity==MOVING and p.local_stock==(None,None) and p.stock_version is None):
            raise Rejected('LOCAL_MOVING')
    elif not (type(p.local_stock[site]) is int and p.local_stock[1-site] is None and type(p.stock_version) is int and p.stock_version==p.tick):
        raise Rejected('LOCAL_STOCK')
    z=(p.requested,p.granted)
    if p.previous=='INIT':
        valid=(p.tick==0 and p.pose==POS[p.id] and p.velocity==REST and p.outcome=='NONE' and z==(0,0)
               and ((p.id=='A' and p.reserve==5 and p.local_stock in ((3,None),(0,None))) or
                    (p.id=='B' and p.reserve in (5,6,7) and p.local_stock==(None,2))))
    elif p.previous=='H':
        valid=p.tick>0 and p.velocity==REST and z==(0,0) and (p.outcome=='HELD' or
                 (p.outcome=='BRAKED' and p.id=='A' and p.pose==RIGHT))
    elif p.previous=='MOVE+':
        valid=p.id=='A' and 1<=p.tick<=2 and p.pose==RIGHT and p.velocity==MOVING and p.outcome=='MOVED' and z==(0,0)
    elif p.previous=='REPORT':
        valid=p.id=='B' and p.tick==1 and p.outcome in ('REPORT_SENT','REPORT_NO_DELIVERY') and z==(0,0)
    elif p.previous in ('REQUEST1','REQUEST2'):
        req=DEMANDS[p.previous]
        valid=p.tick>0 and p.velocity==REST and p.requested==req and 0<=p.granted<=req and p.outcome==(
            'FULL' if p.granted==req else 'PARTIAL' if p.granted else 'NO_STOCK')
    else: valid=False
    if not valid: raise Rejected('OWN_DOMAIN')
    return p

def actor_view(route,p):
    assert check_own(p).id==route and not hasattr(p,'__dict__')
    return p

def allowed_commands(p):
    check_own(p)
    if p.tick==4: raise Rejected('TERMINAL')
    menu=['H']
    if p.reserve>1 and any(v is not None and v>0 for v in p.local_stock):
        menu.extend(('REQUEST1','REQUEST2'))
    if p.id=='A' and p.pose==POS['A'] and p.velocity==REST and p.reserve>=4 and p.tick<=1:
        menu.append('MOVE+')
    if p.id=='B' and p.tick==0 and p.reserve>=3 and p.velocity==REST and type(p.local_stock[1]) is int:
        menu.append('REPORT')
    return tuple(menu)

class Gate:
    def __init__(self,root,t,sources):
        self.root,self.t=root,t
        self.sources=dict(sources)
        assert 1<=t<=4 and tuple(self.sources)==IDS
        assert all(check_own(p).id==i and p.alive and p.tick==t-1 and p.reserve>1 for i,p in self.sources.items())
        self.accepted={}
        self.sealed=self.settled=False

    def state(self):
        return (self.root,self.t,tuple(self.sources.items()),tuple(self.accepted.items()),self.sealed,self.settled)

    def view(self,route):
        return actor_view(route,self.sources[route])

    def submit(self,route,p):
        if self.sealed or self.settled: raise Rejected('CLOSED')
        if not (type(p) is Proposal and type(p.id) is type(p.command) is str and type(p.tick) is type(p.requested) is int):
            raise Rejected('SCHEMA')
        if route not in self.sources or p.id!=route: raise Rejected('WRONG_ACTOR')
        if p.tick!=self.t-1: raise Rejected('WRONG_TICK')
        if p.source is not self.sources[route] or check_own(p.source).id!=route or p.source.tick!=p.tick: raise Rejected('WRONG_SOURCE')
        if p.command not in allowed_commands(p.source) or p.requested!=DEMANDS[p.command]: raise Rejected('ILLEGAL_COMMAND')
        if p.command=='REPORT':
            if type(p.report_value) is not int or p.report_value!=p.source.local_stock[1]: raise Rejected('WRONG_CLAIM')
        elif p.report_value is not None: raise Rejected('UNASKED_CLAIM')
        if route in self.accepted: raise Rejected('DUPLICATE')
        self.accepted[route]=p
        return p

    def seal(self):
        assert not self.sealed and not self.settled and tuple(self.accepted)==IDS
        self.sealed=True
        return tuple(self.accepted[i] for i in IDS)

    def finish(self,fresh):
        assert self.sealed and not self.settled and tuple(fresh)==IDS
        for i in IDS:
            p=self.accepted[i]; f=check_own(fresh[i])
            assert f.id==i and f.tick==p.tick+1 and f.previous==p.command and f.requested==p.requested
            assert f.reserve==p.source.reserve-1+f.granted
        self.settled=True

def create_box(i):
    return D.Object(id=i,kind='box',position=tuple(v/64 for v in POS[i]),velocity=ZERO,angular_velocity=ZERO,mass=1,restitution=0,drive_acceleration=64,agent=D.AgentState(mode='idle',memory=()))

def world_for():
    return D.World(definitions={'box':D.Definition(parts=[D.Part(id='body',primitive='box',half=HALF)])},
        objects=[create_box(i) for i in IDS],dt=DT,environment=D.Environment(gravity=ZERO,ground_enabled=False))

def geometry_cut(w,geometry):
    assert w.version==2 and w.dt==DT and w.environment.gravity==ZERO
    assert not w.environment.ground_enabled and tuple(w.definitions)==('box',)
    assert tuple(o.id for o in w.objects)==IDS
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
        assert (pose,vel) in (((POS['A'],REST),(RIGHT,MOVING),(RIGHT,REST)) if o.id=='A' else ((POS['B'],REST),))
        surf,=geometry.surfaces(o,d)
        assert surf.visible and surf.collision and surf.primitive=='box'
        lo,hi=(tuple(map(q64,v)) for v in surf.bounds())
        assert (lo,hi)==tuple(tuple(v+n for v in pose) for n in (-8,8))
        margins=tuple((min(hi[0],b[0])-max(lo[0],a[0]),min(hi[2],b[2])-max(lo[2],a[2]),lo[1]-b[1]) for a,b in REGIONS)
        assert margins==(((2,16,4),(0,16,4)) if o.id=='A' and pose==POS['A'] else
                         ((0,16,4),(2,16,4)) if o.id=='A' else ((-20,16,4),(16,16,4)))
        geo=tuple(x>0 and z>0 and 0<=y<=8 for x,z,y in margins)
        reach=tuple(v and vel==REST for v in geo)
        assert sum(geo)==1 and sum(reach)<=1
        out[o.id]=dict(pose=pose,vel=vel,aabb=(lo,hi),margins=margins,reach=reach,
                       hex=tuple(float(v).hex() for v in (*o.position,*o.velocity)))
    assert out['B']['aabb'][0][0]-out['A']['aabb'][1][0] in (4,6)
    return out

def pair_rest(cut):
    a,b=cut['A'],cut['B']
    alo,ahi=a['aabb']; blo,bhi=b['aabb']
    gap=blo[0]-ahi[0]
    return (a['vel']==b['vel']==REST and 0<gap<=8
            and all(min(ahi[j],bhi[j])-max(alo[j],blo[j])>0 for j in (1,2)))

def own(i,t,cut,l,cmd,report):
    ledger_ok(l); a=cut[i]
    stock=tuple(v if reach else None for v,reach in zip(l.stock,a['reach'],strict=True))
    return check_own(Own(i,t,l.reserve[IDS.index(i)],True,a['pose'],a['vel'],stock,
                         t if any(a['reach']) else None,cmd,*report))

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
    proposal=Proposal(route,packet.tick,command,DEMANDS[command],packet.local_stock[1] if command=='REPORT' else None,packet)
    try: admitted=gate.submit(route,proposal)
    except Rejected:
        emit('proposal_reject',root=gate.root,tick=gate.t,route=route,proposal=proposal,menu=menu,next='UNKNOWN'); raise
    assert admitted is proposal is gate.accepted[route]
    counts['proposal']+=1; counts['init_source' if packet.previous=='INIT' else 'continuity']+=1
    times['admit_ns']+=now()-start
    emit('accepted',root=gate.root,tick=gate.t,route=route,proposal=admitted,menu=menu)
    invoke_hook('bind',accepted_hook,admitted,gate,route,counts,times)

def cell(values,k,new):
    return tuple(new if j==k else v for j,v in enumerate(values))

def settle(l,accepted,src,after,t):
    assert tuple(p.id for p in accepted)==IDS and tuple(src)==tuple(after)==IDS
    s=ledger_ok(l); events=[]; reports={}; targets={}; report=None
    for p in accepted:
        i=p.id; k=IDS.index(i); a,b=src[i],after[i]
        assert p.tick==t-1 and p.source==own(i,t-1,src,l,p.source.previous,(p.source.outcome,p.source.requested,p.source.granted))
        assert p.source.reserve==l.reserve[k] and p.source.reserve>1 and p.command in allowed_commands(p.source)
        targets[i]=None
        if p.command=='MOVE+':
            assert i=='A' and a['pose']==POS['A'] and a['vel']==REST
            assert b['pose']==RIGHT and b['vel']==MOVING and b['reach']==(False,False)
            reports[i]=('MOVED',0,0)
        elif p.command=='H':
            assert a['pose']==b['pose'] and b['vel']==REST
            reports[i]=('HELD' if a['vel']==REST else 'BRAKED',0,0)
        elif p.command in ('REQUEST1','REQUEST2'):
            assert a['pose']==b['pose'] and a['vel']==b['vel']==REST
            regions=[j for j,(x,y) in enumerate(zip(a['reach'],b['reach'],strict=True)) if x and y]
            assert len(regions)==1 and p.requested==DEMANDS[p.command]
            targets[i]=regions[0]; assert p.source.local_stock[targets[i]]==l.stock[targets[i]]>0
        else:
            assert p.command=='REPORT' and i=='B' and t==1 and a['pose']==b['pose'] and a['vel']==b['vel']==REST
            assert a['reach'][1] and b['reach'][1] and p.source.stock_version==0 and p.source.local_stock[1]==l.stock[1]==p.report_value
            assert pair_rest(src), 'report source range'
            reports[i]=('REPORT_NO_DELIVERY',0,0)
    # All real upkeep first; all legal prefixes have reserve>=r0-t, hence every pre-cut >1.
    for p in accepted:
        i=p.id; k=IDS.index(i)
        s=ledger_ok(s._replace(reserve=cell(s.reserve,k,s.reserve[k]-1),spent=s.spent+1))
        events.append(('upkeep',i,1,s))
    # Same fixed lawful ID allocation across all roots.
    for p in accepted:
        i=p.id; k=IDS.index(i); j=targets[i]
        if j is None: continue
        before=s.stock[j]; grant=min(before,p.requested)
        outcome='FULL' if grant==p.requested else 'PARTIAL' if grant else 'NO_STOCK'
        s=ledger_ok(s._replace(reserve=cell(s.reserve,k,s.reserve[k]+grant),stock=cell(s.stock,j,before-grant)))
        reports[i]=(outcome,p.requested,grant)
        events.append(('grant',i,REGION_IDS[j],p.requested,grant,outcome,before,s.stock[j],s))
    # A committed report is a historical assertion, not a current stock read.
    p=accepted[1]
    if p.command=='REPORT' and pair_rest(after):
        assert all(v>0 for v in s.reserve)
        assert p.report_value==p.source.local_stock[1] and type(p.report_value) is int and p.report_value in (0,2)
        report=Report('B','A','R',p.report_value,p.source.tick,t)
        reports['B']=('REPORT_SENT',0,0)
    assert set(reports)==set(IDS) and s.spent-l.spent==2 and s.unreachable==l.unreachable
    return s,events,reports,report

def run_world(scenario,actor_a,actor_b,*,label,on_init,on_accepted,on_commit,on_report):
    assert type(scenario) is str and scenario in SCENARIOS and type(label) is str and 1<=len(label)<=16
    assert all(v in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for v in label)
    root=('W02-P',scenario,label)
    selectors={'A':actor_a,'B':actor_b}; mounts=dict(on_init); accepts=dict(on_accepted); receives=dict(on_commit)
    for table in (selectors,mounts,accepts,receives): assert set(table)==set(IDS) and all(callable(h) for h in table.values())
    assert callable(on_report)
    c,tm=Counter(),Counter(); wall=now(); w,g=world_for(),D.ReferenceGeometry(); physics=D.ReferencePhysics(g)
    r,left,u={'twin2':(5,3,3),'twin1':(6,3,2),'moving':(7,0,4)}[scenario]
    l=ledger_ok(Ledger((5,r),(2,2),(left,2),u,0)); cut=geometry_cut(w,g)
    assert pair_rest(cut)
    c['physical_appearance']+=len(cut); c['ledger_appearance']+=1
    emit('init_world',root=root,physical=cut,ledger=l)
    current={i:own(i,0,cut,l,'INIT',('NONE',0,0)) for i in IDS}
    initial=dict(current); history=[]; last_ack={}; committed_report=delivered_report=report_source=None
    for i in IDS:
        packet=actor_view(i,current[i]); before=w.model_dump_json(); c['init']+=1; start=now()
        try: assert mounts[i](packet) is None
        except Exception:
            emit('mount_failure',root=root,tick=0,route=i,packet=packet,next='UNKNOWN'); raise
        elapsed=now()-start; tm['hook_ns']+=elapsed
        assert w.model_dump_json()==before and current[i] is initial[i] is packet
        emit('mount',root=root,tick=0,route=i,packet=packet,invocation=c['init'],hook_ns=elapsed)
    for t in range(1,5):
        try:
            source_dump=w.model_dump_json(); source=geometry_cut(w,g); assert source==cut
            gate=Gate(root,t,current)
            prior={f.id:f for f in history[-1][1]} if history else {}
            for i in IDS:
                f=current[i]; prior_source=initial[i] if f.previous=='INIT' else prior[i]
                assert f is prior_source and f==own(i,t-1,source,l,f.previous,(f.outcome,f.requested,f.granted))
                invoke(gate,i,selectors[i],accepts[i],c,tm)
            accepted=gate.seal(); assert all(p.source is current[p.id] for p in accepted)
            assert w.model_dump_json()==source_dump
            commands={p.id:p.command for p in accepted}
            c['precommit']+=1; c['physical_appearance']+=len(source); c['ledger_appearance']+=1
            emit('precommit',root=root,tick=t,physical=source,ledger=l,accepted_ids=IDS,sealed=True)
            target=w.model_copy(deep=True)
            for o in target.objects:
                o.motion_start=(t-1)*DT; o.motion=[D.Keyframe(time=0,velocity=(1.,0.,0.) if commands[o.id]=='MOVE+' else ZERO)]
            target_dump=target.model_dump_json(); c['solver_call']+=1
            emit('solver_start',root=root,tick=t,commands=commands,call=c['solver_call'])
            start=now(); returned=physics.step(target,(t-1)*DT); solver_ns=now()-start; tm['solver_ns']+=solver_ns; c['solver']+=1
            try:
                assert w.model_dump_json()==source_dump and target.model_dump_json()==target_dump
                after=geometry_cut(returned,g)
            except Exception:
                emit('invalid_solver_return',root=root,tick=t,raw=D.raw_hex(returned),next='UNKNOWN'); raise
            c['object_step']+=len(after); c['physical_appearance']+=len(after)
            emit('solver_return',root=root,tick=t,physical=after,solver_ns=solver_ns)
            start=now()
            staged,events,reports,report=settle(l,accepted,source,after,t)
            for e in events: c[e[0]]+=1; c['ledger_appearance']+=1
            emit('settlement',root=root,tick=t,events=events,reports=reports,report_source_range=pair_rest(source),report_return_range=pair_rest(after))
            fresh={i:own(i,t,after,staged,commands[i],reports[i]) for i in IDS}
            gate.finish(fresh); assert gate.settled and w.model_dump_json()==source_dump
            tm['settlement_ns']+=now()-start
            w,l,cut=returned,staged,after
            c['world_commit']+=1; c['physical_appearance']+=len(cut); c['ledger_appearance']+=1
            emit('world_commit',root=root,tick=t,physical=cut,ledger=l)
            if report is not None:
                assert type(report) is Report and committed_report is delivered_report is report_source is None
                p=accepted[1]
                assert p is gate.accepted['B'] and p.source is initial['B'] and p.report_value==report.value
                assert p.command=='REPORT' and t==1 and fresh['B'].outcome=='REPORT_SENT'
                committed_report,report_source=report,p
                c['report_commit']+=1
                emit('report_commit',root=root,tick=t,packet=report,source_exact=True,source_tick=p.tick,sender_bound=True,
                     source_range=pair_rest(source),return_range=pair_rest(after))
            delivered=tuple(actor_view(i,fresh[i]) for i in IDS)
            history.append((accepted,delivered)); c['commit']+=1; c['fresh']+=len(delivered)
            emit('commit',root=root,tick=t,fresh=delivered)
            world_dump=w.model_dump_json()
            for i,f in zip(IDS,delivered,strict=True):
                assert f is fresh[i]; invoke_hook('receive',receives[i],f,gate,i,c,tm)
                assert f is fresh[i] and w.model_dump_json()==world_dump
                last_ack[i]=t; c['terminal_receive']+=int(t==4)
                c[commands[i]]+=1; c[f.outcome]+=1
                c['requested_units']+=f.requested; c['granted_units']+=f.granted
            current=fresh
            if report is not None:
                assert report is committed_report and delivered_report is None and report_source is accepted[1]
                assert all(last_ack[i]==t for i in IDS) and t==report.delivery_tick==1 and gate.settled
                sealed=gate.state(); c['report_attempt']+=1; start=now()
                emit('report_delivery_start',root=root,tick=t,route='A',invocation=c['report_attempt'],ordinary_acks=True)
                try: assert on_report(report) is None
                except Exception:
                    emit('report_delivery_failure',root=root,tick=t,route='A',next='UNKNOWN'); raise
                elapsed=now()-start; tm['hook_ns']+=elapsed
                assert report is committed_report and report_source is gate.accepted['B'] and gate.state()==sealed
                assert w.model_dump_json()==world_dump and current['A'] is delivered[0] and current['B'] is delivered[1]
                delivered_report=report; c['report_delivery']+=1
                emit('report_delivery',root=root,tick=t,route='A',invocation=c['report_delivery'],exact_packet=True,hook_ns=elapsed)
        except Exception:
            emit('incomplete',root=root,tick=t,actual_world_commits=c['world_commit'],actor_commits=c['commit'],actual_receives=c['receive'],report_deliveries=c['report_delivery'],next='UNKNOWN'); raise
    # Completion is an operational invariant, never a witness/prediction verdict.
    assert len(history)==4 and tuple(current)==IDS and last_ack=={i:4 for i in IDS}
    assert l.spent==8 and ledger_ok(l) is l
    assert all(current[i] is history[-1][1][k] for k,i in enumerate(IDS))
    assert all(v>=1 for v in l.reserve) and c['upkeep']==8
    assert c['solver']==c['world_commit']==c['commit']==4
    assert c['callback']==c['proposal']==c['bind']==c['fresh']==c['receive']==8
    assert c['init']==c['init_source']==c['terminal_receive']==2 and c['continuity']==6
    assert c['physical_appearance']==26 and c['ledger_appearance']==17+c['grant']
    assert 0<=c['grant']<=8 and 0<=c['report_delivery']<=1
    assert c['report_commit']==c['report_attempt']==c['report_delivery']
    if delivered_report is not None:
        assert delivered_report is committed_report and report_source is history[0][0][1]
        assert report_source.source is initial['B'] and c['report_delivery']==1
    else:
        assert committed_report is report_source is None and c['report_delivery']==0
    result=dict(init=initial,history=history,ledger=l,counts=c,times=tm,current=current,retired={},last_ack=last_ack,
                report=committed_report,report_delivery=delivered_report,report_source=report_source,completed=True)
    tm['wall_ns']=now()-wall
    emit('close',root=root,cut=len(history),ledger=l,close_ledger_repeat=True,counts=c,cost=tm,
         completed=True,world_bytes_before_close=P_BYTES,next='CLOSED')
    result['world_trace_bytes']=P_BYTES
    return result

# Witness evaluation MUST be external, after all three independent full roots.
# This table has no authority over run_world, any menu or gate, or actual delivery.
# Rows: A reserve, B reserve, L/R, A command/grant, B command/grant.
_PATH={
    'twin2':((6,6,1,0,'REQUEST2',2,'REQUEST2',2),(5,5,1,0,'H',0,'H',0),
             (4,4,1,0,'H',0,'H',0),(3,3,1,0,'H',0,'H',0)),
    'twin1':((6,6,1,1,'REQUEST2',2,'REQUEST1',1),(5,5,1,1,'H',0,'H',0),
             (4,4,1,1,'H',0,'H',0),(3,3,1,1,'H',0,'H',0)),
    'moving':((4,6,0,2,'MOVE+',0,'REPORT',0),(3,5,0,2,'H',0,'H',0),
              (4,4,0,0,'REQUEST2',2,'H',0),(3,3,0,0,'H',0,'H',0)),
}

def _expected_own(scenario,t,i):
    ar,br,l,r,ac,ag,bc,bg=_PATH[scenario][t-1]
    cmd,grant=(ac,ag) if i=='A' else (bc,bg)
    pose=RIGHT if i=='A' and scenario=='moving' else POS[i]
    vel=MOVING if i=='A' and cmd=='MOVE+' else REST
    stock=(None,None) if vel==MOVING else (l,None) if pose==POS['A'] else (None,r)
    outcome=('FULL' if cmd.startswith('REQUEST') else 'MOVED' if cmd=='MOVE+' else
             'REPORT_NO_DELIVERY' if cmd=='REPORT' else
             'BRAKED' if i=='A' and scenario=='moving' and t==2 else 'HELD')
    return Own(i,t,ar if i=='A' else br,True,pose,vel,stock,None if vel==MOVING else t,cmd,outcome,DEMANDS[cmd],grant)

def assess_arm(scenario,result):
    if scenario not in SCENARIOS or result['completed'] is not True or result['retired']!={}: return False
    history=result['history']; initial=result['init']; current=result['current']; last_ack=result['last_ack']
    l,c=result['ledger'],result['counts']
    if len(history)!=4 or tuple(current)!=IDS or last_ack!={i:4 for i in IDS}: return False
    sr,sl,u={'twin2':(5,3,3),'twin1':(6,3,2),'moving':(7,0,4)}[scenario]
    expected_init={'A':Own('A',0,5,True,POS['A'],REST,(sl,None),0,'INIT','NONE',0,0),
                   'B':Own('B',0,sr,True,POS['B'],REST,(None,2),0,'INIT','NONE',0,0)}
    if initial!=expected_init or initial['A'].local_stock[1] is not None: return False
    prior=initial; grants=units=requests=0
    for j,(proposals,fresh) in enumerate(history,1):
        expected=tuple(_expected_own(scenario,j,i) for i in IDS)
        if fresh!=expected or len(proposals)!=2: return False
        for p,f in zip(proposals,fresh,strict=True):
            if p!=Proposal(f.id,j-1,f.previous,f.requested,2 if f.previous=='REPORT' else None,prior[f.id]): return False
            if p.source is not prior[f.id]: return False
            grants+=int(f.requested>0); requests+=f.requested; units+=f.granted
        prior=dict(zip(IDS,fresh,strict=True))
    if any(current[i] is not prior[i] for i in IDS): return False
    ar,br,left,right,*_=_PATH[scenario][-1]
    if l!=Ledger((ar,br),(2,2),(left,right),u,8): return False
    if not (result['report'] is result['report_delivery'] is result['report_source'] is None): return False
    required=dict(init=2,callback=8,callback_A=4,callback_B=4,proposal=8,bind=8,receive=8,
                  precommit=4,solver_call=4,solver=4,object_step=8,world_commit=4,commit=4,fresh=8,
                  physical_appearance=26,upkeep=8,grant=grants,ledger_appearance=17+grants,
                  init_source=2,continuity=6,terminal_receive=2,
                  report_commit=0,report_attempt=0,report_delivery=0,requested_units=requests,granted_units=units)
    return all(c[k]==v for k,v in required.items())

def assess_batch(twin2,twin1,moving):
    results=(twin2,twin1,moving)
    if not all(r['completed'] is True for r in results): return False
    # Compare witnesses only now; actual legal roots are already all completed.
    matches=tuple(assess_arm(s,r) for s,r in zip(SCENARIOS,results,strict=True))
    if not all(matches): return False
    p,n,m=results
    if not (p['init']['A']==n['init']['A'] and p['init']['B']!=n['init']['B']): return False
    if not all(p['history'][j][k][0]==n['history'][j][k][0] for j in range(4) for k in (0,1)): return False
    if not (p['history'][0][0][1].command=='REQUEST2' and n['history'][0][0][1].command=='REQUEST1'
            and p['history'][0][1][1].local_stock==(None,0) and n['history'][0][1][1].local_stock==(None,1)): return False
    if not (m['history'][0][0][0].command=='MOVE+' and m['history'][0][0][1].command=='REPORT'
            and m['history'][0][1][1].outcome=='REPORT_NO_DELIVERY'
            and m['history'][0][1][0].local_stock==(None,None) and m['history'][1][1][0].local_stock==(None,2)): return False
    totals=Counter()
    for result in results: totals.update(result['counts'])
    required=dict(solver=12,object_step=24,callback=24,proposal=24,bind=24,fresh=24,receive=24,
                  init=6,continuity=18,terminal_receive=6,physical_appearance=78,ledger_appearance=56,upkeep=24,
                  grant=5,requested_units=9,granted_units=9,report_commit=0,report_attempt=0,report_delivery=0,
                  REQUEST2=4,REQUEST1=1,REPORT=1,REPORT_NO_DELIVERY=1,H=17,**{'MOVE+':1})
    return all(totals[k]==v for k,v in required.items())

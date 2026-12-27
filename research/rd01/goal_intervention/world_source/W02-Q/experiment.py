"""W02-Q UNRUN exact historical-cut reconstruction and ordinary suffix provider; no actor policy or runner."""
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
spec = spec_from_file_location('_genesis_rd02_w02q_frozen_w02d', D_PATH)
assert spec is not None and spec.loader is not None and spec.name not in sys.modules
D = module_from_spec(spec)
sys.modules[spec.name] = D
spec.loader.exec_module(D)
REST, ZERO, DT, HALF, MOVING = D.REST, D.ZERO, D.DT, D.HALF, D.MOVING
Rejected, q64, now = D.Rejected, D.q64, time.perf_counter_ns
Q_CAP = 96*1024
Q_BYTES = 0

def emit(kind, **fields):
    global Q_BYTES
    line = json.dumps(dict(kind=kind, **fields), sort_keys=True, separators=(',', ':'), allow_nan=False)
    size = len(line.encode('ascii'))+1
    assert size <= 8192 and Q_BYTES+size <= Q_CAP, 'Q world trace cap'
    D.emit(kind, **fields)
    Q_BYTES += size

IDS = ('A','B')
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
    counts['proposal']+=1; counts['restore_source' if packet.tick==1 else 'continuity']+=1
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

# Exact custody of one historical source, not a general snapshot format.
PREFIX_SHA = '0292c4fefbf7d44f160eff2b68106a1af9e481d4a8352c0b5b870b803b586621'
P_SOURCE_SHA = '8899373c1b63e96de55e5d8f505cdc203082eeac7aeb7a14d5428cfad8f14e86'
PREFIX_SIZE, PREFIX_ROWS = 4290, 17
SOURCE_ROOT = ('W02-P','moving','E15')

class Restore(NamedTuple):
    initial: Own
    menu: tuple
    proposal: Proposal
    fresh: Own

class Cut(NamedTuple):
    world: object
    ledger: Ledger
    physical: dict
    restores: dict


def _canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',', ':'),allow_nan=False)


def _unique_pairs(pairs):
    result={}
    for k,v in pairs:
        assert k not in result, 'duplicate prefix key'
        result[k]=v
    return result


def _nonfinite(value):
    raise Rejected('NONFINITE_PREFIX')


def _row(row,kind,*,ns=None,**payload):
    assert type(row) is dict
    wanted=dict(kind=kind,root=SOURCE_ROOT,**payload)
    if ns is not None:
        elapsed=row[ns]
        assert type(elapsed) is int and 0<=elapsed<=25_000_000_000
        wanted[ns]=elapsed
    # JSON equality checks explicit schema, including bool vs integer and float.
    assert _canonical(row)==_canonical(wanted), 'prefix row mismatch: '+kind


def _own_record(record):
    assert type(record) is list and len(record)==12
    for i in (4,5,6): assert type(record[i]) is list
    packet=check_own(Own(*record[:4],tuple(record[4]),tuple(record[5]),tuple(record[6]),*record[7:]))
    assert _canonical(packet)==_canonical(record)
    return packet


def _ledger_record(record):
    assert type(record) is list and len(record)==5 and all(type(v) is list for v in record[:3])
    ledger=ledger_ok(Ledger(*(tuple(v) for v in record[:3]),*record[3:]))
    assert _canonical(ledger)==_canonical(record)
    return ledger


def restore_cut(prefix_bytes):
    # Only this exact original byte range. No original whole log or later rows.
    assert type(prefix_bytes) is bytes and len(prefix_bytes)==PREFIX_SIZE
    assert sha256(prefix_bytes).hexdigest()==PREFIX_SHA and prefix_bytes.endswith(b'\n')
    lines=prefix_bytes[:-1].decode('ascii').split('\n')
    assert len(lines)==PREFIX_ROWS and all(lines)
    rows=[]
    for line in lines:
        row=json.loads(line,object_pairs_hook=_unique_pairs,parse_constant=_nonfinite)
        assert type(row) is dict and _canonical(row)==line
        rows.append(row)
    (init,ma,mb,ca,aa,ba,cb,ab,bb,pre,ss,sr,se,wc,cm,ra,rb)=rows
    # Source-derived immutable constructor. Canonical full model validation mirrors
    # the original solver return's final normalization; no historical solve.
    w=D.World.model_validate(world_for().model_dump()); g=D.ReferenceGeometry()
    fixed=w.model_dump(); at0=geometry_cut(w,g)
    l0=_ledger_record(init['ledger'])
    assert l0==Ledger((5,7),(2,2),(0,2),4,0) and pair_rest(at0)
    _row(init,'init_world',physical=at0,ledger=l0)
    initial={}; menus={}; accepted={}
    for i,m,c,a,b,ix in (('A',ma,ca,aa,ba,1),('B',mb,cb,ab,bb,2)):
        packet=_own_record(m['packet']); assert packet==own(i,0,at0,l0,'INIT',('NONE',0,0))
        _row(m,'mount',ns='hook_ns',invocation=ix,route=i,tick=0,packet=packet)
        command=c['returned_command']; menu=allowed_commands(packet)
        assert type(command) is str and command in menu and command==('MOVE+' if i=='A' else 'REPORT')
        record=a['proposal']; assert type(record) is list and len(record)==6
        proposal=Proposal(record[0],record[1],record[2],record[3],record[4],packet)
        assert _canonical(record)==_canonical(proposal)
        assert type(proposal.tick) is type(proposal.requested) is int and proposal.tick==0
        assert proposal.id==i and proposal.command==command and proposal.requested==DEMANDS[command]
        if command=='REPORT': assert type(proposal.report_value) is int and proposal.report_value==packet.local_stock[1]
        else: assert proposal.report_value is None
        _row(c,'callback',ns='callback_ns',invocation=ix,route=i,tick=1,returned_command=command)
        _row(a,'accepted',route=i,tick=1,proposal=proposal,menu=menu)
        _row(b,'bind',ns='hook_ns',invocation=ix,route=i,tick=1,exact_packet=True)
        initial[i]=packet; menus[i]=menu; accepted[i]=proposal
    _row(pre,'precommit',tick=1,physical=at0,ledger=l0,accepted_ids=IDS,sealed=True)
    commands={i:accepted[i].command for i in IDS}
    _row(ss,'solver_start',tick=1,commands=commands,call=1)
    # Exact six recorded binary64 hex fields determine position/velocity. All
    # other solver-relevant values below come from frozen source, not guesses.
    projected=wc['physical']; assert type(projected) is dict and tuple(projected)==IDS
    for o in w.objects:
        hexes=projected[o.id]['hex']; assert type(hexes) is list and len(hexes)==6
        assert all(type(h) is str for h in hexes)
        floats=tuple(float.fromhex(h) for h in hexes)
        assert tuple(v.hex() for v in floats)==tuple(hexes)
        o.position=floats[:3]; o.velocity=floats[3:]
        o.motion_start=0*DT
        o.motion=[D.Keyframe(time=0,velocity=(1.,0.,0.) if commands[o.id]=='MOVE+' else ZERO)]
    w=D.World.model_validate(w.model_dump()); derived=w.model_dump()
    assert _canonical({k:v for k,v in derived.items() if k!='objects'})==_canonical({k:v for k,v in fixed.items() if k!='objects'})
    changes={'position','velocity','motion_start','motion'}
    for before,after in zip(fixed['objects'],derived['objects'],strict=True):
        assert _canonical({k:v for k,v in after.items() if k not in changes})==_canonical({k:v for k,v in before.items() if k not in changes})
        motion=({'time':0.0,'targets':{},'velocity':(1.,0.,0.) if commands[after['id']]=='MOVE+' else ZERO},)
        assert after['motion_start']==0.0 and _canonical(after['motion'])==_canonical(motion)
    at1=geometry_cut(w,g)
    assert at1['A']['pose']==RIGHT and at1['A']['vel']==MOVING and not any(at1['A']['reach'])
    assert at1['B']==at0['B'] and not pair_rest(at1)
    _row(sr,'solver_return',ns='solver_ns',tick=1,physical=at1)
    # Check the original observed ledger chain; do NOT replay settle or a gate.
    events=se['events']; assert type(events) is list and len(events)==2
    l_a=_ledger_record(events[0][-1]); l1=_ledger_record(wc['ledger'])
    assert l_a==l0._replace(reserve=(4,7),spent=1)
    assert l1==l_a._replace(reserve=(4,6),spent=2)
    observed_reports={'A':('MOVED',0,0),'B':('REPORT_NO_DELIVERY',0,0)}
    _row(se,'settlement',tick=1,events=(('upkeep','A',1,l_a),('upkeep','B',1,l1)),
         reports=observed_reports,report_source_range=True,report_return_range=False)
    _row(wc,'world_commit',tick=1,physical=at1,ledger=l1)
    actual_fresh=cm['fresh']; assert type(actual_fresh) is list and len(actual_fresh)==2
    restored={}
    for i,record,ack,ix in zip(IDS,actual_fresh,(ra,rb),(1,2),strict=True):
        fresh=_own_record(record)
        assert fresh==own(i,1,at1,l1,commands[i],observed_reports[i]) and fresh is not initial[i]
        assert fresh.reserve==initial[i].reserve-1+fresh.granted
        assert accepted[i].source is initial[i]
        _row(ack,'receive',ns='hook_ns',invocation=ix,route=i,tick=1,exact_packet=True)
        restored[i]=Restore(initial[i],menus[i],accepted[i],fresh)
    _row(cm,'commit',tick=1,fresh=tuple(restored[i].fresh for i in IDS))
    # Frozen actual B outcome + source/returned pair range excludes an addressed
    # report; ordinary ACKs completed, no outstanding callback after receive B.
    return Cut(w,l1,at1,restored)


def run_suffix(prefix_bytes,actor_a,actor_b,*,label,on_restore,on_ready,on_accepted,on_commit):
    assert type(label) is str and 1<=len(label)<=16
    assert all(v in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for v in label)
    root=('W02-Q','moving_t1',label)
    selectors={'A':actor_a,'B':actor_b}; restorers=dict(on_restore); accepts=dict(on_accepted); receives=dict(on_commit)
    for table in (selectors,restorers,accepts,receives): assert set(table)==set(IDS) and all(callable(h) for h in table.values())
    assert callable(on_ready)
    c,tm=Counter(),Counter(); wall=now(); start=now(); source=restore_cut(prefix_bytes)
    tm['reconstruct_ns']+=now()-start
    w,l,cut,restores=source; g=D.ReferenceGeometry(); physics=D.ReferencePhysics(g)
    assert geometry_cut(w,g)==cut and tuple(restores)==IDS
    current={i:restores[i].fresh for i in IDS}; history=[]; last_ack={}
    c['restored_physical']=2; c['restored_ledger']=1
    c['physical_appearance']+=len(cut); c['ledger_appearance']+=1
    emit('source_cut_restored',root=root,tick=1,source_root=SOURCE_ROOT,prefix_sha=PREFIX_SHA,
         physical=cut,ledger=l,source_reconstruction=True,new_observation=False)
    # The local record is reconstructed history, NOT a mount/observation/new
    # ordinary decision/receipt. No raw prefix, peer data or root passes to hook.
    frozen=w.model_dump_json()
    for i in IDS:
        record=restores[i]; assert record.proposal.source is record.initial and current[i] is record.fresh
        start=now(); c['restore_attempt']+=1
        try: assert restorers[i](record) is None
        except Exception:
            emit('restore_failure',root=root,tick=1,route=i,next='UNKNOWN'); raise
        elapsed=now()-start; tm['hook_ns']+=elapsed
        assert w.model_dump_json()==frozen and current[i] is record.fresh and restores[i] is record
        last_ack[i]=1; c['restore']+=1
        emit('restore_ack',root=root,tick=1,route=i,record=record,invocation=c['restore'],hook_ns=elapsed,new_observation=False)
    assert last_ack=={'A':1,'B':1}; start=now(); c['ready_attempt']+=1
    # Consumer/operator only; no world argument or target in world law.
    try: assert on_ready() is None
    except Exception:
        emit('ready_failure',root=root,tick=1,next='UNKNOWN'); raise
    elapsed=now()-start; tm['hook_ns']+=elapsed
    assert w.model_dump_json()==frozen and all(current[i] is restores[i].fresh for i in IDS)
    c['ready']+=1; emit('ready',root=root,tick=1,restore_acks=True,hook_ns=elapsed)
    for t in range(2,5):
        try:
            source_dump=w.model_dump_json(); source_geometry=geometry_cut(w,g); assert source_geometry==cut
            gate=Gate(root,t,current)
            prior={f.id:f for f in history[-1][1]} if history else {i:restores[i].fresh for i in IDS}
            for i in IDS:
                f=current[i]; assert f is prior[i] and f==own(i,t-1,source_geometry,l,f.previous,(f.outcome,f.requested,f.granted))
                invoke(gate,i,selectors[i],accepts[i],c,tm)
            accepted=gate.seal(); assert all(p.source is current[p.id] for p in accepted)
            assert w.model_dump_json()==source_dump
            commands={p.id:p.command for p in accepted}
            assert all(cmd in ('H','REQUEST1','REQUEST2') for cmd in commands.values())
            c['precommit']+=1; c['physical_appearance']+=len(source_geometry); c['ledger_appearance']+=1
            emit('precommit',root=root,tick=t,physical=source_geometry,ledger=l,accepted_ids=IDS,sealed=True)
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
            staged,events,reports,report=settle(l,accepted,source_geometry,after,t)
            assert report is None
            for e in events: c[e[0]]+=1; c['ledger_appearance']+=1
            emit('settlement',root=root,tick=t,events=events,reports=reports,report_source_range=pair_rest(source_geometry),report_return_range=pair_rest(after))
            fresh={i:own(i,t,after,staged,commands[i],reports[i]) for i in IDS}
            gate.finish(fresh); assert gate.settled and w.model_dump_json()==source_dump
            tm['settlement_ns']+=now()-start
            w,l,cut=returned,staged,after
            c['world_commit']+=1; c['physical_appearance']+=len(cut); c['ledger_appearance']+=1
            emit('world_commit',root=root,tick=t,physical=cut,ledger=l)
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
        except Exception:
            emit('incomplete',root=root,tick=t,actual_world_commits=c['world_commit'],actor_commits=c['commit'],actual_receives=c['receive'],next='UNKNOWN'); raise
    # Operational only, no predicted witness or archived suffix enters this check.
    assert len(history)==3 and last_ack=={'A':4,'B':4} and tuple(current)==IDS
    assert l.spent==8 and ledger_ok(l) is l and all(v>=1 for v in l.reserve)
    assert all(current[i] is history[-1][1][k] for k,i in enumerate(IDS))
    assert c['restore']==c['restore_attempt']==2 and c['ready']==c['ready_attempt']==1
    assert c['solver']==c['world_commit']==c['commit']==3 and c['upkeep']==6
    assert c['callback']==c['proposal']==c['bind']==c['fresh']==c['receive']==6
    assert c['restore_source']==2 and c['continuity']==4 and c['terminal_receive']==2 and c['init']==0
    assert c['physical_appearance']==20 and c['ledger_appearance']==13+c['grant'] and 0<=c['grant']<=6
    assert c['report_commit']==c['report_attempt']==c['report_delivery']==0
    result=dict(restored=restores,source_cut=source.physical,source_ledger=source.ledger,history=history,
                ledger=l,counts=c,times=tm,current=current,last_ack=last_ack,completed=True)
    tm['wall_ns']=now()-wall
    emit('close',root=root,cut=4,ledger=l,close_ledger_repeat=True,counts=c,cost=tm,completed=True,world_bytes_before_close=Q_BYTES,next='CLOSED')
    result['world_trace_bytes']=Q_BYTES
    return result

from __future__ import annotations
from bisect import bisect_right
from copy import deepcopy
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable
import hashlib, json, math, os, warnings
from .contracts import World
from .physics import PhysicsBackend
from ..config import Settings
from ..io import atomic_bytes


def history_budget(data: dict, max_ticks: int) -> tuple[str, int | None]:
    """Conservative solver-step bound for a trusted live dump, not validation."""
    frames: dict[str, list[int]] = {}
    for row in data['keyframes']:
        tick = row['tick']
        if tick > max_ticks:
            return 'BUDGET_EXCEEDED', None
        frames.setdefault(row['head'], []).append(tick)

    targets = {(head, data['branch_ticks'][name]) for name, head in data['branches'].items()}
    targets.add((data['head'], data['tick']))
    if any(tick > max_ticks for _, tick in targets):
        return 'BUDGET_EXCEEDED', None

    # Same-head verified frames telescope. Ignore cross-head ancestor savings
    # and other periodic replay hints; this is an upper, not a lower, bound.
    upper = 0
    for ticks in frames.values():
        ticks.sort()
        upper += ticks[-1]
    for head, tick in targets:
        ticks = frames.get(head, [])
        i = bisect_right(ticks, tick)
        upper += tick - (ticks[i - 1] if i else 0)
    return ('BUDGET_FIT' if upper <= max_ticks else 'BUDGET_UNKNOWN'), upper


def save_timeline_json(path: Path, data: dict, max_ticks: int) -> None:
    """Guard ordinary JSON save; an unqualified history may be archived once."""
    status, upper = history_budget(data, max_ticks)
    # Test the directory entry, including a dangling symlink, not its target.
    exists = os.path.lexists(path)
    if status != 'BUDGET_FIT':
        reason = ('a required tick exceeds the replay budget' if status == 'BUDGET_EXCEEDED'
                  else f'cannot prove fit within the replay budget (upper bound {upper})')
        message = (f'{status}: {reason}; max_ticks={max_ticks}. '
                   'Use a new path to archive or explicitly increase the trusted replay budget.')
        if exists:
            raise ValueError(message)
        warnings.warn(message + ' The archive is not certified restorable under this budget.',
                      RuntimeWarning, stacklevel=2)
    atomic_bytes(path, json.dumps(data, ensure_ascii=False, indent=2).encode(),
                 replace=exists)


def digest(value:Any)->str:
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()).hexdigest()


def regions(world:World,size:float)->dict[str,list[str]]:
    index:dict[str,list[str]]={}
    for o in world.objects:
        key=','.join(str(math.floor(x/size)) for x in o.position)
        index.setdefault(key,[]).append(o.id)
    return {k:sorted(v) for k,v in sorted(index.items())}


def diff(before:World,after:World,size:float)->dict:
    a,b=before.model_dump(mode='json'),after.model_dump(mode='json')
    aa={o['id']:o for o in a['objects']};bb={o['id']:o for o in b['objects']}
    changed=set(k for k in aa.keys()|bb.keys() if aa.get(k)!=bb.get(k))
    defs={k:v for k,v in b['definitions'].items() if a['definitions'].get(k)!=v};deleted=sorted(set(a['definitions'])-set(b['definitions']))
    affected=changed|{o.id for w in (before,after) for o in w.objects if o.kind in defs or o.kind in deleted}
    globals_={k:v for k,v in b.items() if k not in ('objects','definitions') and a.get(k)!=v}
    if 'environment' in globals_ or 'lights' in globals_:affected|=set(aa)|set(bb)
    touched=sorted({key for w in (before,after) for key,ids in regions(w,size).items() if affected.intersection(ids)})
    return {'upsert':{k:bb[k] for k in sorted(changed&bb.keys())},'remove':sorted(changed-bb.keys()),'order':[o['id'] for o in b['objects']] if [o['id'] for o in a['objects']]!=[o['id'] for o in b['objects']] else None,'definitions':defs,'delete_definitions':deleted,'globals':globals_,'regions':touched}


def apply(world:World,patch:dict)->World:
    raw=world.model_dump(mode='json');objects={o['id']:o for o in raw['objects']}
    for key in patch['remove']:
        if key not in objects:raise ValueError('event removes missing object')
        del objects[key]
    for key,obj in patch['upsert'].items():
        if key!=obj['id']:raise ValueError('event ID mismatch')
        objects[key]=obj
    order=patch['order'] if patch['order'] is not None else list(objects)
    if len(order)!=len(objects) or set(order)!=set(objects):raise ValueError('invalid event object order')
    raw['objects']=[objects[k] for k in order]
    for key in patch['delete_definitions']:del raw['definitions'][key]
    raw['definitions'].update(patch['definitions'])
    if not set(patch['globals'])<=set(raw)-{'objects','definitions','dt','version'}:raise ValueError('invalid event global patch')
    raw.update(patch['globals']);return World.model_validate(raw)

@dataclass(frozen=True, init=False)
class Event:
    parent:str
    tick:int
    _patch_json: str = field(compare=False)  # id covers the canonical payload, independent of key order.
    cause:str
    id:str

    def __init__(self, parent: str, tick: int, patch: dict, cause: str, id: str | None = None):
        if not (isinstance(parent, str) and type(tick) is int and isinstance(patch, dict) and isinstance(cause, str)):
            raise ValueError('invalid event payload')
        encoded = json.dumps(patch, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
        object.__setattr__(self, 'parent', parent)
        object.__setattr__(self, 'tick', tick)
        object.__setattr__(self, '_patch_json', encoded)
        object.__setattr__(self, 'cause', cause)
        expected = digest(dict(parent=parent, tick=tick, patch=self.patch, cause=cause))
        if id is not None and id != expected:
            raise ValueError('invalid event ID')
        object.__setattr__(self, 'id', expected)

    @property
    def patch(self) -> dict:
        # Never lend mutable event contents to replay, path() or export callers.
        return json.loads(self._patch_json)

    @classmethod
    def make(cls, parent: str, tick: int, patch: dict, cause: str) -> Event:
        return cls(parent, tick, patch, cause)

    def data(self)->dict:return {'parent':self.parent,'tick':self.tick,'patch':self.patch,'cause':self.cause,'id':self.id}

class Timeline:
    """Content-addressed append-only revision DAG; snapshots are acceleration hints, not event replacements."""
    def __init__(self,world:World,physics:PhysicsBackend,settings:Settings)->None:
        self.settings=settings;self.physics=physics;self.initial=World.model_validate(world.model_dump());self.root=digest(self.initial.model_dump(mode='json'))
        self.events:dict[str,Event]={};self.head=self.root;self.tick=0;self.world=self.initial.model_copy(deep=True)
        self.snapshots:dict[tuple[str,int],World]={(self.root,0):self.world.model_copy(deep=True)};self.branches:dict[str,str]={};self.branch_ticks:dict[str,int]={}
    def path(self,head:str)->list[Event]:
        out=[];seen=set()
        while head!=self.root:
            if head in seen or head not in self.events:raise ValueError('invalid event ancestry')
            seen.add(head);e=self.events[head];out.append(e);head=e.parent
        out.reverse()
        if any(a.tick>b.tick for a,b in zip(out,out[1:])):raise ValueError('event time reversal')
        return out
    def _replay(self, target: int, head: str, *, allow_current: bool = True,
                charge: Callable[[int], None] | None = None) -> World:
        if target<0:raise ValueError('negative tick')
        path=self.path(head);ancestors={self.root: path[0].tick if path else math.inf}
        for i,e in enumerate(path):ancestors[e.id]=path[i+1].tick if i+1<len(path) else math.inf
        starts=[(t,w) for (h,t),w in self.snapshots.items() if h in ancestors and t<=target and t<ancestors[h]]
        if allow_current and head==self.head and self.tick<=target:starts.append((self.tick,self.world))
        if starts:
            start,w=max(starts,key=lambda x:x[0]);w=w.model_copy(deep=True)
        else:
            start=0;w=self.initial.model_copy(deep=True)
            for e in path:
                if e.tick==0:w=apply(w,e.patch)
        if target-start>self.settings.max_ticks:raise ValueError('seek exceeds replay budget; advance incrementally or use a keyframe')
        if charge is not None:
            charge(target - start)
        by_tick:dict[int,list[Event]]={}
        for e in path:
            if start<e.tick<=target:by_tick.setdefault(e.tick,[]).append(e)
        pending={}
        for tick in range(start+1,target+1):
            if len(w.objects) > self.settings.object_budget:
                raise ValueError('object budget exceeded before replay step')
            w=self.physics.step(w,tick*w.dt)
            for e in by_tick.get(tick,[]):w=apply(w,e.patch)
            if tick%self.settings.checkpoint_interval==0:pending[(head,tick)]=w.model_copy(deep=True)
        self.snapshots.update(pending);return w
    def seek(self,tick:int)->World:
        w=self._replay(tick,self.head);self.tick,self.world=tick,w;return w.model_copy(deep=True)
    def step(self,count:int)->World:
        if count<0:raise ValueError('negative step')
        return self.seek(self.tick+count)
    def edit(self,world:World,cause:str='edit')->None:
        w=World.model_validate(world.model_dump())
        if w.dt!=self.initial.dt:raise ValueError('dt change requires a new timeline')
        patch=diff(self.world,w,self.settings.region_size)
        # After a historical edit, retain the old future as an accessible branch.
        eligible=[e for e in self.path(self.head) if e.tick<=self.tick];parent=eligible[-1].id if eligible else self.root
        e=Event.make(parent,self.tick,patch,cause)
        if apply(self.world,patch)!=w:raise ValueError('event patch roundtrip mismatch')
        if parent!=self.head:
            base='history-'+self.head[:12]
            pair=(self.head,max(self.tick,self.path(self.head)[-1].tick))
            # Keep the legacy name when free. After a collision, reuse only
            # an exact canonical numeric suffix, including one after a gap.
            if base not in self.branches:
                self.branches[base],self.branch_ticks[base]=pair
            elif (self.branches[base],self.branch_ticks[base])!=pair and not any(
                    isinstance(name,str) and name.startswith(base+'-')
                    and (suffix:=name[len(base)+1:]).isascii()
                    and suffix.isdecimal() and suffix[0]!='0'
                    and (head,self.branch_ticks[name])==pair
                    for name,head in self.branches.items()):
                serial=1;name=f'{base}-{serial}'
                while name in self.branches:
                    serial+=1;name=f'{base}-{serial}'
                self.branches[name],self.branch_ticks[name]=pair
        self.events.setdefault(e.id,e);self.head=e.id;self.world=w.model_copy(deep=True)
        if self.tick%self.settings.checkpoint_interval==0:self.snapshots[(self.head,self.tick)]=self.world.model_copy(deep=True)
    def bookmark(self,name:str)->None:
        if not name or name in self.branches:raise ValueError('duplicate or empty branch')
        self.branches[name]=self.head;self.branch_ticks[name]=self.tick
    def checkout(self,name:str,tick:int)->World:
        head=self.branches[name];w=self._replay(tick,head,allow_current=False);self.head,self.tick,self.world=head,tick,w;return w.model_copy(deep=True)
    def dump(self)->dict:
        snaps=[]
        # Persist periodic keyframes and the current cursor. Non-periodic edit snapshots remain an in-memory cache.
        candidates={k:w for k,w in self.snapshots.items() if k[1]%self.settings.checkpoint_interval==0}
        candidates[(self.head,self.tick)]=self.world
        for (head,tick),w in sorted(candidates.items()):
            row={'head':head,'tick':tick,'world':w.model_dump(mode='json')};snaps.append({**row,'hash':digest(row)})
        return {'version':8,'backend':getattr(self.physics,'backend_id','reference-v1'),'backend_options':deepcopy(getattr(self.physics,'options',{})),'region_size':self.settings.region_size,'initial':self.initial.model_dump(mode='json'),'root':self.root,'events':[e.data() for e in self.events.values()],'head':self.head,'tick':self.tick,'branches':self.branches.copy(),'branch_ticks':self.branch_ticks.copy(),'keyframes':snaps}
    @classmethod
    def load(cls,data:dict,physics:PhysicsBackend,settings:Settings)->Timeline:
        if data.get('version')!=8:raise ValueError('v0.8 timeline required; import a world snapshot, not a legacy history')
        if data['backend']!=getattr(physics,'backend_id','reference-v1') or data.get('backend_options',{})!=getattr(physics,'options',{}):raise ValueError('physics backend/options mismatch')
        if data['region_size']!=settings.region_size:raise ValueError('region size differs from history')
        t=cls(World.model_validate(data['initial']),physics,settings)
        if t.root!=data['root']:raise ValueError('initial hash mismatch')
        for raw in data['events']:
            e=Event.make(raw['parent'],raw['tick'],raw['patch'],raw['cause'])
            if e.id!=raw['id'] or e.id in t.events or e.tick<0 or e.parent not in {t.root,*t.events}:raise ValueError('invalid append-only event')
            t.events[e.id]=e;t.path(e.id)
        # All imported branches and the cursor share one solver-step budget.
        # A frame's own digest proves neither its parentage nor its memory.
        remaining = settings.max_ticks

        def charge(steps: int) -> None:
            nonlocal remaining
            if steps > remaining:
                raise ValueError('timeline import exceeds replay budget')
            remaining -= steps

        if type(data['tick']) is not int or data['tick'] < 0:
            raise ValueError('invalid timeline tick')
        frames = data['keyframes']
        if any(type(row['tick']) is not int or row['tick'] < 0 for row in frames):
            raise ValueError('invalid keyframe tick')
        for row in sorted(frames, key=lambda r: r['tick']):
            core = {k: row[k] for k in ('head', 'tick', 'world')}
            if row['hash'] != digest(core):
                raise ValueError('keyframe hash mismatch')
            w = World.model_validate(row['world'])
            if w.dt != t.initial.dt:
                raise ValueError('keyframe dt mismatch')
            head, tick = row['head'], row['tick']
            expected = t._replay(tick, head, allow_current=False, charge=charge)
            if w != expected:
                label = 'tick-zero keyframe' if tick == 0 else 'keyframe'
                raise ValueError(f'{label} diverges from events')
            t.snapshots[(head, tick)] = expected
        t.branches=dict(data['branches']);t.branch_ticks=dict(data.get('branch_ticks',{}));[t.path(h) for h in t.branches.values()]
        if set(t.branch_ticks)!=set(t.branches) or any(not isinstance(x,int) or x<0 for x in t.branch_ticks.values()):raise ValueError('invalid branch cursor')
        active = (data['tick'], data['head'])
        targets = {(tick, t.branches[name]) for name, tick in t.branch_ticks.items()}
        targets.add(active)
        for tick, head in sorted(targets):
            if (tick, head) == active:
                active_world = t._replay(tick, head, allow_current=False, charge=charge)
            else:
                t._replay(tick, head, allow_current=False, charge=charge)
        t.tick, t.head = active
        t.world = active_world
        return t

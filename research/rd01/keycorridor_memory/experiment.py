"""E53-B: native KeyCorridor bounded spatial memory; no third-party import here.

Actor receives immutable public observation frames only. Evaluator owns native
environments and audit states; no seed, native grid, true pose, goal location,
or evaluator outcome is a planner argument.
"""
from collections import deque
from hashlib import sha256
import json
from typing import NamedTuple

DIR=((1,0),(0,1),(-1,0),(0,-1))
COLORS=("red","green","blue","purple","yellow","grey")
OBJ={"empty":1,"wall":2,"floor":3,"door":4,"key":5,"ball":6}
UNSEEN=0
EMPTY=1
WALL=2
FLOOR=3
DOOR=4
KEY=5
BALL=6
ARMS=("F","R16","C")
SEEDS=(0,1,2)
MAX_STEPS=480
VIEW=7
SIZE=10
INFERRED=(-1,-1,-1)  # traversable from own occupied pose, never an observed tile
PAIR_RAW=4096
ROW_RAW=4096


def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def h(obj):
    return sha256(canonical(obj)).hexdigest()


def plus(a,b):
    return (a[0]+b[0],a[1]+b[1])


def cell(image,x,y,side=VIEW):
    offset=3*(side*x+y)
    return tuple(image[offset:offset+3])


def world_point(p,d,x,y):
    dx,dy=DIR[d]
    rx,ry=-dy,dx
    return (p[0]+(VIEW-1-y)*dx+(x-3)*rx,
            p[1]+(VIEW-1-y)*dy+(x-3)*ry)


def visible(frame):
    for x in range(VIEW):
        for y in range(VIEW):
            if (x,y)==(3,6):
                continue  # carrying overlay, not the physical underfoot tile
            tile=cell(frame.image,x,y)
            if tile[0]!=UNSEEN:
                yield world_point(frame.pos,frame.direction,x,y),tile


def forward(state):
    x,y,d=state
    return (x+DIR[d][0],y+DIR[d][1])


def passable(tile):
    return tile is not None and (tile==INFERRED or tile[0] in (EMPTY,FLOOR)
                                  or (tile[0]==DOOR and tile[2]==0))


def true_forward_passable(tile):
    return tile[0] in (EMPTY,FLOOR) or (tile[0]==DOOR and tile[2]==0)


class Frame(NamedTuple):
    tick:int
    action:int | None
    image:bytes
    direction:int
    mission:str
    pos:tuple
    inventory:tuple | None


class Decision(NamedTuple):
    action:int
    reason:str
    target:tuple | None


def frame_row(f):
    return dict(tick=f.tick,action=f.action,image=f.image.hex(),direction=f.direction,
                mission=f.mission,pos=f.pos,inventory=f.inventory)


def public_frame(obs,tick,action,pos):
    # obs only, not env: native own image/compass/mission, own odometry.
    image=obs["image"]
    assert tuple(image.shape)==(VIEW,VIEW,3) and str(image.dtype)=="uint8"
    raw=image.tobytes(order="C")
    assert len(raw)==147
    d=int(obs["direction"])
    mission=obs["mission"]
    assert d in range(4) and type(mission) is str
    goal=mission.split()
    assert len(goal)==5 and goal[:3]==["pick","up","the"] and goal[3] in COLORS and goal[4]=="ball"
    overlay=cell(raw,3,6)
    assert overlay[0] in (EMPTY,KEY,BALL)
    inventory=None if overlay[0]==EMPTY else overlay
    return Frame(tick,action,raw,d,mission,pos,inventory)


class Memory:
    """Only retained actual public frames-derived map and orientation visits."""
    def __init__(self,frames):
        assert frames
        self.map={}
        self.last_seen={}
        self.visited=set()
        self.current=None
        self.unlocked=False
        for f in frames:
            self.ingest(f)

    def ingest(self,f):
        assert type(f) is Frame
        if self.current is not None:
            assert f.tick==self.current.tick+1 and f.mission==self.current.mission
            # Door unlock is inferred exclusively from selected prior visible
            # matching locked tile and actual returned visible open tile.
            old=self.current
            before=cell(old.image,3,5)
            after=cell(f.image,3,5)
            if f.action==5 and old.inventory is not None and old.inventory[0]==KEY:
                if before==(DOOR,old.inventory[1],2) and after==(DOOR,old.inventory[1],0):
                    self.unlocked=True
        for p,tile in visible(f):
            self.map[p]=tile
            self.last_seen[p]=f.tick
        if f.pos not in self.map:
            self.map[f.pos]=INFERRED
        # A known underlying door is not overwritten by the carrying overlay.
        assert passable(self.map[f.pos])
        self.visited.add((*f.pos,f.direction))
        self.current=f

    def signature(self):
        return h(dict(map=[[p,t,self.last_seen.get(p)] for p,t in sorted(self.map.items())],
                      visited=sorted(self.visited),unlocked=self.unlocked,
                      current=frame_row(self.current)))


def paths(memory):
    """Deterministic BFS in orientation state space, ordered actions 0,1,2."""
    f=memory.current
    start=(*f.pos,f.direction)
    result={start:()}
    queue=deque([start])
    while queue:
        state=queue.popleft()
        x,y,d=state
        items=[(0,(x,y,(d-1)%4)),(1,(x,y,(d+1)%4))]
        p=forward(state)
        if passable(memory.map.get(p)):
            items.append((2,(*p,d)))
        for action,nxt in items:
            if nxt not in result:
                result[nxt]=result[state]+(action,)
                queue.append(nxt)
    return result


def facing_goals(memory,reached,predicate):
    candidates=[]
    for s,path in reached.items():
        p=forward(s)
        t=memory.map.get(p)
        if t is not None and t!=INFERRED and predicate(t):
            candidates.append((path,p,s))
    return candidates


def shortest(candidates):
    return min(candidates,key=lambda r:(len(r[0]),r[0],r[1],r[2])) if candidates else None


def choice(candidate,act,reason):
    if candidate is None:
        return None
    path,p,s=candidate
    return Decision(path[0] if path else act,reason,p)


def walk_cells(start,path):
    p,d=start[:2],start[2]
    out=set()
    for a in path:
        if a==0:
            d=(d-1)%4
        elif a==1:
            d=(d+1)%4
        else:
            assert a==2
            p=plus(p,DIR[d])
            out.add(p)
    return out


def choose_drop(memory,reached,goal_color):
    # Known observed empty targets only. Prefer not adjacent to a doorway or
    # on the shortest known route toward a visible mission object, then fewer
    # traversable neighbours (alcove), then shorter deterministic route.
    candidates=facing_goals(memory,reached,lambda t:t[0]==EMPTY)
    if not candidates:
        return None
    target=shortest(facing_goals(memory,reached,lambda t:t[:2]==(BALL,goal_color)))
    route=walk_cells((*memory.current.pos,memory.current.direction),target[0]) if target else set()
    def rank(c):
        path,p,s=c
        neigh=[memory.map.get(plus(p,d)) for d in DIR]
        near_door=any(t is not None and t[0]==DOOR for t in neigh)
        degree=sum(passable(t) for t in neigh)
        return (near_door,p in route,degree,len(path),path,p,s)
    return choice(min(candidates,key=rank),4,"DROP_KEY_OFF_ROUTE")


def frontier(memory,reached):
    # Unvisited reachable orientation whose geometric 7x7 look footprint
    # contains an unknown tile. A footprint is only a candidate for a look;
    # actual visibility is established by the next native observation.
    cand=[]
    for s,path in reached.items():
        if s in memory.visited:
            continue
        if any(world_point(s[:2],s[2],x,y) not in memory.map
               for x in range(VIEW) for y in range(VIEW) if (x,y)!=(3,6)):
            assert path
            cand.append((path,s))
    if not cand:
        return None
    path,s=min(cand,key=lambda z:(len(z[0]),z[0],z[1]))
    return Decision(path[0],"EXPLORE_FRONTIER_ORIENTATION",s)


def validate_action(memory,action):
    f=memory.current
    t=cell(f.image,3,5)
    if action in (0,1):
        return
    if action==2:
        assert true_forward_passable(t)
    elif action==3:
        assert f.inventory is None and t[0] in (KEY,BALL)
    elif action==4:
        assert f.inventory is not None and f.inventory[0]==KEY and t[0]==EMPTY
    elif action==5:
        assert t[0]==DOOR and (t[2]==1 or (t[2]==2 and f.inventory is not None
                                         and f.inventory[:2]==(KEY,t[1])))
    else:
        raise AssertionError("unadmitted action")


def decide(memory):
    f=memory.current
    graph=paths(memory)
    goal_color=COLORS.index(f.mission.split()[3])
    result=None
    if f.inventory is not None and f.inventory[0]==KEY:
        if memory.unlocked:
            result=choose_drop(memory,graph,goal_color)
        else:
            match=(DOOR,f.inventory[1],2)
            result=choice(shortest(facing_goals(memory,graph,lambda t:t==match)),5,"MATCHING_LOCKED_DOOR")
    elif memory.unlocked:
        if f.inventory is None:
            result=choice(shortest(facing_goals(memory,graph,lambda t:t[:2]==(BALL,goal_color))),
                          3,"MISSION_TARGET")
    elif f.inventory is None:
        result=choice(shortest(facing_goals(memory,graph,lambda t:t[0]==KEY)),3,"PREKEY_OBSERVED_KEY")
    if result is None:
        result=choice(shortest(facing_goals(memory,graph,lambda t:t[0]==DOOR and t[2]==1)),
                      5,"CLOSED_UNLOCKED_DOOR")
    if result is None:
        result=frontier(memory,graph)
    if result is not None:
        validate_action(memory,result.action)
    return result


def prior_door(memory):
    f=memory.current
    assert f.inventory is not None and f.inventory[0]==KEY
    matching=(DOOR,f.inventory[1],2)
    seen_now={p for p,t in visible(f) if t==matching}
    reachable=[]
    for path,p,s in facing_goals(memory,paths(memory),lambda t:t==matching):
        last=memory.last_seen[p]
        if p not in seen_now and f.tick-last>16:
            reachable.append((path,p,s,last))
    if not reachable:
        return None
    path,p,s,last=min(reachable,key=lambda z:(len(z[0]),z[0],z[1],z[2]))
    return dict(position=p,last_seen=last,age=f.tick-last,route=path,facing=s)


def no_media(env,pygame):
    assert env.render_mode is None and env.window is None and env.clock is None
    assert not pygame.get_init() and not pygame.display.get_init()
    assert pygame.mixer.get_init() is None and not pygame.joystick.get_init()
    assert not pygame.freetype.get_init()
    font=getattr(pygame,"font",None)
    if font is not None and hasattr(font,"get_init"):
        assert not font.get_init()


def state(env):
    """Evaluator-only actual native state; never passed into decide()."""
    g=env.grid.encode()
    assert tuple(g.shape)==(SIZE,SIZE,3) and str(g.dtype)=="uint8"
    grid=g.tobytes(order="C")
    assert len(grid)==300
    obj=env.obj
    carry=env.carrying
    return dict(grid=grid.hex(),tick=int(env.step_count),pos=tuple(int(x) for x in env.agent_pos),
                direction=int(env.agent_dir),carry=None if carry is None else tuple(int(x) for x in carry.encode()),
                target=tuple(int(x) for x in obj.encode()),
                target_pos=tuple(int(x) for x in obj.cur_pos),
                target_match=carry is obj,mission=env.mission)


def native_meta(s):
    return {k:v for k,v in s.items() if k!="grid"}


def delta(before,after):
    a,b=bytes.fromhex(before["grid"]),bytes.fromhex(after["grid"])
    changes=[]
    for i in range(SIZE*SIZE):
        x,y=a[3*i:3*i+3],b[3*i:3*i+3]
        if x!=y:
            changes.append([i,x.hex(),y.hex()])
    return changes


class Trial:
    def __init__(self,seed,arm,Env,pygame):
        self.case=(seed,arm)
        self.seed=seed
        self.arm=arm
        self.pygame=pygame
        self.env=Env(room_size=4,num_rows=3,render_mode=None)
        assert self.env.width==self.env.height==SIZE and self.env.agent_view_size==VIEW
        assert self.env.max_steps==MAX_STEPS and not self.env.see_through_walls
        no_media(self.env,pygame)
        obs,info=self.env.reset(seed=seed)
        assert info=={}
        no_media(self.env,pygame)
        self.native=state(self.env)
        assert self.native["tick"]==0 and self.native["carry"] is None
        self.start=self.native["pos"]
        f=public_frame(obs,0,None,(0,0))
        assert f.direction==self.native["direction"] and f.mission==self.native["mission"]
        assert f.inventory is None and not self.native["target_match"]
        locked=[tuple(bytes.fromhex(self.native["grid"])[3*i:3*i+3])
                for i in range(SIZE*SIZE) if cell(bytes.fromhex(self.native["grid"]),i//SIZE,i%SIZE,SIZE)[0]==DOOR
                and cell(bytes.fromhex(self.native["grid"]),i//SIZE,i%SIZE,SIZE)[2]==2]
        assert len(locked)==1
        self.key_color=locked[0][1]  # evaluator qualification only
        self.memory=Memory((f,))
        self.prefix_frames=[f]
        self.prefix_actions=[]
        self.prefix_closed=False
        self.prefix_status=None
        self.status=None
        self.cut_tick=None
        self.reward=0.
        self.terminated=False
        self.truncated=False
        self.first=None

    def reset_row(self):
        return dict(kind="reset",case=self.case,native=self.native,native_sha256=h(self.native),
                    own=frame_row(self.memory.current),own_sha256=h(frame_row(self.memory.current)),
                    phase="PREFIX",matching_lock_color=self.key_color)

    def finish_prefix(self,status):
        assert not self.prefix_closed
        self.prefix_closed=True
        self.prefix_status=status
        if status!="KEY_CUT":
            self.status=status
        else:
            self.cut_tick=self.memory.current.tick

    def prefix_row(self):
        return dict(kind="prefix_end",case=self.case,status=self.prefix_status,tick=self.native["tick"],
                    own_tick=self.memory.current.tick,
                    own_history_sha256=h([frame_row(f) for f in self.prefix_frames]),
                    action_history_sha256=h(self.prefix_actions),
                    native_sha256=h(self.native),terminated=self.terminated,truncated=self.truncated,
                    reward=float(self.reward).hex())

    def apply_retention(self):
        assert self.prefix_status=="KEY_CUT" and self.status is None
        frames=tuple(self.prefix_frames)
        kept=frames if self.arm=="F" else frames[-16:] if self.arm=="R16" else frames[-1:]
        # Fresh reconstruction only. No old map/landmark/visited object passed.
        self.memory=Memory(kept)
        assert not self.memory.unlocked
        assert self.memory.current==frames[-1]
        self.first=decide(self.memory)
        return dict(kind="cut",case=self.case,tick=self.cut_tick,retained_frames=len(kept),
                    retained_first_tick=kept[0].tick,retained_last_tick=kept[-1].tick,
                    retained_history_sha256=h([frame_row(f) for f in kept]),memory_sha256=self.memory.signature(),
                    map_cells=len(self.memory.map),visited_orientations=len(self.memory.visited),
                    first=None if self.first is None else self.first._asdict(),own=frame_row(self.memory.current))

    def step(self,decision,phase,emit,reserve):
        assert self.status is None and not self.terminated and not self.truncated
        assert phase in ("PREFIX","SUFFIX") and (phase=="PREFIX")== (not self.prefix_closed)
        no_media(self.env,self.pygame)
        f=self.memory.current
        before=self.native
        assert state(self.env)==before and before["tick"]==f.tick<MAX_STEPS
        validate_action(self.memory,decision.action)
        if reserve(PAIR_RAW,2) is False:
            return False
        a=decision.action
        pre=dict(kind="precommit",case=self.case,phase=phase,tick=f.tick+1,
                 source_sha256=h(before),own_source_sha256=h(frame_row(f)),
                 memory_sha256=self.memory.signature(),action=a,reason=decision.reason,
                 target=decision.target,relative_pos=f.pos,direction=f.direction,inventory=f.inventory)
        emit(pre)
        # Exactly the selected native action; evaluator truth isn't actor input.
        obs,reward,terminated,truncated,info=self.env.step(a)
        after=state(self.env)
        dlt=delta(before,after)
        newpos=plus(f.pos,DIR[f.direction]) if a==2 else f.pos
        new=public_frame(obs,f.tick+1,a,newpos)
        new_dir=(f.direction-1)%4 if a==0 else (f.direction+1)%4 if a==1 else f.direction
        try:
            no_media(self.env,self.pygame)
            media_ok=True
        except AssertionError:
            media_ok=False
        checks=dict(tick=after["tick"]==f.tick+1,direction=after["direction"]==new.direction==new_dir,
                    odometry=tuple(after["pos"][i]-self.start[i] for i in range(2))==new.pos,
                    mission=new.mission==f.mission==after["mission"],inventory=new.inventory==after["carry"],
                    grid_delta=len(dlt)<=1,info=info=={},reward=0<=float(reward)<=1,headless=media_ok)
        # If an unexpected multi-cell grid mutation occurs, preserve the complete
        # actual returned grid rather than truncating the delta evidence.
        row=dict(kind="return",case=self.case,phase=phase,tick=new.tick,action=a,
                 source_sha256=h(before),native_sha256=h(after),native=native_meta(after),
                 grid_delta_count=len(dlt),grid_delta=dlt if len(dlt)<=1 else None,
                 grid_full_if_invalid=after["grid"] if len(dlt)>1 else None,
                 own=frame_row(new),own_sha256=h(frame_row(new)),reward=float(reward).hex(),
                 terminated=bool(terminated),truncated=bool(truncated),checks=checks)
        assert len(canonical(pre))+len(canonical(row))+2<=PAIR_RAW
        self.native=after
        self.reward=float(reward)
        self.terminated=bool(terminated)
        self.truncated=bool(truncated)
        emit(row)
        if not all(checks.values()):
            self.status="INVALID_NATIVE_RETURN"
            if phase=="PREFIX":
                self.finish_prefix(self.status)
            return True
        self.memory.ingest(new)
        if phase=="PREFIX":
            self.prefix_frames.append(new)
            self.prefix_actions.append(a)
        success=(self.terminated and after["target_match"] and a==3 and self.reward>0)
        if success:
            terminal_status="SUCCESS"
        elif self.terminated:
            terminal_status="NATIVE_TERMINATED"
        elif self.truncated:
            terminal_status="NATIVE_TRUNCATED"
        else:
            terminal_status=None
        if phase=="PREFIX":
            if terminal_status is not None:
                self.finish_prefix(terminal_status)
            elif a==3 and after["carry"] is not None:
                if (before["carry"] is None and after["carry"][:2]==(KEY,self.key_color)
                        and len(dlt)==1 and new.inventory==after["carry"]):
                    self.finish_prefix("KEY_CUT")
                else:
                    self.finish_prefix("INVALID_KEY_PICKUP")
        elif terminal_status is not None:
            self.status=terminal_status
        return True

    def close_row(self):
        return dict(kind="episode_end",case=self.case,status=self.status,tick=self.native["tick"],
                    key_cut=self.cut_tick,terminated=self.terminated,truncated=self.truncated,
                    native_target_match=self.native["target_match"],reward=float(self.reward).hex(),
                    native_sha256=h(self.native))


def run(emit,reserve,Env,pygame):
    """Called exactly once by admitted worker; reserve failure stops before action."""
    trials=[]
    def record(obj):
        if reserve(ROW_RAW,1) is False:
            return False
        assert len(canonical(obj))+1<=ROW_RAW
        emit(obj)
        return True
    def censored():
        # Outer owns bounded censor/footer custody. No further rows or actions.
        return dict(status="RESOURCE_CENSOR",resets=len(trials),
                    actual_steps=sum(t.native["tick"] for t in trials))
    def stop_invalid(t,phase):
        # Native return (if available) is already emitted. Attempt the bounded
        # invalid prefix/episode marker; never convert a known invalid protocol
        # into a resource-only censor if the marker has insufficient capacity.
        try:
            if phase=="PREFIX":
                record(t.prefix_row())
            else:
                record(t.close_row())
            record(dict(kind="invalid_stop",case=t.case,phase=phase,status=t.status,
                        actual_resets=len(trials),actual_steps=sum(q.native["tick"] for q in trials),
                        native_sha256=h(t.native),no_more_native_actions=True))
        except Exception as e:
            raise RuntimeError("INVALID_NATIVE_PROTOCOL_MARKER_INCOMPLETE") from e
        raise RuntimeError("INVALID_NATIVE_PROTOCOL_STOP")
    # Exactly nine fresh actual resets, each reserved beforehand.
    for seed in SEEDS:
        for arm in ARMS:
            if reserve(ROW_RAW,1) is False:
                return censored()
            t=Trial(seed,arm,Env,pygame)
            trials.append(t)
            reset=t.reset_row()
            assert len(canonical(reset))+1<=ROW_RAW
            emit(reset)
    assert len({id(t.env) for t in trials})==9
    # Complete ALL native prefixes before any suffix decision or reconstruction.
    for t in trials:
        while not t.prefix_closed:
            decision=decide(t.memory)
            if decision is None:
                t.finish_prefix("PLANNER_EXHAUSTION")
                break
            if not t.step(decision,"PREFIX",emit,reserve):
                return censored()
            if t.status is not None and t.status.startswith("INVALID"):
                stop_invalid(t,"PREFIX")
        if not record(t.prefix_row()):
            return censored()
    equality={}
    for seed in SEEDS:
        group=[t for t in trials if t.seed==seed]
        ref=group[0]
        own_equal=all(t.prefix_frames==ref.prefix_frames and t.prefix_actions==ref.prefix_actions
                      and t.prefix_status==ref.prefix_status for t in group)
        native_equal=all(t.native==ref.native for t in group)
        equality[seed]=own_equal and native_equal
        if not record(dict(kind="prefix_gate",seed=seed,own_bit_exact=own_equal,
                           native_bit_exact=native_equal,statuses=[t.prefix_status for t in group],
                           steps=[t.native["tick"] for t in group],
                           own_sha256=[h([frame_row(f) for f in t.prefix_frames]) for t in group],
                           before_any_suffix=True)):
            return censored()
    invalid=not all(equality.values()) or any(t.prefix_status.startswith("INVALID") for t in trials)
    qualifications={}
    if not invalid:
        for t in trials:
            if t.prefix_status=="KEY_CUT":
                if not record(t.apply_retention()):
                    return censored()
        for seed in SEEDS:
            group=[t for t in trials if t.seed==seed]
            f,r,c=group
            candidate=prior_door(f.memory) if f.prefix_status=="KEY_CUT" else None
            different=(f.first is not None and r.first is not None and f.first.action!=r.first.action)
            qualified=candidate is not None and different
            qualifications[seed]=qualified
            if not record(dict(kind="qualification",seed=seed,qualified=qualified,
                               evidence=candidate,first=[None if t.first is None else t.first._asdict()
                                                         for t in group],
                               differs_F_R16=different,all_prefixes_complete=True)):
                return censored()
        for t in trials:
            if t.status is not None:
                continue
            first=True
            while t.status is None:
                decision=t.first if first else decide(t.memory)
                first=False
                if decision is None:
                    t.status="PLANNER_EXHAUSTION"
                    break
                if not t.step(decision,"SUFFIX",emit,reserve):
                    return censored()
                if t.status is not None and t.status.startswith("INVALID"):
                    stop_invalid(t,"SUFFIX")
    else:
        # Gate failure stops suffix decisions for every case; retain all native
        # completed prefix evidence, do not manufacture native failures/ranks.
        for t in trials:
            if t.status is None:
                t.status="INVALID_PREFIX_GATE"
    for t in trials:
        if not record(t.close_row()):
            return censored()
    endpoints=[t.close_row() for t in trials]
    valid=not invalid and not any(t.status.startswith("INVALID") for t in trials)
    gains=0
    harm_r16=False
    harm_c=False
    slower=False
    if valid:
        for seed in SEEDS:
            f,r,c=[t for t in trials if t.seed==seed]
            fs,rs,cs=f.status=="SUCCESS",r.status=="SUCCESS",c.status=="SUCCESS"
            if rs and not fs:
                harm_r16=True
            if cs and not fs:
                harm_c=True
            if fs and rs and f.native["tick"]>r.native["tick"]:
                slower=True
            if qualifications[seed] and fs and (not rs or f.native["tick"]<r.native["tick"]):
                gains+=1
    harm=harm_r16 or harm_c
    positive=valid and gains>=2 and not harm and not slower
    if not record(dict(kind="summary",status="COMPLETE" if valid else "INVALID",
                       actual_resets=len(trials),actual_steps=sum(t.native["tick"] for t in trials),
                       qualified=qualifications,qualified_gains=gains if valid else None,
                       F_success_harm=harm if valid else None,
                       F_success_harm_vs_R16=harm_r16 if valid else None,
                       F_success_harm_vs_C=harm_c if valid else None,
                       F_slower_when_both_success=slower if valid else None,
                       positive=positive,endpoints=endpoints,algorithm_adoption=False,learning=False,
                       unchosen_native="NOT_RUN")):
        return censored()
    if not valid:
        raise RuntimeError("INVALID_PREFIX_GATE")
    return dict(status="COMPLETE",actual_steps=sum(t.native["tick"] for t in trials),
                resets=len(trials),positive=positive)

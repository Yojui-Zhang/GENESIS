"""E30 bounded caller-owned segments over one exact in-memory SharedLoop."""
from collections import Counter
import json
import time

from session import SessionIndividual
from shared_loop import SharedLoop, make_world, decode, state, q64, PORTS, ORIGINS, HIT, NO_RETURN

now=time.perf_counter_ns


def emit(kind, **fields):
    line=json.dumps(dict(kind=kind,**fields),sort_keys=True,separators=(",",":"),allow_nan=False)
    assert len(line.encode("ascii"))+1<=8192
    print(line,flush=True)


def raw4(w):
    a,b=w.objects
    return [float(x).hex() for x in (a.position[0],b.position[0],a.velocity[0],b.velocity[0])]


class Session:
    """Caller-owned research session. A yielded current packet is not yet consumed."""
    __slots__=("loop","actors","total","phase","counts","solver_and_projection_ns")

    def __init__(self,a_goal,b_final,total):
        assert type(a_goal) is int and a_goal in (0,4,8)
        assert type(b_final) is int and b_final in (-2,0,4,6,8,10)
        assert type(total) is int and 1<=total<=6
        self.total=total
        self.loop=SharedLoop(make_world())
        self.actors=(SessionIndividual("follow",(a_goal,)),SessionIndividual("waypoint",(2,b_final)))
        assert self.actors[0] is not self.actors[1] and self.loop.tick==0
        self.counts=Counter(solver_calls=0,world_commits=0,advance_invocations=0,
                            precommit=0,select=0,mount=2,init_projection=2,fresh_projection=0,
                            proposal_consumptions=0,terminal_consumptions=0,yield_count=0,resume_count=0,
                            finish_count=0)
        self.solver_and_projection_ns=0
        self.phase="OPEN"
        assert all(a.last is None for a in self.actors)
        assert all(decode(p)[0]==0 for p in self.loop.packets)
        emit("e30_mount",global_tick=0,total=total,evaluator_goals=[a.goals for a in self.actors],
             own_packets=[p.hex() for p in self.loop.packets],distinct_actors=True,
             state_q64=state(self.loop.world),raw_x_v_hex=raw4(self.loop.world),phase=self.phase)

    def _remaining(self):
        return self.total-self.loop.tick

    def _fail(self,operation,error):
        # No rollback or retry. A failed step/terminal operation is unusable even if
        # the exact frozen provider failed midway through its own internal work.
        self.phase="FAILED"
        emit("e30_incomplete",operation=operation,error_type=type(error).__name__,
             phase=self.phase,last_committed_tick=self.loop.tick,counts=self.counts,
             solver_counts_confirmed_completed_only=True,failed_native_stage="UNKNOWN",next="UNKNOWN")

    def advance_budget(self,n):
        # Guard first: invalid request is a no-op, not a failed accepted operation.
        assert type(n) is int and 1<=n<=self._remaining() and self.phase in ("OPEN","PAUSED")
        try:
            resume_cut=self.loop.packets if self.phase=="PAUSED" else None
            if resume_cut is not None:
                self.counts["resume_count"]+=1
                emit("e30_resume",global_tick=self.loop.tick,own_packets=[p.hex() for p in self.loop.packets],
                     own_lasts=[a.last.hex() for a in self.actors],remaining=self._remaining(),requested=n)
            self.phase="BUSY"
            for _ in range(n):
                tick=self.loop.tick
                source=self.loop.world
                source_dump=source.model_dump_json()
                cut=self.loop.packets  # both actual private packets captured before either proposal
                actors=self.actors
                solver=self.loop.solver
                source_q=state(source)
                source_raw=raw4(source)
                assert all(decode(p)[0]==tick for p in cut)
                actions=[]
                for i,(port,actor,packet) in enumerate(zip(PORTS,actors,cut,strict=True)):
                    prior=actor.last
                    assert (prior is None if tick==0 else decode(prior)[0]==tick-1)
                    action,forecast=actor.propose(packet)
                    assert actor.last is packet and forecast=="UNKNOWN"
                    actions.append(action)
                    self.counts["select"]+=1
                    self.counts["precommit"]+=1
                    self.counts["proposal_consumptions"]+=1
                    emit("e30_precommit",port=port,global_source=tick,
                         own_prior=prior.hex() if prior is not None else None,
                         own_packet=packet.hex(),action=action,forecast=forecast,
                         exact_source_alias=True,evaluator_cursor=actor.cursor)
                    assert self.loop.world is source and self.loop.packets is cut and self.loop.tick==tick
                    assert source.model_dump_json()==source_dump
                assert self.loop.solver is solver and self.actors is actors
                if resume_cut is not None:
                    assert cut is resume_cut and all(a.last is p for a,p in zip(actors,resume_cut,strict=True))
                    emit("e30_same_session_resumed",exact_previous_yield_packets_consumed=True,
                         same_solver_actors=True,global_source=tick)
                    resume_cut=None
                # Exact old SharedLoop.advance performs one bare solver then both own projections.
                self.counts["advance_invocations"]+=1
                start=now()
                fresh=self.loop.advance(tuple(actions))
                elapsed=now()-start
                self.solver_and_projection_ns+=elapsed
                self.counts["solver_calls"]+=1
                self.counts["world_commits"]+=1
                self.counts["fresh_projection"]+=2
                assert source.model_dump_json()==source_dump and self.loop.solver is solver and self.actors is actors
                assert self.loop.tick==tick+1 and self.loop.packets is fresh and self.loop.world is not source
                assert all(actor.last is packet for actor,packet in zip(actors,cut,strict=True))
                actual=state(self.loop.world)
                for i,p in enumerate(fresh):
                    t,s,r,x,v,previous=decode(p)
                    assert t==tick+1 and previous==actions[i] and p is not cut[i]
                    assert x==actual[i]-q64(ORIGINS[i]) and v==actual[2+i]
                assert decode(fresh[0])[1:3]==(HIT,actual[1]-actual[0]-8)
                assert decode(fresh[1])[1:3]==(NO_RETURN,65535)
                # Queued fresh is not yet consumed; actor.last points to prior exact source.
                emit("e30_actual_tick",global_tick=self.loop.tick,actions=actions,
                     source_state_q64=source_q,source_raw_x_v_hex=source_raw,
                     actual_state_q64=actual,raw_x_v_hex=raw4(self.loop.world),
                     fresh_own_packets=[p.hex() for p in fresh],actor_lasts=[a.last.hex() for a in actors],
                     queued_not_consumed=True,same_solver_actors=True,source_immutable=True,
                     gap_q64=actual[1]-actual[0]-16,
                     elapsed_solver_and_projection_ns=elapsed)
            if self._remaining():
                self.phase="PAUSED"
                self.counts["yield_count"]+=1
                emit("e30_yield",global_tick=self.loop.tick,remaining=self._remaining(),
                     own_packets=[p.hex() for p in self.loop.packets],actor_lasts=[a.last.hex() for a in self.actors],
                     queued_not_consumed=True)
            else:
                self.phase="READY_FINISH"
            # No implicit status read, proposal, or terminal consumption at segment boundary.
            return self.phase,self.loop.tick,self._remaining()
        except BaseException as error:
            self._fail("advance_budget",error)
            raise

    def status(self):
        """Pure operator value from already committed packets; no sensing or actor call."""
        assert self.phase in ("OPEN","PAUSED","READY_FINISH","CLOSED")
        results=[]
        for port,actor,packet in zip(PORTS,self.actors,self.loop.packets,strict=True):
            t,s,r,x,v,previous=decode(packet)
            assert t==self.loop.tick
            cursor=actor.cursor
            effective=1 if actor.kind=="waypoint" and cursor==0 and x==actor.goals[0] else cursor
            reached=x==actor.goals[-1] and v==0 and (actor.kind=="follow" or effective==1)
            results.append(dict(port=port,goal_at_rest=reached,own_position_q64=x,own_velocity_q64=v,
                                own_packet=packet.hex(),own_cursor=cursor,display_cursor=effective))
        return dict(phase=self.phase,global_tick=self.loop.tick,remaining=self._remaining(),
                    operator_status=results)

    def finish(self):
        # Reject invalid phase/horizon before any terminal delivery.
        assert self.phase=="READY_FINISH" and self.loop.tick==self.total and self.counts["finish_count"]==0
        cut=self.loop.packets
        try:
            self.phase="BUSY"
            results=[]
            for port,actor,packet in zip(PORTS,self.actors,cut,strict=True):
                prior=actor.last
                assert prior is not packet and decode(prior)[0]==self.total-1
                reached=actor.finish_at(packet,self.total)
                assert actor.last is packet
                self.counts["terminal_consumptions"]+=1
                _,_,_,x,v,_=decode(packet)
                results.append(dict(port=port,goal_at_rest=reached,own_position_q64=x,
                                    own_velocity_q64=v,own_packet=packet.hex(),own_cursor=actor.cursor))
            self.phase="CLOSED"
            self.counts["finish_count"]+=1
            emit("e30_terminal_delivery",reason="BUDGET_STOP",global_tick=self.loop.tick,
                 results=results,exact_final_aliases=True,phase=self.phase)
            return tuple(results)
        except BaseException as error:
            self._fail("finish",error)
            raise


def snapshot(s):
    """Evaluator-only value and exact refs across read/reject; no actor sees pooled view."""
    l=s.loop
    refs=(l,l.world,l.solver,s.actors,*s.actors,l.packets,*l.packets,
          *(a.last for a in s.actors),*(a.goals for a in s.actors))
    value=(s.phase,s.total,l.tick,l.world.model_dump_json(),tuple(l.packets),
           tuple((a.kind,a.goals,a.cursor,a.last,a.last_action) for a in s.actors),
           s.counts.copy(),s.solver_and_projection_ns)
    return refs,value


def identical(s,before):
    refs,value=snapshot(s)
    return before[1]==value and all(a is b for a,b in zip(before[0],refs,strict=True))


def reject(s,label,fn):
    before=snapshot(s)
    accepted=False
    try:
        fn()
        accepted=True
    except AssertionError:
        pass
    unchanged=identical(s,before)
    emit("e30_negative",case=label,accepted=accepted,unchanged=unchanged,phase=s.phase,
         global_tick=s.loop.tick,remaining=s._remaining(),counts=s.counts)
    assert not accepted and unchanged



def run(a_goal,b_final,total,chunks):
    """Execute the caller's declared finite sequence; no hidden actor schedule input."""
    assert type(chunks) is tuple and chunks and all(type(n) is int and n>0 for n in chunks)
    assert sum(chunks)==total
    wall=now()
    s=Session(a_goal,b_final,total)
    initial_solver=s.loop.solver
    initial_actors=s.actors
    status_reads=0
    api_negative=0
    boundary=None
    elapsed_ticks=0
    for j,n in enumerate(chunks):
        if boundary is not None:
            assert identical(s,boundary)
        elapsed_ticks+=n
        endpoint="READY_FINISH" if elapsed_ticks==total else "PAUSED"
        assert s.advance_budget(n)==(endpoint,elapsed_ticks,total-elapsed_ticks)
        assert s.actors is initial_actors and s.loop.solver is initial_solver
        if endpoint=="PAUSED":
            boundary=snapshot(s)
            first=s.status()
            first_unchanged=identical(s,boundary)
            status_reads+=1
            emit("e30_status",read=status_reads,values=first,unchanged=first_unchanged,counts=s.counts)
            second=s.status()
            second_unchanged=identical(s,boundary)
            status_reads+=1
            emit("e30_status",read=status_reads,values=second,unchanged=second_unchanged,counts=s.counts)
            assert first_unchanged and second_unchanged and first==second
            if j==0:
                reject(s,"advance_zero",lambda:s.advance_budget(0))
                reject(s,"advance_over_remaining",lambda:s.advance_budget(s._remaining()+1))
                reject(s,"early_finish",lambda:s.finish())
                api_negative+=3
            assert identical(s,boundary)
        else:
            boundary=None
    reached=s.finish()
    assert s.actors is initial_actors and s.loop.solver is initial_solver
    reject(s,"duplicate_finish",lambda:s.finish())
    reject(s,"advance_closed",lambda:s.advance_budget(1))
    api_negative+=2
    elapsed=now()-wall
    yields=len(chunks)-1
    expected=Counter(solver_calls=total,world_commits=total,advance_invocations=total,
                    precommit=2*total,select=2*total,mount=2,init_projection=2,fresh_projection=2*total,
                    proposal_consumptions=2*total,terminal_consumptions=2,
                    yield_count=yields,resume_count=yields,finish_count=1)
    assert s.counts==expected and status_reads==2*yields and api_negative==(5 if yields else 2)
    emit("e30_summary",result="E30_SEGMENTED_SESSION_COMPLETE_PENDING_EXTERNAL_AUDIT",
         phase=s.phase,counts=s.counts,status_reads=status_reads,api_negative=api_negative,
         unique_packet_consumptions=s.counts["proposal_consumptions"]+s.counts["terminal_consumptions"],
         actual_own_packets=s.counts["init_projection"]+s.counts["fresh_projection"],
         chunks=chunks,total=total,same_session=True,goal_at_rest=[r["goal_at_rest"] for r in reached],
         solver_and_projection_ns=s.solver_and_projection_ns,wall_ns=elapsed,
         beyond_horizon="UNKNOWN",clearance="UNKNOWN")

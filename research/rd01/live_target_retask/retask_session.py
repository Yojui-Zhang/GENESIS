"""E32 one trusted operator target update at an admitted live paused cut."""
from collections import Counter
import time

from session_segments import Session,snapshot,identical,emit
from shared_loop import decode,state

DOMAIN=(-2,0,4,6,8,10)


class RetaskSession(Session):
    """The inherited actor/solver keep their identity; only B's final target is writable here."""
    __slots__=()

    def __init__(self,a_goal,b_final,total):
        super().__init__(a_goal,b_final,total)
        self.counts["retask"]=0

    def retask_b_final(self,target,expected_tick):
        # Every admission predicate precedes any change.
        assert type(target) is int and target in DOMAIN
        assert type(expected_tick) is int and expected_tick==self.loop.tick
        assert self.phase=="PAUSED" and 1<=expected_tick<self.total and self._remaining()>0
        assert self.counts["retask"]==0
        a,b=self.actors
        assert a.kind=="follow" and b.kind=="waypoint"
        assert type(b.goals) is tuple and len(b.goals)==2 and b.goals[0]==2 and b.goals[1] in DOMAIN
        old=b.goals
        assert target!=old[-1] and b.cursor in (0,1)
        queued=self.loop.packets
        for actor,packet in zip(self.actors,queued,strict=True):
            assert actor.last is not None and actor.last is not packet
            assert decode(actor.last)[0]==expected_tick-1
            assert decode(packet)[0]==expected_tick and decode(packet)[-1]==actor.last_action
        before=snapshot(self)
        new=(old[0],target)
        try:
            b.goals=new
            self.counts["retask"]+=1
            after=snapshot(self)
            # E30 snapshot ordering: last reference is B.goals; everything else
            # including A goals, current queued packets and prior aliases is unchanged.
            assert before[0][-1] is old and after[0][-1] is new and old is not new
            assert all(x is y for x,y in zip(before[0][:-1],after[0][:-1],strict=True))
            bv,av=before[1],after[1]
            assert bv[:5]==av[:5] and bv[7:]==av[7:]
            assert bv[5][0]==av[5][0] and bv[5][1][0]==av[5][1][0] and bv[5][1][2:]==av[5][1][2:]
            assert bv[5][1][1]==old and av[5][1][1]==new
            counts=bv[6].copy()
            counts["retask"]+=1
            assert av[6]==counts and self.loop.packets is queued and b.goals is new
            emit("e32_retask",global_tick=expected_tick,phase=self.phase,
                 previous_B_goals=old,new_B_goals=new,A_goals=a.goals,
                 B_cursor=b.cursor,own_packets=[p.hex() for p in queued],
                 prior_packets=[actor.last.hex() for actor in self.actors],
                 all_other_refs_values_unchanged=True,counts_before=bv[6],counts_after=av[6],
                 external_operator_event=True,new_observation=False,new_step=False)
            return new
        except BaseException as error:
            # Accepted-operation failure: never claim a rollback or permit another operation.
            self.phase="FAILED"
            emit("e32_incomplete",operation="retask_b_final",error_type=type(error).__name__,
                 phase=self.phase,last_committed_tick=self.loop.tick,no_rollback_claim=True,next="UNKNOWN")
            raise


def reject(s,label,target,tick):
    before=snapshot(s)
    accepted=False
    try:
        s.retask_b_final(target,tick)
        accepted=True
    except AssertionError:
        pass
    unchanged=identical(s,before)
    emit("e32_negative",case=label,requested_target=target,expected_tick=tick,
         global_tick=s.loop.tick,phase=s.phase,accepted=accepted,unchanged=unchanged,
         synthetic=True,retask_count=s.counts["retask"],counts=s.counts)
    assert not accepted and unchanged


def show(s,label):
    before=snapshot(s)
    value=s.status()
    unchanged=identical(s,before)
    emit("e32_status",point=label,value=value,unchanged=unchanged,counts=s.counts)
    assert unchanged
    return value


def run():
    start=time.perf_counter_ns()
    s=RetaskSession(4,0,3)
    solver=s.loop.solver
    actors=s.actors
    initial_state=state(s.loop.world)
    reject(s,"before_paused",4,0)
    assert s.advance_budget(1)==("PAUSED",1,2)
    at1=state(s.loop.world)
    # Snapshot/negative controls are evaluator-only; neither actor receives pooled status.
    paused=snapshot(s)
    queued=s.loop.packets
    t1_packets=tuple(p.hex() for p in queued)
    status_before=show(s,"before_retask")
    reject(s,"stale_expected_tick",4,0)
    reject(s,"bool_target",True,1)
    reject(s,"no_op_target",0,1)
    assert identical(s,paused)
    assert s.retask_b_final(4,1)==(2,4)
    assert s.loop.packets is queued and s.actors is actors and s.loop.solver is solver
    after=snapshot(s)
    status_after=show(s,"after_retask")
    reject(s,"duplicate_retask",6,1)
    assert identical(s,after) and s.loop.packets is queued
    # Inherited E30 emits exact prior-yield consumption at first resumed step.
    assert s.advance_budget(2)==("READY_FINISH",3,0)
    assert s.actors is actors and s.loop.solver is solver
    final_state=state(s.loop.world)
    final_packets=tuple(p.hex() for p in s.loop.packets)
    done=s.finish()
    assert s.actors is actors and s.loop.solver is solver and s.phase=="CLOSED"
    expected=Counter(solver_calls=3,world_commits=3,advance_invocations=3,precommit=6,select=6,mount=2,
                     init_projection=2,fresh_projection=6,proposal_consumptions=6,terminal_consumptions=2,
                     yield_count=1,resume_count=1,finish_count=1,retask=1)
    assert s.counts==expected
    # Paper final/before event witness checked only after the actual bounded trajectory.
    witness=(initial_state==(0,18,0,0) and at1==(0,20,0,64) and final_state==(4,22,0,0)
             and t1_packets==("0101000c0000000000","0102ffff0002004001")
             and final_packets==("0301000a0004000000","0302ffff0004000000")
             and status_before["operator_status"][1]["own_cursor"]==status_after["operator_status"][1]["own_cursor"]==0
             and [r["goal_at_rest"] for r in done]==[True,True])
    emit("e32_summary",result="E32_LIVE_RETASK_COMPLETE_PENDING_EXTERNAL_AUDIT",
         phase=s.phase,witness="MATCH" if witness else "MISMATCH",counts=s.counts,
         synthetic_negative=5,status_reads=2,unique_packet_consumptions=s.counts["proposal_consumptions"]+s.counts["terminal_consumptions"],
         actual_own_packets=s.counts["init_projection"]+s.counts["fresh_projection"],same_session=True,
         initial_B_goals=(2,0),final_B_goals=s.actors[1].goals,unchanged_A_goals=s.actors[0].goals,
         goal_at_rest=[r["goal_at_rest"] for r in done],actual_retask_tick=1,
         solver_and_projection_ns=s.solver_and_projection_ns,wall_ns=time.perf_counter_ns()-start,
         unchanged_target_counterfactual="NOT_RUN",beyond_horizon="UNKNOWN",clearance="UNKNOWN")

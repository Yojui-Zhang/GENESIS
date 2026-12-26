"""E06 new single live trajectory through real frozen Q13 composite law."""
from collections import Counter
from experiment import world_for, state, actor_receipt, advance, emit
from ledger import Ledger
from viability import LifetimeActor, model_state, potential

KEY="E06-high-normal"
# This limit belongs only to the external evaluator. It is never an actor input.
MAX_SOLVER_CALLS=9


def raw_hex(world):
    return [[float(z).hex() for z in (*o.position,*o.velocity)] for o in world.objects]


def run():
    world=world_for()
    ledger=Ledger(8,2)
    actor=LifetimeActor()
    initial=actor_receipt(world,ledger,0,"INIT")
    trace_pose=raw_hex(world)
    emit({"kind":"mount","key":KEY,"A_own":initial,"world_pose":state(world),
          "physical_raw_hex":trace_pose,"evaluator_ledger":ledger.snapshot()})
    actor.consume(initial)
    emit({"kind":"A_consumed","key":KEY,"tick":0,"own":initial,
          "consumed":actor.consumed,"retired":actor.retired})
    assert initial==(0,0,0,"INIT",8,True,0,(),2)
    actions=[]; res=[]; stock=[]; spent=[]; alive=[]; deaths=[]; counts=Counter()
    travel=0; calls=0; proposals=0; receipts=0; steps=0; snapshots=1; hex_count=12
    departure_scores=None
    for tick in range(1,MAX_SOLVER_CALLS+1):
        assert actor.last is not None and actor.last[0]==tick-1 and not actor.retired
        assert ledger.alive["A"]
        action,decision=actor.choose()
        proposals+=1
        emit({"kind":"precommit","key":KEY,"tick":tick,"own_packet":actor.last,
              "action":action,"decision":decision})
        if tick==4:
            departure_scores=decision["scores"]
        prior_pose=state(world)
        calls+=1
        world,ledger,events=advance(world,ledger,tick,action,KEY)
        steps+=1
        actual_pose=state(world)
        travel+=abs(actual_pose[0]-prior_pose[0])
        actions.append(action)
        counts.update(e["kind"] for e in events)
        deaths.extend((e["entity"],tick) for e in events if e["kind"]=="expiry")
        res.append(ledger.reserve["A"]); stock.append(ledger.available); spent.append(ledger.spent)
        alive.append(ledger.alive["A"])
        fresh=actor_receipt(world,ledger,tick,action)
        receipts+=1
        snapshots+=len(events)+1
        trace_pose=raw_hex(world)
        hex_count+=sum(len(pose) for pose in trace_pose)
        # Persist actual unmodified output before independent actor verification.
        emit({"kind":"committed_tick","key":KEY,"tick":tick,"actual_pose":actual_pose,
              "physical_raw_hex":trace_pose,"events":events,
              "committed_ledger":ledger.snapshot(),"fresh_A":fresh})
        actor.consume(fresh)
        emit({"kind":"A_consumed","key":KEY,"tick":tick,"own":fresh,
              "consumed":actor.consumed,"retired":actor.retired})
        if tick==1:
            # Unseen B's actual expiry was not forecast by the INIT actor.
            assert not ledger.alive["B"] and deaths==[("B",1)]
            assert fresh==(1,0,0,"H",7,True,0,((2,2),),2)
            assert potential(model_state(fresh))==9
        if actor.retired:
            emit({"kind":"A_terminal","key":KEY,"tick":tick,"own":fresh,
                  "expired":True})
            break
    if not actor.retired:
        emit({"kind":"invalid_close","key":KEY,"result":"INCOMPLETE_ALIVE_AT_EXTERNAL_CAP",
              "solver_calls":calls,"actual_steps":steps,"final_own":actor.last})
        raise AssertionError("alive after external solver budget; no further calls")

    close={"kind":"world_close","key":KEY,"solver_calls":calls,"actual_steps":steps,
           "actions":actions,"reserve_path":res,"stock_path":stock,"spent_path":spent,
           "alive_path":alive,"living_ticks":sum(alive),"expiry_tick":actor.last[0],
           "travel_q64":travel,"requests":actions.count("C"),"grants":counts["collection_granted"],
           "denials":counts["collection_denied"],"deaths":deaths,"event_counts":dict(counts),
           "ledger_snapshots":snapshots,"physical_hex_values":hex_count,"A_proposals":proposals,
           "fresh_A_receipts":receipts,"A_consumptions_including_INIT":actor.consumed,
           "ledger":ledger.snapshot(),"final_own":actor.last}
    emit(close)
    # Fixed prospective gate. A disagreement remains a captured invalid prefix.
    assert actions==list("HHHMHCCHH")
    assert res==[7,6,5,3,2,2,2,1,0] and stock==[0,0,1,2,2,1,0,0,0]
    assert spent==[2,3,4,6,7,8,9,10,11] and alive==[True]*8+[False]
    assert departure_scores=={"H":(4,0,0),"M":(5,-4,-2)}
    assert calls==steps==proposals==receipts==9 and actor.consumed==10
    assert deaths==[("B",1),("A",9)] and travel==4 and actions.count("C")==2
    assert counts=={"debit":10,"expiry":2,"release":2,"collection_granted":2}
    assert snapshots==26 and hex_count==120
    assert ledger.snapshot()=={"reserve":{"A":0,"B":0},"body":{"A":0,"B":0},
                               "alive":{"A":False,"B":False},"spent":11,"available":0,
                               "corpses":{"B":(0,1),"A":(2,9)},"total":13}
    assert actor.last==(9,4,0,"H",0,False,0,((2,2),),2)
    emit({"kind":"summary","key":KEY,"result":"E06_ACTUAL_PENDING_EXTERNAL_AUDIT",
          "mounts":1,"solver_calls":calls,"A_proposals":proposals,"fresh_A_receipts":receipts,
          "living_ticks":sum(alive),"expiry_tick":actor.last[0],"travel_q64":travel,
          "requests":actions.count("C"),"grants":counts["collection_granted"],
          "denials":counts["collection_denied"],"event_counts":dict(counts),
          "ledger_snapshots":snapshots,"physical_hex_values":hex_count})

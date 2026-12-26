"""Fixed two-root cold suffix, using unchanged M01 actor and solver methods."""
from collections import Counter
from hashlib import sha256
from genesis_lite.world.contracts import World
from genesis_lite.world.physics import ReferencePhysics
from shared_loop import SharedLoop, Individual, admit, decode, emit, state, q64, ORIGINS, HIT, NO_RETURN
from mission_policy import Mission
from codec import canonical, milestone


def a_private(a):
    return dict(goals=a.goals, cursor=a.cursor, last=a.last.hex(),
                last_action=a.last_action)


def restore(record):
    """Already admitted data only. Neither old W9 nor the cut is observed again."""
    encoded = record["world_json"]
    world = World.model_validate_json(encoded)
    assert world.model_dump_json() == encoded
    admit(world, initial=False)
    a_src, b_src = record["A_private"], record["B_private"]
    # SharedLoop.__init__ creates a new observation at t0. Do not use it.
    loop = SharedLoop.__new__(SharedLoop)
    loop.world = world
    loop.solver = ReferencePhysics()
    loop.tick = 3
    loop.packets = tuple(bytes.fromhex(record[p+"_prefix"][3]) for p in ("A","B"))
    assert sha256(loop.world.model_dump_json().encode()).hexdigest() == record["world_sha256"]
    # Both private constructors merely initialize fields; no observation/command.
    a = Individual("follow", a_src["goals"])
    a.cursor = a_src["cursor"]
    a.last = bytes.fromhex(a_src["last"])
    a.last_action = a_src["last_action"]
    b = Mission()
    b.goals = tuple(b_src["goals"])
    b.current = bytes.fromhex(b_src["current"])
    for field in ("pending", "visited", "completed", "first_visit", "first_completion", "fallback"):
        setattr(b, field, b_src[field])
    b.received_count, b.proposed_count = b_src["received"], b_src["proposed"]
    assert canonical(a_private(a)) == canonical(a_src)
    assert canonical(b.private()) == canonical(b_src)
    assert decode(a.last)[0] == 2 and b.current == loop.packets[1]
    assert b.pending is None and (b.received_count,b.proposed_count) == (4,3)
    return loop,a,b


def check_packet(raw, tick, action, index, s):
    t,status,r,x,v,previous = decode(raw)
    assert t == tick and previous == action
    assert x == s[index]-q64(ORIGINS[index]) and v == s[index+2]
    assert ((status,r) == (HIT,s[1]-s[0]-8) if index == 0
            else (status,r) == (NO_RETURN,65535))


def run_root(record, counts):
    locator = record["locator"]  # evaluator label only, never an actor input
    loop,a,b = restore(record)
    source_hex = tuple(p.hex() for p in loop.packets)
    emit(dict(kind="restored_cut", locator=locator, tick=3,
              world_sha256=record["world_sha256"], state_q64=state(loop.world),
              own_packets=source_hex, A_private=a_private(a), B_private=b.private(),
              A_t3_pending_consumption=True, B_t3_consumed=True,
              historical_prefix_w9=8, remount=False, new_world_steps=0,
              new_observations=0))
    counts["restored_cuts"] += 1
    counts["historical_prefix_w9"] += 8
    # Independent evaluator sees the archived own prefix and later fresh B bytes.
    # It cannot supply information to either actor.
    own_history = [decode(bytes.fromhex(w)) for w in record["B_prefix"]]
    actions_seen = []
    for t in range(3,6):
        assert loop.tick == t
        world_before = loop.world.model_dump_json()
        packets = loop.packets
        old = state(loop.world)
        assert all(decode(p)[0] == t for p in packets)
        assert decode(a.last)[0] == t-1
        assert b.current == packets[1] and b.pending is None
        assert (b.received_count,b.proposed_count) == (t+1,t)
        a_before,b_before = a_private(a),b.private()
        ac,af = a.propose(packets[0])
        counts["A_consumes"] += 1
        if t == 3:
            counts["A_archived_t3_consumes"] += 1
        assert a.last == packets[0] and af == "UNKNOWN"
        emit(dict(kind="precommit", locator=locator, port="A", tick=t,
                  own_prior=a_before["last"], own_packet=packets[0].hex(),
                  action=ac, forecast=af, private_before=a_before,
                  private_after=a_private(a)))
        # At t3 B has already received its current wire. No second receive.
        bc,bf = b.propose(True)
        assert bf["clearance"] == "UNKNOWN" and b.current == packets[1]
        assert b.pending == bc and (b.received_count,b.proposed_count) == (t+1,t+1)
        emit(dict(kind="precommit", locator=locator, port="B", tick=t, allowed=True,
                  own_packet=packets[1].hex(), action=bc, forecast=bf,
                  private_before=b_before, private_after=b.private()))
        counts["new_precommits"] += 2
        assert loop.world.model_dump_json() == world_before and loop.packets == packets
        choices = (ac,bc)
        fresh = loop.advance(choices)
        counts["new_world_steps"] += 1
        counts["new_fresh_w9"] += len(fresh)
        s = state(loop.world)
        floats = tuple(float(v).hex() for o in loop.world.objects
                       for v in (o.position[0],o.velocity[0]))
        emit(dict(kind="actual_tick", locator=locator, tick=loop.tick, actions=choices,
                  state_q64=s, raw_position_velocity_hex_A_B=floats,
                  fresh_own_packets=tuple(w.hex() for w in fresh)))
        assert s == (old[0]+2*ac,old[1]+2*bc,64*ac,64*bc)
        assert s[0] == s[2] == 0 and s[1]-s[0] in (18,20)
        for i,raw in enumerate(fresh):
            check_packet(raw,t+1,choices[i],i,s)
        b.receive(fresh[1])
        counts["B_new_fresh_consumes"] += 1
        assert b.current == fresh[1] and b.pending is None
        assert (b.received_count,b.proposed_count) == (t+2,t+1)
        own_history.append(decode(fresh[1]))
        emit(dict(kind="fresh_consumed_B", locator=locator, tick=loop.tick,
                  own_packet=fresh[1].hex(), private_after=b.private()))
        actions_seen.append(bc)
    assert loop.tick == 6 and b.current == loop.packets[1]
    assert b.pending is None and (b.received_count,b.proposed_count) == (7,6)
    a_goal = a.finish(loop.packets[0])
    counts["A_consumes"] += 1
    assert a.last == loop.packets[0]
    # Independent scorer: no expected archived tail, no root-conditioned action.
    computed = milestone(own_history)
    x,v = own_history[-1][3:5]
    b_goal = bool(computed["visited"] and x == v == 0)
    for name,value in computed.items():
        assert b.private()[name] == value
    total_travel = sum(abs(now[3]-old[3]) for old,now in zip(own_history,own_history[1:]))
    suffix_travel = sum(abs(now[3]-old[3]) for old,now in zip(own_history[3:],own_history[4:]))
    result = dict(locator=locator, B_suffix_commands=actions_seen,
                  A_goal_at_rest=a_goal, B_goal_actual_visited_then_returned_at_rest=b_goal,
                  B_actual_first_completion=computed["first_completion"],
                  B_local_acknowledgement=b.first_completion,
                  B_total_travel_q64=total_travel, B_suffix_travel_q64=suffix_travel)
    emit(dict(kind="terminal", **result, B_private=b.private(), A_private=a_private(a),
              own_packets=tuple(p.hex() for p in loop.packets), new_proposal=False))
    return result


def consume(data):
    counts = Counter()
    results = [run_root(r,counts) for r in data["roots"]]
    assert counts == dict(restored_cuts=2, historical_prefix_w9=16,
                          A_consumes=8, A_archived_t3_consumes=2,
                          new_precommits=12, new_world_steps=6, new_fresh_w9=12,
                          B_new_fresh_consumes=6)
    emit(dict(kind="summary", counts=dict(counts), observed_results=results,
              result="SUFFIX_EXECUTED_PENDING_EXTERNAL_PARITY_AUDIT"))

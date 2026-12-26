"""Minimal wrapper around the frozen shared research loop."""
from shared_loop import Individual, SharedLoop, PORTS, ORIGINS, decode, make_world, state, emit, q64, HIT, NO_RETURN

class SessionIndividual(Individual):
    def finish_at(self, raw, horizon):
        t, _, _, x, v, previous = decode(raw)
        assert 1 <= horizon <= 6 and t == horizon
        assert self.last is not None and decode(self.last)[0] == t-1
        assert previous == self.last_action
        if self.kind == "waypoint" and self.cursor == 0 and x == self.goals[0]:
            self.cursor = 1
        self.last = raw
        return x == self.goals[-1] and v == 0 and (self.kind == "follow" or self.cursor == 1)

def run(a_goal, b_final, horizon):
    assert type(a_goal) is int and a_goal in (0,4,8)
    assert type(b_final) is int and b_final in (-2,0,4,6,8,10)
    assert type(horizon) is int and 1 <= horizon <= 6
    loop = SharedLoop(make_world())
    actors = (SessionIndividual("follow", (a_goal,)),
              SessionIndividual("waypoint", (2,b_final)))
    emit({"kind":"mount", "public_horizon":horizon,
          "evaluator_private_goals":[a.goals for a in actors],
          "own_packets":[p.hex() for p in loop.packets]})
    for tick in range(horizon):
        before = loop.world.model_dump_json()
        cut = loop.packets
        actions = []
        for port, actor, packet in zip(PORTS, actors, cut):
            assert decode(packet)[0] == tick
            prior = actor.last
            action, forecast = actor.propose(packet)
            assert forecast == "UNKNOWN"
            actions.append(action)
            emit({"kind":"precommit", "port":port, "tick":tick,
                  "own_prior":prior.hex() if prior is not None else None,
                  "own_packet":packet.hex(), "action":action, "forecast":forecast,
                  "evaluator_cursor":actor.cursor})
        assert loop.world.model_dump_json() == before
        fresh = loop.advance(tuple(actions))
        actual = state(loop.world)
        a,b = loop.world.objects
        for i,p in enumerate(fresh):
            t,s,r,x,v,previous = decode(p)
            assert t==tick+1 and previous==actions[i]
            assert x==actual[i]-q64(ORIGINS[i]) and v==actual[2+i]
        assert decode(fresh[0])[1:3] == (HIT,actual[1]-actual[0]-8)
        assert decode(fresh[1])[1:3] == (NO_RETURN,65535)
        emit({"kind":"actual_tick", "tick":loop.tick, "actions":actions,
              "fresh_own_packets":[p.hex() for p in fresh], "state_q64":actual,
              "raw_x_v_hex":[float(v).hex() for v in (a.position[0],b.position[0],a.velocity[0],b.velocity[0])]})
    assert loop.tick == horizon
    results = []
    for port,actor,packet in zip(PORTS,actors,loop.packets):
        reached = actor.finish_at(packet,horizon)
        assert actor.last == packet
        _,_,_,x,v,_ = decode(packet)
        results.append({"port":port,"goal_at_rest":reached,"own_position_q64":x,
                        "own_velocity_q64":v,"own_packet":packet.hex(),"own_cursor":actor.cursor})
    emit({"kind":"terminal_delivery","reason":"BUDGET_STOP","world_steps":loop.tick,
          "operator_status":results})

"""Actual finite shared-loop mission, including a genuine budget yield/resume."""
from collections import Counter
from copy import deepcopy
import hashlib
import sys

from shared_loop import (
    Individual, SharedLoop, PORTS, ORIGINS, HIT, NO_RETURN, INITIAL,
    decode, emit, make_world, q64, state,
)
from mission_policy import Mission, DuplicateReceipt, DuplicateProposal


ROOTS = {"P": (True, True, False), "Q": (False, False, False)}
PANEL = (("P", "retain"), ("Q", "retain"), ("P", "repeat"), ("Q", "wait"))
EXPECTED = {
    ("P", "retain"): ((1, -1, 0, 0, 0, 0), 4, 3, 3, (1,)),
    ("Q", "retain"): ((0, 0, 0, 1, -1, 0), 4, 6, 6, (4,)),
    ("P", "repeat"): ((1, -1, 0, 1, -1, 0), 8, 3, 6, (1, 4)),
    ("Q", "wait"): ((0, 0, 0, 0, 0, 0), 0, None, None, ()),
}
CUT_PACKETS = ("0301000a0000000000", "0302ffff0000000000")


def a_private(a):
    return dict(goals=a.goals, cursor=a.cursor, last=None if a.last is None else a.last.hex(),
                last_action=a.last_action)


def snapshot(loop, a, b):
    return dict(tick=loop.tick, world_json=loop.world.model_dump_json(),
                state_q64=state(loop.world), own_packets=tuple(p.hex() for p in loop.packets),
                A_private=a_private(a), B_private=b.private())


def check_packet(raw, tick, action, index, s):
    t, status, r, x, v, previous = decode(raw)
    assert t == tick and previous == action
    assert x == s[index] - q64(ORIGINS[index]) and v == s[index + 2]
    if index == 0:
        assert (status, r) == (HIT, s[1] - s[0] - 8)
    else:
        assert (status, r) == (NO_RETURN, 65535)


def probes(key, b, counts):
    live = b.private()
    copy_a = deepcopy(b)
    before = copy_a.private()
    try:
        copy_a.receive(copy_a.current)
    except DuplicateReceipt as exc:
        receipt_reason = str(exc)
    else:
        raise AssertionError("duplicate receipt accepted")
    assert copy_a.private() == before and b.private() == live
    counts["rejected_duplicate_receipts"] += 1
    emit({"kind": "copy_probe", "key": key, "control": "duplicate_receipt",
          "before": before, "after": copy_a.private(), "reason": receipt_reason,
          "own_copy_only": True, "solver_calls": 0})

    copy_b = deepcopy(b)
    legal, forecast = copy_b.propose(True)
    counts["legal_copy_proposals"] += 1
    before = copy_b.private()
    emit({"kind": "copy_probe", "key": key, "control": "one_legal_proposal",
          "action": legal, "forecast": forecast, "after": before,
          "own_copy_only": True, "solver_calls": 0})
    try:
        copy_b.propose(True)
    except DuplicateProposal as exc:
        proposal_reason = str(exc)
    else:
        raise AssertionError("duplicate proposal accepted")
    assert copy_b.private() == before and b.private() == live
    counts["rejected_duplicate_proposals"] += 1
    emit({"kind": "copy_probe", "key": key, "control": "duplicate_proposal",
          "before": before, "after": copy_b.private(), "reason": proposal_reason,
          "own_copy_only": True, "solver_calls": 0})
    assert receipt_reason == "already_consumed_tick" and proposal_reason == "proposal_already_pending"
    return legal, forecast


def trajectory(root, arm, counts):
    """Execute t0..2, actually yield to host at the cut, then resume same state."""
    key = (root, arm)
    loop = SharedLoop(make_world())
    a = Individual("follow", (0,))
    b = Mission()
    b.receive(loop.packets[1])
    counts["B_receives"] += 1
    counts["initial_packets"] += len(loop.packets)
    initial = state(loop.world)
    assert initial == (0, 18, 0, 0)
    for i, p in enumerate(loop.packets):
        check_packet(p, 0, INITIAL, i, initial)
    mount_packets = tuple(p.hex() for p in loop.packets)
    emit({"kind": "mount", "key": key, "own_packets": mount_packets,
          "state_q64": initial, "A_private": a_private(a), "B_private": b.private()})
    actions_seen, prefix, fresh_seen, visits = [], [], [], []
    actual_first_completion = None
    travel = 0
    last_x = 0
    probe_action = None
    cut = None

    for tick in range(6):
        if tick == 3:
            # B has consumed its actual t3 receipt. Frozen A has not consumed
            # t3 yet; it will do so through its unchanged next propose call.
            assert loop.tick == 3 and decode(a.last)[0] == 2
            assert b.current == loop.packets[1] and b.pending is None
            assert b.received_count == 4 and b.proposed_count == 3
            assert tuple(p.hex() for p in loop.packets) == CUT_PACKETS
            assert b.goals == (2, 0)
            if root == "P":
                assert b.visited is b.completed is True and b.first_visit == 1 and b.first_completion == 3
            else:
                assert b.visited is b.completed is False and b.first_completion is None
            cut_snapshot = snapshot(loop, a, b)
            cut = dict(cut_snapshot, world_sha256=hashlib.sha256(
                cut_snapshot["world_json"].encode()).hexdigest(),
                allowed_on_resume=True, B_t3_consumed=True, A_t3_pending_consumption=True)
            # This generator returns control to its caller with the exact
            # live world and private objects retained in the suspended frame.
            yield cut
            # Before any actual new work, prove neither world nor private
            # protocol changed while the caller held the budget cut.
            assert snapshot(loop, a, b) == cut_snapshot
            counts["budget_resumes"] += 1
            emit({"kind": "budget_resume", "key": key, "tick": loop.tick,
                  "world_sha256": cut["world_sha256"], "own_packets": cut["own_packets"],
                  "same_live_state": True, "new_world_steps": 0, "new_observations": 0})
            if arm != "retain":
                before = b.private()
                b.withhold_progress(arm)
                after = b.private()
                for field in ("goals", "current", "pending", "received", "proposed"):
                    assert before[field] == after[field]
                emit({"kind": "control_withhold", "key": key, "before": before,
                      "after": after, "same_current": True,
                      "evaluator_prior_completion": actual_first_completion,
                      "scope": "candidate_local_milestone_only"})
            probe_action = probes(key, b, counts)
            assert loop.tick == cut_snapshot["tick"] and loop.world.model_dump_json() == cut_snapshot["world_json"]
            assert tuple(p.hex() for p in loop.packets) == cut_snapshot["own_packets"]
            assert a_private(a) == cut_snapshot["A_private"]

        assert loop.tick == tick
        source = loop.packets
        before_world = loop.world.model_dump_json()
        old = state(loop.world)
        assert b.current == source[1] and b.pending is None
        assert decode(source[0])[0] == decode(source[1])[0] == tick
        allowed = ROOTS[root][tick] if tick < 3 else True
        b_before = b.private()
        a_before = a_private(a)
        ac, af = a.propose(source[0])
        assert a.last == source[0]
        counts["A_consumptions"] += 1
        bc, bf = b.propose(allowed)
        choices = (ac, bc)
        # Same-information bit oracle is independently reconstructed from
        # the actual *previous* own receipts (not actor state or future). It
        # does not supply the chosen action or hidden geometry to the actor.
        bit_action = None
        if arm == "retain":
            bit_target = 0 if visits else 2
            bit_action = 0 if not allowed or actual_first_completion is not None else (
                (bit_target > last_x) - (bit_target < last_x))
            assert bc == bit_action
        emit({"kind": "precommit", "key": key, "port": "A", "tick": tick,
              "own_prior": a_before["last"], "own_packet": source[0].hex(),
              "action": ac, "forecast": af})
        emit({"kind": "precommit", "key": key, "port": "B", "tick": tick,
              "own_packet": source[1].hex(), "allowed": allowed, "action": bc,
              "forecast": bf, "private_before": b_before, "private_after": b.private(),
              "same_information_bit_action_evaluator_only": bit_action})
        counts["actor_precommits"] += len(choices)
        assert ac == 0 and af == "UNKNOWN" and bf["clearance"] == "UNKNOWN"
        assert allowed or bc == 0
        if tick == 3:
            assert probe_action == (bc, bf)
        assert loop.world.model_dump_json() == before_world and loop.packets == source
        fresh = loop.advance(choices)
        counts["world_steps"] += 1
        counts["fresh_packets"] += len(fresh)
        s = state(loop.world)
        raw = tuple(float(v).hex() for o in loop.world.objects
                    for v in (o.position[0], o.velocity[0]))
        emit({"kind": "actual_tick", "key": key, "tick": loop.tick, "actions": choices,
              "state_q64": s, "raw_position_velocity_hex_A_B": raw,
              "fresh_own_packets": tuple(p.hex() for p in fresh),
              "predicted_free_q64": (old[0] + 2 * ac, old[1] + 2 * bc, 64 * ac, 64 * bc)})
        assert s == (old[0] + 2 * ac, old[1] + 2 * bc, 64 * ac, 64 * bc)
        assert s[0] == s[2] == 0 and s[1] - s[0] in (18, 20)  # no touch/contact
        for i, p in enumerate(fresh):
            check_packet(p, tick + 1, choices[i], i, s)
        assert b.current == source[1] and b.pending == bc
        b.receive(fresh[1])
        counts["B_receives"] += 1
        emit({"kind": "fresh_consumed_B", "key": key, "tick": loop.tick,
              "own_packet": fresh[1].hex(), "private_after": b.private()})
        _, _, _, x, v, _ = decode(fresh[1])
        # Independent scorer uses only actual B own arrival and subsequent rest.
        if x == 2 and last_x != 2:
            visits.append(tick + 1)
        if visits and x == v == 0 and actual_first_completion is None:
            actual_first_completion = tick + 1
        travel += abs(x - last_x)
        last_x = x
        if tick < 3:
            prefix.append((tuple(p.hex() for p in source), allowed, choices,
                           tuple(p.hex() for p in fresh)))
        actions_seen.append(bc)
        fresh_seen.append(tuple(p.hex() for p in fresh))

    # No terminal proposal. B has already consumed t6; A consumes it through
    # the original terminal method, with its unchanged single goal.
    assert loop.tick == 6 and b.current == loop.packets[1] and b.pending is None
    a_goal = a.finish(loop.packets[0])
    counts["A_consumptions"] += 1
    assert a.last == loop.packets[0] and a_goal
    assert b.received_count == 7 and b.proposed_count == 6
    _, _, _, x, v, _ = decode(loop.packets[1])
    actual_goal = bool(visits and x == v == 0)
    outcome = (tuple(actions_seen), travel, actual_first_completion, b.first_completion, tuple(visits))
    emit({"kind": "terminal", "key": key, "A_goal_at_rest": a_goal,
          "B_goal_actual_visited_then_returned_at_rest": actual_goal,
          "B_visit_ticks": tuple(visits), "B_actual_first_completion": actual_first_completion,
          "B_local_acknowledgement": b.first_completion, "B_local_status": b.completed,
          "B_actual_travel_q64": travel, "B_private": b.private(),
          "own_packets": tuple(p.hex() for p in loop.packets),
          "new_proposal": False})
    assert outcome == EXPECTED[key] and actual_goal is (arm != "wait")
    if arm == "wait":
        assert b.completed is None and b.visited is None
    else:
        assert b.completed is True
    assert cut is not None
    counts["trajectories"] += 1
    return dict(mount=mount_packets, cut=cut, prefix=prefix, outcome=outcome,
                fresh=fresh_seen, actual_goal=actual_goal, final_private=b.private())


def run():
    counts, results = Counter(), {}
    emit({"kind": "study", "prereg": "0f455655811b95ef717459b40da7ed4c0249e87d",
          "panel": PANEL, "B_initial_allow": ROOTS, "B_mission": (2, 0),
          "cost": "ACTUAL_TRAVEL_Q64_NOT_ENERGY"})
    for key in PANEL:
        live = trajectory(*key, counts)
        cut = next(live)  # Three real shared updates, then control returns here.
        assert cut["tick"] == 3 and cut["own_packets"] == CUT_PACKETS
        counts["budget_yields"] += 1
        emit(dict(cut, kind="budget_yield", key=key, actual_yield=True,
                  new_world_steps=0, new_observations=0, remount=False))
        try:
            next(live)  # Continue the same three-tick tail, not a replay.
        except StopIteration as finished:
            results[key] = finished.value
        else:
            raise AssertionError("unexpected extra budget yield")

    p, q = results[("P", "retain")], results[("Q", "retain")]
    pr, qw = results[("P", "repeat")], results[("Q", "wait")]
    assert p["prefix"] == pr["prefix"] and q["prefix"] == qw["prefix"]
    assert p["mount"] == pr["mount"] == q["mount"] == qw["mount"]
    assert p["prefix"] != q["prefix"]
    assert p["cut"]["own_packets"] == q["cut"]["own_packets"] == CUT_PACKETS
    assert p["cut"]["B_private"]["goals"] == q["cut"]["B_private"]["goals"] == (2, 0)
    assert p["cut"]["B_private"]["completed"] is True and q["cut"]["B_private"]["completed"] is False
    assert counts == {"B_receives": 28, "initial_packets": 8, "actor_precommits": 48,
                      "world_steps": 24, "fresh_packets": 48, "budget_yields": 4,
                      "budget_resumes": 4, "rejected_duplicate_receipts": 4,
                      "legal_copy_proposals": 4, "rejected_duplicate_proposals": 4,
                      "A_consumptions": 28, "trajectories": 4}
    assert "torch" not in sys.modules
    # These comparisons do not turn unrun policy duplicates into observations.
    emit({"kind": "summary", "counts": counts, "total_unique_own_packets": 56,
          "actual_results": [[key, val["outcome"]] for key, val in results.items()],
          "matched_current_and_different_lawful_history": True,
          "paper_duplicates_not_run": {
              "Q_repeat": "same_as_Q_retain_physical_actions",
              "P_wait": "same_as_P_retain_physical_actions_local_acknowledgement_UNKNOWN"},
          "retained_travel_q64": p["outcome"][1] + q["outcome"][1],
          "current_only_repeat_travel_q64_actual_plus_paper_duplicate": pr["outcome"][1] + q["outcome"][1],
          "current_only_wait_travel_q64_actual_plus_paper_duplicate": p["outcome"][1] + qw["outcome"][1],
          "strong_same_information_visit_and_rest_bit": "TIES_RETAINED",
          "result": "FUNCTIONAL_MISSION_CONTINUATION_ONLY_NO_STRATEGY_ADOPTION"})

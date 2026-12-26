"""Actual bounded OOD family; actors only receive their own selected packets."""
import sys
from collections import Counter

from brain import Peer
from experiment import (
    admit, actual_record, emit, make_world, physical_check, poses, ray, state, step,
)
from policy import DwellPeer, LocalBrain, MountBrain


GX, GY = 22, 26
# Role B first waits on its own initial waypoint, then pursues its own next
# waypoint. C has the original private two-waypoint policy. No policy sees root.
ROOTS = {"S": (1, -1, 1), "N": (-1, 1, 0)}
ARMS = ("C", "W", "F")
EXPECTED = {
    ("S", "C"): ("X", 14, "Y+2", "Y", 22, True, 4),
    ("S", "W"): ("X", 14, "H", "X", 24, False, 0),
    ("S", "F"): ("Y", 16, "Y+2", "Y", 22, True, 4),
    ("N", "C"): ("X", 14, "Y+2", "Y", 24, False, 4),
    ("N", "W"): ("X", 14, "H", "X", 20, True, 0),
    ("N", "F"): ("Y", 20, "H", "X", 20, True, 0),
}


def no_touch(s):
    for i, (x, y, _, _) in enumerate(s):
        for bx, by, _, _ in s[:i]:
            assert abs(x - bx) > 16 or abs(y - by) > 16, "contact outside task"


def run():
    counts = Counter()
    histories, outcomes, decisions = {}, {}, {}
    emit({"kind": "study", "prereg": "64b9475b890e81c3188da155fae4119ec3c3885f",
          "root_gaps_q64": (GX, GY), "roots": ROOTS, "arms": ARMS,
          "own_action_price": "1/10", "paid_query_price": "1/10",
          "forecast_scope": "NOMINAL_CONDITIONAL_ONLY_NOT_CALIBRATED"})
    for root, (b2, c1, c2) in ROOTS.items():
        for arm in ARMS:
            key = (root, arm)
            world = make_world(GX, GY)
            a = LocalBrain() if arm == "C" else MountBrain("model" if arm == "W" else "fixedY")
            b = DwellPeer((0, 2 * b2))
            c = Peer((2 * c1, 2 * (c1 + c2)))
            p0 = poses(world, 0, ("INIT", "INIT", "INIT"), GX, GY)
            no_touch(admit(world))
            mount = tuple(ray(world, axis)[1] for axis in ("X", "Y"))
            counts["mount_rays"] += 2
            emit({"kind": "mount", "key": key, "A_pose": p0[0], "A_rays": mount,
                  "peer_own_poses": p0[1:], "evaluator_peer_plans": (b.goals, c.goals),
                  "B_private_dwell": True, "state_q64": state(world)})
            assert mount == (14, 18)
            first = (a.mount(p0[0], mount), b.choose(p0[1]), c.choose(p0[2]))
            emit({"kind": "precommit", "key": key, "tick": 0,
                  "own_poses": p0, "actions": first})
            counts["actor_precommits"] += len(first)
            assert first == ("H", 0, c1)
            world = step(world, 0, first)
            counts["world_steps"] += 1
            p1 = poses(world, 1, first, GX, GY)
            counts["fresh_pose_packets"] += len(p1)
            actual_record(key, 1, first, world, p1)
            s = state(world)
            physical_check(s, GX, GY, first[1:], first, 1)
            no_touch(s)

            request, plan = a.plan_query(p1[0])
            emit({"kind": "query_precommit", "key": key, "A_pose": p1[0], "plan": plan})
            counts["query_decisions"] += 1
            assert plan["direct"] == "3/4"
            assert plan["query_values"] == {"X": "17/20", "Y": "29/40"}
            assert request == ("Y" if arm == "F" else "X")
            # Exactly the selected actual middle ray, no unchosen read.
            middle = ray(world, request)
            counts["paid_middle_rays"] += 1
            emit({"kind": "query_receipt", "key": key, "receipt": middle})
            assert middle == EXPECTED[key][:2]
            command, decision = a.decide(middle)
            # Keep original planner's words as nominal model labels only;
            # no unconditional certificate in any study arm.
            report = dict(decision, nominal_forecast=decision["forecast"], forecast="UNKNOWN")
            second = (command, b.choose(p1[1]), c.choose(p1[2]))
            emit({"kind": "precommit", "key": key, "tick": 1,
                  "own_poses": p1, "actions": second, "A_decision": report})
            counts["actor_precommits"] += len(second)
            assert second == (EXPECTED[key][2], b2, c2)
            assert a.axis == EXPECTED[key][3] and report["forecast"] == "UNKNOWN"
            prefix = (p0[0], mount, first[0], p1[0], request, plan, middle)
            histories[key] = prefix
            decisions[key] = (command, report)
            if arm == "C":
                assert a.support == () and decision["support"] == ()
                assert decision["global_status"] == "UNKNOWN" and decision["withdrawn_axis"] == "X"
                assert decision["forecast"] == "UNKNOWN" and decision["chosen"] == ("Y", 4)
                assert decision["estimate"]["p"] is None
                assert decision["conditional_y"]["nominal_utility"] == "13/20"
                assert decision["conditional_y"]["possible_gaps"] == (18, 22, 26)
            elif arm == "W":
                assert decision["support"] == () and decision["chosen"] == ("X", 0)
                assert decision["forecast"] == "UNKNOWN"
            else:
                assert decision["support"]

            world = step(world, 1, second)
            counts["world_steps"] += 1
            p2 = poses(world, 2, second, GX, GY)
            counts["fresh_pose_packets"] += len(p2)
            actual_record(key, 2, second, world, p2)
            s = state(world)
            physical_check(s, GX, GY, first[1:], second, 2)
            no_touch(s)
            # Actual selected goal-axis ray only, after both decisions.
            terminal = ray(world, a.axis)
            counts["terminal_rays"] += 1
            final = a.finish(p2[0], terminal)
            peers = (b.finish(p2[1]), c.finish(p2[2]))
            emit({"kind": "terminal", "key": key, "A_pose": p2[0], "A_ray": terminal,
                  "A_result": final, "peer_own_poses": p2[1:], "peer_position_goals": peers,
                  "paid_middle_rays": 1, "own_motion_q64": final["advance"],
                  "toy_total_cost": "1/5" if command != "H" else "1/10"})
            counts["trajectories"] += 1
            ax, ay, _, _ = s[0]
            actual_gap = s[1][0] - ax if a.axis == "X" else s[2][1] - ay
            advance = ax if a.axis == "X" else ay
            other = ay if a.axis == "X" else ax
            intended = 0 if command == "H" else 4
            assert all(peers) and terminal == (a.axis, actual_gap - 8)
            assert (final["gap"], final["advance"]) == (actual_gap, advance)
            assert final["goal"] is (18 <= actual_gap <= 22 and advance == intended and other == 0)
            observed = (request, middle[1], command, a.axis, final["gap"], final["goal"], final["advance"])
            assert observed == EXPECTED[key]
            outcomes[key] = observed
            if arm in ("C", "W"):
                assert final["terminal_support"] == ()
            if arm == "C":
                assert final["global_status"] == "UNKNOWN" and final["x_status"] == "WITHDRAWN_OOD"
                assert final["y_status"] == ("CONSISTENT_NOT_VERIFIED" if root == "S" else "WITHDRAWN_OOD")
                assert (final["conditional_y"] is None) is (root == "N")

    # Equal lawful predecision history both within the local arm across roots
    # and with the whole fallback; the local precommit itself is equal across S,N.
    assert histories[("S", "C")] == histories[("N", "C")] == histories[("S", "W")] == histories[("N", "W")]
    assert decisions[("S", "C")] == decisions[("N", "C")]
    assert decisions[("S", "W")] == decisions[("N", "W")]
    assert counts == {"trajectories": 6, "world_steps": 12, "actor_precommits": 36,
                      "fresh_pose_packets": 36, "query_decisions": 6, "paid_middle_rays": 6,
                      "mount_rays": 12, "terminal_rays": 6}
    totals = {arm: sum(result[5] for key, result in outcomes.items() if key[1] == arm) for arm in ARMS}
    assert totals == {"C": 1, "W": 1, "F": 2}
    assert "torch" not in sys.modules
    emit({"kind": "summary", "counts": counts, "actual_A_rays": sum(
              counts[k] for k in ("mount_rays", "paid_middle_rays", "terminal_rays")),
          "results": [[k, v] for k, v in outcomes.items()], "goal_successes": totals,
          "matched_same_legal_prefix": True, "both_local_decisions_UNKNOWN": True,
          "candidate_y_compatible_S_withdrawn_N": True,
          "paper_only_noquery": {"command": "H", "axis": "X", "extra_middle_cost": "0",
                                 "scope": "same_geometry_if_only_passive_read_not_actual_arm"},
          "paper_only_ternary": {"H_X_utility": "2/3", "Y_MOVE_utility": "17/30",
                                  "scope": "declared_prior_not_calibrated_or_actual_arm"},
          "result": "FUNCTIONAL_OOD_WITHDRAWAL_ONLY_NO_STRATEGY_ADOPTION"})

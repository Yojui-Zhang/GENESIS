"""One preregistered pure-logic fixture. No World, DB, simulator or IPC."""
import json
import sys
from pydantic import ValidationError
from genesis_lite.world.autonomy import AgentState, decide
from prepare_goal import prepare_goal

POSITION = (0., 0., 0.)
EARLY = .125
DUE = .25


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def emit(**record):
    print(json.dumps(record, sort_keys=True, separators=(",", ":")), flush=True)


def original_edit(previous, **goal):
    # Equivalent AgentState validation portion of general trusted Runtime.edit;
    # do not instantiate or invoke Runtime/World or another private authority.
    return AgentState.model_validate({**previous.model_dump(), **goal})


def snapshot_row(scenario, arm, t, agent, desired, invalidated=None):
    emit(kind="cut", scenario=scenario, arm=arm, time=t,
         desired=list(desired), intent=agent.intent,
         next_decision=agent.next_decision, decisions=agent.decisions,
         energy=agent.energy, distance=agent.distance, memory=agent.memory,
         internal_fear=agent.internal_fear, invalidated=invalidated)


def step(scenario, arm, agent, t, expected_x, expected_intent,
         expected_decisions, expected_due, invalidated=None):
    desired = decide(agent, POSITION, t)
    snapshot_row(scenario, arm, t, agent, desired, invalidated)
    require(tuple(desired) == (expected_x, 0., 0.), f"{scenario}/{arm}/{t} desired")
    require(agent.intent == expected_intent, f"{scenario}/{arm}/{t} intent")
    require(agent.decisions == expected_decisions, f"{scenario}/{arm}/{t} decisions")
    require(agent.next_decision == expected_due, f"{scenario}/{arm}/{t} due")
    require(agent.distance == 0. and agent.memory == ["private-sentinel"]
            and agent.internal_fear == 0., f"{scenario}/{arm}/{t} private state")


def main():
    require("sqlite3" not in sys.modules and "mujoco" not in sys.modules,
            "unexpected DB or simulator module")
    parent = AgentState(mode="seek", waypoints=[(2., 0., 0.)],
                        speed=.5, energy=1., interval=DUE,
                        memory=["private-sentinel"])
    step("prefix", "shared", parent, 0., .5, "move", 1, DUE)
    frozen = parent.model_dump()
    branches = (
        ("unchanged", dict(mode="seek", waypoints=[(2., 0., 0.)], index=0),
         False, .5, "move", .5, "move"),
        ("cancel", dict(mode="idle", waypoints=[], index=0),
         True, 0., "idle", 0., "idle"),
        ("replace", dict(mode="seek", waypoints=[(-2., 0., 0.)], index=0),
         True, 0., "idle", -.5, "move"),
    )
    for name, goal, changed, new_early, new_intent, at_due, due_intent in branches:
        original = original_edit(parent, **goal)
        proposed, invalidated = prepare_goal(parent, **goal)
        require(invalidated is changed, f"{name} expected invalidation")
        expected = original.model_dump()
        if changed:
            expected.update(desired=(0., 0., 0.), intent="idle")
        require(proposed.model_dump() == expected, f"{name} only cache may change")
        step(name, "baseline", original, EARLY, .5, "move", 1, DUE)
        step(name, "candidate", proposed, EARLY, new_early, new_intent, 1, DUE, invalidated)
        if not changed:
            require(original.model_dump() == proposed.model_dump(), "unchanged early differs")
        step(name, "baseline", original, DUE, at_due, due_intent, 2, 2*DUE)
        step(name, "candidate", proposed, DUE, at_due, due_intent, 2, 2*DUE, invalidated)
        require(original.model_dump() == proposed.model_dump(), f"{name} due state differs")
        require(original.energy == proposed.energy == 1., f"{name} energy changed")
        require(parent.model_dump() == frozen, f"{name} parent mutated")

    bad = dict(mode="seek", waypoints=[], index=0)
    for arm, apply in (("baseline", original_edit), ("candidate", prepare_goal)):
        try:
            apply(parent, **bad)
        except ValidationError:
            emit(kind="refusal", scenario="invalid_goal", arm=arm, result="ValidationError")
        else:
            raise AssertionError(f"{arm} accepted no-waypoint seek")
        require(parent.model_dump() == frozen, f"{arm} invalid goal mutated parent")

    # Distinct diagnostics: an explicitly reset due clock, and original energy
    # timing, without any alternate candidate rule or actual event execution.
    reset = original_edit(parent, **branches[2][1])
    reset.next_decision = EARLY
    step("explicit_due_reset", "original_only", reset, EARLY, -.5, "move", 2, EARLY+DUE)
    low = parent.model_copy(deep=True)
    low.energy = .05
    step("scheduled_low_energy", "original_only", low, EARLY, .5, "move", 1, DUE)
    step("scheduled_low_energy", "original_only", low, DUE, 0., "rest", 2, 2*DUE)
    empty = parent.model_copy(deep=True)
    empty.energy = 0.
    step("zero_energy", "original_only", empty, EARLY, 0., "rest", 1, DUE)
    require(parent.model_dump() == frozen, "diagnostics mutated parent")
    require("sqlite3" not in sys.modules and "mujoco" not in sys.modules,
            "unexpected DB or simulator module")
    emit(kind="summary", shared_parent=1, paired_branches=3, paired_cut_times=6,
         paired_calls=12, prefix_calls=1, diagnostic_calls=4, total_decide_calls=17,
         invalid_goal_refusals=2, result="limited_cache_invalidation_only")


if __name__ == "__main__":
    main()

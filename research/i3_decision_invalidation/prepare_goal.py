"""Research-only accepted goal edit; not an authorization or a physical stop."""
from genesis_lite.world.autonomy import AgentState


def prepare_goal(previous: AgentState, *, mode, waypoints, index):
    """Validate an independently accepted goal; preserve the decision clock.

    Caller is trusted to have accepted these goal fields at an event boundary.
    Equality concerns only the current spatial-goal fields, not authority or
    same-valued new grants. Neutral desired is only a placeholder proposal.
    """
    updated = AgentState.model_validate({**previous.model_dump(),
                                         "mode": mode, "waypoints": waypoints,
                                         "index": index})
    changed = (previous.mode, previous.waypoints, previous.index) != (
        updated.mode, updated.waypoints, updated.index)
    if changed:
        updated.desired = (0., 0., 0.)
        updated.intent = "idle"
    return updated, changed

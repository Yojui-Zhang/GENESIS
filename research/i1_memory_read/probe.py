"""Offline, fixed-state intervention on the existing v8 reference decision path."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from genesis_lite.config import Settings
from genesis_lite.planning import ReferencePlanner
from genesis_lite.runtime import Runtime, physics_backend
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Emotion
from genesis_lite.world.timeline import Timeline, digest


class FixedFear:
    def predict(self, event, prior, settings):
        return Emotion(fear=.9)


def capture(world):
    obj = world.objects[0]
    agent = obj.agent
    body = world.model_dump(mode="json")
    memory = body["objects"][0]["agent"].pop("memory")
    return dict(memory=memory, intent=agent.intent, desired=agent.desired,
                decisions=agent.decisions, x=obj.position[0], vx=obj.velocity[0],
                nonmemory_sha256=digest(body))


def probe(folder, backend):
    settings = Settings(memory={"device": "cpu"})
    rt = Runtime(folder, settings, planner=ReferencePlanner(),
                 physics=physics_backend(backend), emotion=FixedFear())
    rt.generate("create 1 sphere")
    world = rt.timeline.world.model_copy(deep=True)
    world.objects[0].agent = AgentState(mode="seek", waypoints=[(10, 0, 0)],
                                       desired=(.5, 0, 0), interval=.1)
    rt.edit(world)
    rt.event("g0-0", "danger")
    source = rt.timeline.world
    obj = source.objects[0]
    assert obj.agent.memory == ("danger",)
    assert obj.emotion.fear == obj.agent.internal_fear == .9
    assert obj.agent.next_decision == rt.timeline.tick == 0
    rows = {}
    for arm in ("keep", "clear", "replace", "calm", "delay"):
        initial = source.model_copy(deep=True)
        subject = initial.objects[0]
        if arm == "clear":
            subject.agent.memory = ()
        elif arm == "replace":
            subject.agent.memory = ("safety",)
        elif arm == "calm":
            subject.emotion.fear = 0.
        elif arm == "delay":
            subject.agent.next_decision = 2 * initial.dt
        t = Timeline(initial, physics_backend(backend), settings)
        rows[arm] = [capture(t.world), capture(t.step(1)), capture(t.step(2))]
    base = rows["keep"]
    checks = {
        "avoid": base[1]["intent"] == "avoid" and base[1]["desired"][0] < 0,
        "calm": rows["calm"][1]["intent"] == "move" and rows["calm"][1]["desired"][0] > 0,
        "cached": rows["delay"][1]["decisions"] == 0 and rows["delay"][1]["desired"][0] == .5,
        "fresh": rows["delay"][2]["decisions"] == 1 and rows["delay"][2]["intent"] == "avoid"
                 and rows["delay"][2]["desired"][0] < 0,
    }
    for arm in ("clear", "replace"):
        assert rows[arm][0]["nonmemory_sha256"] == base[0]["nonmemory_sha256"]
        assert rows[arm][0]["memory"] != base[0]["memory"]
    changes = {arm: [tick for tick, a, b in zip((0, 1, 3), base, rows[arm])
                     if a["nonmemory_sha256"] != b["nonmemory_sha256"]]
               for arm in ("clear", "replace")}
    return dict(backend=backend, ticks=[0, 1, 3], controls=checks, changed_ticks=changes, rows=rows)


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        for name in ("articulated-v1", "mujoco-v1"):
            print(json.dumps(probe(Path(tmp), name), allow_nan=False, sort_keys=True), flush=True)

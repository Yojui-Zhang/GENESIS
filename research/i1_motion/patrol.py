"""Offline passive motor forecasts. Run from repo root with -m research.i1_motion.patrol."""
import csv
import json
import subprocess
import sys
from math import fsum

from genesis_lite.config import Settings
from genesis_lite.world.articulated import ArticulatedPhysics
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Object, World
from genesis_lite.world.registry import builtin
from genesis_lite.world.timeline import Timeline, digest

STEPS = 1200


def patrol(backend=ArticulatedPhysics):
    agent = AgentState(mode="patrol", waypoints=[(.6, 0, .5), (-.6, 0, .5)])
    body = Object(id="a", kind="sphere", agent=agent, position=(0, 0, .5))
    return Timeline(World(definitions=builtin(), objects=[body]), backend(),
                    Settings(checkpoint_interval=60))


def own(timeline):
    body, = timeline.world.objects
    if body.id != "a" or body.agent is None:
        raise ValueError("owner changed")
    return body.velocity[0], body.agent.desired[0]


def collect(reader, writer):
    live, control = patrol(), patrol()
    assert live.root == control.root
    writer.writerow(("tick", "vx", "command", "forecast", "next_vx", "next_command", "world_after"))
    errors, turns = [], []
    for t in range(STEPS):
        v, u = own(live)
        print(t, v, u, file=reader.stdin, flush=True)
        tick, value = reader.stdout.readline().split()
        pred = float(value)
        assert int(tick) == t and -1 <= pred <= 1
        # No future state has been stepped or supplied to the predictor.
        live.step(1)
        control.step(1)
        assert live.tick == control.tick == t+1
        key = digest(live.world.model_dump(mode="json"))
        assert key == digest(control.world.model_dump(mode="json"))
        y, command = own(live)
        writer.writerow((t, v, u, pred, y, command, key))
        errors.append(tuple(abs(y-k) for k in (pred, v, u)))
        if u * command < 0:
            turns.append(errors[-1])
    print(STEPS, y, file=reader.stdin, flush=True)
    reader.stdin.close()
    assert reader.stdout.readline().split() == ["settled", str(STEPS)]
    assert reader.wait(timeout=3) == 0 and not reader.stdout.read()

    def metrics(rows):
        return dict(zip(("learned", "velocity", "command"),
                        (fsum(col)/len(rows) for col in zip(*rows)))) if rows else None

    return dict(root=live.root, end=key, steps=len(errors), turns=len(turns),
                mae=metrics(errors), turn_mae=metrics(turns))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("validation required")
    with open(sys.argv[2], "x", newline="") as out, subprocess.Popen(
            [sys.argv[1]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
        result = collect(proc, csv.writer(out, lineterminator="\n"))
    print(json.dumps(result, indent=2))

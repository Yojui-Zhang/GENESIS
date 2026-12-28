"""Paired offline forecasts issued before each single-owner drive impulse."""
import csv
import gzip
import json
import subprocess
import sys
from math import copysign, fsum
from pathlib import Path

from .patrol import ArticulatedPhysics, STEPS, digest, own, patrol


def forecast(proc, t, v, u):
    print(t, v, u, file=proc.stdin, flush=True)
    tick, value = proc.stdout.readline().split()
    pred = float(value)
    assert int(tick) == t and -1 <= pred <= 1
    return pred


def paired(current, lagged, out):
    columns = ("selected", "lagged", "hold", "drive", "drag")
    out.writerow(("substep", "previous", "command", *columns, "observed"))
    history = []
    turns = []

    class Probe(ArticulatedPhysics):
        count = 0
        previous = 0.
        resistance = 0.
        pending = None

        def settle(self, v):
            if self.pending is None:
                return
            t, old, u, estimates = self.pending
            out.writerow((t, old, u, *estimates, v))
            history.append(tuple(abs(v-x) for x in estimates))
            if old*u < 0:
                turns.append(history[-1])
            self.resistance = abs(estimates[3]-v)
            self.pending = None

        def _observe_drive(self, velocity, command):
            self.settle(velocity)
            t, v, u = self.count, velocity, command
            d = v + max(-5/120, min(5/120, u-v))
            drag = copysign(max(0., abs(d)-self.resistance), d)
            estimates = (forecast(current, t, v, u),
                         forecast(lagged, t, v, self.previous), v, d, drag)
            self.pending = (t, self.previous, u, estimates)
            self.previous = u
            self.count += 1

    live, control = patrol(Probe), patrol()
    sensor = live.physics
    assert live.root == control.root and sensor.substeps == 2
    assert live.world.dt == 1/60 and live.world.objects[0].drive_acceleration == 5
    with gzip.open(Path(__file__).with_name("trace.csv.gz"), "rt") as original:
        rows = csv.DictReader(original)
        for step in range(STEPS):
            assert own(live)[1] == sensor.previous
            live.step(1)
            assert sensor.count == 2*(step+1)
            control.step(1)
            row = next(rows)
            v, u = own(live)
            assert int(row["tick"]) == step and float(row["next_command"]) == u == sensor.previous
            assert live.tick == control.tick == step+1
            assert (digest(live.world.model_dump(mode="json")) == row["world_after"]
                    == digest(control.world.model_dump(mode="json")))
        assert next(rows, None) is None
    sensor.settle(v)
    assert len(history) == sensor.count
    for proc in (current, lagged):
        print(sensor.count, v, file=proc.stdin, flush=True)
        proc.stdin.close()
        assert proc.stdout.readline().split() == ["settled", str(sensor.count)]
        assert proc.wait(timeout=3) == 0 and not proc.stdout.read()

    def mae(errors):
        if errors:
            return dict(zip(columns, (fsum(c)/len(errors) for c in zip(*errors)), strict=True))

    return dict(substeps=len(history), turns=len(turns), mae=mae(history), turn_mae=mae(turns))


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("validation required")
    options = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    with (open(sys.argv[2], "x", newline="") as out,
          subprocess.Popen([sys.argv[1]], **options) as current,
          subprocess.Popen([sys.argv[1]], **options) as lagged):
        print(json.dumps(paired(current, lagged, csv.writer(out, lineterminator="\n")), indent=2))

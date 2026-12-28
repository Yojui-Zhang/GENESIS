"""Verify the native stream boundary and independently audit the frozen receipts."""
import csv
import gzip
import hashlib
import json
import math
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1] / "research/i1_motion"


def test_forecast_boundary(tmp_path):
    exe = tmp_path / "forecast"
    subprocess.run(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
                    ROOT / "forecast.cpp", "-o", exe], check=True)

    def send(text):
        return subprocess.run([exe], input=text, capture_output=True, text=True, timeout=3)

    start = "0 0 0.5\n"
    for suffix in ("", "0 0\n", "2 0\n", "1 1.2\n", "1 0 -1.5\n2 0\n",
                   "1 nan\n", "1 0 0 extra\n", "1 0\n2 0\n"):
        bad = send(start + suffix)
        assert bad.returncode == 2 and "settled" not in bad.stdout
    for y in [-.4, .4]:
        valid = send(start + f"1 {y}\n")
        assert valid.returncode == 0 and valid.stdout == "0 0\nsettled 1\n"


def test_original_receipts():
    with gzip.open(ROOT / "trace.csv.gz", "rb") as f:
        raw = f.read(256 * 1024)
    assert hashlib.sha256(raw).hexdigest() == "e0666127715c0f2f9a1397397629d080291a391eaa702ce37bebb8de801325a6"
    result = json.loads((ROOT / "result.json").read_text())
    rows = list(csv.DictReader(raw.decode("ascii").splitlines()))
    assert len(rows) == result["steps"] == 1200
    for i, row in enumerate(rows):
        assert int(row["tick"]) == i
        if i:
            for field in ("vx", "command"):
                assert rows[i-1]["next_" + field] == row[field]
    assert rows[-1]["world_after"] == result["end"]
    turns = [r for r in rows if float(r["command"]) * float(r["next_command"]) < 0]
    assert len(turns) == result["turns"] == 4
    for group, key in ((rows, "mae"), (turns, "turn_mae")):
        for name, column in (("learned", "forecast"), ("velocity", "vx"), ("command", "command")):
            mae = math.fsum(abs(float(r["next_vx"])-float(r[column])) for r in group) / len(group)
            assert mae == result[key][name]


def test_drive_observation_order(monkeypatch):
    from genesis_lite.world import articulated
    from research.i1_motion.patrol import patrol

    decide = articulated.decide
    events = []

    def counted(*args):
        command = decide(*args)
        events.append(("decide", command[0]))
        return command

    class Probe(articulated.ArticulatedPhysics):
        def _observe_drive(self, velocity, command):
            events.append(("read", command))
            return -1.0  # must not feed back into drive

    control = patrol().step(1)
    monkeypatch.setattr(articulated, "decide", counted)
    assert patrol(Probe).step(1) == control
    assert events == [("decide", .5), ("read", .5)] * 2


def test_substep_receipts():
    with gzip.open(ROOT / "command.csv.gz", "rb") as f:
        raw = f.read(512 * 1024)
    assert hashlib.sha256(raw).hexdigest() == "35f779af1f0cdffc52b4850e2d79188c37b931c8f6d1208976ec02e825b7357e"
    result = json.loads((ROOT / "command.json").read_text())
    rows = [{k: float(v) for k, v in r.items()} for r in csv.DictReader(raw.decode().splitlines())]
    with gzip.open(ROOT / "trace.csv.gz", "rt") as baseline:
        frames = list(csv.DictReader(baseline))
    assert len(rows) == result["substeps"] == 2*len(frames) == 2400
    previous = velocity = resistance = 0.
    turns = []
    for i, r in enumerate(rows):
        assert (r["substep"], r["previous"], r["hold"]) == (i, previous, velocity)
        u = r["command"]
        if previous*u < 0:
            turns.append(r)
        drive = velocity + min(5/120, max(-5/120, u-velocity))
        assert r["drive"] == drive
        assert r["drag"] == math.copysign(max(0., abs(drive)-resistance), drive)
        previous, velocity = u, r["observed"]
        resistance = abs(drive-velocity)
        if i % 2:
            frame = frames[i//2]
            assert (u, velocity) == (float(frame["next_command"]), float(frame["next_vx"]))
    assert len(turns) == result["turns"] == 4
    for group, key in ((rows, "mae"), (turns, "turn_mae")):
        for column in ("selected", "lagged", "hold", "drive", "drag"):
            assert math.fsum(abs(r["observed"]-r[column]) for r in group)/len(group) == result[key][column]

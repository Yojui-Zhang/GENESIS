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

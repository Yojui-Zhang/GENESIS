"""Native WF2-L1 engineering controls only: short, separate worlds, no 36,000-tick case."""
import contextlib
import hashlib
import json
import os
import select
import shlex
import shutil
import sqlite3
import struct
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
BINDING = b"8066c9f9701a813ab495b3782307763d126fcba727a6f0c41414640d7db3ae2c/1/1000"
ORIGINAL = {"history.hpp": "16ac09c1df180d3bc9f9d9c3f8db23170c007dd0edc3668287c730f1050e504d",
            "gravity.hpp": "fcd0fafeb25298598ba9c21febacebaf9e131e63b7cc9395f09ef400f5d55c81"}


def hx(data):
    return hashlib.sha256(data).hexdigest().encode("ascii")


def k(prefix, n):
    return prefix + struct.pack(">Q", n)


def expected(n):
    z, v, g = 1.15, 0.0, -1.0
    state0 = struct.pack(">iddd", 0, z, v, g)
    asset = hx(b"wf1-gravity60-v1/" + BINDING + state0)
    prev = b""
    rows = []
    for t in range(n + 1):
        if t:
            dt = 1.0 / 60.0
            z, v = z + dt * (v + 0.5 * g * dt), v + g * dt
            req = k(b"WF2L1KEY", t)
            payload = ("%d/%d/%d/advance" % (t, t, t)).encode("ascii")
        else:
            req, payload = b"root", asset
        state = struct.pack(">iddd", t, z, v, g)
        digest = hx(prev + asset + ("%d/%d/1" % (t + 1, t)).encode("ascii") +
                    state + hx(req) + hx(payload))
        rows.append((t + 1, t, 1, state, req, payload, digest))
        prev = digest
    return rows


@pytest.fixture(scope="module")
def exe(tmp_path_factory):
    for name, digest in ORIGINAL.items():
        assert hx((ROOT / "native/world" / name).read_bytes()).decode() == digest
    out = tmp_path_factory.mktemp("wf2-native-build") / "history-long"
    flags = shlex.split(subprocess.check_output(
        ["pkg-config", "--cflags", "--libs", "Qt5Core", "sqlite3"], text=True))
    subprocess.run(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Wno-deprecated-copy",
                    "-fPIC", "-pthread", "-Inative/world", "tests/world_history_long.cpp"] +
                   flags + ["-o", str(out)], cwd=ROOT, check=True, timeout=90)
    return out


def subdir(where, name):
    d = where / name
    d.mkdir(mode=0o700)
    return d.resolve()


@contextlib.contextmanager
def process(exe, mode, file, *nums):
    args = [str(exe), mode, str(file)] + [str(v) for v in nums]
    p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         bufsize=0)
    try:
        yield p
    finally:
        if p.poll() is None:
            p.kill()
        p.communicate(timeout=5)


def message(p):
    assert select.select([p.stdout], [], [], 10)[0], "native did not send a receipt"
    data = p.stdout.readline()
    assert data, "EOF with no receipt"
    return json.loads(data)


def ack(p, r):
    p.stdin.write(("ACK %d %d %s\n" % (r["seq"], r["id"], r["digest"])).encode("ascii"))
    p.stdin.flush()


def rows(file):
    uri = file.as_uri() + "?mode=ro"
    with contextlib.closing(sqlite3.connect(uri, uri=True, isolation_level=None)) as db:
        return db.execute("SELECT id,parent,branch,state,request,payload,digest FROM history ORDER BY id").fetchall()


def run(exe, mode, file, *nums, observe=lambda _: None):
    seen = []
    with process(exe, mode, file, *nums) as p:
        while True:
            r = message(p)
            assert r["seq"] == len(seen)
            if r["event"] == "done":
                assert p.wait(timeout=5) == 0
                assert p.stdout.read() == b"" and p.stderr.read() == b""
                return seen, r
            if not seen:
                assert r["event"] == "ready" and r["binding"].encode() == BINDING
                assert r["qt_version"] and r["sqlite_version"]
            assert len(bytes.fromhex(r["state_hex"])) == 28
            assert len(bytes.fromhex(r["digest"])) == 32
            observe(r)
            ack(p, r)
            seen.append(r)


def test_consecutive_heads_split_and_clean_reopen(exe, tmp_path):
    db = subdir(tmp_path, "short") / "history.db"
    ref = expected(6)
    def visible(r):
        current = rows(db)
        assert current == ref[:len(current)] and len(current) == r["id"]
        row = current[-1]
        assert r["tick"] == row[0] - 1 and r["parent"] == row[1] and r["branch"] == 1
        assert r["digest"].encode() == row[-1] and bytes.fromhex(r["state_hex"]) == row[3]
        if r["event"] == "commit":
            assert r["submit_ns"] >= 0
    a, da = run(exe, "create", db, 0, 2, observe=visible)
    b, dbb = run(exe, "resume", db, 2, 6, observe=visible)
    assert [x["tick"] for x in a] == [0, 1, 2]
    assert [x["tick"] for x in b] == [2, 3, 4, 5, 6]
    assert [da["id"], dbb["id"]] == [3, 7]
    snapped, complete = run(exe, "reopen", db, 6)
    assert [x["tick"] for x in snapped] == [6, 0, 6] and complete["id"] == 7
    assert rows(db) == ref


@pytest.mark.parametrize("bad", ["seq", "id", "digest", "repeat", "eof"])
def test_bad_ack_stops_with_at_most_the_one_committed_row(exe, tmp_path, bad):
    db = subdir(tmp_path, "blocked") / "history.db"
    with process(exe, "create", db, 0, 4) as p:
        first = message(p)
        assert first["event"] == "ready" and rows(db) == expected(0)
        assert not select.select([p.stdout], [], [], 0.03)[0]
        ack(p, first)
        one = message(p)
        assert one["event"] == "commit" and one["id"] == 2
        assert not select.select([p.stdout], [], [], 0.03)[0]
        assert rows(db) == expected(1)
        if bad == "eof":
            p.stdin.close()
            p.stdin = None
        else:
            wrong = dict(one)
            if bad == "seq":
                wrong["seq"] += 1
            elif bad == "id":
                wrong["id"] += 1
            elif bad == "digest":
                wrong["digest"] = "0" * 64
            else:
                wrong = first
            ack(p, wrong)
        assert p.wait(timeout=5) == 2
        assert p.stdout.read() == b"" and b"ACK" in p.stderr.read()
    assert rows(db) == expected(1)  # native never prewrote tick 2, nor rolled back committed tick 1


def test_retriable_and_rejected_copies_leave_prefix_unchanged(exe, tmp_path):
    src = subdir(tmp_path, "pristine") / "history.db"
    run(exe, "create", src, 0, 7)
    original = src.read_bytes()
    d = subdir(tmp_path, "copied") / "controls.db"
    shutil.copyfile(src, d)
    before = rows(d)
    def read_before_ack(r):
        actual = rows(d)
        if r["event"] != "recovered":
            assert actual == before and all(x[4] != k(b"WF2L1CTL", 2) for x in actual)
        else:
            assert actual[:-1] == before and actual[-1][4:6] == (k(b"WF2L1CTL", 2), b"8/8/8/advance")
    got, done = run(exe, "controls", d, 7, observe=read_before_ack)
    assert [r["event"] for r in got] == [
        "ready", "retry", "duplicate", "stale", "injected", "wrong_binding", "recovered"]
    assert got[1]["returned_id"] == 2
    assert [r["reason"] for r in got[2:6]] == [
        "duplicate conflict", "stale revision", "injected failure", "world binding mismatch"]
    assert done["id"] == 9 and src.read_bytes() == original and rows(src) == expected(7)


def test_branch_from_actual_tick_60_not_current_head(exe, tmp_path):
    src = subdir(tmp_path, "branch-src") / "history.db"
    run(exe, "create", src, 0, 50)
    run(exe, "resume", src, 50, 95)
    original = src.read_bytes()
    d = subdir(tmp_path, "fork-copy") / "branch.db"
    shutil.copyfile(src, d)
    events, complete = run(exe, "fork", d, 95)
    assert [e["event"] for e in events] == ["ready", "forked"] + ["fork_step"] * 30 + ["original90", "branch90"]
    all_rows = rows(d)
    assert all_rows[:96] == expected(95) and len(all_rows) == 127 and complete["id"] == 127
    assert (all_rows[96][1], all_rows[96][2]) == (61, 97)
    assert all_rows[96][3][:20] == all_rows[60][3][:20]  # tick, z, v bytes (not g)
    for t, row in enumerate(all_rows[96:], 60):
        assert row[4] == k(b"WF2L1FRK", t) and row[2] == 97
        if t > 60:
            parent = row[0] - 1
            assert row[1] == parent and row[5] == ("%d/%d/%d/advance" % (parent, parent, t)).encode()
    _, za, va, ga = struct.unpack(">iddd", all_rows[90][3])
    _, zb, vb, gb = struct.unpack(">iddd", all_rows[-1][3])
    assert abs(za-.025) < 1e-10 and abs(zb-.11875) < 1e-10
    assert abs((zb-za)-.09375) < 1e-10 and abs((vb-va)-.375) < 1e-10 and (ga,gb)==(-1,-.25)
    assert src.read_bytes() == original


def test_bad_path_unexpected_resume_and_no_clobber(exe, tmp_path):
    d = subdir(tmp_path, "guard")
    db = d / "history.db"
    def reject(*args):
        p = subprocess.run([str(exe)] + [str(a) for a in args], input=b"", capture_output=True, timeout=5)
        assert p.returncode == 2 and p.stdout == b"" and p.stderr
    reject("create", ":memory:", 0, 2)
    reject("create", "file::memory:?cache=shared", 0, 2)
    reject("create", d/"elsewhere.db", 0, 2)
    reject("resume", db, 1, 2)
    db.write_bytes(b"")
    reject("resume", db, 1, 2)
    reject("create", db, 0, 2)
    assert db.read_bytes() == b""
    db.unlink()
    run(exe, "create", db, 0, 3)
    original = db.read_bytes()
    reject("create", db, 0, 4)
    reject("resume", db, 2, 4)
    reject("controls", db, 3)  # must be named copy
    soft = d/"controls.db"; soft.symlink_to(db)
    reject("controls", soft, 3)
    soft.unlink(); os.link(db, soft)
    reject("controls", soft, 3)
    assert db.read_bytes() == original

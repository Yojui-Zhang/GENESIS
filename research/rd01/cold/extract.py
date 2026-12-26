"""Host-only bounded extraction from the pinned authorized M01 archive."""
import os
from pathlib import Path
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))

from codec import (ARCHIVE_SIZE, ARCHIVE_SHA, ARCHIVE_COMMIT, SCHEMA, ROOTS,
                   CAP, canonical, sha, parse, decode, unpack)


def read_bound(path, cap):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, "rb") as f:
        st = os.fstat(f.fileno())
        assert stat.S_ISREG(st.st_mode) and 0 < st.st_size <= cap
        raw = f.read(cap+1)
        assert len(raw) == st.st_size
    return raw


def save_new(path, raw):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, "wb") as f:
        f.write(raw)
        f.flush()
        os.fsync(f.fileno())


def prefix(rows, locator):
    selected = [r for r in rows if r.get("key") == [locator, "retain"]]
    cuts = [i for i, r in enumerate(selected) if r.get("kind") == "budget_yield"]
    assert cuts == [13]
    # Exactly mount, (A precommit, B precommit, actual shared step, fresh B consume)*3,
    # then the immutable budget_yield. Nothing following this cut is transferred.
    mount, *events, cut = selected[:cuts[0]+1]
    assert mount["kind"] == "mount" and len(events) == 12
    assert mount["state_q64"] == [0, 18, 0, 0]
    a, b = ([p] for p in mount["own_packets"])
    assert mount["A_private"] == {"goals": [0], "cursor": 0, "last": None,
                                  "last_action": -128}
    b_previous = mount["B_private"]
    assert b_previous["current"] == b[0] and b_previous["received"] == 1
    assert b_previous["proposed"] == 0 and b_previous["pending"] is None
    for t in range(3):
        pa,pb,step,received = events[4*t:4*t+4]
        assert [r["kind"] for r in (pa,pb,step,received)] == [
            "precommit", "precommit", "actual_tick", "fresh_consumed_B"]
        assert pa["port"] == "A" and pb["port"] == "B"
        assert pa["tick"] == pb["tick"] == t and step["tick"] == received["tick"] == t+1
        assert pa["own_prior"] == (a[t-1] if t else None)
        assert pa["own_packet"] == a[t] and pb["own_packet"] == b[t]
        assert pb["private_before"] == b_previous and pb["private_after"]["pending"] == pb["action"]
        assert pb["private_after"]["received"] == t+1 and pb["private_after"]["proposed"] == t+1
        assert step["actions"] == [pa["action"],pb["action"]]
        next_a, next_b = step["fresh_own_packets"]
        aa,bb = unpack(next_a,"A",t+1),unpack(next_b,"B",t+1)
        assert [aa[5],bb[5]] == step["actions"]
        assert step["state_q64"] == [aa[3],18+bb[3],aa[4],bb[4]]
        assert received["own_packet"] == next_b
        b_previous = received["private_after"]
        assert b_previous["current"] == next_b and b_previous["pending"] is None
        assert b_previous["received"] == t+2 and b_previous["proposed"] == t+1
        a.append(next_a)
        b.append(next_b)
    assert cut["tick"] == 3 and cut["actual_yield"] is True
    assert cut["new_observations"] == cut["new_world_steps"] == 0
    assert cut["remount"] is False and cut["A_t3_pending_consumption"] is True
    assert cut["B_t3_consumed"] is True and cut["allowed_on_resume"] is True
    assert cut["own_packets"] == [a[3], b[3]] and cut["state_q64"] == [0,18,0,0]
    assert cut["A_private"]["last"] == a[2] and cut["A_private"]["last_action"] == events[-4]["action"]
    assert cut["B_private"] == b_previous
    # Preserve the exact archived world string, actor snapshots and actual wires.
    return {"locator":locator, "world_json":cut["world_json"],
            "world_sha256":cut["world_sha256"], "A_prefix":a, "B_prefix":b,
            "A_private":cut["A_private"], "B_private":cut["B_private"]}


def extract(archive, out):
    raw = read_bound(archive, ARCHIVE_SIZE)
    assert len(raw) == ARCHIVE_SIZE and sha(raw) == ARCHIVE_SHA
    # The full opaque archive is pinned first. Parse record framing to locate
    # and verify unique prefixes; extracted checkpoint never includes results/tails.
    lines = raw.splitlines()
    assert raw.endswith(b"\n")
    rows = [parse(line) for line in lines if line.startswith(b"{")]
    assert len(rows) == 128
    data = dict(schema=SCHEMA, archive_commit=ARCHIVE_COMMIT, archive_sha256=ARCHIVE_SHA,
                cut=3, A_t3_pending_consumption=True, B_t3_consumed=True,
                allowed_on_resume=True, roots=[prefix(rows, root) for root in ROOTS])
    payload = canonical(data)
    digest = sha(payload)
    decode(payload, digest)
    checkpoint = out/"checkpoint.json"
    save_new(checkpoint, payload)
    readback = read_bound(checkpoint, CAP)
    assert readback == payload and sha(readback) == digest
    mode = stat.S_IMODE(checkpoint.stat().st_mode)
    assert mode == 0o400
    receipt = dict(schema="RD01-C01-host-transfer-v1", archive_commit=ARCHIVE_COMMIT,
                   archive_sha256=ARCHIVE_SHA, archive_bytes=len(raw),
                   checkpoint_bytes=len(readback), checkpoint_sha256=digest,
                   file_mode=oct(mode), exact_readback=True,
                   mount_records=2, prefix_actual_tick_records=6,
                   prefix_precommits=12, prefix_fresh_B_consumes=6,
                   historical_prefix_w9=16, actual_cut_records=2,
                   tail_records_transferred=0)
    save_new(out/"transfer.json", canonical(receipt)+b"\n")
    print(digest, flush=True)


if __name__ == "__main__":
    assert len(sys.argv) == 3
    extract(Path(sys.argv[1]), Path(sys.argv[2]))

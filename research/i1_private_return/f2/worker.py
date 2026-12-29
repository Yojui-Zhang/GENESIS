"""F2: one new isolated E123 W mother, independent verifier, or restored suffix."""
from base64 import b64encode
from contextlib import redirect_stdout
from hashlib import sha256
from pathlib import Path
import os
import resource
import sys
import time

START = time.monotonic()

ROOT = Path("/src")
STAGE = ROOT / "research/rd01/deadline_local_recheck"
def hashes(path):
    assert path.is_file() and not path.is_symlink()
    rows = {}
    for line in path.read_text(encoding="ascii").splitlines():
        digest, name = line.split("  ")
        rel = Path(name)
        assert len(digest)==64 and all(c in "0123456789abcdef" for c in digest)
        assert not rel.is_absolute() and ".." not in rel.parts and name not in rows
        src = ROOT / rel
        assert src.is_file() and not src.is_symlink()
        assert sha256(src.read_bytes()).hexdigest() == digest
        rows[name] = digest
    return rows


def source_check():
    prior = STAGE / "SOURCE_SHA256"
    sha = "f9a70e7a781cadff06a840c5b0d4f80bae788ce5d1597a85ea6c92eb601e8fe2"
    assert sha256(prior.read_bytes()).hexdigest() == sha
    original = hashes(prior)
    current = hashes(ROOT / "F2_SHA256")
    old_name = str(prior.relative_to(ROOT))
    assert len(original)==123 and len(current)==126
    assert set(current) == set(original) | {old_name,"codec.py","worker.py"}
    assert all(current[k] == v for k,v in original.items()) and current[old_name] == sha
    actual = set()
    for p in ROOT.rglob("*"):
        assert not p.is_symlink()
        if p.is_dir():
            continue
        assert p.is_file()
        actual.add(str(p.relative_to(ROOT)))
    assert actual == set(current) | {"F2_SHA256"}


assert __debug__
source_check()
sys.path.insert(0, str(ROOT / "research/i1_cloud_integration_review"))
from run_passive_check import boundary
with redirect_stdout(sys.stderr):
    boundary()
assert __debug__ and sys.version_info[:3] == (3, 12, 16)
assert os.sched_getaffinity(0) == {0}
assert len(sys.argv) == 2 and sys.argv[1] in ("mother", "verifier", "restore")
assert not any(k.startswith("LD_") or k in ("DISPLAY", "WAYLAND_DISPLAY") for k in os.environ)
assert not any(k in sys.modules for k in ("experiment", "numpy", "pydantic", "torch"))
sys.path[:0] = [str(ROOT), str(STAGE)]
import numpy
import pydantic
import PIL
assert (numpy.__version__, pydantic.__version__, PIL.__version__) == ("2.3.5", "2.13.4", "13.0.0")
import experiment as n
import codec
assert Path(n.__file__) == STAGE / "experiment.py"
assert Path(codec.__file__) == ROOT / "codec.py"
assert n.raw_bytes == 0

def law():
    # Verbatim law statement from exact E123 run(), not the old run().
    from experiment import (emit_bounded,Q,DT,IDS,OWNERS,MATERIALS,CHANNELS,
        OFFSETS,INITIAL_RESERVES,INITIAL_STOCK,INITIAL_LOCKED,TOKENS,CAP,CADENCES,
        PHASE,HORIZON,BATCH_CAP,PAIR_ORDER)
    arm = "W"
    emit_bounded(dict(kind="law",arm=arm,q_hex=Q.hex(),dt_hex=DT.hex(),raw_order=IDS,
                      owner_pv_binding=dict(zip(OWNERS,range(2),strict=True)),material_order=MATERIALS,
                      ray_channel_order=CHANNELS,ray_offsets_q=OFFSETS,ray_range_q=64,
                      ray_entry=["distance_hex_or_NO_RETURN","nearest_ids"],reach_entry=[
                      "center_unique_candidate_or_null","owner_rest","material_role","material_rest",
                      "distance_ok","signed_gap_hex_or_null","eligible"],
                      initial_reserves=INITIAL_RESERVES,initial_stock=INITIAL_STOCK,initial_locked=INITIAL_LOCKED,
                      initial_tokens=TOKENS,cap=CAP,cadence_owner_order=OWNERS,cadence=CADENCES,phase=PHASE,
                      own_due_in="actual committed ledger period-(tick-phase)%period, only own positive time to due",
                      local_recheck="W only: after prior mandatory zero-next-due/FULL/local AVAILABLE gates, actual stationary and own qualified EMPTY/no AVAILABLE; r1 due1 H or r0 due<=3 H; speculative fresh recheck, no hidden source",
                      source_pins={"E107":"cf2ea4bd1bc89ec728de364b3ab5f944f23ac77c2c9a1705f6c6a65a697cc906","E115":"74596d24aceb700532f29d285b167fa136d596013435e4365d4197e6e5c5cf3d"},
                      world_horizon=HORIZON,max_actual_batch_steps=BATCH_CAP,
                      swept_gap_order=[[name for j,name in enumerate(IDS) if j!=i] for i in range(2)],
                      geometry_pair_order=[(IDS[i],IDS[j]) for i,j in PAIR_ORDER],
                      source="prior committed own/world/ledger, actual native return and rest/reach, C passive station direct source",
                      order="old dues/capture or OFFSITE, old available token grant A-before-B, old waste process, old pending release after grants",
                      due_event_order=["owner","outcome","reserve_before","reserve_after","debit","paid_record_or_null","capture_channel_or_null"],
                      grant_event_order=["claim_source","owner","material","outcome","revalidated","stock_before","stock_after",
                                         "reserve_after_due_before_grant","reserve_after_grant","debit","credit","grant_record_or_null"],
                      paid_record=["source","payer","token","tick","location"],grant_record=["claim","source","owner","material","token","tick"],
                      process_record=["source","tick","entries","old_waste"],release_record=["source","process","tick","tokens"],
                      paid_id="h((PAID,t,owner,token,location,channel,oldworld,request,native,oldledger,ownhash,pre_reach_hash,post_reach_hash))",
                      grant_id="h((GRANT,claim_source,t,native,token))",
                      process_id="h((PROCESS2,t,oldworld,request,native,oldledger,(station_pre_hash,station_post_hash),entries))",
                      release_id="h((RELEASE,t,oldworld,request,native,oldledger,(station_pre_hash,station_post_hash),old_process_id,tokens))",
                      ledger_delta="mount full Ledger; due append Paid and move token, missed/retired; grant append resolved and Grant, move FIFO; process consume old waste; release old pending; locations snapshot and hash every return",
                      token_law="unique abstract locations Q11; cumulative paid separate; K2 finite exogenous abstract work; no historic spent relabel",
                      private="original E105 select/Own, no token/payer/environment fields; grants never inspect payer provenance"))


def control(msg):
    print(msg, flush=True)


def read_control():
    line = sys.stdin.buffer.readline(128)
    assert 0 < len(line) < 128 and line.endswith(b"\n")
    return line


def readonly(path):
    p = Path(path)
    assert p.is_file() and not p.is_symlink()
    assert os.statvfs(path).f_flag & os.ST_RDONLY
    return p


def pins():
    raw = readonly("/pins").read_bytes()
    assert len(raw) == 130 and raw.endswith(b"\n")
    a, b = raw.decode("ascii").strip().split(" ")
    assert n.hexid(a) and n.hexid(b)
    assert raw == (a + " " + b + "\n").encode("ascii")
    return a, b


def pending(c):
    l = c.ledger
    assert c.policy == "W" and 0 < l.tick <= 13
    assert all(n.alive(l,i) for i in range(2))
    assert l.release is None and l.pending is not None and l.pending.due == l.tick+1


def suffix(s, t):
    assert s.tick == t and s.l.pending is not None
    for i in (1,2):
        assert s.tick == t+i-1 and s.tick < n.BATCH_CAP
        s.step()
        assert s.tick == t+i and all(n.alive(s.l,j) for j in range(2))
        assert s.l.pending is None and s.l.release is not None and s.l.release.tick == t+1
        state = sha256(codec.capture(n,s,"0"*64)).hexdigest()
        control(f"@STATE {s.tick} {state} {n.raw_bytes} {s.l.release.tick}")
        if i == 1:
            assert read_control() == b"GO2\n"
    control("@DONE 2")


def mother():
    assert not any(Path(p).exists() for p in ("/cut","/pins","/prefix","/verifier/prefix.py"))
    law()
    s = n.Session(n.select_wait)
    while s.tick < 14:
        assert all(n.alive(s.l,i) for i in range(2))
        s.step()
        assert all(n.alive(s.l,i) for i in range(2))
        if s.l.pending is not None:
            break
    assert s.l.pending is not None and s.l.pending.due == s.tick+1 and s.l.release is None
    t = s.tick
    # F1 codec cannot encode the final t16 cut. Preserve t14 raw and
    # fail closed before transfer or suffix; no changed codec or replacement root.
    assert t <= 13, "F1 final-state digest requires tick below BATCH_CAP"
    control(f"@CUT_READY {t} {n.raw_bytes}")
    command = read_control()
    kind, anchor, size = command.decode("ascii").strip().split(" ")
    assert kind == "PIN" and n.hexid(anchor) and size == str(n.raw_bytes)
    assert command == f"PIN {anchor} {size}\n".encode("ascii")
    raw = codec.capture(n,s,anchor)
    for i in range(0,len(raw),3072):
        control("@CP " + b64encode(raw[i:i+3072]).decode("ascii"))
    control(f"@CP_END {sha256(raw).hexdigest()} {len(raw)}")
    assert read_control() == b"GO\n"
    suffix(s,t)


def verifier():
    pin, anchor = pins()
    sys.path.insert(0,"/verifier")
    import prefix
    assert Path(prefix.__file__) == Path("/verifier/prefix.py")
    with readonly("/cut").open("rb") as f:
        raw = f.read(codec.LIMIT+1)
    with readonly("/prefix").open("rb") as f:
        stream = f.read(n.RAW_CAP+1)
    c = prefix.verify(n,raw,pin,stream,anchor)
    pending(c)
    assert n.raw_bytes == 0
    control(f"@VERIFIED {c.ledger.tick} {c.raw_bytes}")


def restore():
    assert not any(Path(p).exists() for p in ("/prefix","/verifier/prefix.py"))
    pin, anchor = pins()
    c = codec.load(n,readonly("/cut"),pin,anchor)
    pending(c)
    assert n.raw_bytes == 0
    s = object.__new__(n.Session)
    s.policy = n.select_wait
    s.w, s.l, s.own, s.rays, s.local = c.world,c.ledger,c.own,c.rays,c.local
    (s.tick,s.native_calls,s.callbacks,s.receipts,s.ray_count,s.terminal_receipts) = c.counters
    s.action_counts, s.outcome_counts = dict(c.actions),dict(c.outcomes)
    s.initial_passive = c.passive
    s.role_patches, s.terminal_raw = [],{}
    s.physics = n.ReferencePhysics()
    n.raw_bytes = c.raw_bytes
    assert codec.capture(n,s,anchor) == codec.encode(n,c)
    suffix(s,s.tick)


if __name__ == "__main__":
    try:
        {"mother":mother,"verifier":verifier,"restore":restore}[sys.argv[1]]()
        assert "torch" not in sys.modules
    finally:
        print(f"METRICS cpu_s={time.process_time():.9f} "
              f"peak_rss_kib={resource.getrusage(resource.RUSAGE_SELF).ru_maxrss} "
              f"elapsed_s={time.monotonic()-START:.9f}", file=sys.stderr, flush=True)

"""E83 host-only actual waited-producer checkpoint extraction. Stdlib/data only."""
from base64 import b64decode, b64encode
from copy import deepcopy
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import resource
import stat
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from checkpoint_contract import validate_checkpoint

CAP = 16384
CHUNK = 3072
LOG_CAP = 300000
ROW_CAP = 8192
BOUNDARY = b"BOUNDARY: one CPU; AS 512MiB; FSIZE 512KiB; NPROC 0; no dump; socket denied; source RO\n"
E81_SHA = "7b20ffa30de6c40e7ba735fc71a106f3e1a806d0d0b4c6cb4cfbc38a35453746"
STAGE = "research/rd01/hinged_cold_continuity"
ZERO = ["0x0.0p+0"] * 3


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def h(obj):
    return sha256(canon(obj)).hexdigest()


def unique(pairs):
    d = {}
    for k, v in pairs:
        assert k not in d
        d[k] = v
    return d


def bad_constant(s):
    raise ValueError(s)


def parse(raw):
    assert raw.isascii()
    obj = json.loads(raw.decode("ascii"), object_pairs_hook=unique, parse_constant=bad_constant)
    assert canon(obj) == raw
    return obj


def read_regular(path, cap):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f:
        s = os.fstat(f.fileno())
        assert stat.S_ISREG(s.st_mode) and s.st_uid == os.getuid() and 0 < s.st_size <= cap
        raw = f.read(cap + 1)
        assert len(raw) == s.st_size
        return raw


def save_once(path, raw):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, "wb") as f:
        assert f.write(raw) == len(raw)
        f.flush()
        os.fsync(f.fileno())
        assert stat.S_IMODE(os.fstat(f.fileno()).st_mode) == 0o400


def manifest_check():
    root = Path(__file__).resolve().parents[3]
    stage = root / STAGE
    path = stage / "SOURCE_SHA256"
    raw = path.read_bytes()
    rows = {}
    for line in raw.decode("ascii").splitlines():
        digest, name = line.split("  ")
        assert re.fullmatch("[0-9a-f]{64}", digest)
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in rows
        p = root / name
        assert p.is_file() and not p.is_symlink() and sha256(p.read_bytes()).hexdigest() == digest
        rows[name] = digest
    core = {n for n in rows if n.startswith("genesis_lite/") and n.endswith(".py")}
    required = core | {"genesis_lite/world/editor.html", "research/i1_cloud_integration_review/run_passive_check.py"} | {
        STAGE + "/" + n for n in ("PREREG.md", "SOURCE_ADMISSION.md", "STATIC_BUDGET.md", "FREEZE.md",
                                   "experiment.py", "run.py", "run_batch.sh", "extract.py",
                                   "checkpoint_contract.py", "e81_native.py")}
    assert len(core) == 115 and set(rows) == required and len(rows) == 127
    assert rows[STAGE + "/e81_native.py"] == E81_SHA
    assert Path(sys.modules["checkpoint_contract"].__file__).resolve() == stage / "checkpoint_contract.py"
    return sha256(raw).hexdigest()


def verify_prefix(before, pre, ret, cp):
    """Validate actual prefix/source joins only; no project call or native reconstruction run."""
    w = deepcopy(before[1][1])
    mount = before[2]
    assert before[1][0] == "WORLD_TEMPLATE" and mount[0] == "MOUNT" and len(mount) == 11
    assert [o["id"] for o in w["objects"]] == ["B", "P", "D"]
    assert mount[1] == h(w)
    assert mount[2] == [[float(v).hex() for v in o["position"] + o["velocity"]] for o in w["objects"]]
    assert mount[3] == ZERO and mount[4] is None and mount[5] == h(None)
    world_sha, raw, motor, tr, tr_sha, geo, ledger, ledger_sha, own, own_sha = mount[1:]
    assert h(ledger) == ledger_sha and h(own) == own_sha
    assert ledger == [0, world_sha, 1, 0, 0, []]
    assert own[0] == 0 and own[1] == raw[0] and own[2] == motor and own[11:] == ["INIT", "NONE"]
    pick_id = None
    for tick, (p, r) in enumerate(zip(pre, ret, strict=True)):
        assert len(p) == 14 and len(r) == 19
        assert p[0] == "P" and p[1] == tick and r[0] == "R" and r[1] == tick + 1
        assert p[2] == world_sha == h(w)
        assert p[4:7] == [ledger_sha, own_sha, h(geo)]
        assert p[7:10] == [motor, tr, tr_sha]
        requested, req_sha, choice, src = p[10:]
        assert req_sha == h(requested)
        assert requested == [float(tick / 32).hex(), 0.0.hex(), ZERO, choice[1]]
        target = .5 if tick < 3 else -.5
        assert choice == (
            ["TARGET", target.hex(), "OWN_PICKUP_TASK"] if tick == 0 else
            ["TARGET", target.hex(), "GEOMETRIC_NEAR_BUT_OWN_MOVING_WITHHOLD"] if tick == 1 else
            ["PICK", target.hex(), "CURRENT_LOCAL_AND_OWN_ROOT_JOINT_REST"] if tick == 2 else
            ["TARGET", target.hex(), "OWN_HELD_RECEIPT_DESTINATION"])
        # Only declared accepted target/track mutation. Hash complete committed
        # actual World using logged raw state, not a counterfactual physics call.
        req = deepcopy(w)
        req["objects"][0]["motion_start"] = float.fromhex(requested[0])
        req["objects"][0]["motion"] = [{"time": float.fromhex(requested[1]),
            "targets": {"hinge": float.fromhex(requested[3])},
            "velocity": [float.fromhex(v) for v in requested[2]]}]
        assert p[3] == h(req) == r[2]
        assert r[4] == raw and r[6:8] == [requested, req_sha]
        native_world = deepcopy(req)
        for o, pv in zip(native_world["objects"], r[4], strict=True):
            o["position"] = [float.fromhex(x) for x in pv[:3]]
            o["velocity"] = [float.fromhex(x) for x in pv[3:]]
        native_world["objects"][0]["motors"]["hinge"] = {
            k: float.fromhex(x) for k, x in zip(("angle", "speed", "target"), r[5], strict=True)}
        assert r[3] == h(native_world)
        assert r[5] == [target.hex(), (16. if tick == 0 else -32. if tick == 3 else 0.).hex(), 0.0.hex()]
        assert r[10] == h(r[9]) and r[12] == h(r[11]) and r[15] == h(r[14]) and r[17] == h(r[16])
        assert r[11] == [tick+1, r[3], *ledger[2:]]
        if tick == 2:
            fields = ["B", "PICK", target.hex(), "PICKUP", tick, p[2], p[4], p[5], p[6], req_sha]
            assert src == fields + [h(fields)]
            pick_id = src[-1]
            assert r[18] == [pick_id, "PICKED"]
            assert r[14] == [3, r[3], 0, 1, 0, [[pick_id, "PICK", 3]]]
        else:
            assert src is None and r[18] is None and r[14] == r[11]
        assert r[16][0:5] == [tick+1, r[4][0], r[5], requested[3], r[9][3]]
        assert r[16][5:8] == [r[9][4], r[9][5], r[9][8]]
        assert r[16][9:11] == [r[14][3], bool(r[14][4])]
        assert r[16][11:13] == [choice[0], "PICKED" if tick == 2 else "NONE"]
        w, world_sha, raw, motor, tr, tr_sha, geo, ledger, ledger_sha, own, own_sha = (
            native_world, r[3], r[4], r[5], r[6], r[7], r[9], r[14], r[15], r[16], r[17])
    assert pick_id is not None and cp["tick"] == 4 and cp["phase"] == "POSTCOMMIT_PREDECISION" and cp["pending"] is None
    assert cp["world"] == w and cp["world_sha"] == world_sha
    assert cp["raw"] == raw and cp["raw_sha"] == h(raw) and cp["motor"] == motor and cp["motor_sha"] == h(motor)
    assert cp["track"] == tr and cp["track_sha"] == tr_sha
    assert cp["geometry"] == geo and cp["geometry_sha"] == h(geo)
    assert cp["ledger"] == ledger and cp["ledger_sha"] == ledger_sha
    assert cp["own"] == own and cp["own_sha"] == own_sha
    assert cp["pick_ack"] == [3, "PICKED", pick_id] and cp["pick_ack_sha"] == h(cp["pick_ack"])
    assert own[7] == "DESTINATION" and own[9:13] == [1, False, "TARGET", "NONE"]
    assert motor == [(-.5).hex(), (-32.).hex(), 0.0.hex()] and ledger[2:] == [0, 1, 0, [[pick_id, "PICK", 3]]]


def from_log(log):
    lines = log.splitlines(keepends=True)
    assert all(v.endswith(b"\n") and len(v) <= ROW_CAP and v.isascii() for v in lines)
    assert len(lines) >= 17 and lines[0] == BOUNDARY
    assert re.fullmatch(rb"peak_rss_kib=[0-9]+ elapsed_s=[0-9]+\.[0-9]{9}\n", lines[-1])
    rows = [parse(line[:-1]) for line in lines[1:-1]]
    # Exact actual four P/R pairs; no suffix source/action is executable or recorded.
    assert rows[0][0] == "LAW" and rows[1][0] == "WORLD_TEMPLATE" and rows[2][0] == "MOUNT"
    assert [r[0] for r in rows[3:11]] == ["P", "R"] * 4
    pre = rows[3:11:2]
    ret = rows[4:11:2]
    meta = rows[11]
    assert len(meta) == 4 and meta[0] == "CHECKPOINT_META"
    want, size, count = meta[1:]
    assert type(want) is str and re.fullmatch("[0-9a-f]{64}", want)
    assert type(size) is int and 0 < size <= CAP and type(count) is int
    assert 1 <= count <= 6 and count == (size + CHUNK - 1) // CHUNK
    assert len(rows) == 14 + count
    chunks = rows[12:12+count]
    raw_parts = []
    for i, ch in enumerate(chunks):
        assert type(ch) is list and len(ch) == 5 and ch[:4] == ["CHECKPOINT_CHUNK", i, count, want]
        data = ch[4]
        assert type(data) is str and data.isascii() and len(data) <= 4096
        b = b64decode(data, validate=True)
        assert len(b) == min(CHUNK, size - i*CHUNK) and b64encode(b).decode("ascii") == data
        raw_parts.append(b)
    raw = b"".join(raw_parts)
    assert len(raw) == size and sha256(raw).hexdigest() == want
    assert rows[12+count] == ["CHECKPOINT_END", want, size, count]
    cp = validate_checkpoint(raw, want)
    assert type(cp) is dict and canon(cp) == raw
    done = rows[13+count]
    assert type(done) is dict and done["kind"] == "summary" and done["result"] == "E83_PRODUCER_COMPLETE_PENDING_AUDIT"
    assert (done["tick"], done["actual_steps"], done["checkpoint_sha256"], done["checkpoint_bytes"], done["checkpoint_chunks"]) == (4, 4, want, size, count)
    assert done["final_world_sha"] == cp["world_sha"] and done["final_own_sha"] == cp["own_sha"] and done["pick_ack"] == cp["pick_ack"]
    verify_prefix(rows[:3], pre, ret, cp)
    return raw, want, count


def transfer(directory):
    assert __debug__ and os.sched_getaffinity(0) == {0}
    for res, n in ((resource.RLIMIT_AS,536870912),(resource.RLIMIT_FSIZE,524288),
                   (resource.RLIMIT_NPROC,0),(resource.RLIMIT_CORE,0)):
        assert resource.getrlimit(res) == (n,n)
    assert all(n not in sys.modules for n in ("genesis_lite", "e81_native", "experiment", "numpy", "pydantic", "torch"))
    manifest_sha = manifest_check()
    log = read_regular(directory / "producer.log", LOG_CAP)
    custody = read_regular(directory / "execution.txt", 4096).decode("ascii").splitlines()
    assert len(custody) == 5
    waited = re.fullmatch(r"(\d+) producer wait_exit=0 capture_exit=0 bytes=(\d+)", custody[-2])
    start = re.fullmatch(r"(\d+) extract start", custody[-1])
    assert waited and start and int(waited[2]) == len(log) and int(waited[1]) <= int(start[1])
    raw, digest, count = from_log(log)
    dest = directory / "checkpoint.json"
    save_once(dest, raw)
    assert stat.S_IMODE(dest.lstat().st_mode) == 0o400 and read_regular(dest, CAP) == raw
    receipt = dict(schema="E83-host-transfer-v1", bytes=len(raw), sha256=digest, chunks=count,
                   producer_log_bytes=len(log), producer_log_sha256=sha256(log).hexdigest(),
                   producer_wait_exit=0, producer_wait_ns=int(waited[1]), extract_start_ns=int(start[1]),
                   source_manifest_sha256=manifest_sha, mode="0400", exact_readback=True)
    save_once(directory / "transfer.json", canon(receipt) + b"\n")
    fd = os.open(directory, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)
    print(digest, flush=True)


if __name__ == "__main__":
    assert len(sys.argv) == 2
    transfer(Path(sys.argv[1]))

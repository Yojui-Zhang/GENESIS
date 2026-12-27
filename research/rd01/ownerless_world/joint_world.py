"""One post-retirement world cut; old owner/driver files are hash evidence, never imports."""
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
SRC = HERE / "world_source"
S = SRC / "W02-S"
OLD = HERE / "lineage"
GUARD = "research/i1_cloud_integration_review/run_passive_check.py"
S_SHA = "6b6a79dd331eaef808092e91593ee3a864d760f05fd6ad2cd9fa21b8b1292736"
N_SHA = "8ecdcee0ef5be8e450d37634bce1ed77cbd3a0306e1e2a433aa68d306054705d"
D_SHA = "ec40464ded952d7f5b9361d508395110ff9e7908bc20c3af0e061b2387dbde1e"
PREFIX_SHA = "f8fa7c02da16d2fc982021c8b4fe877e86283ef8a43014c1920c663b47e775f7"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def manifest(path, expected, count):
    data = path.read_bytes()
    assert sha256(data).hexdigest() == expected
    rows = {}
    for line in data.decode("ascii").splitlines():
        h, name = line.split("  ")
        assert len(h) == 64 and all(c in "0123456789abcdef" for c in h)
        assert not Path(name).is_absolute() and ".." not in Path(name).parts and name not in rows
        rows[name] = h
    assert len(rows) == count
    return rows


def sources():
    s = manifest(S/"SOURCE_SHA256.txt", "ea82e607e9b7aded7875bb8d0f2eff50d66ccaebef0fd38e7e1195d096f422ac", 121)
    old = manifest(OLD/"E12_SOURCE_SHA256", "2a583852d50d82e9c8682987cc1e5dc9a8763b97b2ff3f766301a3d4c21a6cdb", 127)
    core = {n for n in s if n.startswith("genesis_lite/") and n.endswith(".py")}
    assert len(core) == 115
    common = core | {GUARD}
    tails = ("W02-D/experiment.py", "W02-N/experiment.py", "W02-S/experiment.py",
             "W02-S/PREREG.md", "W02-S/PREFIX.jsonl")
    assert set(s) == common | {"research/rd02/" + n for n in tails}
    for n in common:
        assert digest(ROOT/n) == s[n] == old[n]
    for n in tails:
        assert digest(SRC/n) == s["research/rd02/" + n]
    orig = "research/rd01/shared_demand/"
    for component in ("consumer.py", "joint_world.py"):
        assert digest(OLD/("E12_" + component)) == old[orig + component]
    for provider, h in (("W02-N", N_SHA), ("W02-D", D_SHA)):
        n = provider + "/experiment.py"
        assert old[orig + "world_source/" + n] == s["research/rd02/" + n] == h
    assert digest(S/"FREEZE.md") == "bcb7c42a4ba108520d9e6c98d3ff7ccdf8c8d92bd113922bac10959b0f5fb621"
    assert s["research/rd02/W02-S/experiment.py"] == S_SHA
    with (S/"PREFIX.jsonl").open("rb") as f:
        prefix = f.read(1964)
    assert len(prefix) == 1963 and sha256(prefix).hexdigest() == PREFIX_SHA
    return prefix


def run():
    prefix = sources()
    spec = spec_from_file_location("_rd01_e19_frozen_s", S/"experiment.py")
    assert spec is not None and spec.loader is not None and spec.name not in sys.modules
    provider = module_from_spec(spec)
    sys.modules[spec.name] = provider
    spec.loader.exec_module(provider)
    n, d = provider.N, provider.D
    assert provider.N_SHA == N_SHA and n.D_SHA == D_SHA
    assert provider.PREFIX_SHA == PREFIX_SHA and provider.PREFIX_SIZE == 1963
    assert n.N_CAP == 96*1024 and d.CAP == 128*1024 and n.N_BYTES == d.LOG_BYTES == 0

    # Exactly one provider entry. No schema/banner emitted through D prior to
    # this call: S requires both counters pristine. No cut is replayed.
    r = provider.run_world_only(prefix, label="E19")
    assert r["completed"] is True and r["cut"] == 7 and r["next"] == "HORIZON"
    assert r["world_trace_bytes"] == n.N_BYTES == d.LOG_BYTES <= n.N_CAP
    source, final = r["source_ledger"], r["ledger"]
    c = r["counts"]
    owner = ("init", "callback", "proposal", "bind", "fresh", "receive", "restore",
             "actor_commit", "terminal_receive", "upkeep", "request", "grant", "birth", "expiry")
    # Compare after the actual commit. The outcome is reported, not supplied
    # to the provider. Material due at t8 is not an observed return.
    witness = (source.stock == 2 and source.locked == (2,0,2) and final.stock == 4
               and final.locked == (1,0,1) and source.spent == final.spent == 14
               and source.pending == (("A","P",7),("C","P",7))
               and final.pending == (("A","P",8),("C","P",8))
               and tuple((e[0],e[1],e[3],e[-1].stock) for e in r["events"])
                   == (("release","A",1,3),("release","C",1,4))
               and r["status"] == r["source_status"] == "NO_LIVE_PENDING"
               and r["source_cut"] == r["physical"]
               and all(k in c and c[k] == 0 for k in owner)
               and c["solver"] == c["solver_call"] == c["world_commit"] == 1)
    data = dict(result="E19_S_COMPLETE_PENDING_EXTERNAL_AUDIT", witness="MATCH" if witness else "MISMATCH",
                cut=r["cut"], next=r["next"], status=r["status"], source_status=r["source_status"],
                stock_before=source.stock, stock_after=final.stock, spent=final.spent,
                releases=c["release"], solver_calls=c["solver_call"], inert_steps=c["inert_step"],
                owner_counters={k:c[k] for k in owner}, pending_after=final.pending,
                new_physical=c["physical_appearance"], new_hex=c["physical_hex"], new_ledger=c["ledger_appearance"],
                source_physical=c["restored_physical"], source_hex=c["restored_hex"], source_ledger=c["restored_ledger"],
                source_sha=S_SHA, prefix_sha=PREFIX_SHA, world_bytes=n.N_BYTES,
                original_world="SOURCE_DERIVED_NOT_SNAPSHOT", beyond_horizon="UNKNOWN")
    kind = "e19_summary"
    size = len(json.dumps(dict(kind=kind, **data), sort_keys=True, separators=(",",":"), allow_nan=False).encode("ascii")) + 1
    assert size <= 8192 and size+256 <= 32768 and n.N_BYTES+size+256 <= d.CAP
    d.emit(kind, **data)
    assert d.LOG_BYTES == n.N_BYTES+size

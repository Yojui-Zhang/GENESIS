"""Isolated synthetic data checks only. No historical checkpoint or Session."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parent))
import codec


def materialize(folder):
    def blob(path):
        return subprocess.check_output(["git", "show", codec.REV + ":" + path])

    base = "research/rd01/deadline_local_recheck/"
    manifest = blob(base + "SOURCE_SHA256")
    assert sha256(manifest).hexdigest() == codec.MANIFEST
    for line in manifest.decode().splitlines():
        pin, name = line.split()
        if not name.endswith(".py") or not (name.startswith("genesis_lite/") or name == base+"experiment.py"):
            continue
        data = blob(name)
        assert sha256(data).hexdigest() == pin
        target = folder / ("experiment.py" if name == base+"experiment.py" else name)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)


def fixture(n, tick):
    # Hand-built type fixture. No claim these coordinates/actions form a trajectory.
    w = n.make_world()
    for obj in w.objects[:2]:
        obj.motion = [n.Keyframe(time=0, velocity=n.ZERO)]
        obj.motion_start = (tick-1)*n.DT
    paid = tuple(n.Paid(n.h(("test", t)), owner, token, t, where)
                 for t, owner, token, where in ((3,"B","B0","OFFSITE"), (4,"A","A0","C"),
                     (6,"B","B1","OFFSITE"), (8,"A","A1","C"), (9,"B","S_E","OFFSITE")))
    entries = paid[1:4:2]
    proc = n.Process(n.h("process"), 9, entries, entries)
    grants = tuple(n.Grant(n.h(("claim", t)), n.h(("grant", t)), who, site, "S_"+site, t)
                   for t, who, site in ((4,"B","E"), (5,"A","C")))
    resolved = tuple((g.claim, g.owner, g.material, "GRANTED", g.tick) for g in grants)
    release = n.Release(n.h("release"), proc.source, 10, ("A0","A1")) if tick == 10 else None
    pending = None if release else n.Pending(proc.source, 10, entries)
    available = ((), (), release.tokens if release else (), ("D0","D1","D2"), ())
    l = n.Ledger(tick, n.whash(w), (("S_C",), ()), n.INITIAL_LOCKED_TOKENS, available,
                 (), paid[::2], pending, 0, 2, (None,None), paid, (), resolved, grants, proc,
                 release, n.CADENCES, n.PHASE)
    rays = n.actual_rays(w, (True, True))
    local = n.reach(w, rays, (True, True))
    own = tuple(n.packet(w, l, rays, local, i, "H",
                         "PAID" if n.is_due(l,i,tick) else "NOT_DUE", "NO_OWN_COLLECT")
                for i in range(2))
    return codec.Cut(w, l, own, rays, local, "W", (tick,tick,2*tick,2*tick,24*(tick+1),0),
                     {"NO_WIDTH_CLEAR":2*tick-2, "LOCAL_AVAILABLE":2}, {"GRANTED":2},
                     n.raw(w)[2:], 32000, n.h(("synthetic", tick)))


def check(n):
    def blocked(*args, **kwargs):
        raise RuntimeError("live operation forbidden")

    n.Session.__init__ = n.Session.step = n.ReferencePhysics.step = n._choose = blocked
    for tick in (9, 10):
        cut = fixture(n, tick)
        raw = codec.encode(n, cut)
        pin = sha256(raw).hexdigest()
        with TemporaryDirectory() as directory:
            path = Path(directory) / "cut.json"
            assert codec.save(n, cut, path) == pin
            out = codec.load(n, path, pin, cut.prefix_sha)
            try:
                codec.save(n, fixture(n, 19-tick), path)
            except FileExistsError:
                pass
            else:
                raise AssertionError("overwrote original")
            alias = path.with_suffix(".link")
            alias.symlink_to(path)
            try:
                codec.load(n, alias, pin, cut.prefix_sha)
            except OSError:
                pass
            else:
                raise AssertionError("followed symlink")
            assert path.read_bytes() == raw and len(list(path.parent.iterdir())) == 2
        assert out == cut and type(out.ledger.process.entries[0]) is n.Paid
        assert type(out.own[1].channels[0]) is n.Channel
        assert type(out.ledger.pending or out.ledger.release) is (n.Pending if tick == 9 else n.Release)
        out.actions.clear()
        out.world.objects[0].mass = 2
        assert codec.encode(n, cut) == raw

        def reject(b, expected, prefix=cut.prefix_sha):
            try:
                codec.decode(n, b, expected, prefix)
            except ValueError:
                return
            raise AssertionError("accepted invalid cut")

        reject(raw, "0"*64)
        reject(raw, pin, "0"*64)
        reject(raw+b" ", sha256(raw+b" ").hexdigest())
        reject(b"x"*(codec.LIMIT+1), pin)
        mutations = [
            lambda d: d.update(phase="PRECOMMIT"),
            lambda d: d.update(source="unknown"),
            lambda d: d["ledger"]["cadence"].reverse(),
            lambda d: d["ledger"]["paid"].append(d["ledger"]["paid"][0]),
            lambda d: d["own"].reverse(),
            lambda d: d["own"][1].update(due_in=99),
            lambda d: d["world"]["objects"][0].update(position=[0,0,1]),
            lambda d: d["rays"][0][0][0].clear(),
            lambda d: d["counters"].__setitem__(1, tick+1),
            lambda d: d["actions"].update(H=d["actions"].pop("NO_WIDTH_CLEAR")),
            lambda d: d.update(raw_bytes=n.RAW_CAP),
            lambda d: d["ledger"]["pending" if tick == 9 else "release"].__setitem__(
                0 if tick == 9 else 1, "0"*64),
        ]
        for mutate in mutations:
            data = json.loads(raw)
            mutate(data)
            bad = n.canon(data)
            reject(bad, sha256(bad).hexdigest())
        assert codec.encode(n, cut) == raw and n.raw_bytes == 0
        print(tick, len(raw), pin, len(mutations)+4, "rejected")


def artificial_rows(n, cut):
    # Projected rows only. Intermediate hashes are synthetic, not a world history.
    yield dict(kind="law", arm=cut.policy)
    world, ledger = n.value(cut.world), {"fixture": True}
    w, l = n.digest(world), n.h(ledger)
    for t in range(cut.ledger.tick+1):
        people = [p._replace(tick=t) for p in cut.own]
        hashes = [n.h(n.own_data(p)) for p in people]
        common = dict(tick=t, raw=n.raw(cut.world), own_sha256=hashes)
        if not t:
            yield dict(kind="mount", world=world, ledger=ledger, world_sha256=w, ledger_sha256=l, **common)
        else:
            link = dict(source_sha256=w, old_ledger_sha256=l, request_sha256=n.h(("request", t)))
            choices = [dict(reason="LOCAL_AVAILABLE" if (t,i) in ((4,1),(5,0))
                            else "NO_WIDTH_CLEAR") for i in range(2)]
            yield dict(kind="precommit", tick=t, own_sha256=prior, choices=choices, **link)
            l = n.ledger_hash(cut.ledger) if t == cut.ledger.tick else n.h(("ledger", t))
            yield dict(kind="return", ledger_sha256=l, committed_world_sha256=w,
                       native_return_sha256=w, locations=n.locations(cut.ledger), role_patch=[],
                       **link, **common)
        for i,p in enumerate(people):
            yield n.Session.owner_row(t, i, p, cut.rays[i], cut.local[i], cut.local[i])
        prior = hashes


def check_prefix(n, export=None):
    from dataclasses import replace
    from prefix import verify

    def digest(data):
        return sha256(data).hexdigest()

    for tick in (9, 10):
        cut = fixture(n, tick)
        original = codec.encode(n, cut)
        lines = [n.canon(r)+b"\n" for r in artificial_rows(n, cut)]
        stream = b"".join(lines)

        def handoff(data, delta=0, pin=None, saved=None):
            bound = replace(cut, raw_bytes=len(data)+delta, prefix_sha=saved or digest(data))
            raw = codec.encode(n, bound)
            return verify(n, raw, digest(raw), data, pin or bound.prefix_sha)

        def change(index, **fields):
            copy = lines[:]
            copy[index] = n.canon(dict(json.loads(lines[index]), **fields))+b"\n"
            return b"".join(copy)

        assert handoff(stream).ledger == cut.ledger
        cases = [
            (stream, 0, "0"*64), (stream, 0, None, digest(stream[:-1])),
            (stream, 1), (stream, -1), (stream[:-1],),
            (b"".join(lines[:-1]),), (b"".join(lines[:6]+lines[7:]),),
            (b"".join(lines[:-1]+[lines[-2]]),), (b"".join(lines[:-2]+lines[-2:][::-1]),),
            (change(-1, tick=tick-1),), (change(4, source_sha256="0"*64),),
            (change(-3, old_ledger_sha256="0"*64),), (change(-3, ledger_sha256="0"*64),),
            (change(-1, own=dict(json.loads(lines[-1])["own"], due_in=99)),),
            (change(-2, rays=[]),), (change(0, arm="C"),),
            (change(5, request_sha256="0"*64),), (change(8, own_sha256=["0"*64]*2),),
        ]
        for index, args in enumerate(cases):
            try:
                handoff(*args)
            except ValueError:
                continue
            raise AssertionError(f"accepted damaged stream {index}")
        assert codec.encode(n, cut) == original and n.raw_bytes == 0
        verified = handoff(stream)
        assert verified.own == cut.own
        if export is not None:
            pin = digest(codec.encode(n, verified))
            written = codec.save(n, verified, export / f"{tick}.json")
            assert written == pin
            with (export / f"{tick}.pins").open("x") as f:
                print(pin, digest(stream), file=f)
            (export / f"{tick}.expected").write_bytes(codec.summary(n, verified))
        print("prefix", tick, len(stream), digest(stream), len(cases), "rejected")


if __name__ == "__main__":
    if not __debug__ or not sys.flags.isolated:
        raise RuntimeError("use python -I -B without optimization")
    with TemporaryDirectory() as directory:
        materialize(Path(directory))
        sys.path.insert(0, directory)
        import experiment
        check(experiment)
        check_prefix(experiment)

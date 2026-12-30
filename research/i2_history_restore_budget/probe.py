"""Exact H1 public Timeline probe, with inert counted copy backend only."""
from __future__ import annotations

import hashlib
import importlib
import json
from pathlib import Path
import sys
import sysconfig
import traceback


ROOT = Path(__file__).resolve().parents[2]
SEEK = "seek exceeds replay budget; advance incrementally or use a keyframe"
SHARED = "timeline import exceeds replay budget"


def emit(event, **fields):
    # Preserve raw nested map insertion order for independent ordered digests.
    print(json.dumps(dict(event=event, **fields), ensure_ascii=False, allow_nan=False),
          flush=True)


def require(test, message):
    if not test:
        raise RuntimeError(message)


def encode(data, ordered=False):
    return json.dumps(data, sort_keys=not ordered, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def hashes(data):
    return {"canonical": sha(encode(data)), "ordered": sha(encode(data, True))}


class Inert:
    backend_id = "h1-inert-copy-v1"
    options = {}

    def __init__(self):
        self.calls = []

    def step(self, w, time):
        require(not w.objects and not w.definitions, "unexpected physical content")
        self.calls.append([float(time), float(w.camera.eye[0])])
        return w.model_copy(deep=True)


def calls(dt, *moves):
    return [[float(tick * dt), float(marker)] for tick, marker in moves]


def snap_keys(t):
    return [[head, tick] for head, tick in sorted(t.snapshots)]


def state(t):
    return {"head": t.head, "tick": t.tick,
            "world": t.world.model_dump(mode="json"),
            "branches": dict(t.branches), "branch_ticks": dict(t.branch_ticks),
            "snapshots": snap_keys(t), "events": [e.data() for e in t.events.values()]}


def state_check(t, head, tick, expected_world, snapshots, branches, ticks, label):
    require(t.head == head and t.tick == tick and t.world == expected_world,
            label + " active mismatch")
    require(set(t.snapshots) == set(snapshots), label + " snapshot keys mismatch")
    require(t.branches == branches and t.branch_ticks == ticks,
            label + " named pairs mismatch")


def action(label, t, command, expected_calls, error=None):
    before = len(t.physics.calls)
    previous = state(t)
    result = None
    exc = None
    try:
        result = command()
    except Exception as caught:
        exc = caught
    actual_calls = t.physics.calls[before:]
    emit("operation", label=label, calls=actual_calls,
         exception=None if exc is None else type(exc).__name__,
         message=None if exc is None else str(exc), state=state(t))
    require(actual_calls == expected_calls, label + " call mismatch")
    if error is None:
        require(exc is None, label + " unexpected error")
    else:
        require(type(exc) is ValueError and str(exc) == error, label + " expected ValueError")
        require(state(t) == previous, label + " rejected action changed state")
    return result


def export(label, t, expected_keys):
    before = len(t.physics.calls)
    raw = t.dump()
    require(len(t.physics.calls) == before, label + " dump stepped")
    emit("dump", label=label, hashes=hashes(raw), raw=raw)
    require({(f["head"], f["tick"]) for f in raw["keyframes"]} == set(expected_keys),
            label + " exported frame keys mismatch")
    require(len(raw["keyframes"]) == len(expected_keys), label + " duplicate export frame")
    return raw


def load(label, Timeline, Settings, raw, budget, expected_calls, error=None):
    backend = Inert()
    ordered = encode(raw, True)
    canonical = encode(raw)
    loaded = None
    exc = None
    try:
        loaded = Timeline.load(raw, backend, Settings(checkpoint_interval=16, max_ticks=budget))
    except Exception as caught:
        exc = caught
    after = hashes(raw)
    emit("load", label=label, budget=budget, calls=backend.calls,
         exception=None if exc is None else type(exc).__name__,
         message=None if exc is None else str(exc),
         raw_before={"canonical": sha(canonical), "ordered": sha(ordered)}, raw_after=after,
         state=None if loaded is None else state(loaded))
    require(encode(raw, True) == ordered and encode(raw) == canonical,
            label + " load input mutated")
    require(backend.calls == expected_calls, label + " load call mismatch")
    if error is None:
        require(exc is None and loaded is not None, label + " unexpected load error")
        require(loaded.physics is backend, label + " wrong backend")
        require([e.data() for e in loaded.events.values()] == raw["events"],
                label + " event mutation")
    else:
        require(type(exc) is ValueError and str(exc) == error and loaded is None,
                label + " expected load ValueError")
    return loaded


def world_copy_with_eye(w, x):
    new = w.model_copy(deep=True)
    new.camera.eye = (float(x), 0., 1.)
    return new


def run(role, Timeline, Settings, World):
    world = World()
    world.camera.eye = (0., 3., 1.)
    world.camera.target = (0., 0., 0.)
    world = World.model_validate(world.model_dump())
    dt = world.dt
    base_world = world.model_copy(deep=True)
    def new():
        return Timeline(world, Inert(), Settings(checkpoint_interval=16, max_ticks=1))

    def expect_root(t, tick, named, keys, label):
        state_check(t, t.root, tick, base_world, [(t.root, k) for k in keys],
                    {k:t.root for k in named}, named, label)
        require(not t.events, label + " unexpected events")

    # A: ordinary two one-step advances, bookmark, seek backward, dump root.
    a = new()
    action("A.step1", a, lambda:a.step(1), calls(dt, (1, 0)))
    action("A.step2", a, lambda:a.step(1), calls(dt, (2, 0)))
    action("A.bookmark", a, lambda:a.bookmark("two"), [])
    action("A.seek0", a, lambda:a.seek(0), [])
    expect_root(a, 0, {"two":2}, [0], "A producer")
    raw_a = export("A.final", a, [(a.root, 0)])
    la = load("A.max1", Timeline, Settings, raw_a, 1, [], SEEK if role=="C" else None)
    if role=="B":
        expect_root(la, 0, {"two":2}, [0], "A baseline")
        action("A.checkout2", la, lambda:la.checkout("two", 2), [], SEEK)

    # B: a genuinely verified nonperiodic frame can work while live, then
    # ordinary dump drops it; the final image is the same A input.
    b = new()
    action("B.step1", b, lambda:b.step(1), calls(dt, (1, 0)))
    expect_root(b, 1, {}, [0], "B initial producer")
    raw_b1 = export("B.current1", b, [(b.root, 0), (b.root, 1)])
    lb = load("B.intermediate", Timeline, Settings, raw_b1, 1, calls(dt, (1, 0)))
    expect_root(lb, 1, {}, [0,1], "B verified cache")
    action("B.step2", lb, lambda:lb.step(1), calls(dt, (2, 0)))
    action("B.bookmark", lb, lambda:lb.bookmark("two"), [])
    action("B.live_checkout2", lb, lambda:lb.checkout("two", 2), calls(dt, (2, 0)))
    expect_root(lb, 2, {"two":2}, [0,1], "B live restore")
    action("B.seek0", lb, lambda:lb.seek(0), [])
    expect_root(lb, 0, {"two":2}, [0,1], "B before drop")
    raw_b = export("B.final", lb, [(lb.root, 0)])
    require(encode(raw_a) == encode(raw_b) and encode(raw_a,True) == encode(raw_b,True),
            "A/B final data differ")
    lb2 = load("B.max1", Timeline, Settings, raw_b, 1, [], SEEK if role=="C" else None)
    if role=="B":
        expect_root(lb2, 0, {"two":2}, [0], "B baseline")
        action("B.checkout2", lb2, lambda:lb2.checkout("two",2), [], SEEK)

    # C: same immutable A image, predeclared larger budget, no named cache.
    lc = load("C.max2", Timeline, Settings, raw_a, 2,
              calls(dt, (1,0), (2,0)) if role=="C" else [])
    expect_root(lc, 0, {"two":2}, [0], "C load")
    action("C.checkout2", lc, lambda:lc.checkout("two",2), calls(dt, (1,0),(2,0)))
    expect_root(lc, 2, {"two":2}, [0], "C restore")

    # D: duplicated exact pair, including active and imported keyframe.
    d = new()
    action("D.step1", d, lambda:d.step(1), calls(dt, (1,0)))
    action("D.bookmark_d1", d, lambda:d.bookmark("d1"), [])
    action("D.bookmark_d2", d, lambda:d.bookmark("d2"), [])
    raw_d = export("D.final", d, [(d.root,0),(d.root,1)])
    ld = load("D.max1", Timeline, Settings, raw_d, 1, calls(dt,(1,0)))
    expect_root(ld, 1, {"d1":1,"d2":1}, [0,1], "D load")
    action("D.checkout_d1", ld, lambda:ld.checkout("d1",1), [])
    action("D.checkout_d2", ld, lambda:ld.checkout("d2",1), [])
    expect_root(ld, 1, {"d1":1,"d2":1}, [0,1], "D restore")

    # E: genuine separate edit heads at tick zero, same later tick,
    # distinct camera markers visible in the inert callback.
    e = new()
    root = e.root
    pw, qw = world_copy_with_eye(base_world,3), world_copy_with_eye(base_world,-3)
    action("E.origin", e, lambda:e.bookmark("origin"), [])
    action("E.edit_p", e, lambda:e.edit(pw, "camera"), [])
    p = e.head
    action("E.step_p", e, lambda:e.step(1), calls(dt,(1,3)))
    action("E.bookmark_p", e, lambda:e.bookmark("p"), [])
    action("E.restore_origin", e, lambda:e.checkout("origin",0), [])
    action("E.edit_q", e, lambda:e.edit(qw, "camera"), [])
    q = e.head
    action("E.step_q", e, lambda:e.step(1), calls(dt,(1,-3)))
    action("E.bookmark_q", e, lambda:e.bookmark("q"), [])
    action("E.seek_q0", e, lambda:e.seek(0), [])
    require(len({root,p,q}) == 3 and len(e.events)==2, "E distinct source heads")
    branch, ticks = {"origin":root,"p":p,"q":q}, {"origin":0,"p":1,"q":1}
    keys = [(root,0),(p,0),(q,0)]
    state_check(e,q,0,qw,keys,branch,ticks,"E producer")
    raw_e = export("E.final", e, keys)
    marker = {p:3,q:-3}
    sorted_moves = [(1,marker[h]) for h in sorted((p,q))]
    emit("E_order", root=root, p=p, q=q, expected_heads=sorted((p,q)),
         expected_calls=calls(dt,*sorted_moves))
    le1 = load("E.max1", Timeline, Settings, raw_e, 1,
               calls(dt,sorted_moves[0]) if role=="C" else [], SHARED if role=="C" else None)
    if role=="B":
        state_check(le1,q,0,qw,keys,branch,ticks,"E max1 baseline")
        action("E.max1.checkout_p",le1,lambda:le1.checkout("p",1),calls(dt,(1,3)))
        state_check(le1,p,1,pw,keys,branch,ticks,"E max1 p")
        action("E.max1.checkout_q",le1,lambda:le1.checkout("q",1),calls(dt,(1,-3)))
        state_check(le1,q,1,qw,keys,branch,ticks,"E max1 q")
    le2 = load("E.max2", Timeline, Settings, raw_e, 2,
               calls(dt,*sorted_moves) if role=="C" else [])
    state_check(le2,q,0,qw,keys,branch,ticks,"E max2")
    action("E.max2.checkout_p",le2,lambda:le2.checkout("p",1),calls(dt,(1,3)))
    state_check(le2,p,1,pw,keys,branch,ticks,"E max2 p")
    action("E.max2.checkout_q",le2,lambda:le2.checkout("q",1),calls(dt,(1,-3)))
    state_check(le2,q,1,qw,keys,branch,ticks,"E max2 q")

    # F: only map insertion order differs, original remains untouched.
    ordered_original = encode(raw_e,True)
    raw_f = {**raw_e, "branches":dict(reversed(tuple(raw_e["branches"].items()))),
             "branch_ticks":dict(reversed(tuple(raw_e["branch_ticks"].items())))}
    emit("permuted_dump", label="F", hashes=hashes(raw_f), raw=raw_f)
    require(encode(raw_e,True) == ordered_original and encode(raw_e) == encode(raw_f)
            and ordered_original != encode(raw_f,True), "F order-only control")
    lf = load("F.max1", Timeline, Settings, raw_f, 1,
              calls(dt,sorted_moves[0]) if role=="C" else [], SHARED if role=="C" else None)
    if role=="B":
        state_check(lf,q,0,qw,keys,branch,ticks,"F baseline")
    require(world == base_world, "producer initial world changed")
    emit("summary", role=role, cases=6,
         result="HISTORY_NAMED_RESTORE_BUDGET_PASS" if role=="C"
         else "EXPECTED_BASELINE_NAMED_RESTORE_BUDGET_DEFECT",
         failed_admission=4 if role=="C" else 0,
         failed_checkout=0 if role=="C" else 2)


def main():
    require(sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode
            and sys.flags.optimize==0 and sys.version_info[:3]==(3,12,16),
            "unexpected runtime flags/version")
    require(sys.argv[1:] in (["B"],["C"]), "expected role B or C")
    role=sys.argv[1]
    purelib=Path(sysconfig.get_path("purelib")).resolve(strict=True)
    require(purelib.is_dir() and not any(n.startswith("genesis_lite") for n in sys.modules),
            "missing dependencies or preloaded project")
    sys.path[:0]=[str(ROOT),str(purelib)]
    emit("environment",role=role,python=sys.version.split()[0],executable=sys.executable,
         root=str(ROOT),purelib=str(purelib))
    for name,version in (("numpy","2.3.5"),("pydantic","2.13.4")):
        module=importlib.import_module(name)
        file=Path(module.__file__).resolve(strict=True)
        emit("dependency",module=name,version=module.__version__,file=str(file))
        require(module.__version__==version and file.is_relative_to(purelib),
                "dependency version or origin mismatch")
    for name in ("genesis_lite.config","genesis_lite.world.contracts","genesis_lite.world.timeline"):
        module=importlib.import_module(name)
        file=Path(module.__file__).resolve(strict=True)
        emit("source",module=name,file=str(file),sha256=sha(file.read_bytes()))
        require(file==ROOT.joinpath(*name.split(".")).with_suffix(".py"),
                "project source path mismatch")
    from genesis_lite.config import Settings
    from genesis_lite.world.contracts import World
    from genesis_lite.world.timeline import Timeline

    run(role,Timeline,Settings,World)


if __name__=="__main__":
    try:
        main()
    except Exception as e:
        emit("failure",exception=type(e).__name__,message=str(e),traceback=traceback.format_exc())
        raise SystemExit(1)

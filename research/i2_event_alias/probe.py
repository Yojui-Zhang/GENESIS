"""EA-I2-01: real Event and tick-0 Timeline data boundaries; no solver or DB."""
from __future__ import annotations

import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import sys

REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / "genesis_lite/world/timeline.py"
EXPECTED_SOURCE = "1cabe68dadb17eedee853d799315a372155359558b307e008e66a2ac302d2608"
assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == EXPECTED_SOURCE
sys.path.insert(0, str(REPO))  # -I isolates ambient paths; use only the exact checkout.
from genesis_lite.world import timeline as original
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Definition, Object, Part, World
from genesis_lite.config import Settings
import numpy
import pydantic

assert Path(original.__file__).resolve() == SOURCE.resolve()


def load_candidate(path: Path):
    spec = importlib.util.spec_from_file_location("genesis_lite.world._ea_i2_candidate", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def canonical_hash(data):
    # Independent recomputation from the raw content, not Event.digest/id.
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False, allow_nan=False).encode("utf-8")).hexdigest()


def content(data):
    return {k: data[k] for k in ("parent", "tick", "patch", "cause")}


def valid(data):
    return canonical_hash(content(data)) == data["id"]


def patch():
    return {"globals": {"lights": [{"intensity": 2}]}}


def intensity(p):
    return p["globals"]["lights"][0]["intensity"]


def modify(p):
    p["globals"]["lights"][0]["intensity"] = 99


def new_event(module):
    value = patch()
    expected = canonical_hash({"parent": "parent", "tick": 7, "patch": value, "cause": "edit"})
    event = module.Event.make("parent", 7, value, "edit")
    assert event.id == expected
    return event, value, expected


def event_record(e):
    d = e.data()
    # Record actual live patch as well as exported data/hash.
    assert e.patch == d["patch"]
    return {"id": e.id, "live_intensity": intensity(e.patch),
            "recomputed": canonical_hash(content(d)), "live_valid": valid(d)}


class NoBackend:
    """Only an alarm. The real constructor/edit/dump must never invoke it."""
    calls = 0

    def step(self, *a, **k):
        self.calls += 1
        raise AssertionError("forbidden physics call")


def timeline(module):
    backend = NoBackend()
    w = World(definitions={"body": Definition(parts=[Part(id="shell")])},
              objects=[Object(id="A", kind="body", agent=AgentState(memory=["prior"]))])
    t = module.Timeline(w, backend, Settings())
    return t, backend


def edit(t, value):
    w = t.world.model_copy(deep=True)
    w.objects[0].agent.memory = [value]
    t.edit(w)


def memory(row):
    return row["patch"]["upsert"]["A"]["agent"]["memory"][0]


def run(module, candidate):
    rows = []
    e, inp, ident = new_event(module)
    out = e.data()
    a = event_record(e)
    a.update(input_equal=out["patch"] == inp, repeat_equal=out == e.data(), parent=e.parent, tick=e.tick, cause=e.cause)
    assert a["live_valid"] and a["live_intensity"] == 2 and a["input_equal"] and a["repeat_equal"]
    assert (a["parent"], a["tick"], a["cause"], a["id"]) == ("parent", 7, "edit", ident)
    rows.append({"case": "P0", **a})

    e, inp, ident = new_event(module)
    modify(inp)
    a = event_record(e)
    a.update(caller_intensity=intensity(inp))
    assert a["caller_intensity"] == 99 and a["id"] == ident
    assert a["live_intensity"] == (2 if candidate else 99) and a["live_valid"] == candidate
    rows.append({"case": "N1", **a})

    e, inp, ident = new_event(module)
    out = e.data()
    modify(out["patch"])
    a = event_record(e)
    a.update(export_intensity=intensity(out["patch"]), export_valid=valid(out), export_id=out["id"])
    assert a["export_intensity"] == 99 and not a["export_valid"] and a["export_id"] == a["id"] == ident
    assert a["live_intensity"] == (2 if candidate else 99) and a["live_valid"] == candidate
    rows.append({"case": "N2", **a})

    t, backend = timeline(module)
    edit(t, "committed")
    head = t.head
    event = t.events[head]
    initial_event = event.data()
    assert memory(initial_event) == "committed" and valid(initial_event)
    raw = t.dump()
    raw["events"][0]["patch"]["upsert"]["A"]["agent"]["memory"][0] = "changed"
    live, second = event.data(), t.dump()["events"][0]
    a = {"head": t.head, "id": event.id, "recomputed": canonical_hash(content(live)),
         "live_memory": memory(live), "second_dump": memory(second), "current_world": t.world.objects[0].agent.memory[0],
         "export_memory": memory(raw["events"][0]), "export_valid": valid(raw["events"][0]),
         "live_valid": valid(live), "second_dump_valid": valid(second), "event_count": len(t.events),
         "tick": t.tick, "backend_calls": backend.calls}
    assert a["head"] == a["id"] == head and a["event_count"] == 1 and a["tick"] == a["backend_calls"] == 0
    assert a["export_memory"] == "changed" and not a["export_valid"] and a["current_world"] == "committed"
    expected = "committed" if candidate else "changed"
    assert a["live_memory"] == a["second_dump"] == expected and a["live_valid"] == a["second_dump_valid"] == candidate
    rows.append({"case": "N3", **a})

    t, backend = timeline(module)
    edit(t, "committed")
    first = t.head
    edit(t, "new")
    second = t.head
    records = t.dump()["events"]
    a = {"first": first, "second": second, "first_parent": records[0]["parent"], "second_parent": records[1]["parent"],
         "first_memory": memory(records[0]), "second_memory": memory(records[1]),
         "first_valid": valid(records[0]), "second_valid": valid(records[1]), "event_count": len(t.events),
         "current_world": t.world.objects[0].agent.memory[0], "tick": t.tick, "backend_calls": backend.calls}
    assert a["first"] != a["second"] and a["first_parent"] == t.root and a["second_parent"] == a["first"]
    assert a["first_valid"] and a["second_valid"] and a["first_memory"] == "committed" and a["second_memory"] == a["current_world"] == "new"
    assert a["event_count"] == 2 and a["backend_calls"] == a["tick"] == 0
    rows.append({"case": "P1", **a})

    e, inp, ident = new_event(module)
    modify(e.patch)
    a = event_record(e)
    assert a["id"] == ident and a["live_intensity"] == 99 and not a["live_valid"]
    rows.append({"case": "R1", **a})
    return rows


def main():
    path = Path(sys.argv[1]).resolve()
    patched = load_candidate(path)
    old, new = run(original, False), run(patched, True)
    for i in (0, 4, 5):
        assert old[i] == new[i], (old[i], new[i])
    result = {"protocol": "EA-I2-01", "source_sha256": EXPECTED_SOURCE,
              "candidate_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
              "python": platform.python_version(), "numpy": numpy.__version__, "pydantic": pydantic.__version__,
              "baseline": old, "candidate": new, "arm_cases": len(old)+len(new),
              "all_expected": True, "physics_calls": sum(row.get("backend_calls", 0) for row in old+new)}
    print(json.dumps(result, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False))


if __name__ == "__main__":
    main()

"""Frozen offline public Timeline history reachability fixture; no physical solver."""
import copy
import json
import sys

from genesis_lite.config import Settings
from genesis_lite.world.contracts import Light, World
from genesis_lite.world.timeline import Timeline


class CopyOnly:
    backend_id = "history-test-copy"
    options = {}

    def step(self, world, _time):
        return world.model_copy(deep=True)


SETTINGS = Settings(checkpoint_interval=50, max_ticks=200, object_budget=1)
FAILURES = []


def emit(case, label, **fields):
    print(json.dumps({"case": case, "label": label, **fields},
                     sort_keys=True, allow_nan=False), flush=True)


def expect(case, label, actual, expected):
    ok = actual == expected
    emit(case, label, actual=actual, expected=expected, ok=ok)
    if not ok:
        FAILURES.append((case, label))


def world_data(world):
    return world.model_dump(mode="json")


def export(case, label, t):
    data = t.dump()
    emit(case, label, exported=data)
    return data


def pairs(data):
    return {k: [v, data["branch_ticks"][k]] for k, v in data["branches"].items()}


def fresh():
    t = Timeline(World(lights=[Light(id="fixture", intensity=1)]),
                 CopyOnly(), SETTINGS)
    t.bookmark("root")
    t.seek(5)
    set_light(t, 2, "first")
    head = t.head
    at5 = world_data(t.world)
    t.seek(15)
    t.bookmark("future")
    return t, head, at5, world_data(t.world)


def set_light(t, value, cause):
    changed = t.world.model_copy(deep=True)
    changed.lights[0].intensity = value
    t.edit(changed, cause)


def auto_name(head):
    return "history-" + head[:12]


def edit_at2(t):
    t.seek(2)
    set_light(t, 3, "historical")


def preserved(case, label, before, after):
    old = pairs(before)
    current = pairs(after)
    expect(case, label + "-manual-pairs",
           {k: current.get(k) for k in old}, old)


def restore(case, label, data, name, cut, expected_world):
    # Same name/cut sequence as API restore; independent loaded copy keeps
    # observations from changing the fixture's cursor or later edits.
    t = Timeline.load(copy.deepcopy(data), CopyOnly(), SETTINGS)
    w = t.checkout(name, cut)
    expect(case, label, world_data(w), expected_world)


def newly_accessible(case, label, before, after, head, cut, expected_world,
                     reuse=False):
    old, current = pairs(before), pairs(after)
    expected_pair = [head, cut]
    eligible = [k for k, p in sorted(current.items())
                if p == expected_pair and (reuse or k not in old)]
    emit(case, label + "-pairs", before_pairs=old, after_pairs=current,
         expected_pair=expected_pair, eligible_names=eligible,
         prior_exact_names=[k for k, p in sorted(old.items())
                            if p == expected_pair])
    expect(case, label + "-count", len(eligible), 1)
    for name in eligible:
        restore(case, label + "-restore-" + name, after, name, cut, expected_world)
    return eligible


def c0():
    case = "C0"
    t, head, at5, at15 = fresh()
    before = export(case, "before", t)
    edit_at2(t)
    after = export(case, "after", t)
    preserved(case, "original", before, after)
    expect(case, "legacy-unoccupied-auto-name",
           pairs(after).get(auto_name(head)), [head, 5])
    newly_accessible(case, "saved-old-future", before, after, head, 5, at5)
    restore(case, "manual-future-15", after, "future", 15, at15)


def c1():
    case = "C1"
    t, head, at5, at15 = fresh()
    t.checkout("root", 0)
    manual_world = world_data(t.world)
    name = auto_name(head)
    t.bookmark(name)  # ordinary manual operation on a different head
    t.checkout("future", 15)
    before = export(case, "before", t)
    expect(case, "preclaim-different-head", pairs(before)[name], [before["root"], 0])
    edit_at2(t)
    after = export(case, "after", t)
    preserved(case, "existing", before, after)
    restore(case, "preclaim-restore", after, name, 0, manual_world)
    newly_accessible(case, "new-auto-only", before, after, head, 5, at5)
    restore(case, "manual-future-15", after, "future", 15, at15)


def c2():
    case = "C2"
    t, head, at5, at15 = fresh()
    name = auto_name(head)
    t.bookmark(name)  # same head, different time, tick15
    before = export(case, "different-cut-before", t)
    expect(case, "preclaim-same-head-different-cut", pairs(before)[name], [head, 15])
    edit_at2(t)
    after = export(case, "different-cut-after", t)
    preserved(case, "different-cut", before, after)
    restore(case, "preclaim-15", after, name, 15, at15)
    newly_accessible(case, "distinct-exact-pair", before, after, head, 5, at5)

    # Independent scenario: preexisting exact pair may be reused, not duplicated.
    t, head, at5, _ = fresh()
    t.seek(5)
    t.bookmark(auto_name(head))
    t.checkout("future", 15)
    before = export(case, "exact-before", t)
    edit_at2(t)
    after = export(case, "exact-after", t)
    expect(case, "reuse-exact-map", pairs(after), pairs(before))
    newly_accessible(case, "reuse", before, after, head, 5, at5, reuse=True)


def occupy_names(t, head, return_name, return_tick):
    # Fixed ordinary preclaims. A numerical suffix candidate must skip -1,-2.
    # Full-head name also occupied; no claim that an alternative candidate
    # algorithm encounters these unless its exact policy names them.
    t.checkout("root", 0)
    base = auto_name(head)
    for name in (base, base + "-1", base + "-2", "history-" + head):
        t.bookmark(name)
    t.checkout(return_name, return_tick)


def c3():
    case = "C3"
    t, head, at5, at15 = fresh()
    occupy_names(t, head, "future", 15)
    before1 = export(case, "first-before", t)
    edit_at2(t)
    after1 = export(case, "first-after", t)
    preserved(case, "first", before1, after1)
    names1 = newly_accessible(case, "first-auto", before1, after1, head, 5, at5)
    # Second identical historical edit from the original named future.
    # Must reuse exact pair instead of growing an arbitrary new alias.
    t.checkout("future", 15)
    edit_at2(t)
    repeated = export(case, "repeat-after", t)
    expect(case, "repeat-map-identical", pairs(repeated), pairs(after1))
    t.seek(7)
    set_light(t, 4, "second-future")
    head2 = t.head
    at7 = world_data(t.world)
    t.seek(12)
    t.bookmark("second-future")
    at12 = world_data(t.world)
    occupy_names(t, head2, "second-future", 12)
    before2 = export(case, "second-before", t)
    t.seek(3)
    set_light(t, 5, "second-historical")
    after2 = export(case, "second-after", t)
    preserved(case, "second", before2, after2)
    names2 = newly_accessible(case, "second-auto", before2, after2, head2, 7, at7)
    for name in names1:
        restore(case, "first-still-accessible-" + name, after2, name, 5, at5)
    expect(case, "both-auto-pairs-accessible", [len(names1), len(names2)], [1, 1])
    restore(case, "first-manual-15", after2, "future", 15, at15)
    restore(case, "second-manual-12", after2, "second-future", 12, at12)


def rejected_unchanged(case, label, t, action, error_type):
    before = export(case, label + "-before", t)
    try:
        action()
        got = "none"
    except Exception as exc:
        got = type(exc).__name__
    expect(case, label + "-rejected", got, error_type.__name__)
    after = export(case, label + "-after", t)
    expect(case, label + "-unchanged", after, before)


def c4():
    case = "C4"
    t, head, at5, at15 = fresh()
    t.checkout("root", 0)
    t.bookmark(auto_name(head))
    t.checkout("future", 15)
    before = export(case, "before", t)
    edit_at2(t)
    data = export(case, "after", t)
    loaded = Timeline.load(copy.deepcopy(data), CopyOnly(), SETTINGS)
    roundtrip = export(case, "roundtrip", loaded)
    expect(case, "version", roundtrip["version"], 8)
    expect(case, "roundtrip-export", roundtrip, data)
    expect(case, "roundtrip-pairs", pairs(roundtrip), pairs(data))
    expect(case, "cursor-canonical-world", world_data(loaded.world), world_data(t.world))
    preserved(case, "existing", before, data)
    # Check only mappings actually present; C1/C2 independently test absence.
    for name, pair in sorted(pairs(data).items()):
        h, cut = pair
        original = Timeline.load(copy.deepcopy(data), CopyOnly(), SETTINGS)
        expected = world_data(original.checkout(name, cut))
        restore(case, "clone-restore-" + name, roundtrip, name, cut, expected)
    restore(case, "manual-future-canonical", roundtrip, "future", 15, at15)
    for name, pair in sorted(pairs(data).items()):
        if pair == [head, 5]:
            restore(case, "auto-future-canonical-" + name, roundtrip, name, 5, at5)
    rejected_unchanged(case, "duplicate-bookmark", loaded,
                       lambda: loaded.bookmark("root"), ValueError)
    rejected_unchanged(case, "empty-bookmark", loaded,
                       lambda: loaded.bookmark(""), ValueError)
    rejected_unchanged(case, "invalid-checkout", loaded,
                       lambda: loaded.checkout("no-such-bookmark", 0), KeyError)
    rejected_unchanged(case, "negative-cut", loaded,
                       lambda: loaded.checkout("root", -1), ValueError)
    loaded.checkout("future", 15)
    loaded.seek(2)
    changed = loaded.world.model_copy(deep=True)
    changed.dt = .025
    rejected_unchanged(case, "historical-dt-change", loaded,
                       lambda: loaded.edit(changed, "invalid-dt"), ValueError)


def c5():
    case = "C5"
    t, head, _, at15 = fresh()
    edit_at2(t)
    data = export(case, "after", t)
    name = auto_name(head)
    expect(case, "explicit-tick-not-high-water",
           pairs(data).get(name), [head, 5])
    restore(case, "explicit-checkout-15", data, name, 15, at15)
    raw = t.dump()
    # Only mutate detached public export and public Event.patch copies.
    raw["events"][0]["patch"]["globals"]["lights"][0]["intensity"] = 99
    event = t.path(head)[0]
    patch = event.patch
    patch["globals"]["lights"][0]["intensity"] = 98
    expect(case, "event-and-export-immutable", t.dump(), data)
    restore(case, "old-canonical-after-mutation", t.dump(), name, 15, at15)


def main():
    for case in (c0, c1, c2, c3, c4, c5):
        try:
            case()
        except Exception as exc:
            label = case.__name__.upper()
            FAILURES.append((label, "exception"))
            emit(label, "exception", actual=type(exc).__name__, message=str(exc), ok=False)
    emit("ALL", "summary", failures=FAILURES, ok=not FAILURES)
    return int(bool(FAILURES))


if __name__ == "__main__":
    sys.exit(main())

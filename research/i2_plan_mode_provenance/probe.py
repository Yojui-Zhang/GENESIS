"""LC01: characterize operation-mode provenance, not lifecycle or a fix."""
import hashlib
import json
import os
from pathlib import Path
import sys

PRE = "fa50aa163e2a7014efe99d6ef1cabc47a5474153"
BASE = "fcbde6610abfccebcaf9d721c39286f4e956f990"
ROOT = Path(__file__).resolve().parents[2]
VENV = Path("/home/6T_HDD/GENESIS_Model/.venv")
BASE_SITE = Path("/home/es912/miniconda3/lib/python3.12/site-packages")
VENV_SITE = VENV / "lib/python3.12/site-packages"
USER_SITE = Path("/home/es912/.local/lib/python3.12/site-packages")
SOURCES = {
    "genesis_lite/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "genesis_lite/runtime.py": "57dc347f2c86046dd10a44086924225201ea858f0aa01ae4021487f019a24433",
    "genesis_lite/planning.py": "890996660f8815f5689e5a3ca6137573484b1ec8f11953ed41989f15c2b12086",
    "genesis_lite/config.py": "0c28e2947e880c99661a31df406f8863f25397341cd8944175ac74974034771b",
    "genesis_lite/schema.py": "23e850ab99cd4086de3e0a8a25105f7fbdbfc7a88b11d35007be90f2fdb0b361",
    "genesis_lite/materials.py": "5ae8d8695f5f1eae91de117641497f92056336c3fd02f4792d2cfd877a486240",
    "genesis_lite/emotion.py": "f2374f4e8496248307d5d1c9f046b2d8e0ea96406847f440f471fbce62ca5047",
    "genesis_lite/memory.py": "ab005f4adc36f862f492049cfbfd560c0a7dada11c5777ca1197e8e392b0be70",
    "genesis_lite/io.py": "a1c38e8a9f27ec3753d24e5bafcce8128265f41979ddfa8acd1a9f1b3c049a87",
    "genesis_lite/world/__init__.py": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "genesis_lite/world/contracts.py": "bdb992a201e57173e9d9027c1a3f1cfecc9f522f02812a0430a9f4063002c8b3",
    "genesis_lite/world/autonomy.py": "276231fab5e23c3b98411ff6e1bd1b03d83014d5097761ad7098d6d399d39c79",
    "genesis_lite/world/registry.py": "3a5146d2ea87a5d40eaba06e2177fb3af7f0140e16e6e5e15383f31cc",
    "genesis_lite/world/geometry.py": "4a4ec3ebda2fddf18027df90da6e8eddb82c1163145892fa5605ba46d218c8e2",
    "genesis_lite/world/articulated.py": "e569e8346cd6112d02fd89783e02e0ace79873418e5c37a10993631e1f015bfa",
    "genesis_lite/world/physics.py": "98ef9cb3caeba7357c4e4bb2fb3e18c751a5eb9561e4739986e0df83a8ed089b",
    "genesis_lite/world/timeline.py": "a2a4b3bc6a832fde56f18e306413a28665724661523ba1658c099781d9985570",
    "genesis_lite/world/render.py": "de9bfdfbc254ace3c2abd1436d530d391f644d0ce2cca471de15a0f4f9e43054",
    "genesis_lite/world/mesh.py": "66ff19e92a40477816d6b603447d22e3204ce41bbb19266d381941c64084aa83",
    "genesis_lite/world/sdf.py": "4cec85ccfa07716bd1bee6fe1adcbd51709e43e48aedeb1f3cfa53bd1cd735eb",
    "genesis_lite/world/appearance.py": "54da41ffc16d3efb41248bd8ce72040b5a30cd6690e4c3923df0fff1404f4062",
    "genesis_lite/world/shading.py": "ba250b8cbf1f00613ce4294d6707e5297e2d64a6639cdfff12790a0682f2301d",
    "genesis_lite/world/tonemap.py": "5b9d03066c3bdb8332412e6feca5ed326f8c8fc4bed9a380d8222082071cc497",
    "genesis_lite/world/motion.py": "005f563ff9828fc7f787056d25e6ecaff49e80931cacfa50c08103e6350c3de6",
}
NOOP = dict(upsert={}, remove=[], order=None, definitions={},
            delete_definitions=[], globals={}, regions=[])


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=False, allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def source_hashes():
    return {name: hashlib.sha256((ROOT/name).read_bytes()).hexdigest() for name in SOURCES}


def imports():
    # All actual project import origins must match the pinned source set.
    found = []
    for name, module in sys.modules.items():
        if name == "genesis_lite" or name.startswith("genesis_lite."):
            found.append(Path(module.__file__).resolve().relative_to(ROOT).as_posix())
    return sorted(found)


def dependencies(report):
    assert sys.version_info[:3] == (3, 12, 2) and Path(sys.prefix).resolve() == VENV.resolve()
    assert os.environ.get("CUDA_VISIBLE_DEVICES") == ""
    assert USER_SITE.is_dir()
    sys.path.insert(0, str(ROOT))
    # A deliberate single existing package path; not addsitedir and no .pth execution.
    sys.path.append(str(USER_SITE))
    import numpy
    import pydantic
    import pydantic_core
    import PIL
    import psutil
    import torch
    expected = (
        (numpy, "2.1.3", BASE_SITE, "numpy"),
        (pydantic, "2.14.4", VENV_SITE, "pydantic"),
        (pydantic_core, "2.50.5", VENV_SITE, "pydantic_core"),
        (PIL, "11.1.0", BASE_SITE, "PIL"),
        (psutil, "7.0.0", USER_SITE, "psutil"),
        (torch, "2.7.1+cu126", USER_SITE, "torch"),
    )
    origins = {str(BASE_SITE): "base", str(VENV_SITE): "project_venv", str(USER_SITE): "explicit_user_site"}
    for module, version, site, name in expected:
        actual = Path(module.__file__).resolve()
        wanted = (site/name/"__init__.py").resolve()
        report["dependencies"][name] = dict(version=str(module.__version__),
                                            expected_version=version,
                                            origin=origins[str(site)],
                                            matches_origin=actual == wanted)
        assert str(module.__version__) == version and actual == wanted
    # CPU thread configuration only. No GPU queries, model, solver or renderer calls.
    torch.set_num_threads(1)
    report["python"] = sys.version.split()[0]
    report["cpu_torch_threads"] = torch.get_num_threads()
    assert report["cpu_torch_threads"] == 1


class NoStep:
    backend_id = "lc01-no-step-v1"
    options = {}

    def __init__(self, counters):
        self.counters = counters

    def step(self, *_args, **_kwargs):
        self.counters["backend_step_calls"] += 1
        raise AssertionError("LC01 forbids any physics step")


class NoRender:
    def __init__(self, counters):
        self.counters = counters

    def render(self, *_args, **_kwargs):
        self.counters["renderer_calls"] += 1
        raise AssertionError("LC01 forbids any render")


def world_data(world):
    return world.model_dump(mode="json")


def event_hash(event):
    return digest({key: event[key] for key in ("parent", "tick", "patch", "cause")})


def commit(rt, plan, arm, counts):
    counts["plan_attempts"] += 1
    returned = rt.apply_plan(plan)
    counts["plan_completed"] += 1
    t = rt.timeline
    actual = t.events[t.head].data()
    returned_data = world_data(returned)
    committed_data = world_data(t.world)
    arm["commits"].append(dict(
        command=plan.model_dump(mode="json"), last_plan=rt.last_plan.model_dump(mode="json"),
        event=actual, independently_recomputed_event_id=event_hash(actual),
        returned_world_digest=digest(returned_data), committed_world_digest=digest(committed_data),
        returned_equals_committed=returned_data == committed_data,
        object_ids=[o["id"] for o in committed_data["objects"]], tick=t.tick))


def fixture(name, Runtime, Timeline, Plan, Group, Settings, builtin, assets, report):
    counts = report["denominators"]
    arm = dict(name=name, commits=[], stage="initializing")
    report["arms"].append(arm)
    settings = Settings(memory={"device": "cpu"}, object_budget=2,
                        checkpoint_interval=5, max_ticks=1, region_size=10.)
    rt = Runtime(assets, settings, builtin(), physics=NoStep(counts), renderer=NoRender(counts))
    counts["runtimes"] += 1
    arm["root"] = rt.timeline.root
    arm["stage"] = "commits"

    def seed():
        return Plan(mode="replace", groups=[Group(kind="box", count=1, dynamic=False)])

    commit(rt, seed(), arm, counts)
    if name in ("A", "C"):
        commit(rt, Plan(mode="append", groups=[]), arm, counts)
    elif name == "B":
        commit(rt, seed(), arm, counts)
    elif name == "D":
        commit(rt, Plan(mode="replace", groups=[]), arm, counts)
        commit(rt, seed(), arm, counts)
    else:
        raise AssertionError("unexpected arm")

    t = rt.timeline
    world = world_data(t.world)
    dump = t.dump()
    path = [e.data() for e in t.path(t.head)]
    arm.update(stage="load", head=t.head, tick=t.tick, final_world=world,
               final_world_digest=digest(world), dump=dump, dump_digest=digest(dump),
               path=path, last_plan_mode=rt.last_plan.mode)
    counts["path_event_occurrences"] += len(path)
    counts["load_attempts"] += 1
    loaded = Timeline.load(json.loads(canonical(dump)), NoStep(counts), settings)
    counts["loads_completed"] += 1
    after = loaded.dump()
    loaded_path = [e.data() for e in loaded.path(loaded.head)]
    arm.update(stage="complete", loaded=dict(
        head=loaded.head, tick=loaded.tick, world_digest=digest(world_data(loaded.world)),
        dump_digest=digest(after), path=loaded_path, world_equals=world_data(loaded.world) == world,
        dump_equals=after == dump, path_equals=loaded_path == path,
        head_tick_equals=(loaded.head, loaded.tick) == (t.head, t.tick)))


def assess(report):
    a, b, c, d = report["arms"]
    arms = report["arms"]
    seeds = [x["commits"][0] for x in arms]
    final_events = [x["path"][-1] for x in (a, b, c)]
    removed, recreated = d["path"][1:]
    count = report["denominators"]
    return dict(
        exact_denominator=count == dict(runtimes=4, plan_attempts=9, plan_completed=9,
                                        path_event_occurrences=9, load_attempts=4, loads_completed=4,
                                        backend_step_calls=0, renderer_calls=0),
        common_seed=all(x["root"] == a["root"] and x["tick"] == 0 for x in arms)
                    and all(s["event"] == seeds[0]["event"] and s["object_ids"] == ["g0-0"] for s in seeds),
        final_world_equal=all(x["final_world"] == a["final_world"] and x["commits"][-1]["object_ids"] == ["g0-0"]
                              and x["final_world_digest"] == seeds[0]["committed_world_digest"] for x in arms),
        actual_modes=(a["last_plan_mode"], b["last_plan_mode"], c["last_plan_mode"], d["last_plan_mode"])
                     == ("append", "replace", "append", "replace"),
        same_mode_reproducible=a["dump"] == c["dump"] and a["commits"] == c["commits"],
        mode_alias=all(e == final_events[0] and e["parent"] == seeds[0]["event"]["id"]
                       and e["tick"] == 0 and e["cause"] == "plan" and e["patch"] == NOOP
                       for e in final_events) and a["dump"] == b["dump"],
        explicit_remove_recreate=d["commits"][1]["object_ids"] == []
                                 and removed["patch"]["remove"] == ["g0-0"]
                                 and not removed["patch"]["upsert"]
                                 and recreated["patch"]["remove"] == []
                                 and set(recreated["patch"]["upsert"]) == {"g0-0"}
                                 and recreated["parent"] == removed["id"]
                                 and removed["parent"] == seeds[0]["event"]["id"]
                                 and d["head"] != a["head"] and d["dump"] != a["dump"],
        independent_hash_all=all(e["id"] == event_hash(e) for x in arms for e in x["path"]),
        all_returns_equal=all(q["returned_equals_committed"] and q["tick"] == 0
                              and q["event"]["id"] == q["independently_recomputed_event_id"]
                              for x in arms for q in x["commits"]),
        reload_exact=all(all(x["loaded"][k] for k in
                             ("world_equals", "dump_equals", "path_equals", "head_tick_equals"))
                         for x in arms))


def run(folder):
    report = dict(prereg=PRE, base=BASE, stage="environment", passed=False, arms=[],
                  dependencies={}, denominators=dict(runtimes=0, plan_attempts=0, plan_completed=0,
                  path_event_occurrences=0, load_attempts=0, loads_completed=0,
                  backend_step_calls=0, renderer_calls=0))
    try:
        report["source_hashes_before"] = source_hashes()
        assert report["source_hashes_before"] == SOURCES
        dependencies(report)  # Any missing/mismatched dependency stops; no install.
        from genesis_lite.runtime import Runtime
        from genesis_lite.world.timeline import Timeline
        from genesis_lite.planning import Plan, Group
        from genesis_lite.config import Settings
        from genesis_lite.world.registry import builtin
        report["imported_sources_before"] = imports()
        assert report["imported_sources_before"] == sorted(SOURCES)
        report["stage"] = "fixtures"
        assets = folder / "assets"
        assets.mkdir(mode=0o700)
        for name in ("A", "B", "C", "D"):
            fixture(name, Runtime, Timeline, Plan, Group, Settings, builtin, assets, report)
        report["imported_sources_after"] = imports()
        report["source_hashes_after"] = source_hashes()
        report["gates"] = assess(report)
        report["gates"]["exact_sources"] = (report["imported_sources_after"] == sorted(SOURCES)
                                           and report["source_hashes_after"] == SOURCES)
        report["gates"]["no_assets_created"] = not any(assets.iterdir())
        report.update(stage="complete", passed=all(report["gates"].values()))
    except Exception as exc:
        # Fixed synthetic problem, preserve completed/attempted denominators and stage.
        report.update(error_type=type(exc).__name__, error_message=str(exc)[:512])
    data = canonical(report) + b"\n"
    assert len(data) <= 512*1024
    with (folder/"result.json").open("xb") as stream:
        stream.write(data)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(run(Path(sys.argv[1])))

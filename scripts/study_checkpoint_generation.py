"""Frozen WP-D/R5b: offline two-role recovery. Only self-created fixtures are loaded."""
import argparse
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import time
from unittest import mock

import numpy as np
import torch

from genesis_lite import checkpoint_generation as gen
from genesis_lite.gre.layers.forms import load_codec
from genesis_lite.io import digest, publish, save_checkpoint
from scripts.study_checkpoint_shards import compare, exact_files

PROTOCOL = "c39ab2ebea7816d03c3135e0248e353769ad7052f7cbb86562d187a40ce0b73e"
SEEDS, UNIT, CAP = (53, 71, 89), 65536, 128 << 20
NAMES = ("last.pt", "best.pt")
SINGLE, PAIR, TRAIN = "genesis_lite.checkpoint_shards", "genesis_lite.checkpoint_generation", "scripts.train_forms"
SOURCES = ("docs/R5B_PROTOCOL.md", "genesis_lite/checkpoint_generation.py", "genesis_lite/checkpoint_shards.py",
           "genesis_lite/io.py", "scripts/study_checkpoint_generation.py", "scripts/study_checkpoint_shards.py",
           "scripts/train_forms.py", "genesis_lite/gre/layers/forms.py", "genesis_lite/gre/layers/global_forms.py",
           "genesis_lite/gre/layers/subsets.py", "genesis_lite/gre/layers/structure_flow.py",
           "genesis_lite/gre/layers/region_modulation.py", "genesis_lite/gre/model.py", "genesis_lite/gre/data.py",
           "configs/household_prompts.json", "tests/test_checkpoint_generation.py")


def need(condition, why):
    if not condition:
        raise ValueError(why)


def tensor_hash(x):
    return hashlib.sha256(x.detach().cpu().contiguous().numpy().tobytes()).hexdigest()


def external_identity(stopped):
    """Reference encoder over BOTH originals, independent of the generation packer/its metadata."""
    entries = []
    for name in ("last.pt", "best.pt"):
        src = stopped/name
        entries.append({"name": name, "size": src.stat().st_size, "sha256": digest(src)})
    identity = {"format":"genesis-training-generation-v1", "members":entries}
    wire = json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("ascii") + b"\n"
    return identity, hashlib.sha256(wire).hexdigest()


def fixture(out):
    out.mkdir()
    t = np.linspace(-1, 1, 32, dtype=np.float32)
    x, y, z = np.meshgrid(t, t, t, indexing="ij")
    rows = []
    for i, obj in enumerate(("bar stool", "step stool", "folding chair")):
        ident = f"njc-household-{7721+i:05d}"
        leaf = out/ident; leaf.mkdir()
        v = np.maximum.reduce((np.abs(x+.08*i)-(.42-.035*i), np.abs(y-.05*i)-(.22+.065*i),
                               np.abs(z+.03*i)-(.31+.015*i)))
        np.save(leaf/"field.npy", v.astype("float32"), allow_pickle=False)
        note = f"R5b synthetic stationary archive fixture {i}; not external geometry"
        src = dict(id=ident, split="train" if i < 2 else "val", object=obj, caption=note,
                   origin="GENESIS synthetic R5b fixture", sha256=hashlib.sha256(note.encode()).hexdigest())
        rows.append(dict(source=src, hashes={"field.npy":digest(leaf/"field.npy")}))
    publish(out/"manifest.json", {"format":"household-tsdf-v1", "side":32, "axis":"x,-z,y", "records":rows,
                                 "purpose":"offline recovery only; synthetic boxes in legacy loader schema"})
    return digest(out/"manifest.json")


def byte_count(root):
    return sum(p.stat().st_size for p in root.rglob("*") if p.is_file() and not p.is_symlink())


class Session:
    def __init__(self, out, secs=240):
        self.root = out
        self.start = time.monotonic()
        self.deadline = self.start + secs
        self.logs = out/"logs"; self.logs.mkdir()
        self.calls = []
        self.env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", CUDA_VISIBLE_DEVICES="", OMP_NUM_THREADS="1",
                        MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1", HF_HUB_OFFLINE="1",
                        USE_TF="0")
        self.env.pop("PYTHONPATH", None)

    def call(self, module, *args, ok=True):
        elapsed = time.monotonic()
        need(elapsed < self.deadline and byte_count(self.root) < CAP, "time or artifact budget exhausted")
        result = subprocess.run([sys.executable, "-B", "-m", module, *map(str, args)], env=self.env,
                                capture_output=True, text=True, timeout=self.deadline-elapsed)
        name = f"{len(self.calls)+1:03d}-{module.split('.')[-1]}.txt"
        (self.logs/name).write_text(result.stdout + ("\n[stderr]\n"+result.stderr if result.stderr else ""))
        self.calls.append(dict(module=module, status=result.returncode, log=name, seconds=time.monotonic()-elapsed))
        need((result.returncode == 0) == ok, f"unexpected exit {result.returncode} from {module} ({name})")
        return result.stdout if ok else result.stderr.strip()


def training(s, dataset, folder, seed, *args):
    stdout = s.call(TRAIN, dataset, folder, "--device", "cpu", "--width", 16, "--batch", 2,
                    "--epochs", 2, "--seed", seed, *args)
    return [json.loads(line) for line in stdout.splitlines() if line.startswith("{")]


def capture(folder, seed, data_hash, x):
    # Called only on files from our completed training child and its verified byte copies.
    last = torch.load(folder/"last.pt", map_location="cpu", weights_only=True)
    best = torch.load(folder/"best.pt", map_location="cpu", weights_only=True)
    c = last["config"]
    need(best["config"] == c and c["data"] == data_hash and c["format"] == best["format"] == "metric-field-codec-v1"
         and (c["width"], c["batch"], c["seed"], c["epochs"], c["device"]) == (16, 2, seed, 2, "cpu"),
         "role config, model or data mismatch")
    need(1 <= best["epoch"] <= last["epoch"] == last["steps"] == 2 and math.isfinite(best["score"])
         and best["score"] == last["best"], "inconsistent best selection or final cursor")
    model = load_codec(folder/"best.pt")
    with torch.inference_mode(): y = model(x).detach().clone()
    need(torch.isfinite(y).all().item(), "nonfinite prediction")
    params = dict(model.named_parameters())
    states = model.state_dict()
    need(params and all(torch.equal(states[k], best["state"][k]) for k in params), "loader changed parameters")
    meta = dict(best_epoch=best["epoch"], last_epoch=last["epoch"], steps=last["steps"], score=best["score"],
                best_equals_last_weights=compare(best["state"], last["net"])[0],
                parameter_tensors=len(params), parameter_count=sum(v.numel() for v in params.values()),
                output_shape=list(y.shape), output_sha256=tensor_hash(y))
    return states, y, meta


def checked_arms(s, folder, source, dataset, data_hash, seed, x):
    start = time.monotonic()
    arms = folder/"arms"; arms.mkdir()
    identity, h = external_identity(source)
    # This authoritative receipt is written before either pack is constructed, outside both packages.
    publish(arms/"trusted-receipt.json", {"generation":h, "identity":identity})
    native, output, observed = capture(source, seed, data_hash, x)
    direct, only, paired, package = (arms/n for n in ("direct", "only-last", "paired", "pair-pack"))
    direct.mkdir()
    for name in NAMES: shutil.copyfile(source/name, direct/name)
    single = arms/"single-pack"; only.mkdir()
    last_sha = identity["members"][0]["sha256"]
    need(s.call(SINGLE, "pack", source/"last.pt", single, "--shard-bytes", UNIT).strip() == last_sha, "single pack")
    need(s.call(SINGLE, "restore", single, only/"last.pt", "--expected-sha256", last_sha).strip() == last_sha,
         "single restore")
    need(exact_files(only/"last.pt", source/"last.pt"), "last-only bytes")
    epochs = training(s, dataset, only, seed, "--resume")
    need(not epochs and set(q.name for q in only.iterdir()) == {"last.pt"} and digest(only/"last.pt") == last_sha,
         "horizon unexpectedly updated state or materialized selected weights")
    try: load_codec(only/"best.pt")
    except FileNotFoundError as exc:
        need(Path(exc.filename) == only/"best.pt", "unexpected missing loader dependency")
    else: raise ValueError("real loader unexpectedly accepted a missing best.pt")
    need(s.call(PAIR, "pack", source, package, "--expected-generation", h, "--shard-bytes", UNIT).strip() == h,
         "pair packaging")
    need(s.call(PAIR, "restore", package, paired, "--expected-generation", h).strip() == h, "pair restoration")
    results = {}
    for name, restored in (("direct", direct), ("paired", paired)):
        equal = {n:exact_files(source/n, restored/n) for n in NAMES}
        state, prediction, view = capture(restored, seed, data_hash, x)
        params_ok, param_difference = compare(native, state)
        output_ok, output_difference = compare(output, prediction)
        need(all(equal.values()) and params_ok and output_ok and view == observed, "real loader or role mismatch")
        need((identity, h) == external_identity(restored), "role-generation audit")
        results[name] = dict(bytes_exact=equal, parameters_exact=params_ok, max_parameter_difference=param_difference,
                             output_exact=output_ok, max_output_difference=output_difference, **view)
    need(external_identity(source) == (identity,h), "source generation changed")
    return dict(seed=seed, external_anchor=h, identity=identity, source=observed, arms=results,
                only_last=dict(bytes_exact=True, horizon_updates=0, best_missing=True, real_loader="FileNotFoundError"),
                passed=True, seconds=time.monotonic()-start)


def early_control(s, folder, dataset, data_hash, seed):
    stopped, modified = folder/"stopped-epoch1", folder/"input-intervention"
    step1 = training(s, dataset, stopped, seed, "--stop-after", 1)
    need([v["epoch"] for v in step1] == [1], "control initial stop")
    before_receipt = external_identity(stopped)
    shutil.copytree(stopped, modified)
    a = torch.load(stopped/"last.pt", map_location="cpu", weights_only=True)
    controlled = copy.deepcopy(a)
    rates = [g["lr"] for g in controlled["opt"]["param_groups"]]
    need(rates and all(v > 0 for v in rates), "initial optimizer rates")
    for group in controlled["opt"]["param_groups"]: group["lr"] = 0.
    save_checkpoint(controlled, modified/"last.pt")
    loaded = torch.load(modified/"last.pt", map_location="cpu", weights_only=True)
    restored_rates = [v["lr"] for v in loaded["opt"]["param_groups"]]
    for group, rate in zip(loaded["opt"]["param_groups"], rates): group["lr"] = rate
    need(all(v == 0. for v in restored_rates) and compare(a, loaded)[0]
         and exact_files(stopped/"best.pt", modified/"best.pt"), "intervention changed more than next rate")
    input_sha = digest(modified/"last.pt")
    step2 = training(s, dataset, modified, seed, "--resume")
    need([v["epoch"] for v in step2] == [2] and step1[0]["val"] == step2[0]["val"], "expected equal validation")
    after = torch.load(modified/"last.pt", map_location="cpu", weights_only=True)
    best = torch.load(modified/"best.pt", map_location="cpu", weights_only=True)
    need(a["config"]["data"] == data_hash and a["epoch"] == a["steps"] == best["epoch"] == 1
         and after["epoch"] == after["steps"] == 2 and best["score"] == after["best"] == step1[0]["val"]
         and compare(a["net"],after["net"])[0] and not torch.equal(a["cpu_rng"], after["cpu_rng"])
         and exact_files(stopped/"best.pt", modified/"best.pt") and external_identity(stopped) == before_receipt,
         "controlled optimizer step/cursor or preserved historic selection mismatch")
    return modified, dict(nature="controlled zero next learning rate; not natural learning evidence",
                          before_source_anchor=before_receipt[1], intervention_last_sha256=input_sha,
                          original_rates=rates, supplied_rates=restored_rates, validation=[step1[0]["val"],step2[0]["val"]],
                          steps=[a["steps"],after["steps"]], original_unchanged=True, best_bytes_unchanged=True,
                          identical_model_weights=True, cpu_rng_advanced=True)


def tree_receipt(root):
    """Record presence as well as content. Called only on owned, finite check fixtures."""
    return {str(p.relative_to(root)):("directory" if p.is_dir() else digest(p)) for p in sorted(root.rglob("*"))}


def fault_matrix(s, root, primary, foreign, archive, foreign_archive, expected):
    root.mkdir()
    protected = (primary, foreign, archive, foreign_archive)
    fingerprints = [tree_receipt(p) for p in protected]
    tests = []
    def saved(name, start, details):
        need(all(tree_receipt(p) == x for p,x in zip(protected, fingerprints)), "valid input or old archive changed")
        tests.append(dict(case=name, **details, seconds=time.monotonic()-start, prior_unchanged=True, passed=True))
    for action, origin in (("pack",primary),("restore",archive)):
        for fault in ("missing_last", "missing_best", "corrupt", "other_valid_generation", "wrong_anchor",
                      "existing_empty", "existing_nonempty", "existing_link", "between_members", "before_publish"):
            start = time.monotonic()
            name = action+"-"+fault
            case = root/name; case.mkdir()
            dest = case/"result"; source = origin; used = expected
            notes = {}
            if fault in ("missing_last", "missing_best", "corrupt", "other_valid_generation"):
                source = case/"isolated-bad-input"; shutil.copytree(origin, source)
                member = source/("last.pt" if fault == "missing_last" else "best.pt")
                if fault.startswith("missing_"):
                    if action == "pack": member.unlink()
                    else: shutil.rmtree(member)
                elif fault == "corrupt":
                    path = member if action == "pack" else member/"part-00000.bin"
                    with path.open("r+b") as f:
                        first = f.read(1); f.seek(0); f.write(bytes((first[0]^1,)))
                elif action == "pack":
                    need(digest(member) != digest(foreign/"best.pt"), "foreign control not different")
                    shutil.copyfile(foreign/"best.pt", member)
                else:
                    shutil.rmtree(member); shutil.copytree(foreign_archive/"best.pt", member)
            elif fault == "wrong_anchor":
                used = external_identity(foreign)[1]
                need(used != expected, "foreign anchor not different")
            elif fault.startswith("existing_"):
                if fault == "existing_link": dest.symlink_to(primary, target_is_directory=True)
                else:
                    dest.mkdir()
                    if fault == "existing_nonempty": (dest/"preserve").write_bytes(b"existing")
            if fault in ("between_members", "before_publish"):
                seen = []
                def refuse(*_args, **_kwargs):
                    need(not os.path.lexists(dest), "half generation visible during controlled fault")
                    seen.append("interrupted"); raise OSError("R5b controlled prepublication exception")
                if fault == "before_publish":
                    patch = mock.patch.object(gen, "_publish", side_effect=refuse)
                else:
                    original = getattr(gen.shards, action)
                    def counted(*args, **kwargs):
                        if seen: return refuse()
                        answer = original(*args, **kwargs)
                        need(not os.path.lexists(dest), "first member visible")
                        seen.append("one_completed"); return answer
                    patch = mock.patch.object(gen.shards, action, side_effect=counted)
                with patch:
                    try:
                        if action == "pack": gen.pack(source, dest, used, UNIT)
                        else: gen.restore(source, dest, used)
                    except OSError as e:
                        need(str(e) == "R5b controlled prepublication exception", "unexpected cause of injected failure")
                    else: raise ValueError("generation unexpectedly published")
                need(seen == (["one_completed", "interrupted"] if fault == "between_members" else ["interrupted"]),
                     "injection missed requested boundary")
                notes["error"] = "controlled OSError"; notes["boundary"] = list(seen)
            else:
                args = [PAIR, action, source, dest, "--expected-generation", used]
                if action == "pack": args.extend(["--shard-bytes", UNIT])
                error = s.call(*args, ok=False)
                need("checkpoint generation rejected:" in error, "CLI rejection did not come from generation validator")
                notes["error"] = "CLI rejected"; notes["log"] = s.calls[-1]["log"]
            if fault == "existing_empty": need(dest.is_dir() and not list(dest.iterdir()), "empty old target changed")
            elif fault == "existing_nonempty": need(tree_receipt(dest) == {"preserve":hashlib.sha256(b"existing").hexdigest()}, "old contents overwritten")
            elif fault == "existing_link": need(dest.is_symlink() and dest.resolve() == primary.resolve(), "old link changed")
            else: need(not os.path.lexists(dest), "partial output visible after rejection")
            notes["final"] = "original_unchanged" if fault.startswith("existing_") else "absent"
            saved(name, start, notes)
    return tests


def run(out):
    need(digest(Path("docs/R5B_PROTOCOL.md")) == PROTOCOL, "R5b preregistration changed")
    versions = {name:digest(Path(name)) for name in SOURCES}
    out = out.resolve(); out.mkdir(mode=0o700)
    s = Session(out)
    os.sched_setaffinity(0, sorted(os.sched_getaffinity(0))[:2])
    torch.set_num_threads(1); torch.set_num_interop_threads(1)
    rows, control, cases, issues = [], None, [], []
    dataset = out/"synthetic"; data_hash = None; probe_sha = None
    try:
        data_hash = fixture(dataset)
        x = torch.linspace(-.24, .24, 32**3, dtype=torch.float32).reshape(1,1,32,32,32)
        probe_sha = tensor_hash(x)
        for seed in SEEDS:
            folder = out/f"natural-{seed}"; folder.mkdir()
            source = folder/"stopped-final"
            metrics = training(s, dataset, source, seed)
            need([v["epoch"] for v in metrics] == [1,2], "natural two epochs missing")
            row = checked_arms(s, folder, source, dataset, data_hash, seed, x)
            row["val_by_epoch"] = [v["val"] for v in metrics]
            min_index = min(range(len(metrics)), key=lambda k:metrics[k]["val"])
            need(row["source"]["best_epoch"] == metrics[min_index]["epoch"]
                 and row["source"]["score"] == metrics[min_index]["val"], "validation history disagrees with selection")
            rows.append(row)
        folder = out/"controlled-earlier-best"; folder.mkdir()
        source, intervention = early_control(s, folder, dataset, data_hash, SEEDS[0])
        control = checked_arms(s,folder,source,dataset,data_hash,SEEDS[0],x)
        control["intervention"] = intervention
        need(control["source"]["best_epoch"] == 1 < control["source"]["last_epoch"], "earlier best not demonstrated")
        a, b = [out/f"natural-{seed}" for seed in SEEDS[:2]]
        cases = fault_matrix(s, out/"faults", a/"stopped-final", b/"stopped-final", a/"arms"/"pair-pack",
                             b/"arms"/"pair-pack", rows[0]["external_anchor"])
    except Exception as error:
        # Keep all completed generations and raw per-process logs. Never re-run official seeds.
        issues.append({"type":type(error).__name__, "error":str(error)})
    parent_rss = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    child_rss = resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    source_ok = versions == {name:digest(Path(name)) for name in SOURCES}
    content_bytes = byte_count(out)
    secs = time.monotonic()-s.start
    checks = dict(protocol=digest(Path("docs/R5B_PROTOCOL.md")) == PROTOCOL, source_fingerprints=source_ok,
                  time=secs <= 240, memory=parent_rss+child_rss <= 4*1024**2, disk=content_bytes < CAP,
                  affinity=len(os.sched_getaffinity(0)) <= 2)
    r = dict(protocol_sha256=PROTOCOL, sources=versions, data_sha256=data_hash, test_input_sha256=probe_sha,
             versions={"python":sys.version.split()[0],"torch":str(torch.__version__),"numpy":str(np.__version__)},
             settings=dict(seeds=list(SEEDS), shard_bytes=UNIT, cpu_affinity_count=len(os.sched_getaffinity(0)),
                           child_threads=1, independent_datasets=1, epochs=2, train_items=2, val_items=1),
             natural=rows, natural_earlier_best_count=sum(v["source"]["best_epoch"]<v["source"]["last_epoch"] for v in rows),
             artificial_control=control, fault_checks=cases, checks=checks, issues=issues, calls=s.calls,
             costs=dict(wall_seconds=secs,max_rss_parent_kib=parent_rss,max_rss_child_kib=child_rss,
                        sum_of_peaks_upper_bound_kib=parent_rss+child_rss, bytes_before_report=content_bytes),
             scope="Single host, stopped writer, paired bytes and CPU codec consumer only; no SIGKILL, power loss, concurrent acquisition, raw provenance attestation, device migration or quality claim.")
    r["passed"] = len(rows) == 3 and control is not None and len(cases) == 20 and all(checks.values()) and not issues
    report_size = len((json.dumps(r,sort_keys=True,indent=2)+"\n").encode())
    if content_bytes+report_size > CAP: r["checks"]["disk"] = r["passed"] = False
    publish(out/"report.json",r)
    print(json.dumps({"passed":r["passed"], "natural":len(rows), "fault_checks":len(cases), "issues":issues,
                      "seconds":secs, "sum_of_peak_rss_kib":parent_rss+child_rss, "bytes":byte_count(out)}),flush=True)
    return r["passed"]


if __name__ == "__main__":
    cli=argparse.ArgumentParser(description=__doc__); cli.add_argument("out",type=Path)
    raise SystemExit(0 if run(cli.parse_args().out) else 1)

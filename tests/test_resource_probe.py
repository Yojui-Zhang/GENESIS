"""R5c controls: deterministic synthetic inputs, no actual host sampling."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from genesis_lite import resource_probe as p

M = 1024 ** 2
FILES = ("cpu.max", "memory.max", "memory.current")
ROOT, PARENT, LEAF = ("cg",), ("cg", "group"), ("cg", "group", "leaf")


class Fake:
    linux = True

    def __init__(self):
        self.ncpu = 8
        self.inputs = {"membership": "0::/group/leaf\n",
                       "mounts": "2 1 0:8 / /cg rw - cgroup2 cgroup rw\n",
                       "mem": "MemTotal: 99999999 kB\nMemAvailable: 2097152 kB\n"}
        self.files = {}
        self.seen = []
        self.level(ROOT, "max 100000", "max", 0)
        self.level(PARENT, "75000 100000", 1024*M, 960*M)
        self.level(LEAF, "150000 100000", 512*M, 128*M)

    def level(self, path, cpu, maximum, current):
        for name, val in zip(FILES, (cpu, maximum, current)):
            self.files[path, name] = str(val) + "\n"

    @staticmethod
    def get(value):
        if isinstance(value, Exception):
            raise value
        return value

    def affinity(self):
        return self.get(self.ncpu)

    def proc(self, name):
        assert name in self.inputs
        self.seen.append(name)
        return self.get(self.inputs[name])

    def control(self, path, name):
        assert name in FILES
        self.seen.append((path, name))
        return self.get(self.files.get((path, name), FileNotFoundError("private-tag")))


def result(f=None):
    return p._snapshot(f or Fake())


def pair(r):
    return r["cpu"]["visible_capacity_num"], r["cpu"]["visible_capacity_den"]


def schema(r):
    assert set(r) == {"schema", "scope", "cpu", "ram"}
    assert r["schema"] == "r5c.resource_probe.v1"
    assert r["scope"] == "visible_only"
    assert set(r["cpu"]) == {"status", "reason", "affinity_count",
                            "visible_capacity_num", "visible_capacity_den"}
    assert set(r["ram"]) == {"status", "reason", "proc_available_bytes",
                            "visible_headroom_bytes", "advisory_bytes"}
    reasons = {"unavailable", "unmapped", "malformed", "read_denied", "read_error",
               "read_limit", "unsafe_path", "unsupported_os", "v2_unavailable",
               "ambiguous_mapping", "hybrid_unverified", "finite_visible_limit",
               "no_finite_visible_limit"}
    for fields in (r["cpu"], r["ram"]):
        assert fields["status"] in {"observed", "partial", "unknown"}
        assert fields["reason"] in reasons
        for k, v in fields.items():
            if k not in {"reason", "status"}:
                assert v is None or type(v) is int and v >= 0
    n, d = pair(r)
    assert (n is None and d is None) or n > 0 and d > 0
    if r["ram"]["status"] != "observed":
        assert r["ram"]["advisory_bytes"] is None


def test_nested_case_and_fixed_root_counterexample():
    f = Fake()
    r = result(f)
    schema(r)
    assert r["cpu"] == dict(status="observed", reason="finite_visible_limit",
                            affinity_count=8, visible_capacity_num=3, visible_capacity_den=4)
    assert r["ram"] == dict(status="observed", reason="finite_visible_limit",
                            proc_available_bytes=2048*M, visible_headroom_bytes=64*M,
                            advisory_bytes=64*M)
    # Looking only at the root would see 'max' for both; parent and leaf cannot
    # add their headrooms nor substitute the leaf's current for the parent's.
    assert f.files[ROOT, "memory.max"].strip() == "max"
    assert {v for v in f.seen if isinstance(v, tuple)} == set(f.files)


def test_affinity_and_proc_can_be_tighter_than_cgroup():
    f = Fake()
    f.ncpu = 1
    f.files[PARENT, "cpu.max"] = "170000 100000"
    f.inputs["mem"] = "MemAvailable:\t1024 kB\n"
    r = result(f)
    assert pair(r) == (1, 1)
    assert r["ram"]["visible_headroom_bytes"] == 64 * M
    assert r["ram"]["advisory_bytes"] == M


def test_all_visible_max_not_a_global_unlimited_claim():
    f = Fake()
    for level in (ROOT, PARENT, LEAF):
        f.level(level, "max 100000", "max", 0)
    r = result(f)
    schema(r)
    assert pair(r) == (8, 1)
    assert r["cpu"]["reason"] == r["ram"]["reason"] == "no_finite_visible_limit"
    assert r["ram"]["visible_headroom_bytes"] is None
    assert r["ram"]["advisory_bytes"] == 2048 * M


@pytest.mark.parametrize("cap,now", [(100, 101), (17, 17), (0, 0)])
def test_zero_observed_not_unknown(cap, now):
    f = Fake()
    f.level(LEAF, "25 100", cap, now)
    r = result(f)
    assert r["ram"]["status"] == "observed"
    assert r["ram"]["advisory_bytes"] == r["ram"]["visible_headroom_bytes"] == 0
    assert pair(r) == (1, 4)


def test_submount_root_and_mountinfo_escapes():
    f = Fake()
    # mountinfo escapes; membership is the kernel's path, not mountinfo syntax.
    # Exercise all four defined escapes, without depending on a real mount.
    f.inputs["membership"] = "0::/team alpha/leaf\n"
    f.inputs["mounts"] = r"12 1 0:8 /team\040alpha /deep\011with\012line\134slash rw shared:42 - cgroup2 cgroup rw" + "\n"
    base = ("deep\twith\nline\\slash",)
    f.files = {}
    f.level(base, "100000 100000", 1000, 990)
    f.level(base + ("leaf",), "max 100000", 76, 10)
    r = result(f)
    schema(r)
    assert pair(r) == (1, 1) and r["ram"]["advisory_bytes"] == 10
    assert {v for v in f.seen if isinstance(v, tuple)} == set(f.files)
    assert "alpha" not in json.dumps(r) and "slash" not in json.dumps(r)


@pytest.mark.parametrize("membership,mounts,reason", [
    ("6:cpu,memory:/somewhere\n", None, "v2_unavailable"),
    ("0::/a\n0::/a\n", None, "ambiguous_mapping"),
    ("0::/group/../private-tag\n", None, "unsafe_path"),
    ("0:://group\n", None, "unsafe_path"), ("0::relative\n", None, "unsafe_path"),
    ("bad\n", None, "malformed"),
    ("0::/group10\n", "7 1 0:8 /group1 /cg rw - cgroup2 cgroup rw\n", "unmapped"),
    (None, "7 1 0:8 / /cg rw - tmpfs tmpfs rw\n", "unmapped"),
    (None, r"7 1 0:8 / /cg\123bad rw - cgroup2 cgroup rw" + "\n", "malformed"),
    (None, "bad-mountinfo\n", "malformed"),
    (None, "2 1 0:8 / /cg rw - cgroup2 x rw\n3 1 0:8 /group /cg2 rw - cgroup2 y rw\n", "ambiguous_mapping"),
    (None, PermissionError("private-tag"), "read_denied"),
])
def test_unusable_topology_never_guesses_and_keeps_proc_data(membership, mounts, reason):
    f = Fake()
    if membership is not None:
        f.inputs["membership"] = membership
    if mounts is not None:
        f.inputs["mounts"] = mounts
    r = result(f)
    schema(r)
    assert not any(isinstance(v, tuple) for v in f.seen)
    assert r["cpu"]["status"] == r["ram"]["status"] == "partial"
    assert r["cpu"]["reason"] == r["ram"]["reason"] == reason
    assert pair(r) == (8, 1) and r["ram"]["proc_available_bytes"] == 2048*M
    assert r["ram"]["visible_headroom_bytes"] is r["ram"]["advisory_bytes"] is None
    assert "private-tag" not in json.dumps(r)


@pytest.mark.parametrize("name,value,reason", [
    ("cpu.max", PermissionError("private-tag"), "read_denied"),
    ("cpu.max", FileNotFoundError("private-tag"), "unavailable"),
    ("cpu.max", "max 0", "malformed"), ("cpu.max", "max", "malformed"),
    ("cpu.max", "0 100000", "malformed"), ("cpu.max", "0.8 1", "malformed"),
    ("memory.max", "-1", "malformed"), ("memory.max", "", "malformed"),
    ("memory.current", FileNotFoundError("private-tag"), "unavailable"),
    ("memory.current", "max", "malformed"), ("memory.current", "4 4", "malformed"),
])
def test_missing_or_malformed_single_dimension_does_not_mask_other(name, value, reason):
    f = Fake()
    f.files[PARENT, name] = value
    r = result(f)
    schema(r)
    if name == "cpu.max":
        assert r["cpu"]["status"] == "partial" and r["cpu"]["reason"] == reason
        assert pair(r) == (3, 2)  # bound from leaf alone, explicitly incomplete
        assert r["ram"]["status"] == "observed" and r["ram"]["advisory_bytes"] == 64*M
    else:
        assert r["ram"]["status"] == "partial" and r["ram"]["reason"] == reason
        assert r["ram"]["visible_headroom_bytes"] == 384*M  # not an allocation
        assert r["ram"]["advisory_bytes"] is None
        assert r["cpu"]["status"] == "observed" and pair(r) == (3, 4)


@pytest.mark.parametrize("m", ["MemFree: 7 kB", "MemAvailable: -1 kB",
                               "MemAvailable: 7 MB", "MemAvailable: 1 kB\nMemAvailable: 2 kB",
                               FileNotFoundError("private-tag")])
def test_missing_or_invalid_memavailable(m):
    f = Fake()
    f.inputs["mem"] = m
    r = result(f)
    schema(r)
    assert r["ram"]["status"] == "partial" and r["ram"]["visible_headroom_bytes"] == 64*M
    assert r["ram"]["advisory_bytes"] is r["ram"]["proc_available_bytes"] is None
    assert r["cpu"]["status"] == "observed"


@pytest.mark.parametrize("legacy,dim,ok", [("cpu,cpuacct", "cpu", "ram"),
                                          ("memory", "ram", "cpu")])
def test_unmeasured_hybrid_controller_does_not_hide_v2_other(legacy, dim, ok):
    f = Fake()
    f.inputs["membership"] += f"7:{legacy}:/private-tag\n"
    r = result(f)
    schema(r)
    assert r[dim]["status"] == "partial" and r[dim]["reason"] == "hybrid_unverified"
    assert r[ok]["status"] == "observed"


def test_mount_shadows_only_cpu_control_and_is_never_read():
    f = Fake()
    f.inputs["mounts"] += "63 2 3:4 /private-tag /cg/group/cpu.max rw - tmpfs tmpfs rw\n"
    r = result(f)
    schema(r)
    assert r["cpu"]["reason"] == "ambiguous_mapping" and pair(r) == (3, 2)
    assert r["ram"]["status"] == "observed"
    assert (PARENT, "cpu.max") not in f.seen


def test_unavailable_affinity_zero_memavailable_and_no_limits_known():
    f = Fake()
    f.ncpu = PermissionError("private-tag")
    f.inputs["mem"] = "MemAvailable: 0 kB"
    r = result(f)
    assert r["cpu"]["status"] == "partial" and pair(r) == (3, 4)
    assert r["ram"]["status"] == "observed" and r["ram"]["advisory_bytes"] == 0
    f.inputs["membership"] = f.inputs["mem"] = FileNotFoundError("private-tag")
    r = result(f)
    schema(r)
    assert r["cpu"]["status"] == r["ram"]["status"] == "unknown"


def test_unsupported_os_never_opens_files():
    f = Fake()
    f.linux = False
    r = result(f)
    schema(r)
    assert f.seen == [] and pair(r) == (None, None)
    assert r["cpu"]["reason"] == r["ram"]["reason"] == "unsupported_os"


def test_production_control_reader_uses_only_synthetic_files_and_no_symlink(tmp_path):
    x = p._System()
    if not x.linux:
        pytest.skip("Linux directory-fd control reader")
    parts = tuple(tmp_path.parts[1:])
    (tmp_path / "cpu.max").write_text("1 4\n")
    assert x.control(parts, "cpu.max") == "1 4\n"
    (tmp_path / "memory.max").symlink_to("cpu.max")
    assert p._value(x.control, parts, "memory.max")[1] in {"read_error", "unavailable"}
    (tmp_path / "dir-link").symlink_to(tmp_path, target_is_directory=True)
    assert p._value(x.control, parts+("dir-link",), "cpu.max")[1] in {"read_error", "unavailable"}
    (tmp_path / "memory.current").write_text("7" * 257)
    assert p._value(x.control, parts, "memory.current") == (None, "read_limit")


def test_cli_shape_and_reject_args_without_sampling(capsys):
    f = Fake()
    assert p.main([], f) == 0
    stdout = capsys.readouterr().out
    assert len(stdout.splitlines()) == 1 and len(stdout.encode()) <= 16384
    schema(json.loads(stdout))
    # Exercise real -m argument handling: this path must not construct a reader.
    run = subprocess.run([sys.executable, "-B", "-m", "genesis_lite.resource_probe",
                          "/private-tag"], cwd=Path(__file__).resolve().parents[1],
                         capture_output=True, text=True, timeout=10)
    assert run.returncode == 2 and not run.stdout and "private-tag" not in run.stderr

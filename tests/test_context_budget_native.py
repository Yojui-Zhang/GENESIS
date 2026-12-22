"""R5f engineering-only input frames. No study world, held-out data or sample counts."""
import ctypes
import hashlib
import json
import os
import shutil
import struct
import subprocess
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
ORT = ROOT / "workspace" / "onnxruntime-linux-x64-1.20.1"


def single_thread_env():
    return {
        **os.environ, "GENESIS_ORT_THREADS": "1", "OMP_NUM_THREADS": "1",
        "OPENBLAS_NUM_THREADS": "1", "MKL_NUM_THREADS": "1", "CUDA_VISIBLE_DEVICES": "",
    }


@pytest.fixture(scope="session")
def helper(tmp_path_factory):
    if not (ORT / "include" / "onnxruntime_cxx_api.h").is_file() or not (
        ORT / "lib" / "libonnxruntime.so"
    ).is_file():
        pytest.skip("private ORT 1.20.1 headers/library unavailable; no native verification")
    compiler = shutil.which("g++")
    if not compiler:
        pytest.skip("configured GNU C++ compiler unavailable; no native verification")
    out = tmp_path_factory.mktemp("r5f-native-bin") / "budget-helper"
    lib = ORT / "lib"
    subprocess.run(
        [compiler, "-std=c++17", "-O2", "-Wall", "-Wextra", f"-I{ORT / 'include'}",
         str(ROOT / "tests" / "world_context_budget.cpp"), f"-L{lib}", f"-Wl,-rpath,{lib}",
         "-lonnxruntime", "-lcrypto", "-o", str(out)],
        check=True, capture_output=True, timeout=45, env=single_thread_env(),
    )
    return out


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_owned(folder, name, data):
    path = folder / name
    with path.open("xb") as f:
        f.write(data)
    path.chmod(0o600)
    return path


@pytest.fixture
def frames(tmp_path):
    # A deliberately tiny canonical input and a different optional binary cache.
    # Neither is a Runtime journal, and the byte gate is not asked to parse it.
    body = '{"fixture":"工程列","counter":7}'.encode("utf-8")
    causal = struct.pack("<Q", len(body)) + body + hashlib.sha256(body).digest()
    optional = bytes(range(29)) + b"synthetic-cache"
    return write_owned(tmp_path, "causal.raw", causal), write_owned(tmp_path, "extra.raw", optional), causal, optional


def invoke(helper, paths, cap=None, *, threads="1"):
    env = single_thread_env()
    env.pop("GENESIS_SHARED_BYTES", None)
    env.pop("GENESIS_ORT_THREADS", None)
    if cap is not None:
        env["GENESIS_SHARED_BYTES"] = str(cap)
    if threads is not None:
        env["GENESIS_ORT_THREADS"] = threads
    return subprocess.run([str(helper), *map(str, paths)], capture_output=True, timeout=12, env=env)


def receipt(helper, paths, cap):
    p = invoke(helper, paths, cap)
    assert p.returncode == 0, p.stderr.decode(errors="replace")
    return json.loads(p.stdout)


# Observe independent Linux per-file OPEN/ACCESS notifications. fstatat and
# opening parent directories must not trigger payload reads. Only our own
# temporary fixture is watched; no observations of other tasks or processes.
class AccessWatch:
    ACCESS, OPEN = 0x01, 0x20

    def __init__(self, paths):
        libc = ctypes.CDLL(None, use_errno=True)
        libc.inotify_init1.argtypes = [ctypes.c_int]
        libc.inotify_init1.restype = ctypes.c_int
        libc.inotify_add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
        libc.inotify_add_watch.restype = ctypes.c_int
        self.fd = libc.inotify_init1(os.O_CLOEXEC | os.O_NONBLOCK)
        assert self.fd >= 0, "cannot open local fixture access observer"
        self.wds = []
        for path in paths:
            wd = libc.inotify_add_watch(self.fd, os.fsencode(path), self.ACCESS | self.OPEN)
            if wd < 0:
                os.close(self.fd)
                raise AssertionError("cannot watch the engineering fixture")
            self.wds.append(wd)

    def observed(self):
        values = {wd: 0 for wd in self.wds}
        while True:
            try:
                chunk = os.read(self.fd, 65536)
            except BlockingIOError:
                break
            offset = 0
            while offset < len(chunk):
                wd, mask, _cookie, name_len = struct.unpack_from("=iIII", chunk, offset)
                assert wd in values, "unexpected watch loss/overflow"
                values[wd] |= mask
                offset += 16 + name_len
            assert offset == len(chunk)
        return tuple(values[wd] & (self.ACCESS | self.OPEN) for wd in self.wds)

    def close(self):
        os.close(self.fd)


@pytest.mark.parametrize("boundary,decision,grant_c,grant_o", [
    ("below-c", "reject_c", False, False), ("exact-c", "c_only", True, False),
    ("short-o", "c_only", True, False), ("exact-full", "full", True, True),
    ("surplus", "full", True, True),
])
def test_real_gate_and_independently_observed_opens(helper, frames, boundary, decision, grant_c, grant_o):
    ci, oi, c, o = frames
    sizes = {"below-c": len(c) - 1, "exact-c": len(c), "short-o": len(c) + len(o) - 1,
             "exact-full": len(c) + len(o), "surplus": len(c) + len(o) + 13}
    observed = AccessWatch([ci, oi])
    try:
        row = receipt(helper, [ci, oi], sizes[boundary])
        mask = observed.ACCESS | observed.OPEN
        assert observed.observed() == (mask if grant_c else 0, mask if grant_o else 0)
    finally:
        observed.close()
    cb, ob = len(c) if grant_c else 0, len(o) if grant_o else 0
    assert row == {
        "schema": 1, "decision": decision, "cap": sizes[boundary], "threads": 1,
        "c_bytes": len(c), "o_bytes": len(o), "c_reserved": grant_c,
        "o_attempted": grant_c, "o_reserved": grant_o, "c_opened": grant_c, "o_opened": grant_o,
        "c_read_bytes": cb, "o_read_bytes": ob, "c_sha256": sha(c) if grant_c else None,
        "o_sha256": sha(o) if grant_o else None, "c_after_sha256": sha(c) if grant_c else None,
        "retained_before": 0, "retained_after_c": cb, "retained_after_o": cb + ob,
        "retained_after_o_scope": cb, "retained_after_c_scope": 0, "c_buffer_bytes": cb,
        "o_buffer_bytes": ob, "peak_buffer_payload_bytes": cb + ob, "sizeof_byte": 1,
    }
    for key in ("c_reserved", "o_attempted", "o_reserved", "c_opened", "o_opened"):
        assert type(row[key]) is bool  # bool is numerically equal to 0/1 in Python


@pytest.mark.parametrize("c,o,cap,verdict", [
    (b"", b"", 0, "full"), (b"", b"x", 0, "c_only"),
    (b"x", b"", 0, "reject_c"), (b"x", b"", 1, "full"),
])
def test_empty_granted_bytes_not_a_denied_read(helper, tmp_path, c, o, cap, verdict):
    ci, oi = write_owned(tmp_path, "c", c), write_owned(tmp_path, "o", o)
    row = receipt(helper, [ci, oi], cap)
    assert row["decision"] == verdict
    assert row["c_sha256"] == (sha(c) if row["c_reserved"] else None)
    assert row["o_sha256"] == (sha(o) if row["o_reserved"] else None)
    assert row["c_after_sha256"] == row["c_sha256"]
    assert row["retained_after_c_scope"] == 0


@pytest.mark.parametrize("bad", [
    "same_path", "hardlink", "symlink_c", "symlink_o", "symlink_parent",
    "directory", "missing", "fifo", "parent_traversal",
])
def test_duplicate_or_nonplain_role_refused_even_before_budget_request(helper, frames, tmp_path, bad):
    ci, oi, _, _ = frames
    if bad == "same_path":
        oi = ci
    elif bad == "hardlink":
        link = tmp_path / "same-inode"
        os.link(ci, link)
        oi = link
    elif bad in ("symlink_c", "symlink_o"):
        link = tmp_path / "link"
        link.symlink_to(ci if bad == "symlink_c" else oi)
        if bad == "symlink_c":
            ci = link
        else:
            oi = link
    elif bad == "symlink_parent":
        link = tmp_path / "alias-directory"
        link.symlink_to(tmp_path, target_is_directory=True)
        oi = link / oi.name
    elif bad == "directory":
        oi = tmp_path
    elif bad == "missing":
        oi = tmp_path / "missing"
    elif bad == "fifo":
        oi = tmp_path / "not-a-regular-file"
        os.mkfifo(oi, 0o600)
    else:
        (tmp_path / "inner").mkdir()
        oi = tmp_path / "inner" / ".." / oi.name
    proc = invoke(helper, [ci, oi], 0)
    assert proc.returncode == 2 and proc.stdout == b""


@pytest.mark.parametrize("cap,threads", [
    (None, "1"), ("", "1"), ("-1", "1"), ("3.5", "1"), ("1073741825", "1"),
    ("99", None), ("99", "2"),
])
def test_missing_or_invalid_environment_is_not_a_capacity_refusal(helper, frames, cap, threads):
    ci, oi, _, _ = frames
    p = invoke(helper, [ci, oi], cap, threads=threads)
    assert p.returncode == 2 and p.stdout == b""


def test_role_assignment_is_not_an_authentication_system(helper, tmp_path):
    # Equal content in genuinely distinct files is legal to the generic gate.
    # Identity, envelope checks and semantic replay belong to the study producer.
    a = write_owned(tmp_path, "first", bytes(range(133)))
    b = write_owned(tmp_path, "second", bytes(range(133)))
    r = receipt(helper, [a, b], 266)
    assert r["decision"] == "full" and r["c_sha256"] == r["o_sha256"]
    assert r["peak_buffer_payload_bytes"] == 266 and r["retained_after_o_scope"] == 133


def test_capacity_uses_real_file_size_not_payload_declared_length(helper, tmp_path):
    # Inconsistent synthetic prefix is just bytes to the gate. A full journal
    # consumer must still validate it independently after permission.
    c = struct.pack("<Q", 0) + bytes(range(64))
    ci = write_owned(tmp_path, "opaque", c)
    oi = write_owned(tmp_path, "cache", b"x")
    row = receipt(helper, [ci, oi], 40)
    assert row["decision"] == "reject_c" and row["c_bytes"] == len(c)
    assert row["c_read_bytes"] == 0 and row["c_sha256"] is None


def test_multichunk_reads_witness_last_byte_and_never_leak_content(helper, tmp_path):
    c = b"fixture-private-marker" + bytes(range(256)) * 4283
    o = c[::-1]
    ci, oi = write_owned(tmp_path, "multi-c", c), write_owned(tmp_path, "multi-o", o)
    proc = invoke(helper, [ci, oi], len(c) + len(o))
    assert proc.returncode == 0
    assert len(proc.stdout) < 2048 and b"fixture-private-marker" not in proc.stdout + proc.stderr
    r = json.loads(proc.stdout)
    assert r["c_read_bytes"] == len(c) and r["o_read_bytes"] == len(o)
    assert r["c_sha256"] == r["c_after_sha256"] == sha(c) and r["o_sha256"] == sha(o)
    assert r["retained_after_o"] == len(c) + len(o) and r["retained_after_c_scope"] == 0

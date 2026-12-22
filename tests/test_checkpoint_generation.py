"""Isolated, opaque-byte tests of the two-role generation publication contract."""
import hashlib
import json
import os
from pathlib import Path
import shutil

import pytest

from genesis_lite import checkpoint_generation as gen


def reference(folder):
    items = []
    for name in ("last.pt", "best.pt"):
        b = (folder/name).read_bytes()
        items.append({"name":name, "size":len(b), "sha256":hashlib.sha256(b).hexdigest()})
    b = (json.dumps({"format":"genesis-training-generation-v1", "members":items},
                    separators=(",", ":"), sort_keys=True) + "\n").encode("ascii")
    return hashlib.sha256(b).hexdigest()


def create(folder, marker):
    folder.mkdir()
    for k, role in enumerate(("last.pt", "best.pt")):
        (folder/role).write_bytes((role.encode() + bytes((marker,)))*(11+k))
    return reference(folder)


@pytest.fixture
def pairs(tmp_path):
    a, b = tmp_path/"a", tmp_path/"b"
    h = create(a, 5)
    create(b, 11)
    return a, b, h


def files(root):
    return {str(p.relative_to(root)):p.read_bytes() for p in root.rglob("*") if p.is_file()}


def test_both_roles_and_independent_external_anchor(pairs, tmp_path):
    a, _, h = pairs
    pack, dest = tmp_path/"pack", tmp_path/"run"
    assert gen.pack(a, pack, h, 23) == gen.restore(pack, dest, h) == h
    assert (pack/"generation.json").read_bytes().endswith(b"\n")
    assert hashlib.sha256((pack/"generation.json").read_bytes()).hexdigest() == h
    assert files(a) == files(dest) and reference(dest) == h
    assert len(list(dest.iterdir())) == 2


@pytest.mark.parametrize("action", ["pack", "restore"])
@pytest.mark.parametrize("role", ["last.pt", "best.pt"])
@pytest.mark.parametrize("fault", ["missing", "corrupt", "other_valid", "symlink"])
def test_member_rejects_entire_set(pairs, tmp_path, action, role, fault):
    a, b, h = pairs
    prior = tmp_path/"old"
    gen.pack(a, prior, h, 23)
    prior_bytes, good = files(prior), files(a)
    bad, dest = tmp_path/"bad", tmp_path/"new"
    if action == "pack":
        shutil.copytree(a, bad)
        member, foreign = bad/role, b/role
    else:
        shutil.copytree(prior, bad)
        if fault == "other_valid":
            pack_b = tmp_path/"foreign"
            gen.pack(b, pack_b, reference(b), 23)
            shutil.rmtree(bad/role)
            shutil.copytree(pack_b/role, bad/role)
        member, foreign = bad/role/"part-00000.bin", b/role
    if fault == "missing":
        member.unlink()
    elif fault == "corrupt":
        data = bytearray(member.read_bytes()); data[0] ^= 1
        member.write_bytes(data)
    elif fault == "other_valid" and action == "pack":
        shutil.copyfile(foreign, member)
    elif fault == "symlink":
        member.unlink(); member.symlink_to(foreign)
    with pytest.raises((ValueError, OSError)):
        gen.pack(bad, dest, h, 23) if action == "pack" else gen.restore(bad, dest, h)
    assert not os.path.lexists(dest) and files(prior) == prior_bytes and files(a) == good


@pytest.mark.parametrize("h", ["", "0"*64, "F"*64, None])
def test_no_self_asserted_or_malformed_anchor(pairs, tmp_path, h):
    a, _, valid = pairs
    pack = tmp_path/"pack"
    gen.pack(a, pack, valid, 23)
    for fn in (lambda p:gen.pack(a, p, h, 23), lambda p:gen.restore(pack, p, h)):
        with pytest.raises((ValueError, OSError)):
            fn(tmp_path/"refused")
        assert not os.path.lexists(tmp_path/"refused")


@pytest.mark.parametrize("action", ["pack", "restore"])
@pytest.mark.parametrize("when", ["after_first", "before_publish"])
def test_failure_never_reveals_partial_directory(pairs, tmp_path, monkeypatch, action, when):
    a, _, h = pairs
    prior, dest = tmp_path/"old", tmp_path/"new"
    gen.pack(a, prior, h, 23)
    old, source = files(prior), files(a)
    def reject(*_args, **_kwargs):
        assert not os.path.lexists(dest)
        raise OSError("controlled pre-publication failure")
    if when == "before_publish":
        monkeypatch.setattr(gen, "_publish", reject)
    else:
        fn = getattr(gen.shards, action)
        calls = []
        def hook(*args, **kwargs):
            if calls: reject()
            result = fn(*args, **kwargs)
            calls.append(True)
            assert not os.path.lexists(dest)
            return result
        monkeypatch.setattr(gen.shards, action, hook)
    with pytest.raises(OSError, match="controlled"):
        gen.pack(a, dest, h, 23) if action == "pack" else gen.restore(prior, dest, h)
    assert not os.path.lexists(dest) and files(prior) == old and files(a) == source


@pytest.mark.parametrize("kind", ["empty", "nonempty", "file", "dangling", "linkdir"])
@pytest.mark.parametrize("late", [False, True])
def test_existing_destination_never_replaced(pairs, tmp_path, monkeypatch, kind, late):
    a, _, h = pairs
    pack, dest = tmp_path/"pack", tmp_path/"new"
    gen.pack(a, pack, h, 23)
    def create_dest():
        if kind in ("empty", "nonempty"):
            dest.mkdir()
            if kind == "nonempty": (dest/"receipt").write_bytes(b"old")
        elif kind == "file": dest.write_bytes(b"old")
        else: dest.symlink_to(a if kind == "linkdir" else tmp_path/"not-there")
    if late:
        original = gen._publish
        def race(src, dst):
            create_dest()
            return original(src, dst)
        monkeypatch.setattr(gen, "_publish", race)
    else: create_dest()
    with pytest.raises(OSError): gen.restore(pack, dest, h)
    if kind == "empty": assert not list(dest.iterdir())
    elif kind == "nonempty": assert files(dest) == {"receipt":b"old"}
    elif kind == "file": assert dest.read_bytes() == b"old"
    else: assert dest.is_symlink()


def test_unavailable_atomic_primitive_has_no_fallback(pairs, tmp_path, monkeypatch):
    a, _, h = pairs
    monkeypatch.setattr(gen.ctypes, "CDLL", lambda *args, **kwargs:object())
    with pytest.raises(OSError): gen.pack(a, tmp_path/"new", h, 23)
    assert not (tmp_path/"new").exists()


@pytest.mark.parametrize("case", ["unknown_file", "extra_role", "unsorted_roles", "link", "budget", "wrong_len", "inside"])
def test_schema_and_bounds_refused(pairs, tmp_path, case):
    a, _, h = pairs
    pack, dest = tmp_path/"pack", tmp_path/"new"
    gen.pack(a, pack, h, 23)
    if case == "unknown_file": (pack/"extra").touch()
    elif case == "link":
        path=pack/"generation.json"; path.rename(tmp_path/"detached"); path.symlink_to(tmp_path/"detached")
    elif case in ("extra_role", "unsorted_roles", "wrong_len"):
        path = pack/"generation.json"; doc = json.loads(path.read_bytes())
        if case == "extra_role": doc["members"].append(dict(doc["members"][0], name="other.pt"))
        elif case == "unsorted_roles": doc["members"].reverse()
        else: doc["members"][0]["size"] += 1
        body = (json.dumps(doc, sort_keys=True, separators=(",", ":"))+"\n").encode()
        path.write_bytes(body); h=hashlib.sha256(body).hexdigest()
    elif case == "inside": dest = pack/"new"
    with pytest.raises((OSError, ValueError)):
        gen.restore(pack, dest, h, max_bytes=35 if case == "budget" else gen.shards.MAX_BYTES)
    assert not os.path.lexists(dest)

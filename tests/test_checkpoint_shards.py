"""WP-D/R5a: byte-preserving, bounded, fail-closed storage. No research seeds here."""
import hashlib
import json
from pathlib import Path

import pytest

from genesis_lite import checkpoint_shards as shards

DATA = bytes(range(251))*5


def sha(data):
    return hashlib.sha256(data).hexdigest()


@pytest.fixture
def fixture(tmp_path):
    src = tmp_path/"original.pt"
    src.write_bytes(DATA)
    folder = tmp_path/"generation"
    assert shards.pack(src, folder, 71, 4096) == sha(DATA)
    return src, folder, tmp_path/"restored.pt"


@pytest.mark.parametrize("unit", [19, 71, len(DATA), 4096])
def test_opaque_bytes_and_strict_manifest(tmp_path, unit):
    source, folder, dest = (tmp_path/n for n in ("source", "pack", "copy"))
    source.write_bytes(DATA)
    h = sha(DATA)
    assert shards.pack(source, folder, unit, 4096) == h
    m = json.loads((folder/"manifest.json").read_text())
    assert m["size"] == len(DATA) and m["sha256"] == h and m["shard_bytes"] == unit
    for i, entry in enumerate(m["parts"]):
        data = DATA[i*unit:(i+1)*unit]
        assert entry == {"name":f"part-{i:05d}.bin", "size":len(data), "sha256":sha(data)}
        assert (folder/entry["name"]).read_bytes() == data
    assert shards.restore(folder, dest, h, 4096) == h
    assert source.read_bytes() == dest.read_bytes() == DATA


def rewrite(manifest, fn):
    m = json.loads(manifest.read_text())
    fn(m)
    manifest.write_text(json.dumps(m))


@pytest.mark.parametrize("change", ["missing", "order", "duplicate", "name", "version", "damage",
                                     "size", "total", "forged", "over", "link", "extra", "two_keys"])
def test_invalid_package_fails_without_polluting_prior_artifact(fixture, change):
    src, folder, dest = fixture
    m = folder/"manifest.json"
    first = folder/"part-00000.bin"
    h, limit = sha(DATA), 4096
    if change == "missing":
        first.unlink()
    elif change == "order":
        rewrite(m, lambda v: v["parts"].reverse())
    elif change == "duplicate":
        rewrite(m, lambda v: v["parts"].__setitem__(1, v["parts"][0].copy()))
    elif change == "name":
        rewrite(m, lambda v: v["parts"][0].update(name="../original.pt"))
    elif change == "version":
        rewrite(m, lambda v: v.update(format="unrecognized-version"))
    elif change == "damage":
        first.write_bytes(b"!"*71)
    elif change == "size":
        rewrite(m, lambda v: v["parts"][0].update(size=True))
    elif change == "total":
        h = "0"*64
    elif change == "forged":
        # Even a matching per-part manifest cannot override the caller's whole-file digest.
        first.write_bytes(b"!"*71)
        rewrite(m, lambda v: v["parts"][0].update(sha256=sha(first.read_bytes())))
    elif change == "over":
        limit = len(DATA)-1
    elif change == "link":
        other = src.with_name("samebytes")
        other.write_bytes(first.read_bytes())
        first.unlink()
        first.symlink_to(other)
    elif change == "extra":
        (folder/"unexpected").touch()
    elif change == "two_keys":
        m.write_text('{"format":"unexpected",'+m.read_text().lstrip()[1:])
    before = set(dest.parent.iterdir())
    with pytest.raises((OSError, ValueError)):
        shards.restore(folder, dest, h, limit)
    assert not dest.exists() and src.read_bytes() == DATA and set(dest.parent.iterdir()) == before


def test_existing_generation_or_output_preserved(fixture):
    src, folder, dest = fixture
    snapshot = {p.name:p.read_bytes() for p in folder.iterdir()}
    with pytest.raises(FileExistsError):
        shards.pack(src, folder, 2, 4096)
    dest.write_bytes(b"older generation")
    with pytest.raises(FileExistsError):
        shards.restore(folder, dest, sha(DATA))
    assert dest.read_bytes() == b"older generation"
    assert snapshot == {p.name:p.read_bytes() for p in folder.iterdir()}
    with pytest.raises(ValueError):
        shards.restore(folder, folder/"extra", sha(DATA))


def test_failure_between_parts_and_manifest_and_incomplete_generation(fixture, monkeypatch):
    src, good, dest = fixture
    next_generation = src.parent/"next"
    def fail(folder, _):
        assert (folder/"part-00000.bin").exists() and not (folder/"manifest.json").exists()
        with pytest.raises((OSError, ValueError)):
            shards.restore(folder, dest, sha(DATA))
        raise OSError("interrupted before manifest publication")
    monkeypatch.setattr(shards, "_publish_manifest", fail)
    with pytest.raises(OSError, match="interrupted"):
        shards.pack(src, next_generation, 71)
    assert not (next_generation/"manifest.json").exists()
    assert not dest.exists() and src.read_bytes() == DATA
    shards.restore(good, dest, sha(DATA))
    assert dest.read_bytes() == DATA


def test_interrupted_restore_never_exposes_a_partial_destination(fixture, monkeypatch):
    src, folder, dest = fixture
    original = shards._transfer
    calls = []
    def fail(incoming, outgoing, size, whole):
        calls.append(size)
        if len(calls) == 2:
            assert not dest.exists()
            raise OSError("interrupted after a complete shard")
        return original(incoming, outgoing, size, whole)
    monkeypatch.setattr(shards, "_transfer", fail)
    with pytest.raises(OSError, match="interrupted"):
        shards.restore(folder, dest, sha(DATA))
    assert not dest.exists() and set(src.parent.iterdir()) == {src, folder}
    assert src.read_bytes() == DATA


def test_empty_overbudget_and_symlink_source_refused(tmp_path):
    src, dest = tmp_path/"s", tmp_path/"d"
    src.touch()
    with pytest.raises(ValueError): shards.pack(src, dest, 7)
    src.write_bytes(DATA)
    with pytest.raises(ValueError): shards.pack(src, dest, 7, 10)
    link = tmp_path/"alias"
    link.symlink_to(src)
    with pytest.raises(OSError): shards.pack(link, dest, 7)
    assert not dest.exists()

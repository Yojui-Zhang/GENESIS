import hashlib

import pytest

from scripts import fetch_flighthelmet as source


def test_source_refuses_existing_destination_and_corruption(tmp_path, monkeypatch):
    card = b"publicdomain/zero/1.0"
    monkeypatch.setattr(source, "CARD", hashlib.sha256(card).hexdigest())
    monkeypatch.setattr(source, "fetch", lambda url, limit: card if url.endswith("README.md") else b"bad")
    out = tmp_path/"attempt"
    with pytest.raises(ValueError, match="source mismatch"):
        source.acquire(out)
    assert not list(out.iterdir())
    (out/"original").write_bytes(b"old")
    with pytest.raises(FileExistsError):
        source.acquire(out)
    assert (out/"original").read_bytes() == b"old"

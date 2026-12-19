from pathlib import Path
import json
import sys

import numpy as np
import pytest
import trimesh

pytest.importorskip("pyarrow")
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from prepare_garments import canonical, split_index  # noqa: E402
from fetch_garments import batch_paths, pinned, verify  # noqa: E402


def test_seam_merge_keeps_winding_and_scale():
    ref = trimesh.creation.box(extents=[80, 120, 60]).apply_translation([10, 60, 20])
    soup = trimesh.Trimesh(ref.triangles.reshape(-1, 3), np.arange(len(ref.faces)*3).reshape(-1, 3),
                           process=False)
    v, f, seams = canonical(soup, .01)
    converted = trimesh.Trimesh(v, f, process=False)
    assert converted.is_volume and seams == 28
    np.testing.assert_allclose(converted.extents, [.8, .6, 1.2])
    np.testing.assert_allclose(converted.centroid, [.1, -.2, .6])
    with pytest.raises(ValueError):
        canonical(soup, 1.)


def test_split_overlap_rejected(tmp_path):
    key = "garments_5000_0/default_body/rand_ABCDEFGHI1"
    src = tmp_path/"index.json"
    src.write_text(json.dumps({"training": [key], "test": ["garments_5000_0/random_body/rand_ABCDEFGHI1"]}))
    assert split_index(src) == {"rand_ABCDEFGHI1": "train"}
    src.write_text(json.dumps({"training": [key], "test": [key]}))
    with pytest.raises(ValueError):
        split_index(src)


def test_pinned_batch_selects_its_own_archive_metadata_and_split(tmp_path, monkeypatch):
    import fetch_garments

    base = pinned(0)
    extra = pinned(1)
    assert base == json.loads(fetch_garments.LOCK.read_text())
    assert extra["revision"] == base["revision"] and extra["license"] == "cc-by-4.0"
    assert set(extra["files"])-set(base["files"]) == set(batch_paths(1))
    assert set(base["files"])-set(extra["files"]) == set(batch_paths(0))
    src = tmp_path/"split.json"
    src.write_text(json.dumps({"training": ["garments_5000_0/default_body/rand_ABCDEFGHI1"],
                               "validation": ["garments_5000_1/default_body/rand_ABCDEFGHI2"],
                               "test": ["garments_5000_1/random_body/rand_ABCDEFGHI3"]}))
    assert split_index(src, 1) == {"rand_ABCDEFGHI2": "val"}
    with pytest.raises(ValueError, match="unverified"):
        pinned(999)
    lock = tmp_path/"lock.json"
    lock.write_text(json.dumps(base))
    monkeypatch.setattr(fetch_garments, "LOCK", lock)
    with pytest.raises(ValueError, match="unverified"):
        pinned(1)


def test_hash_and_size_are_independent(tmp_path):
    src = tmp_path/"sample"
    src.write_bytes(b"abc")
    with pytest.raises(ValueError):
        verify(src, {"bytes": 3, "sha256": "0"*64})
    with pytest.raises(ValueError):
        verify(src, {"bytes": 4, "sha256": "0"*64})

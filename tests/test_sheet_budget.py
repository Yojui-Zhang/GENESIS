import json
from pathlib import Path
import subprocess

import pytest
import trimesh

from genesis_lite.gre.layers.face_links import write_links
from genesis_lite.io import digest


def test_solver_budget_is_applied_after_rim_retry(monkeypatch, tmp_path):
    monkeypatch.syspath_prepend(str(Path("scripts").resolve()))
    from audit_qef_locks import encode
    from study_budget import EXE
    if not EXE.exists():
        pytest.skip("build the isolated genesis-crossings target")
    mesh = trimesh.creation.icosphere(subdivisions=2, radius=.73)
    mesh.triangles.astype("<f4").tofile(tmp_path/"src")
    subprocess.run([EXE, "scan", tmp_path/"src", tmp_path/"scan", "--directed", "--side", "16"],
                   timeout=20, check=True)
    payload = tmp_path/"scan/crossings.bin"
    links = tmp_path/"links"
    write_links(mesh.vertices, mesh.faces, payload, links)

    def check(name, *options, fail=False):
        path = tmp_path/name
        proc = subprocess.run([EXE, "decode", payload, path, "--directed", "--sheet", "--links", links,
                               "--no-preview", "--rim-tips", "--rim-contour", *options],
                              timeout=20, capture_output=True, text=True)
        if fail:
            assert proc.returncode == 1 and not path.exists()
            return
        assert proc.returncode == 0, proc.stderr
        assert digest(path/"mesh.obj") == digest(tmp_path/"full/mesh.obj")
        return json.loads((path/"report.json").read_text())

    full = check("full", "--probe-qef")
    original = full["qef_proposals"]
    assert len(original) > 100
    selected = []
    for policy in ("uniform", "residual"):
        args = ("--probe-qef", "--qef-rank", policy, "--qef-budget", "64")
        log = check(policy, *args)
        assert log["qef_solved"] == 64 and log["qef_eligible"] == full["qef_eligible"]
        moves = log["qef_proposals"]
        assert len(moves) <= 64 and all(m in original for m in moves)
        assert check(policy+"2", *args)["qef_proposals"] == moves
        selected.append(moves)
        mask = tmp_path/"mask"
        protected = original[:32]
        mask.write_bytes(encode(digest(links), [m["cell"] for m in protected]))
        locked = check("locked-"+policy, *args, "--qef-lock", mask, "--qef-lock-sha", digest(mask))
        assert locked["qef_eligible"] == log["qef_eligible"]-len(protected)
        assert locked["qef_solved"] == log["qef_solved"]
        assert not any(m in protected for m in locked["qef_proposals"])
        saturated = check("saturated-"+policy, "--probe-qef", "--qef-rank", policy,
                          "--qef-budget", "120000", "--qef-lock", mask, "--qef-lock-sha", digest(mask))
        assert saturated["qef_solved"] == locked["qef_eligible"]
        assert sorted(m["vertex"] for m in saturated["qef_proposals"]) == sorted(
            m["vertex"] for m in original if m not in protected)
    # A high plane residual does not imply a feasible displacement on this sphere.
    # Failed solves still count. The allocator may not refill the budget until something passes.
    assert [len(m) for m in selected] == [50, 0]
    check("missing", "--probe-qef", "--qef-budget", "20", fail=True)
    check("unbound", "--qef-rank", "uniform", "--qef-budget", "2", fail=True)
    check("bad", "--probe-qef", "--qef-rank", "oracle", "--qef-budget", "10", fail=True)
    check("huge", "--probe-qef", "--qef-rank", "uniform", "--qef-budget", "120001", fail=True)

"""Read a closed Studio --capture-live run using the four fields on its live line."""
import hashlib
import json
from pathlib import Path
import sqlite3
import struct
import sys


def digest(raw):
    return hashlib.sha256(raw).hexdigest().encode()


def check(ok, why):
    if not ok:
        raise ValueError(why)


def audit(path, folder, receipt):
    base = folder / "1"
    raw = (base / "report.json").read_bytes()
    check(digest(raw) == receipt, "unexpected report")
    report = json.loads(raw)
    check(report["world_commit"] is False and report["status"] == "PASS" and
          report["static"]["status"] == report["pin_check"]["status"] == "PASS" and
          report["request"] == json.loads((folder/"1.json").read_bytes()), "bad request or status")
    for name, field in (("mesh.obj", "mesh"), ("gauge/mesh.obj", "gauge"), ("coarse.f32", "field")):
        check(digest((base/name).read_bytes()).decode() == report[field+"_sha256"], name)
    check(report["manifest_sha256"] == Path("configs/studio_sections.sha256").read_text().split()[0],
          "unrecognized model")
    check(list(path.parent.glob("live-*.db")) == [path], "expected exactly one live history")
    screens = {}
    for name in ("PASS", "FAIL", "UNVERIFIED", "live", path.name, path.name+".compare"):
        image = (path.parent/(name+".png")).read_bytes()
        check(image.startswith(b"\x89PNG\r\n\x1a\n") and len(image) > 10000, "missing capture")
        screens[name.replace(path.name, "history")] = digest(image).decode()

    root = struct.pack(">iddd", 0, 1.15, 0., -1.)
    asset = digest(b"wf1-gravity60-v1/"+receipt+b"/1/1000"+root)
    db = sqlite3.connect(path.resolve().as_uri()+"?mode=ro", uri=True)
    try:
        check(db.execute("PRAGMA integrity_check").fetchall() == [("ok",)], "database integrity")
        rows = db.execute("SELECT id,parent,branch,state,request,payload,digest FROM history ORDER BY id").fetchall()
    finally:
        db.close()
    check(len(rows) == 183, "revision count")
    hashes = {0: b""}
    for i, (rid, parent, branch, state, key, payload, seal) in enumerate(rows, 1):
        t, z, v, gravity = struct.unpack(">iddd", state)
        wanted = (i-1, 1, i-1) if i <= 181 else (61, 182, 60) if i == 182 else (182, 182, 180)
        check((rid, parent, branch, t) == (i, *wanted), "revision ancestry")
        elapsed = (t-60)/60 if branch == 182 else 0
        check(abs(z-(1.15-.5*(t/60)**2+.375*elapsed**2)) <= 1e-10 and
              abs(v-(-t/60+.75*elapsed)) <= 1e-10 and gravity == (-1 if branch == 1 else -.25),
              "trajectory")
        expected = asset if i == 1 else f"{i-1}/{i-1}/{t}/".encode() + (b"-0.25" if i == 182 else b"advance")
        check(payload == expected, "event")
        stamp = digest(hashes[parent]+asset+f"{i}/{parent}/{branch}".encode()+state+digest(key)+digest(payload))
        check(stamp == seal, f"chain at revision {i}")
        hashes[i] = stamp
    return dict(rows=len(rows), receipt=receipt.decode(), mesh=report["mesh_sha256"],
                pin=report["request"]["pin"], head=hashes[183].decode(), captures=screens)


if __name__ == "__main__":
    _, tag, db, folder, receipt = sys.argv
    check(tag == "live", "expected live line")
    print(json.dumps(audit(Path(db), Path(folder), receipt.encode()), indent=2))

"""Offline R6 audit. All inference, admission and transactions run in native code."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

out = Path(sys.argv[1])
binary = Path("build/ed/runtime/genesis-sections")
model = Path("workspace/ed/section-model")
manifest = Path("configs/studio_sections.sha256").read_text().split()[0]


def new_folder():
    folder = Path("workspace/studio") / ("review-" + uuid.uuid4().hex)
    folder.mkdir(mode=0o700)
    return folder


def verify(folder, seal, request, name, rejection=None):
    db = out / (name+".db")
    result = subprocess.run([out/"check", folder, seal, json.dumps(request), db,
                             "reject" if rejection else "verify"],
                            capture_output=True, text=True, timeout=20)
    if rejection:
        if result.returncode != 2 or result.stderr.strip() != rejection or db.exists():
            raise ValueError((name, result.returncode, result.stderr))
        return
    if result.returncode:
        raise ValueError((name, result.stderr))
    return json.loads(result.stdout)


def corruptions(folder, seal, request):
    verify(folder, "0"*64, request, "seal", "evidence mismatch")
    verify(folder, seal, dict(request, seed=99), "request", "ineligible generated receipt")
    verify(str(folder)+"/../"+folder.name, seal, request, "path", "unauthorized candidate path")
    for i, file in enumerate(("coarse.f32", "mesh.obj", "gauge/mesh.obj", "report.json")):
        copy = new_folder()
        shutil.copytree(folder/"1", copy/"1")
        path = copy/"1"/file
        expected = "evidence mismatch"
        digest = seal
        if file == "report.json":
            r = json.loads(path.read_bytes())
            r["manifest_sha256"] = "0"*64
            path.write_text(json.dumps(r))
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            expected = "ineligible generated receipt"
        else:
            with path.open("ab") as stream:
                stream.write(b"x")
        verify(copy, digest, request, f"wrong{i}", expected)


def generate(seed, radius, name, negative=None):
    req = dict(format="section-request-v1", profile="scaled", seed=seed, height="flat",
               center=[1., 0.], axes=[2.9, 1.2], detail="adaptive", original_first=True,
               pin=dict(radius=radius, gap=.06, growth=0. if negative == "FAIL" else .35, guide=True),
               wall=dict(minimum=.75, allowance=1., guide=True))
    if negative == "UNVERIFIED":
        req["max_tests"] = 1
    folder = new_folder()
    path = folder/"1.json"
    path.write_text(json.dumps(req))
    result = subprocess.run([binary, model, manifest, path, folder/"1", "--receipt"],
                            timeout=20, text=True, capture_output=True)
    if result.returncode not in (0, 2, 3):
        raise RuntimeError(result.stderr)
    seal, status = result.stdout.split()
    raw = (folder/"1/report.json").read_bytes()
    r = json.loads(raw)
    if (hashlib.sha256(raw).hexdigest() != seal or r["request"] != req or
            r["status"] != status or result.returncode != {"PASS": 0, "FAIL": 2, "UNVERIFIED": 3}[status]):
        raise ValueError("receipt mismatch")
    row = dict(seed=seed, radius=radius, seal=seal, status=status,
               refit="original_attempt" in r, folder=str(folder), expected=negative)
    for k in ("mesh_sha256", "gauge_sha256", "faces", "vertices", "effective_axes", "elapsed_ms", "peak_kib"):
        row[k] = r.get(k)
    if status == "PASS":
        if negative:
            raise ValueError("negative control passed")
        row.update(verify(folder, seal, req, name))
        if not any(x["status"] == "PASS" for x in rows):
            corruptions(folder, seal, req)
    else:
        # A diagnostic field may remain, but no accepted mesh. No DB may be created.
        verify(folder, seal, req, name, "invalid candidate path")
    with (out/"cases.jsonl").open("a") as stream:
        print(json.dumps(row), file=stream)
    return row


rows = []
for seed in (17, 29, 43):
    for radius in (.82, 1.16):
        rows.append(generate(seed, radius, f"{seed}-{radius}"))
for status in ("FAIL", "UNVERIFIED"):
    rows.append(generate(17, 1.15, status, status))
good = [x for x in rows if x["status"] == "PASS"]
checks = dict(seeds={r["seed"] for r in good} == {17, 29, 43},
              refit=any(r["refit"] for r in good),
              split={r["probe_pass"] for r in good} == {True, False},
              controls=all(r["status"] == r["expected"] for r in rows[-2:]))
report = dict(manifest=manifest, binary=hashlib.sha256(binary.read_bytes()).hexdigest(),
              checks=checks, rows=rows)
with (out/"result.json").open("x") as stream:
    json.dump(report, stream, indent=2)
print(checks)
sys.exit(0 if all(checks.values()) else 1)

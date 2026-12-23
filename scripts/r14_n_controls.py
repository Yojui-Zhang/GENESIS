"""Public D1 controls for the frozen N adapter. No Q confirmation data or L predictions."""
import argparse
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import time

import r14_n_run as n

KNOWN = dict(center=[700,-150], axes=[2750,1200], radius=810, gap=60, offset=30, wall=750, half_depth=1000)
SOUTH = dict(KNOWN, center=[-100,-980], axes=[1200,3000], radius=1260)
PUBLIC_GOLD = "19405bb3028bb9ad79b261646581e0420bdd31dc3c924d70c73a359f8c4b6c6d"


def control(out, public):
    begin = time.monotonic()
    import study_selective
    model = n.check_tools()
    out.mkdir(mode=0o700, exist_ok=False)
    n.check(n.sha(public)==PUBLIC_GOLD,"not_public_practice")
    results, native_calls = [], 0

    def add(name, ok, **m):
        results.append(dict(id=name, status="PASS" if ok else "FAIL", **m))
        n.new(out/f"check-{len(results):02}.json", n.encoded(results[-1]))
        n.check(ok, "control_failed:"+name)

    def runner(inp, target, seed):
        nonlocal native_calls
        cmd = [sys.executable, "-B", n.ROOT/"scripts/r14_n_run.py", "--plans",inp,"--seed",str(seed),"--out",target]
        first = subprocess.run(cmd, capture_output=True,text=True,timeout=240)
        if first.returncode:
            raise RuntimeError(f"N runner exited {first.returncode}: {first.stdout[-250:]} {first.stderr[-300:]}")
        meta = n.parse(first.stdout)
        native_calls += meta["native_calls"]
        verify = subprocess.run(cmd+["--verify"],capture_output=True,text=True,timeout=180)
        add(f"verify-{target.name}", verify.returncode==0, rows=meta["records"],
            native_calls=meta["native_calls"], costs={k:meta[k] for k in ["elapsed_s","worker_peak_kib","product_bytes_excluding_meta"]})
        return [n.parse(l) for l in (target/"receipts.jsonl").read_bytes().splitlines()]

    known=out/"known.jsonl"; south=out/"south.jsonl"
    n.new(known,n.encoded(dict(id="published-example",action="create",plan=KNOWN)))
    n.new(south,n.encoded(dict(id="published-south",action="create",plan=SOUTH)))
    for seed in n.SEEDS:
        r=runner(known,out/f"known-{seed}",seed)[0]
        areq=n.parse((out/f"known-{seed}"/"row-000/request.json").read_bytes())
        direct=study_selective.request(seed,.81,"known-C")
        add(f"direct-request-{seed}", areq==direct and r["request_sha256"]==n.digest(n.encoded(direct)),seed=seed)
        ds=out/f"direct-{seed}"; ds.mkdir()
        n.new(ds/"request.json",n.encoded(direct)); n.inv(ds,model,direct); native_calls+=1
        d=n.witness(ds,direct,KNOWN)
        add(f"direct-result-{seed}", r["status"]==d["status"]=="PASS" and r["mesh_sha256"]==d["mesh_sha256"]
            and r["metrics"]==d["metrics"],seed=seed,mesh_sha256=d["mesh_sha256"], metrics=d["metrics"])
    # One-call exhaustion control: exactly one native invocation with contact-test budget one.
    ds=out/"limited"; ds.mkdir()
    limited=study_selective.request(17,.81,"known-C"); limited["max_tests"]=1
    n.new(ds/"request.json",n.encoded(limited)); n.inv(ds,model,limited); native_calls+=1
    lim=n.witness(ds,limited,KNOWN)
    add("contact-budget-one",lim["status"]=="UNVERIFIED" and not list((ds/"native").rglob("*.obj")),
        native_status=lim["status"],reason=lim["reason"])
    # Public legal boundary plan whose required pin exceeds either permitted axis plus growth.
    impossible=out/"impossible.jsonl"
    n.new(impossible,n.encoded(dict(id="public-boundary",action="create",
        plan=dict(KNOWN,axes=[1000,1000],radius=3000,gap=450,offset=50))))
    denial=runner(impossible,out/"impossible-17",17)[0]
    add("oversize-physical-refusal",denial["status"]=="FAIL" and denial["mesh_sha256"] is None,
        native_status=denial["status"],reason=denial["reason"])
    # Immutable public negative. KEEP verified separately, never counted as a successful creation.
    new=runner(south,out/"south-29",29)[0]
    source=n.parse((n.ROOT/"docs/results_reuse/r12_selective.json").read_bytes())
    x=next(r for r in source["rows"] if r["group"]=="south" and (r["A"]["seed"],r["A"]["radius"])==(29,1.26))
    archive=n.assets()/"workspace/phase3/selective-1q0xju_9/29-1.26-south-A"
    n.check(n.sha(archive/"mesh.obj")==x["A"]["mesh"] and n.sha(archive/"report.json")==x["A"]["seal"],"original_changed")
    import trimesh
    origvol=float(trimesh.load_mesh(archive/"mesh.obj",process=False).volume)
    delta=abs(new["metrics"]["volume_research"]/origvol-1)
    add("south-new-C-preserves-negative", new["status"]=="PASS" and new["mesh_sha256"]==x["C"]["mesh"]
        and abs(delta-x["delta"]["volume_delta"])<1e-10 and delta>.05,volume_delta=delta,mesh_sha256=new["mesh_sha256"])
    kp=subprocess.run([n.ENGINE,"--repair",n.PINS["model_manifest"],"1","80000000",archive,x["A"]["seal"]],
                      capture_output=True,text=True,timeout=30)
    k=n.parse(kp.stdout)
    add("south-independent-keep",kp.returncode==0 and k["decision"]=="KEEP" and k["selected"]==x["A"]["seal"]
        and k["world_commit"] is False, original_sha256=x["A"]["mesh"], counts_as_create=False)
    # Wrong digest on a fresh copy; never patch the real original or reuse fixed outputs.
    src=out/"known-17/row-000"; bad=out/"tamper"; shutil.copytree(src,bad)
    with (bad/"native/mesh.obj").open("ab") as f: f.write(b"# public corruption control\n")
    try:
        n.witness(bad,n.parse((bad/"request.json").read_bytes()),KNOWN)
        denied=False
    except n.EvidenceError as e:
        denied=str(e)=="artifact_digest_mismatch"
    add("wrong-mesh-seal",denied)
    # Exercise dynamically varying depths, walls, offsets, axes and units from public Q gold.
    for seed in n.SEEDS:
        rr=runner(public,out/f"practice-{seed}",seed)
        flags=[r["invoked"] for r in rr]
        add(f"public-practice-{seed}",flags==[True]*4+[False]*4 and all(r["status"]=="NO_CALL" for r in rr[4:])
            and all(r["status"] in ("PASS","FAIL","UNVERIFIED") for r in rr[:4])
            and rr[0]["status"]==rr[1]["status"] and rr[2]["status"]==rr[3]["status"]
            and rr[0]["mesh_sha256"]==rr[1]["mesh_sha256"] and rr[2]["mesh_sha256"]==rr[3]["mesh_sha256"],
            statuses=[r["status"] for r in rr],by_id=[dict(id=r["id"], status=r["status"], reason=r["reason"],
                mesh_sha256=r["mesh_sha256"],metrics=r["metrics"]) for r in rr])
    disk=sum(p.stat().st_size for p in out.rglob("*") if p.is_file())
    elapsed=time.monotonic()-begin
    add("budget",native_calls<=60 and elapsed<=1800 and disk<=512*2**20, calls=native_calls,
        keep_calls=1, elapsed_s=elapsed,disk_bytes= disk,
        peak_self_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
        max_child_kib=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss)
    n.new(out/"results.jsonl",b"".join(n.encoded(r) for r in results))
    print(json.dumps(dict(controls=len(results),calls=native_calls,seconds=elapsed,bytes=disk)))


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True); p.add_argument("--public-practice",type=Path,required=True)
    a=p.parse_args()
    out, public=a.out.absolute(),a.public_practice.resolve(strict=True)
    os.chdir(n.ROOT)
    control(out,public)

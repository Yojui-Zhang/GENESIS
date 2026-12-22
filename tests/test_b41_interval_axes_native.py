"""B41a non-confirmatory engineering only: no original cohort or formal control coordinates."""
import json
import os
import subprocess
import sys
from fractions import Fraction as F
from pathlib import Path
import pytest
from scripts import build_b41_interval_axes as build

R=build.ROOT
def get(p):return json.loads(Path(p).read_bytes())
@pytest.fixture(scope="module")
def built(tmp_path_factory):
    # Optional engineering build must be private, intact and compiled with these exact sources.
    val=os.environ.get("B41A_ENGINEERING_BUILD")
    if val:
        p=Path(val);d=get(p/"build.json")
        assert d["project_sources"]["native/runtime/sheet_interval_axes.hpp"]==build.digest(build.POLICY)
        assert d["project_sources"]["scripts/build_b41_interval_axes.py"]==build.digest(Path(build.__file__))
        assert all(build.digest(p/k)==v for k,v in d["binaries"].items())
        return p
    p=tmp_path_factory.mktemp("b41a-new")/"matched"
    subprocess.run([sys.executable,"-B","-m","scripts.build_b41_interval_axes",p],check=True,cwd=R,timeout=180)
    return p
def obj(points,faces):
    return ("\n".join(["v "+" ".join(format(x,".17g") for x in v) for v in points]+["f "+" ".join(str(q+1) for q in f) for f in faces])+"\n").encode()
def source(tmp_path,pts,ends=None,faces=((0,1,2),(3,4,5))):
    d=tmp_path/"only-new-synthetic";d.mkdir()
    (d/"start.obj").write_bytes(obj(pts,faces));(d/"mesh.obj").write_bytes(obj(ends if ends is not None else pts,faces))
    (d/"report.json").write_text(json.dumps({"meters_per_unit":1,"links":[{"id":"mesh","vertices":len(pts),"faces":len(faces),"first_vertex":0,"first_face":0}]}))
    return d
def run(built,d,arm,trace=None,extra=(),gap=".002"):
    env=os.environ.copy();env.pop("GENESIS_B41_AXIS_TRACE",None)
    if trace is not None:env["GENESIS_B41_AXIS_TRACE"]=str(trace)
    p=subprocess.run([built/arm,d,"--sheet-from",d/"start.obj","--sheet-self","--clearance",gap,"--max-tests","5000000",*extra],
                     text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,timeout=15)
    return p,(json.loads(p.stdout) if p.stdout.strip() else None)
def logs(path):return [json.loads(x) for x in Path(path).read_bytes().splitlines()]
def planes():
    a=[(0.,0.,0.),(.25,0.,0.),(0.,.75,0.)];b=[(1.,0.,0.),(1.21,0.,0.),(1.,.42,0.)]
    return a+b
def moved(points):
    return [(x+7.75,y-.5,z-.25) for x,y,z in points]
def nospeed(x):
    return {k:v for k,v in x.items() if k!="elapsed_ms"}
def test_unambiguous_reversible_insertion():
    raw=(build.N/"sheet_contact.cpp").read_text()
    patched=build.overlay(raw)
    assert raw.count(build.ORIGINAL)==1 and patched.count(build.HOOK)==1 and patched.replace(build.HOOK,"")==raw
    for s in ("",raw+raw):
        with pytest.raises(ValueError):build.overlay(s)
def test_private_source_and_binary_attestations(built):
    rec=get(built/"build.json")
    assert rec["one_insertion"] and rec["original_source_sha256"]==build.digest(build.N/"sheet_contact.cpp")
    assert rec["overlay_source_sha256"]==build.digest(built/"sheet_contact.b41a.cpp")
    assert rec["overlay_diff_sha256"]==build.digest(built/"overlay.diff")
    assert all(build.digest(built/k)==v for k,v in rec["binaries"].items())
    assert all(s in rec["project_sources"] for s in ("native/runtime/check.cpp","native/runtime/contact.cpp","native/runtime/contact_tree.hpp","native/runtime/sheet_interval_axes.hpp"))
    assert len(rec["system_dependencies"])>10 and "fast-math" not in rec["common_compile_flags"]
    assert (built/"old-check").read_bytes()!=(built/"axes-check").read_bytes()
    assert rec["common_compile_flags"].count("-fno-fast-math")==1
    cmds={x["stage"]:x["argv"] for x in rec["commands"]}
    assert "-include" not in cmds["old-sheet"] and cmds["axes-sheet"].count("-include")==1
    with pytest.raises(FileExistsError):build.build(built)
def test_new_applied_projection_with_own_obj(built,tmp_path):
    p=planes();end=moved(p);faces=((0,1,2),(3,4,5));d=source(tmp_path,p,end,faces)
    base,ref=run(built,d,"old-check");trace=tmp_path/"fresh.trace";candidate,result=run(built,d,"axes-check",trace)
    assert base.returncode==candidate.returncode==0 and ref["status"]==result["status"]=="PASS"
    cert=logs(trace); h,*rows,f=cert
    assert h["schema"]=="b41a.fixed-axis-trace.v1" and h["type"]=="header" and f["type"]=="end" and f["complete"]
    assert f["certs"]==len(rows)==sum(f["grants"].values())>0 and f["unrecorded"]==0
    assert f["considered"]>=len(rows) and f["axis_full_proofs"]>=len(rows) and trace.stat().st_size<=4*1024**2
    fq=lambda q:F.from_float(float(q));fh=lambda q:F.from_float(float.fromhex(q))
    for i,c in enumerate(rows):
        assert c["seq"]==i and c["type"]=="cert" and c["a"]==c["b"]=="mesh" and set((c["i"],c["j"]))=={0,1}
        assert c["family"] in ("ae","be","ee") and 0<=fh(c["lo"])<fh(c["hi"])<=1
        assert fh(c["t"])-fh(c["half"])==fh(c["lo"]) and fh(c["t"])+fh(c["half"])==fh(c["hi"])
        n=[fh(x) for x in c["axis"]];nn=sum(x*x for x in n);assert nn>0
        sign=None
        for t in (fh(c["lo"]),fh(c["hi"])):
            a,b=[[[fq(p[v][k])+(fq(end[v][k])-fq(p[v][k]))*t for k in range(3)] for v in faces[q]] for q in (c["i"],c["j"])]
            for u in a:
                for v in b:
                    dot=sum((x-y)*z for x,y,z in zip(u,v,n,strict=True));assert dot and dot*dot>fq(.002+result["tolerance"])**2*nn
                    if sign is None:sign=dot>0
                    assert (dot>0)==sign
def test_trace_is_precondition_and_new_only(built,tmp_path):
    p=planes();d=source(tmp_path,p,moved(p));f=tmp_path/"used.trace";f.write_bytes(b"existing owner data")
    sub,r=run(built,d,"axes-check",f);assert sub.returncode==3 and r["status"]=="UNVERIFIED" and "evidence" in r["incomplete"]
    assert f.read_bytes()==b"existing owner data"
@pytest.mark.parametrize("option",["--max-probes","--max-tests"])
def test_matched_original_budget_shared_for_entire_call(built,tmp_path,option):
    p=planes();d=source(tmp_path,p,moved(p))
    for arm in ("old-check","axes-check"):
        trace=tmp_path/(arm+".trace");s,r=run(built,d,arm,trace,(option,"1"))
        assert s.returncode==3 and r["status"]=="UNVERIFIED" and "budget" in r["incomplete"]
        assert (r["probes"] if option=="--max-probes" else r["triangle_tests"])==1
        if arm=="old-check":assert not trace.exists()
        else:assert logs(trace)[-1]["certs"]==0
@pytest.mark.parametrize("offset,want",[(.0013,"FAIL"),(.0035,"PASS")])
def test_matched_static_data_and_zero_new_probes(built,tmp_path,offset,want):
    a=planes()[:3];q=a+[(x,y,z+offset) for x,y,z in a];d=source(tmp_path,q)
    _,a=run(built,d,"old-check");_,b=run(built,d,"axes-check",tmp_path/"s.trace")
    assert a["status"]==want and nospeed(a)==nospeed(b)
    assert logs(tmp_path/"s.trace")[-1]["considered"]==0
def test_motion_interior_witness_is_not_an_axis_failure(built,tmp_path):
    front=planes()[:3];shift=lambda z:[(x+.017,y+.011,h+z) for x,y,h in front]
    d=source(tmp_path,front+shift(.12),front+shift(-.20))
    for arm in ("old-check","axes-check"):
        p,r=run(built,d,arm,tmp_path/(arm+".jsonl"))
        assert p.returncode==2 and r["status"]=="FAIL"
        w=r["self"][0]["witness"];assert abs(.12-.32*w["t"])<.002 and w["distance_upper_bound"]<.002
def test_nonfinite_and_private_no_replace(built,tmp_path):
    p=planes();p[0]=(float("nan"),0.,0.);d=source(tmp_path,p)
    for arm in ("old-check","axes-check"):
        s,r=run(built,d,arm,tmp_path/(arm+".trace"));assert s.returncode==1 and r is None
def test_signed_zero_adjacent_and_continuous_area_guards(tmp_path):
    # Engineering roots 3/16 and 7/16; endpoint- and midpoint-only checks would miss both.
    fixture=r'''
#include "sheet_interval_axes.hpp"
#include <cassert>
using namespace b41a;
Q tri(double t){return {constv({0,0,0}),constv({t-.1875,0,0}),constv({0,t-.4375,0})};}
int main(int argc,char**argv){
    const Vec z{0,0,1};
    assert(fp_ok()&&!area_proof({tri(0),tri(1)},z));
    assert(area_proof({tri(.625),tri(1)},z));
    assert(!area_proof({tri(0),tri(.1875)},z)&&!area_proof({tri(.4375),tri(1)},z));
    assert(!area_proof({tri(.625),tri(1)},{0,0,0})&&!valid_axis(I(0))&&!valid_axis(I(NAN)));
    assert(signed_proof(I(2),I(1))==1 && signed_proof(I(-2),I(1))==-1);
    assert(!signed_proof(I(1),I(1))&&!signed_proof(I(-1),I(1))&&!signed_proof(I(-1,1),I(.1)));
    assert(!signed_proof(I(std::nextafter(1.,0.)),I(1))&&!signed_proof(I(INFINITY),I(1)));
    I sum=add(I(1),I(0x1p-54));assert(sum.lo<=1.&&sum.hi>1.);
    assert(!mul(I(1e308),I(1e308)).ok() && !mul(I(NAN),I(0)).ok());
    assert(argc==3);
    { Journal j(argv[1]);Json::Value v;bool refused=false;
      try{for(unsigned k=0;k<trace_count+1;k++)j.record(v,0);}catch(const std::length_error&){refused=true;}
      assert(refused&&j.certs==trace_count&&j.unrecorded==1&&!j.complete); }
    { Journal j(argv[2]);Json::Value v;v["pad"]=std::string(20000,'a');bool refused=false;
      try{for(int k=0;k<600;k++)j.record(v,1);}catch(const std::length_error&){refused=true;}
      assert(refused&&j.certs>0&&j.certs<trace_count&&j.unrecorded==1&&!j.complete); }
}'''
    exe=tmp_path/"isolated";cmd=["g++",*build.FLAGS,"-I",str(build.N),"-I/usr/include/jsoncpp","-x","c++","-","-o",str(exe),"-ljsoncpp"]
    env={k:v for k,v in os.environ.items() if k!="GENESIS_B41_AXIS_TRACE"}
    subprocess.run(cmd,input=fixture,text=True,env=env,capture_output=True,check=True,timeout=45)
    ps=[tmp_path/"count.jsonl",tmp_path/"size.jsonl"];subprocess.run([exe,*ps],env=env,check=True,timeout=15)
    for k,t in enumerate(ps):
        h,*r,f=logs(t);assert h["type"]=="header" and f["type"]=="end" and f["certs"]==len(r) and [v["seq"] for v in r]==list(range(len(r)))
        assert not f["complete"] and f["unrecorded"]==1 and t.stat().st_size<=4*1024**2
        if k==0:assert len(r)==8192

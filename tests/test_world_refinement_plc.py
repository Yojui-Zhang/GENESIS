"""Nonconfirmation engineering only: a much smaller hollow prism and hand-made triangles."""
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

from scripts import build_world_refinement_plc as make


ROOT = Path(__file__).resolve().parents[1]
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONPATH="", CUDA_VISIBLE_DEVICES="",
           OMP_NUM_THREADS="1", MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", NUMEXPR_NUM_THREADS="1")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def cli(*args):
    return subprocess.run([sys.executable,"-B","-m","scripts.build_world_refinement_plc", *map(str,args)],
                          cwd=ROOT,env=ENV,text=True,capture_output=True,timeout=35)


@pytest.fixture(scope="module")
def engineering(tmp_path_factory):
    base = tmp_path_factory.mktemp("plc-native-fixture")
    src = base/"source"
    run = cli("source",src,"--engineering")
    assert run.returncode==0,run.stderr
    anchors={p.name:sha(p) for p in src.iterdir()}
    assert json.loads(run.stdout)["sha256"]==anchors["source.json"]
    return base,src,anchors


def test_small_source_oriented_areas_id_and_interface_seams(engineering):
    _,src,anchors=engineering
    m,a=make.read_source(src,anchors["source.json"])
    assert m["case"]=="engineering" and m["h_metres"]==.2/69
    v,f,role=a["V"],a["F"],a["face_kind"]
    tri=v[f]; nz=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    areas=np.linalg.norm(nz,axis=1)*.5
    assert (areas==1/32).all()
    assert areas[role<=10].sum()==30 and areas[role==11].sum()==areas[role==12].sum()==2
    assert len(f)==1088 and np.array_equal(np.unique(role),np.arange(1,13))
    assert np.array_equal(np.unique(f),a["vertex_id"])
    # Closed genus-one original surface, independently counting undirected edges.
    shell=f[role<=10]
    all_edges=np.sort(np.vstack((shell[:,[0,1]],shell[:,[1,2]],shell[:,[2,0]])),axis=1)
    edges,counts=np.unique(all_edges,axis=0,return_counts=True)
    assert (counts==2).all() and len(np.unique(shell))-len(edges)+len(shell)==0
    oriented=[(int(i),int(j)) for a_,b_,c_ in shell for i,j in ((a_,b_),(b_,c_),(c_,a_))]
    assert set(oriented)=={(j,i) for i,j in oriented} and len(oriented)==len(set(oriented))
    for tag,plane in ((11,-1.25),(12,1.25)):
        rows=f[role==tag]
        assert (v[rows][:,:,1]==plane).all() and (nz[role==tag,1]>0).all()
        ids=np.unique(rows)
        ring=ids[(np.abs(v[ids,0])==1.)|(np.abs(v[ids,2])==.5)]
        assert len(ring)>0 and set(ring)<=set(shell.ravel())
    # At z portals the corresponding open rectangle must not acquire a cap.
    z=tri[np.isin(role,[5,6])].mean(axis=1)
    assert not ((np.abs(z[:,0])<.25)&(np.abs(z[:,1])<.5)).any()
    assert np.array_equal(a["H"],[[0,0,0]]) and np.array_equal(a["R"][:,3:],[ [1,-1],[2,-1],[3,-1] ])


@pytest.mark.parametrize("bad",["orientation","other_diagonal","duplicate","missing","wrong_interface","vertex_marker","face_marker","region"])
def test_invalid_protected_source_rejected_before_invoking_library(engineering,bad):
    _,src,h=engineering
    _,a=make.read_source(src,h["source.json"])
    if bad=="orientation":
        a["F"][0]=a["F"][0,[0,2,1]]
    elif bad=="other_diagonal":
        # Same coplanar square, same area and outward normal, different original triangles.
        f0,f1=a["F"][:2].copy()
        shared=sorted(set(f0)&set(f1));u=(set(f0)-set(f1)).pop();v=(set(f1)-set(f0)).pop()
        expected=np.cross(a["V"][f0[1]]-a["V"][f0[0]],a["V"][f0[2]]-a["V"][f0[0]])
        for i,k in enumerate(shared):
            tri=[u,v,k];q=a["V"][tri]
            if np.dot(np.cross(q[1]-q[0],q[2]-q[0]),expected)<0:
                tri=[u,k,v]
            a["F"][i]=tri
    elif bad=="duplicate":
        a["F"][0]=a["F"][1]
    elif bad=="missing":
        a["F"]=a["F"][:-1]
    elif bad=="wrong_interface":
        a["face_kind"][a["face_kind"]==11]=12
    elif bad=="vertex_marker":
        a["VM"][0]=0
    elif bad=="face_marker":
        a["FM"][0]=117
    else:
        a["R"][1,3]=1
    with pytest.raises(ValueError):
        make.validate(a,"engineering")


def test_fixed_slim_triangle_known_quality_barrier_no_mesh():
    a=np.array([0.,0,0]);b=np.array([1.,0,0]);c=np.array([0.,1.,0])
    e=2**-20
    p=(1-e)*(a+b)/2+e*c
    V=np.vstack([a,b,c,p]);F=np.array([[0,1,3],[1,2,3],[2,0,3]])
    areas=np.linalg.norm(np.cross(V[F[:,1]]-V[F[:,0]],V[F[:,2]]-V[F[:,0]]),axis=1)/2
    assert (areas>0).all() and areas.sum()==.5
    assert make.face_quality_ceiling(V,F)[0]<.01
    with pytest.raises(ValueError,match="unreachable"):
        make.require_attainable_quality(V,F)
    eq=np.array([[0.,0.,0.],[1.,0.,0.],[.5,np.sqrt(3.)/2,0.]])
    assert np.isclose(make.require_attainable_quality(eq,[[0,1,2]])[0],1.0)


@pytest.mark.parametrize("arm",["coarse","fine"])
def test_unmodified_engine_real_cli_raw_bytes_and_regions(engineering,arm):
    base,src,anchors=engineering
    out=base/arm
    run=cli("mesh",src,out,"--arm",arm,"--source-sha256",anchors["source.json"])
    assert run.returncode==0,run.stderr
    row=json.loads((out/"mesh.json").read_bytes())
    assert row["status"]=="ok" and row["case"]=="engineering" and row["flags"]==make.FLAGS[arm]
    assert row["source_sha256"]==anchors["source.json"] and row["engine"]=={
        "libigl":"2.6.1","tetgen":"1.6","binary_sha256":make.BINARY,"stub_sha256":make.STUB}
    start=json.loads((out/"started.json").read_bytes())
    assert start["calls_requested"]==1 and start["source_sha256"]==anchors["source.json"]
    assert {p.name:sha(p) for p in src.iterdir()}==anchors
    raw={}
    for k in make.OUT:
        item=row["arrays"][k];raw[k]=np.load(out/(k+".npy"),allow_pickle=False)
        assert (item["file"],item["sha256"],item["shape"],item["nbytes"],item["dtype"])==(
            k+".npy",sha(out/(k+".npy")),list(raw[k].shape),raw[k].nbytes,raw[k].dtype.str)
    v,t=raw["TV"],raw["TT"]
    assert t.ndim==2 and t.shape[1]==4 and 0<t.shape[0]<=make.MAX_TETS
    assert t.min()>=0 and t.max()<len(v)
    p=v[t];vol=np.linalg.det(p[:,1:]-p[:,:1])/6
    assert (vol>0).all() or (vol<0).all()  # Raw orientation retained; no per-tet repair.
    assert np.isclose(abs(vol.sum()),7.5,rtol=0,atol=1e-11)
    tr=raw["TR"].reshape(-1)
    assert len(tr)==len(t) and np.array_equal(np.unique(tr),[1,2,3]) and row["num_regions"]==3
    for tag,expected in ((1,1.5),(2,4.5),(3,1.5)):
        assert np.isclose(abs(vol[tr==tag].sum()),expected,rtol=0,atol=1e-11)
    assert not list(out.glob("*.so*")) and not (out/"failure.json").exists()


def test_same_source_or_arm_destination_never_overwritten(engineering):
    _,src,anchors=engineering
    p=cli("source",src,"--engineering")
    assert p.returncode!=0 and {x.name:sha(x) for x in src.iterdir()}==anchors
    p=cli("mesh",src,src,"--arm","fine","--source-sha256",anchors["source.json"])
    assert p.returncode!=0 and {x.name:sha(x) for x in src.iterdir()}==anchors


def test_wrong_external_anchor_and_replaced_file_stay_source_failures(engineering,tmp_path,monkeypatch):
    _,src,anchors=engineering
    def forbidden():
        raise AssertionError("a source rejection must precede loading the engine")
    monkeypatch.setattr(make,"installed",forbidden)
    with pytest.raises(ValueError,match="external anchor"):
        make.write_mesh(src,tmp_path/"bad-anchor","coarse","0"*64)
    assert json.loads((tmp_path/"bad-anchor/failure.json").read_text())["stage"]=="source"
    clone=tmp_path/"copy";clone.mkdir()
    for f in src.iterdir():(clone/f.name).write_bytes(f.read_bytes())
    with (clone/"F.npy").open("ab") as f:f.write(b"changed")
    with pytest.raises(ValueError,match="unauthorized input"):
        make.write_mesh(clone,tmp_path/"bad-body","coarse",anchors["source.json"])
    assert not (tmp_path/"bad-body/started.json").exists() and not (tmp_path/"bad-body/mesh.json").exists()


def test_local_library_mismatch_is_not_installed_or_repaired(monkeypatch):
    monkeypatch.setattr(make,"BINARY","0"*64)
    with pytest.raises(ValueError,match="differs"):
        make.installed()


@pytest.mark.parametrize("kind",["engine_exception","too_many","bad_layout"])
def test_failure_receipt_no_repair_or_second_call(engineering,tmp_path,monkeypatch,kind):
    _,src,anchors=engineering;calls=[]
    def fake(*args):
        calls.append(args[-1])
        if kind=="engine_exception":
            raise RuntimeError("fixture-only recognisable rejection")
        if kind=="bad_layout":
            return (np.empty((0,3)),)
        t=np.broadcast_to(np.zeros((1,4),dtype=np.int64),(make.MAX_TETS+1,4))
        return (np.zeros((4,3)),t,*[np.empty(0,dtype=np.int64) for _ in range(6)],0)
    monkeypatch.setattr(make,"installed",lambda:(fake,{"fixture_only":True}))
    w=tmp_path/"arm"
    with pytest.raises((RuntimeError,ValueError)):
        make.write_mesh(src,w,"coarse",anchors["source.json"])
    assert calls==[make.FLAGS["coarse"]] and (w/"started.json").is_file() and not (w/"mesh.json").exists()
    failure=json.loads((w/"failure.json").read_bytes())
    assert failure["stage"]==("engine" if kind=="engine_exception" else "raw-output")
    assert not (w/"TT.npy").exists()

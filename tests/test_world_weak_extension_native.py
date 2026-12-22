"""Native WF3b-6a controls only: alternate geometry, never either registered q or old parts."""
import json
from pathlib import Path
import shlex
import struct
import subprocess

import pytest

ROOT=Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def driver(tmp_path_factory):
    d=tmp_path_factory.mktemp("weak-native")
    out=d/"native"
    flags=shlex.split(subprocess.check_output(["pkg-config","--cflags","--libs","Qt5Core","sqlite3","jsoncpp"],text=True))
    subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Wno-deprecated-copy","-fPIC",
                    "-Inative/world","-Inative/runtime","tests/world_weak_extension.cpp",*flags,"-o",str(out)],
                   cwd=ROOT,check=True,timeout=120)
    return out


@pytest.fixture(scope="module")
def example(driver,tmp_path_factory):
    d=tmp_path_factory.mktemp("weak-engineering")/"fresh"
    proc=subprocess.run([driver,"--engineering",d],cwd=ROOT,capture_output=True,text=True,timeout=100)
    assert proc.returncode==0, proc.stderr
    s=json.loads((d/"native/summary.json").read_text())
    assert s["mode"]=="engineering" and set(s["cases"])=={"active","inactive","gap","orphan"}
    return d,s["cases"]


def test_real_projection_but_not_healthy_or_gripped_rows(example):
    d,c=example
    a,b=c["active"]["A"],c["active"]["B"]
    assert a["status"]==b["status"]=="ok"
    assert a["changed"]==0 and b["changed"]>0 and b["protected_weak"]>0 and b["max_depth"]>=1
    assert b["master_free_dofs"]<b["full_free_dofs"]==a["master_free_dofs"]
    assert b["probe_delta"]>=1 and a["probe_delta"]==0 and c["inactive"]["B"]["changed"]==0
    for kind in ("A","B"):
        for case in ("active","inactive","gap"):
            row=c[case][kind]
            assert row["grip_probe_max"]<=1e-18 and row["zero_max"]==0
            assert row["iterations"]>0 and row["energy"]>0 and row["reaction"]>0
            assert row["residual"]<=1e-8 and row["work_error"]<=1e-6 and row["balance"]<=1e-6
            assert row["relative_reaction"]<=1e-5 and row["relative_energy"]<=1e-5 and row["material_rel_l2"]<=1e-5


def test_unloaded_disconnected_sheet_orphan_and_prevention(example):
    d,c=example
    for name in ("A","B"):
        x=c["gap"][name]
        assert x["coincident_disjoint_nodes"]>0
        assert x["second_max_u"]==x["second_max_force"]==x["second_energy"]==0
    assert c["orphan"]["B"]=={"status":"rejected","reason":"no legal strong host"}
    assert not (d/"native/orphan.B.bin").exists()


def test_pure_geometry_and_result_are_separate_nonempty_objects(example):
    d,c=example
    for case in c:
        g=(d/"geometry"/(case+".bin")).read_bytes()
        magic,nv,nt,outer,nobj,scale,h=struct.unpack(">8s4I2d",g[:40])
        assert magic==b"WF6AG001" and nobj==0 and outer>0 and scale==.1 and h==.2/69
        assert len(g)==40+nv*24+nt*24
    for name in ("A","B"):
        n=(d/"native"/("active."+name+".bin")).read_bytes()
        magic,nodes,pieces,edges=struct.unpack(">8s3I",n[:20])
        assert magic==b"WF6AN001" and min(nodes,pieces,edges)>0


def test_selftests_and_no_overwrite(driver,example,tmp_path):
    q=subprocess.run([driver,"--selftest"],cwd=ROOT,capture_output=True,text=True,timeout=30)
    assert q.returncode==0,q.stderr
    info=json.loads(q.stdout)
    assert all(info[k] for k in ("flipped_rejected","nonmanifold_rejected","missing_parent_rejected",
                                "grip_donor_rejected","virtual_work","different_material_separate","x_conflict_rejected",
                                "same_material_crack_separate","true_face_join"))
    d,c=example; orig=(d/"native/summary.json").read_bytes()
    assert subprocess.run([driver,"--engineering",d],capture_output=True).returncode!=0
    assert (d/"native/summary.json").read_bytes()==orig
    assert subprocess.run([driver,"--unknown",tmp_path/"no"],capture_output=True).returncode!=0
    assert not (tmp_path/"no").exists()

def test_closest_material_face_tie_uses_first_piece(example):
    d,_=example
    blob=(d/"native/active.B.bin").read_bytes()
    nodes,pieces,edges=struct.unpack_from(">3I",blob,8); off=20
    info=[]
    for _ in range(pieces):
        p=struct.unpack_from(">13id",blob,off); off+=60
        info.append((p[1:4],p[4:12],p[13]))
    adj=[set() for _ in range(pieces)]
    for _ in range(edges):
        l,r=struct.unpack_from(">2i",blob,off);off+=8;adj[l].add(r);adj[r].add(l)
    for i in range(nodes):
        x,y,z,host,depth,flags,n=struct.unpack_from(">7i",blob,off)
        off+=28+12*n+72
        if (x,y,z)!=(35,34,34): continue
        incident=[j for j,(_,corners,_) in enumerate(info) if i in corners]
        choices={b for a in incident for b in adj[a] if info[b][2]>=.10 and info[b][0][0]==33}
        assert len(choices)>=2 and depth==1 and host==min(choices) and flags==0
        break
    else: raise AssertionError("missing initialized weak-node test")

"""WF3b-6b, opt-in local geometry only. Build one PLC, then call unchanged TetGen once per arm.

No mechanics, interpolation, parameter search, downloaded library or third-party geometry.
Scientific acceptance is assessed independently from TV/TT, not from this producer's receipt.
"""
import argparse
import hashlib
import importlib
import json
import os
import sys
from importlib import metadata
from pathlib import Path

import numpy as np


PROTOCOL = "4ead1ba2012cc1cf1a0f2d2fcd754f02857bb0a612ebc26ddbac652adfc0393a"
BINARY = "411c200898e72e54bfacd2d957fd4cfd5caa4206b6b43dfa82979911f6dbcce4"
STUB = "bc1bff8268947df78a28a9d4d884fcba5f6efd6820d83e11435077277365d274"
FLAGS = {"coarse": "pYYq1.4a0.027777777777777776AQ", "fine": "pYYq1.4a0.003472222222222222AQ"}
DT = {"V": "<f8", "F": "<i8", "H": "<f8", "VM": "<i8", "FM": "<i8", "R": "<f8",
      "vertex_id": "<i8", "face_id": "<i8", "face_kind": "<i8"}
OUT = ("TV", "TT", "TF", "TM", "TR", "TN", "PT", "FT")
ROLE = ("outer_x_min", "outer_x_max", "outer_y_min", "outer_y_max", "outer_z_min", "outer_z_max",
        "bore_x_min", "bore_x_max", "bore_y_min", "bore_y_max", "clamp_low", "clamp_high")
# All grid limits are integers in quarter-h units. Coordinates given to TetGen are h units.
CASES = {
    "registered": (((-8, 8), (-58, 58), (-4, 4)), ((2, 6), (-4, 4)), (-50, 50),
                   (1., 0., 0.), ((0., -13.5, 0.), (-1., 0., 0.), (0., 13.5, 0.))),
    "engineering": (((-4, 4), (-8, 8), (-2, 2)), ((-1, 1), (-2, 2)), (-5, 5),
                    (0., 0., 0.), ((.625, -1.625, 0.), (.625, 0., 0.), (.625, 1.625, 0.))),
}
H_METRES = .2 / 69
MAX_TETS = 150000


def need(value, why):
    if not value:
        raise ValueError(why)


def file_hash(path):
    with Path(path).open("rb") as fp:
        return hashlib.file_digest(fp, "sha256").hexdigest()


def write_json(path, obj):
    with Path(path).open("xb") as fp:
        fp.write((json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode())


def read_json(path):
    p = Path(path)
    need(p.is_file() and not p.is_symlink() and p.stat().st_size <= 256 * 1024, "invalid source manifest")
    return json.loads(p.read_bytes())


def panels(case):
    b, h, c, _, _ = CASES[case]
    # (fixed axis, quarter-coordinate, two increasing-axis intervals, signed normal).
    return [(0,b[0][0],b[1],b[2],-1),(0,b[0][1],b[1],b[2],1),
            (1,b[1][0],b[0],b[2],-1),(1,b[1][1],b[0],b[2],1),
            (2,b[2][0],b[0],b[1],-1),(2,b[2][1],b[0],b[1],1),
            (0,h[0][0],h[1],b[2],1),(0,h[0][1],h[1],b[2],-1),
            (1,h[1][0],h[0],b[2],1),(1,h[1][1],h[0],b[2],-1),
            (1,c[0],b[0],b[2],1),(1,c[1],b[0],b[2],1)]


def seed_rows(case):
    _, _, _, void, region = CASES[case]
    return (np.array([void], dtype="<f8"),
            np.array([tuple(xyz)+(i, -1.) for i, xyz in enumerate(region, 1)], dtype="<f8"))


def face_quality_ceiling(V, F):
    p = V[F]
    a, b, c = p[:,1]-p[:,0], p[:,2]-p[:,0], p[:,2]-p[:,1]
    area = .5 * np.linalg.norm(np.cross(a, b), axis=1)
    s = np.sum(a*a + b*b + c*c, axis=1)
    need(np.all(s > 0) and np.all(area > 0), "degenerate protected source triangle")
    return 6 * (area*np.sqrt(2*s/9))**(2/3) / s


def require_attainable_quality(V, F):
    ceiling = face_quality_ceiling(V, F)
    need(np.isfinite(ceiling).all() and np.min(ceiling) >= .01,
         "protected face makes quality gate unreachable")
    return ceiling


def validate(a, case):
    need(case in CASES and set(a) == set(DT), "invalid source case or roles")
    for k, v in a.items():
        need(v.dtype.str == DT[k] and v.flags.c_contiguous and np.isfinite(v).all(), "invalid source array: "+k)
    V, F, kinds = a["V"], a["F"], a["face_kind"]
    n, m = len(V), len(F)
    need(V.shape == (n,3) and F.shape == (m,3) and n > 0 and m > 0 and
         F.min() >= 0 and F.max() < n and kinds.shape == (m,), "invalid index shape/range")
    need(np.array_equal(a["vertex_id"], np.arange(n)) and np.array_equal(a["face_id"], np.arange(m))
         and np.array_equal(a["VM"], a["vertex_id"]+1) and np.array_equal(a["FM"], a["face_id"]+1),
         "invalid original identity or marker")
    need(len(np.unique(V,axis=0)) == n and len(np.unique(F)) == n and
         len(np.unique(np.sort(F,axis=1),axis=0)) == m and np.equal(4*V,np.round(4*V)).all(),
         "duplicate/unused original geometry or off-lattice source vertex")
    H, R = seed_rows(case)
    need(np.array_equal(H,a["H"]) and np.array_equal(R,a["R"]), "changed hole or region controls")
    _, hole, _, _, _ = CASES[case]
    sum_expected = 0
    for role, (axis, val, i_range, j_range, norm) in enumerate(panels(case), 1):
        fs = F[kinds==role]
        expect = 2*(i_range[1]-i_range[0])*(j_range[1]-j_range[0])
        if role in (5,6):
            expect -= 2*(hole[0][1]-hole[0][0])*(hole[1][1]-hole[1][0])
        sum_expected += expect
        need(len(fs)==expect, "missing or mislabelled source triangles")
        p = V[fs]
        normal = np.cross(p[:,1]-p[:,0], p[:,2]-p[:,0])
        need(np.equal(p[:,:,axis], val/4).all() and np.equal(normal[:,axis]*norm, 1/16).all(),
             "wrong source face support or orientation")
        uv=p[:,:,[k for k in range(3) if k!=axis]]
        lo,hi=uv.min(axis=1),uv.max(axis=1)
        need((lo >= [i_range[0]/4,j_range[0]/4]).all() and (hi <= [i_range[1]/4,j_range[1]/4]).all()
             and (hi-lo==.25).all() and (uv==lo[:,None,:]).all(axis=2).any(axis=1).all()
             and (uv==hi[:,None,:]).all(axis=2).any(axis=1).all(), "changed prescribed cell diagonal or extent")
        if role in (5,6):
            mid=(lo+hi)*.5
            cap=(mid[:,0]>hole[0][0]/4)&(mid[:,0]<hole[0][1]/4)&(mid[:,1]>hole[1][0]/4)&(mid[:,1]<hole[1][1]/4)
            need(not cap.any(), "portal was capped")
    need(m==sum_expected, "extra source faces")
    require_attainable_quality(V,F)
    return a


def make_plc(case):
    need(case in CASES, "unknown source geometry")
    _, hole, _, _, _ = CASES[case]
    faces, roles = [], []
    for role, (axis, val, i_range, j_range, norm) in enumerate(panels(case), 1):
        other = [k for k in range(3) if k != axis]
        def point(i,j):
            p=[0,0,0]; p[axis]=val; p[other[0]]=i; p[other[1]]=j
            return tuple(p)
        for i in range(*i_range):
            for j in range(*j_range):
                # The z portals have no triangles over the open bore.
                if role in (5,6) and hole[0][0] <= i < hole[0][1] and hole[1][0] <= j < hole[1][1]:
                    continue
                ll, hl, hh, lh = point(i,j), point(i+1,j), point(i+1,j+1), point(i,j+1)
                for tri in ((ll,hl,hh),(ll,hh,lh)):
                    faces.append(tri if norm==(1,-1,1)[axis] else (tri[0],tri[2],tri[1]))
                    roles.append(role)
    vertices = sorted({v for tri in faces for v in tri})
    idx = {v:i for i,v in enumerate(vertices)}
    H,R = seed_rows(case)
    V=np.asarray(vertices,dtype="<f8")/4
    F=np.asarray([[idx[v] for v in tri] for tri in faces],dtype="<i8")
    vi=np.arange(len(V),dtype="<i8"); fi=np.arange(len(F),dtype="<i8")
    return validate(dict(V=V,F=F,H=H,R=R,VM=vi+1,FM=fi+1,vertex_id=vi,face_id=fi,
                         face_kind=np.asarray(roles,dtype="<i8")),case)


def save_array(folder, key, a):
    need(isinstance(a,np.ndarray) and a.dtype.kind in "fiu" and a.ndim<=2, "unsupported binary array")
    path=folder/(key+".npy")
    with path.open("xb") as fp:
        np.save(fp,a,allow_pickle=False)
    return dict(file=path.name, shape=list(a.shape), dtype=a.dtype.str, nbytes=a.nbytes, sha256=file_hash(path))


def write_source(out, case):
    out=Path(out).absolute(); out.mkdir(mode=0o700)
    a=make_plc(case)
    rows={k:save_array(out,k,v) for k,v in a.items()}
    manifest=dict(schema="wf3b6b.plc.v1",status="ok",case=case,protocol_sha256=PROTOCOL,
                  units="h",h_metres=H_METRES,source_grid_spacing_h=.25,
                  face_role_names={str(i+1):v for i,v in enumerate(ROLE)},
                  vertex_id_base=0,face_id_base=0,arrays=rows)
    write_json(out/"source.json",manifest)
    return manifest


def read_source(folder, anchor):
    folder=Path(folder).absolute(); mp=folder/"source.json"
    need(len(anchor)==64 and mp.is_file() and not mp.is_symlink() and file_hash(mp)==anchor,
         "source manifest does not match external anchor")
    m=read_json(mp)
    need(m.get("schema")=="wf3b6b.plc.v1" and m.get("status")=="ok" and m.get("protocol_sha256")==PROTOCOL
         and m.get("case") in CASES and set(m["arrays"])==set(DT), "wrong source manifest")
    a={}
    for name, dtype in DT.items():
        row=m["arrays"][name];p=folder/(name+".npy")
        need(row["file"]==p.name and row["dtype"]==dtype and p.is_file() and not p.is_symlink() and
             p.stat().st_size<=4*1024**2 and file_hash(p)==row["sha256"], "unauthorized input array: "+name)
        v=np.load(p,allow_pickle=False)
        need(list(v.shape)==row["shape"] and v.nbytes==row["nbytes"] and v.dtype.str==dtype,
             "source array differs from pinned shape/type")
        a[name]=v
    return m,validate(a,m["case"])


def installed():
    dist=metadata.distribution("libigl")
    need(dist.version=="2.6.1","wrong private libigl version")
    rel="igl/copyleft/tetgen/pyigl_copyleft_tetgen"
    module=Path(dist.locate_file(rel+".abi3.so")); stub=Path(dist.locate_file(rel+".pyi"))
    need(module.resolve().is_relative_to(Path(sys.prefix).resolve()) and
         stub.resolve().is_relative_to(Path(sys.prefix).resolve()), "not in the selected private Python environment")
    need(module.is_file() and stub.is_file() and file_hash(module)==BINARY and file_hash(stub)==STUB,
         "existing TetGen binary or API stub differs from registration")
    ext=importlib.import_module("igl.copyleft.tetgen.pyigl_copyleft_tetgen")
    lib=importlib.import_module("igl.copyleft.tetgen")
    need(Path(ext.__file__).resolve()==module.resolve() and lib.tetrahedralize is ext.tetrahedralize,
         "loaded wrapper is not the pinned installation")
    return lib.tetrahedralize, dict(libigl=dist.version,tetgen="1.6",binary_sha256=BINARY,stub_sha256=STUB)


def write_mesh(src, out, arm, anchor):
    src=Path(src).absolute();out=Path(out).absolute();out.mkdir(mode=0o700)
    state=dict(schema="wf3b6b.mesh.v1",protocol_sha256=PROTOCOL,arm=arm,
               source_sha256=anchor,flags=FLAGS[arm],calls_requested=1)
    stage="source"
    try:
        m,a=read_source(src,anchor);state["case"]=m["case"]
        stage="dependency";tet,dep=installed();state["engine"]=dep
        state["argument_array_sha256"]={k:m["arrays"][k]["sha256"] for k in ("V","F","H","VM","FM","R")}
        write_json(out/"started.json",{**state,"status":"before_single_call"})
        # All optional library side products stay in this new private arm directory.
        stage="engine";previous=Path.cwd()
        try:
            os.chdir(out)
            raw=tet(a["V"],a["F"],a["H"],a["VM"],a["FM"],a["R"],FLAGS[arm])
        finally:
            os.chdir(previous)
        stage="raw-output"
        need(isinstance(raw,tuple) and len(raw)==9, "unexpected original engine return layout")
        rv={name:np.asarray(x) for name,x in zip(OUT,raw[:8],strict=True)}
        need(all(v.dtype.kind in "fiu" and v.ndim<=2 for v in rv.values()), "unexpected raw output type")
        tv,tt=rv["TV"],rv["TT"]
        state["reported_vertex_count"]=len(tv);state["reported_tet_count"]=len(tt)
        need(tv.ndim==2 and tv.shape[1]==3 and tt.ndim==2 and tt.shape[1]==4 and
             0<len(tt)<=MAX_TETS and len(tv)>0, "empty/over-budget/unexpected primary arrays")
        need(sum(v.nbytes for v in rv.values())<=512*1024**2, "raw arrays alone exceed total artifact budget")
        rows={name:save_array(out,name,v) for name,v in rv.items()}
        need(isinstance(raw[-1],(int,np.integer)), "invalid reported region count")
        state.update(status="ok",arrays=rows,num_regions=int(raw[-1]),
                     note="Raw output, unchanged row order/indexing; not a scientific acceptance decision.")
        write_json(out/"mesh.json",state)
        return state
    except Exception as error:
        # A native process crash still leaves started.json and the outer monitor's exit receipt.
        write_json(out/"failure.json",{**state,"status":"failed","stage":stage,"error":type(error).__name__,
                                      "reason":str(error)[:240]})
        raise


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="mode",required=True)
    p=sub.add_parser("source");p.add_argument("newdir",type=Path);p.add_argument("--engineering",action="store_true")
    p=sub.add_parser("mesh");p.add_argument("source",type=Path);p.add_argument("newdir",type=Path)
    p.add_argument("--arm",choices=tuple(FLAGS),required=True);p.add_argument("--source-sha256",required=True)
    args=parser.parse_args();os.umask(0o077)
    if args.mode=="source":
        m=write_source(args.newdir,"engineering" if args.engineering else "registered");name="source.json"
    else:
        m=write_mesh(args.source,args.newdir,args.arm,args.source_sha256);name="mesh.json"
    print(json.dumps({"status":m["status"],"case":m["case"],"receipt":name,
                      "sha256":file_hash(args.newdir/name)},sort_keys=True))


if __name__=="__main__":
    main()

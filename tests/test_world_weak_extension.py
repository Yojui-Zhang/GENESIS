"""Independent nonconfirmation fixtures for WF3b-6a (no E4b data or formal geometries)."""
from itertools import product
import struct

import numpy as np
import pytest
from scipy.sparse import csr_matrix

from scripts import check_world_weak_extension as w


def specimen(boxes):
    """Deterministic clipped boxes with known true ID incidence, not native-generated."""
    points=[];lookup={};tets=[];mats=[]
    def vi(v,tag):
        k=(tag,*v)
        if k not in lookup:
            lookup[k]=len(points);points.append(v)
        return lookup[k]
    for lo,hi,tag in boxes:
        axes=[[lo[d],*[int(i) for i in range(int(np.floor(lo[d]))+1,int(np.ceil(hi[d])))],hi[d]] for d in range(3)]
        for ix in product(*[range(len(s)-1) for s in axes]):
            a=np.array([axes[d][ix[d]] for d in range(3)],float);b=np.array([axes[d][ix[d]+1] for d in range(3)])
            cen=vi(tuple((a+b)/2),tag); corners=[vi(tuple(a+v*(b-a)),tag) for v in w.BITS]
            for d in range(3):
                for high in (0,1):
                    q=high<<d; u=1<<((d+1)%3); v=1<<((d+2)%3)
                    if not high:u,v=v,u
                    for face in ((q,q+u,q+u+v),(q,q+u+v,q+v)):
                        tets.append([cen,*[corners[i] for i in face]]);mats.append(tag)
    t=np.array(tets,np.int32); exterior,_,_=w.face_groups(t[:,1:]);side=np.full(len(t),-1)
    side[exterior]=np.arange(len(exterior))
    return w.Geometry(np.array(points)/34.5-1,t,np.array(mats),side,len(exterior))

def one(x=.07):
    return specimen([([32.,21.,33.],[34+x,48.,34.],0)])


def test_true_topology_and_donor_without_weights():
    t=w.Topology(one());P,host,depth=w.mapping(t,True);I,a,_=w.mapping(t,False)
    assert (a<0).all() and (I!=csr_matrix(np.eye(len(a)))).nnz==0 and (host>=0).any()
    assert (depth[host>=0]>0).all() and (host[t.fixed|t.healthy]<0).all() and (t.fixed&~t.healthy).any()
    assert np.array_equal(P@t.nodes,t.nodes)
    probe=(t.nodes[:,0]-34.)**2
    assert np.max(abs(P@probe-probe))>=1
    for i in np.flatnonzero(host>=0):
        start=t.inc[i]; C=set(start);seen=set(start)
        for d in range(int(depth[i])+1):
            choices=[]
            for p in sorted(C):
                if t.strong[p] and (22<=t.base[p,1]<47):
                    parents=t.cells[p][w.qshape(t.nodes[i]-t.base[p])!=0]
                    if np.all(t.healthy[parents]&~t.fixed[parents]):choices.append(p)
            if choices: assert min(choices)==host[i] and d==depth[i];break
            C={j for p in C for j in t.adj[p] if j not in seen and 22<=t.base[j,1]<47};seen |= C


def test_inactive_and_duplicate_material_coordinates_do_not_join():
    t=w.Topology(one(.22));P,h,_=w.mapping(t,True);assert (h==-1).all() and (P.diagonal()==1).all()
    z=w.Topology(specimen([([32.,21.,33.],[33.07,48.,34.],0),([33.18,21.,33.],[36.,48.,34.],1)]))
    a=np.unique(z.cells[z.pm==0]);b=np.unique(z.cells[z.pm==1])
    assert not set(a)&set(b) and set(map(tuple,z.nodes[a]))&set(map(tuple,z.nodes[b]))
    p,hh,_=w.mapping(z,True)
    assert (z.nmat[p.nonzero()[0]]==z.nmat[p.nonzero()[1]]).all()

@pytest.mark.parametrize("fault",["flipped","duplicate_tet","different_material","bad_surface","unmatched_id","inf","bad_units"])
def test_invalid_topology(fault,tmp_path):
    g=one(.17)
    if fault=="flipped":g.tet[0,[1,2]]=g.tet[0,[2,1]]
    if fault=="duplicate_tet":g.tet[0]=g.tet[1]
    if fault=="different_material":g.mat[0]=127
    if fault=="bad_surface":g.side[:]=-1
    if fault=="unmatched_id":
        i,j=next((k,1) for k,v in enumerate(g.side) if v==-1)
        g.x=np.vstack((g.x,g.x[g.tet[i,j]]));g.tet[i,j]=len(g.x)-1
    if fault=="inf":g.x[0,0]=np.inf
    if fault=="bad_units":
        f=tmp_path/"g.bin";f.write_bytes(b"WF6AG001"+struct.pack(">4I2d",4,1,4,0,1.,w.H))
        with pytest.raises(ValueError,match="units"):w.load_geometry(f)
        return
    with pytest.raises(ValueError):w.Topology(g)

def test_no_stiff_material_refuses_and_no_donor_may_borrow_grip():
    t=w.Topology(specimen([([37.25,31,31],[37.30,32,32],0)]))
    with pytest.raises(ValueError,match="no legal strong host"):w.mapping(t,True)
    t=w.Topology(specimen([([32.,21.,33.],[33.05,23.,34.],0)]))
    # Every strong host touching this free layer includes gripped rows; a weak
    # corner at y=23 may use only nonzero y=23 parents, never gripped ones.
    p,h,_=w.mapping(t,True)
    for i in np.flatnonzero(h>=0):
        assert not t.fixed[p.indices[p.indptr[i]:p.indptr[i+1]]].any()

def test_malformed_masks_and_affine_but_cross_gap_rows_are_refused():
    t=w.Topology(one());p,h,_=w.mapping(t,True);i=np.flatnonzero(h>=0)[0]
    bad=p.copy();bad.data[bad.indptr[i]]+=.125
    with pytest.raises(ValueError):w.check_mapping(t,bad,h)
    h2=h.copy();h2[np.flatnonzero(t.healthy)[0]]=99
    with pytest.raises(ValueError):w.check_mapping(t,p,h2)

@pytest.mark.parametrize("arm",[False,True])
def test_reference_true_lateral_load_real_solve_and_zero(arm):
    t=w.Topology(one()); P,host,_=w.mapping(t,arm)
    geom=w.footprint(t,"active");f=w.loading(t,"active");K=w.stiffness(t)
    assert np.linalg.norm(f)>0 and np.linalg.norm(f.sum(0))<1e-9 and np.max(abs(f[:,1]))==0
    u,ku,m=w.projected_solve(t,K,P,host,f); mo,real,surf,_=w.measure(t,u,"active")
    x0,x1=geom[0];area=np.prod((x1-x0)[[0,2]]*w.H);eps=2e-6/(25*w.H)
    expected=(w.LA+2*w.MU)*eps*area
    assert abs(m["reaction"]/expected-1)<1e-5 and abs(m["energy"]/(expected*1e-6)-1)<1e-5
    assert mo["analytic_u_rel"]<1e-5 and mo["grip_trace_max"]<=1e-18 and m["residual"]<=1e-8
    assert m["balance"]<=1e-6 and m["work_error"]<=1e-6 and surf.shape[1]==3 and real.shape[1:]==(5,3)
    wrong,_,_=w.projected_solve(t,K,P,host,f*0)
    assert np.linalg.norm(wrong-u)/np.linalg.norm(u)>1e-3
    z,zk,zm=w.projected_solve(t,K,P,host,f,zero=True)
    assert not z.any() and not zk.any() and zm["energy"]==zm["reaction"]==0

def test_zero_reference_separate():
    r=w.relative([1.,0.],[0.,0.]);assert r["zero_reference"] and r["rel"] is None and r["abs"]==1 and not w.relok(r)
    assert w.relok(w.relative([0],[0]))


def test_shared_original_faces_across_distinct_materials_do_not_weld():
    geom=specimen([([32.,31.,33.],[33.,32.,34.],0),([33.,31.,33.],[34.,32.,34.],1)])
    unique,rev=np.unique(geom.x,axis=0,return_inverse=True)
    geom.tet=rev.ravel()[geom.tet];geom.x=unique
    t=w.Topology(geom)
    assert len(t.edges)==0 and len(t.nodes)==16 and len(np.unique(t.nodes,axis=0))==12

def test_independent_original_ray_distinguishes_inner_from_outer_overlap():
    def mk(inner):
        x=[];tri=[]
        for at in [inner,.55]:
            n=len(x);x.extend([[at,-.2,-.2],[at,.2,-.2],[at,.2,.2],[at,-.2,.2]])
            tri.extend(((n,n+1,n+2),(n,n+2,n+3)))
        return w.bore_x_hit(x,tri,[0,0])
    assert np.allclose(mk(.27),(.027,.055)) and np.allclose(mk(.35),(.035,.055))

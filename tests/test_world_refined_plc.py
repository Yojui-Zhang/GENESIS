"""Nonconfirm engineering fixtures for the independent frozen geometry evaluator."""
import itertools
import json
from fractions import Fraction
from pathlib import Path
import numpy as np
import pytest
from scripts import check_world_refined_plc as g

SMALL=g.Domain((-2,2),(-4,4),(-1,1),(-1,0),(-1,1),(-2,2))


def grid(d,fill=False):
    cells=[]
    for i,j,k in itertools.product(range(*d.x),range(*d.y),range(*d.z)):
        if not fill and d.hx[0]<=i<d.hx[1] and d.hy[0]<=j<d.hy[1]:continue
        for perm in itertools.permutations(range(3)):
            p=[i,j,k];tet=[tuple(p)]
            for axis in perm:p[axis]+=1;tet.append(tuple(p))
            inversions=sum(perm[a]>perm[b] for a,b in itertools.combinations(range(3),2))
            if inversions%2:tet[1],tet[2]=tet[2],tet[1]
            cells.append(tet)
    xyz=sorted({p for c in cells for p in c});mp={v:i for i,v in enumerate(xyz)}
    v=np.array(xyz,dtype=float)/4;t=np.array([[mp[p] for p in c] for c in cells],dtype=np.int64)
    cy=v[t][:,:,1].mean(axis=1);reg=np.where(cy<d.grip[0]*.25,1,np.where(cy>d.grip[1]*.25,3,2))
    return v,t,reg


@pytest.fixture
def toy():return (*grid(SMALL),g.reference_plc(SMALL))


def test_hand_mesh_oriented_hollow_material_and_sections(toy):
    v,t,r,src=toy;raw,interior=g.audit(v,t,r,src,SMALL,.25)
    assert raw["status"]=="pass" and all(raw["gates"].values())
    assert raw["faces"]["exterior_topology"]["euler"]==0
    assert raw["faces"]["material_components"]==1 and len(interior[1])==len(t)
    assert raw["geometry"]["section_y0_low_high_x_area_h2"]==[.125,.25]
    assert raw["faces"]["roles"][10]["matched"]==raw["faces"]["roles"][10]["original"]


def test_all_reversed_once_and_reindexed_vertices(toy):
    v,t,r,src=toy; rev=np.arange(len(v)-1,-1,-1)
    a,_=g.audit(v[rev],rev[t[:,[0,2,1,3]]],r[:,None],src,SMALL,.25)
    assert a["status"]=="pass" and a["raw_orientation"]["whole_arm_swap"]


def test_one_reversed_tet_not_repaired(toy):
    v,t,r,s=toy;t=t.copy();t[2]=t[2,[0,2,1,3]]
    with pytest.raises(ValueError,match="mixed or zero"):g.audit(v,t,r,s,SMALL,1)


def test_duplicate_tet_and_aliased_vertex_not_accepted(toy):
    v,t,r,s=toy
    with pytest.raises(ValueError,match="repeated"):g.audit(v,np.vstack([t,t[5]]),np.r_[r,r[5]],s,SMALL,1)
    with pytest.raises(ValueError,match="coincident"):g.audit(np.vstack([v,v[5]]),t,r,s,SMALL,1)


def test_all_candidates_hole_through_exact_not_labeled_void():
    v,t,r=grid(SMALL,fill=True)
    a,_=g.audit(v,t,r,g.reference_plc(SMALL),SMALL,1)
    assert a["status"]=="hold" and a["void"]["positive_intersections"]>0
    assert not a["gates"]["all_exact_original_outer_faces_no_extras"] and not a["gates"]["single_closed_oriented_genus_one_shell"]


def test_missing_tet_and_reversed_external_ref_are_not_harmless(toy):
    v,t,r,(rv,rf,lab)=toy; a,_=g.audit(v,t[1:],r[1:],(rv,rf,lab),SMALL,1)
    assert not a["gates"]["all_exact_original_outer_faces_no_extras"] and not a["gates"]["volume_and_all_three_physical_regions"]
    rf=rf.copy();rf[0]=rf[0,::-1]
    b,_=g.audit(v,t,r,(rv,rf,lab),SMALL,1)
    assert not b["gates"]["all_exact_original_outer_faces_no_extras"]


def test_clamp_requires_two_correct_owners_and_tr_not_tm(toy):
    v,t,r,(rv,rf,l)=toy; rr=np.where(r==1,3,np.where(r==3,1,2))
    a,_=g.audit(v,t,rr,(rv,rf,l),SMALL,1)
    assert not a["gates"]["all_regions_and_labels_exact"] and not a["gates"]["both_registered_interfaces_geometrically_two_sided"]
    f=rf.copy();k=np.flatnonzero(l==11)[0];f[k]=f[k,::-1]
    b,_=g.audit(v,t,r,(rv,f,l),SMALL,1);assert not b["gates"]["both_registered_interfaces_geometrically_two_sided"]
    c,_=g.audit(v,t,np.arange(len(v)),(rv,rf,l),SMALL,1)
    assert not c["gates"]["all_regions_and_labels_exact"]


def test_outside_latent_vertex_cannot_certify_through_z_test(toy):
    v,t,r,s=toy;a,_=g.audit(np.vstack([v,[1.125,0.,1.125]]),t,r,s,SMALL,1)
    assert not a["gates"]["finite_in_closed_outer_box"] and a["void"]["positive_intersections"] is None


def test_exact_infinity_bound_not_euclidean_or_requested_volume(toy):
    v,t,r,s=toy
    a,_=g.audit(v,t,r,s,SMALL,.24999999999999997)
    assert not a["gates"]["every_actual_dinf_within_arm_cap"]
    assert a["quality"]["diameter_euclidean"]["max"]>a["quality"]["diameter_infinity"]["max"]


def test_real_positive_hole_intersection_vertices_and_centroid_out():
    t=np.array([[-1.,0,-.5],[-1,.5,-.5],[-1,-.5,.5],[1.75,0,0]])
    assert all(not (.5<q[0]<1.5 and -1<q[1]<1) for q in [*t,t.mean(axis=0)])
    # Cross-sectional similarity relative to the known 7/4 x-apex; explicit 3D volume, not a bounding box.
    assert abs(g.exact_det(t))/6==Fraction(11,48)
    assert Fraction(11,48)*(Fraction(5,11)**3-Fraction(1,11)**3)==Fraction(31,1452)
    assert g.hole_hit_exact(t)


def test_exact_hole_face_vertex_corner_tangency_and_ulp_positive():
    face=np.array([[.5,0,0],[.5,.5,0],[.5,0,.5],[-.5,0,0]])
    tip=np.array([[-.5,0,0],[-.5,.5,0],[-.5,0,.5],[.5,0,.125]])
    corner=np.array([[.25,-.75,0],[.75,-1.25,0],[.25,-1.25,-.5],[.25,-1.25,.5]])
    for t in (face,tip,corner):assert g.exact_det(t)!=0 and not g.hole_hit_exact(t)
    tip[-1,0]=np.nextafter(.5,1.);assert g.hole_hit_exact(tip)
    corner[0,1]=np.nextafter(-.75,1.);assert g.hole_hit_exact(corner)


def test_thin_protected_face_makes_minimum_q_impossible():
    t=np.array([[0.,0,0],[1,0,0],[0,1,0]]);A,B,C=t
    p=(1-2**-20)*(A+B)/2+2**-20*C
    tri=[np.array([A,B,p]),np.array([B,C,p]),np.array([C,A,p])]
    assert sum(np.linalg.norm(np.cross(z[1]-z[0],z[2]-z[0]))/2 for z in tri)==.5
    assert g.facet_q_upper(tri[0])<.01 and g.facet_q_upper(t)>.01
    assert not g.q_pass_exact(np.array([[0.,0.,0],[1.,0,0],[0,1.,0],[0.,0,2.**-40]]))


def base_and_star():
    v=np.array([[0.,0.,0.],[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]])
    w=np.vstack([v,[.25]*3])
    return v,np.array([[0,1,2,3]]),w,np.array([[4,*f] for f in [(0,1,2),(0,1,3),(0,2,3),(1,2,3)]])


def test_reference_hat_true_tetra_star_and_actual_corner_values():
    v,t,w,f=base_and_star()
    a=g.new_hat((v,t,[]),(w,f,[4]));assert a["status"]=="pass" and a["witness"]["residual"]==1
    assert a["witness"]["exact_barycentric_as_float"]==[.25]*4 and a["witness"]["fine_hat_at_coarse_corners"]==[0]*4
    assert len(a["witness"]["fine_incident_tets"])==4
    assert g.hat_value(w,f,np.arange(4),4,np.array([.125,.125,.125]))==Fraction(1,2)
    assert g.hat_value(w,f,np.arange(4),4,np.array([2.,2.,2.]))==0


def test_renumbered_mesh_unused_ghost_and_face_only_node_not_new_hat():
    v,t,w,f=base_and_star()
    assert g.new_hat((v,t,[]),(v[::-1],3-t,[]))["status"]=="hold"
    a=g.new_hat((v,t,[]),(w,t,[4]));assert not a["central_count_increased"] and a["witness"] is None
    w[-1]=[.25,.25,0];f=np.array([[0,1,4,3],[0,2,4,3],[1,2,4,3]])
    b=g.new_hat((v,t,[]),(w,f,[4]));assert b["central_count_increased"] and b["witness"] is None


def write_src(folder,mut=""):
    v,f,r=g.reference_plc(g.ENG)
    if mut=="reverse":f[0]=f[0,::-1]
    if mut=="missing":f=f[1:];r=r[1:]
    if mut=="wrong_role":r[0]=8
    if mut=="opposite_diagonal":
        a,b,c=f[0];p,q,z=f[1];assert a==p
        shared=set(f[0])&set(f[1]);other=sorted((set(f[0])|set(f[1]))-shared);s=sorted(shared)
        f[0]=[*other,s[0]];f[1]=[*other,s[1]]
    num=len(v);m=len(f);rows=dict(V=v,F=f,face_kind=r,VM=np.arange(num)+1,FM=np.arange(m)+1,
        vertex_id=np.arange(num),face_id=np.arange(m),H=np.array([[0.,0.,0.]]),
        R=np.array([[.625,-1.625,0.,1,-1],[.625,0.,0.,2,-1],[.625,1.625,0.,3,-1]]))
    if mut=="marker":rows["FM"][1]=1
    meta={}
    for k,a in rows.items():
        fn=folder/(k+".npy");np.save(fn,a,allow_pickle=False)
        meta[k]=dict(file=fn.name,sha256=g.Hfile(fn),shape=list(a.shape),dtype=a.dtype.str,nbytes=a.nbytes)
    (folder/"source.json").write_text(json.dumps(dict(schema="wf3b6b.plc.v1",protocol_sha256=g.P_SHA,units="h",h_metres=g.H,source_grid_spacing_h=.25,case="engineering",status="ok",arrays=meta)))


@pytest.mark.parametrize("mut",["","reverse","missing","wrong_role","opposite_diagonal","marker"])
def test_independent_protected_input_and_source_id_checks(tmp_path,mut):
    write_src(tmp_path,mut)
    if mut:
        with pytest.raises(ValueError):g.match_source(tmp_path,g.ENG)
    else:
        *_,out=g.match_source(tmp_path,g.ENG);assert out["non_solver_reference"] and sum(out["role_counts"])==out["original_faces"]

def test_raw_new_hat_not_certified_for_a_corrupt_material_domain(toy):
    v,t,r,src=toy
    broken,_=g.audit(v,t[1:],r[1:],src,SMALL,1)
    assert not g.domain_qualified(broken["gates"])
    only_d,_=g.audit(v,t,r,src,SMALL,.24)
    assert only_d["status"]=="hold" and g.domain_qualified(only_d["gates"])

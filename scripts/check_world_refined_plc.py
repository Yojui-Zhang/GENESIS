"""WF3b-6b: independent, geometry-only PLC evidence. No mesh generator imports."""
import argparse
from dataclasses import dataclass
from fractions import Fraction as Q
from functools import lru_cache
import hashlib
import itertools
import json
import math
from pathlib import Path

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree

H = .2 / 69.
EDGES = tuple(itertools.combinations(range(4), 2))
OUT = np.array(((1, 2, 3), (0, 3, 2), (0, 1, 3), (0, 2, 1)))
PERM = np.array([0, 2, 1, 3])
LIM = 150000
P_SHA = "4ead1ba2012cc1cf1a0f2d2fcd754f02857bb0a612ebc26ddbac652adfc0393a"


def must(p, m):
    if not p:
        raise ValueError(m)


def enc(o):
    return (json.dumps(o, sort_keys=True, ensure_ascii=True, allow_nan=False,
                       separators=(",", ":")) + "\n").encode()


def write_new(p, o):
    with Path(p).open("xb") as f:
        f.write(enc(o))


def Hfile(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


@dataclass(frozen=True)
class Domain:
    # Integer quarter-h units. Distinct formal and nonconfirm domains.
    x: tuple = (-8, 8)
    y: tuple = (-58, 58)
    z: tuple = (-4, 4)
    hx: tuple = (2, 6)
    hy: tuple = (-4, 4)
    grip: tuple = (-50, 50)

    def expected(self):
        x,y,z,hx,hy,g = [np.array(v)*.25 for v in (self.x,self.y,self.z,self.hx,self.hy,self.grip)]
        lx,ly,lz,wx,wy = [b-a for a,b in (x,y,z,hx,hy)]
        vb,vh=lx*ly*lz,wx*wy*lz
        com=(vb*np.array([x.mean(),y.mean(),z.mean()])-vh*np.array([hx.mean(),hy.mean(),z.mean()]))/(vb-vh)
        return dict(volume=float(vb-vh), centroid_h=com.tolist(),
                    region_volume=[float((g[0]-y[0])*lx*lz),float((g[1]-g[0])*lx*lz-vh),float((y[1]-g[1])*lx*lz)],
                    areas=list(map(float,[ly*lz,ly*lz,lx*lz,lx*lz,lx*ly-wx*wy,lx*ly-wx*wy,
                                          wy*lz,wy*lz,wx*lz,wx*lz,lx*lz,lx*lz])),
                    section_x_low_high=[float((hx[0]-x[0])*lz),float((x[1]-hx[1])*lz)])


FORM=Domain()
ENG=Domain((-4,4),(-8,8),(-2,2),(-1,1),(-2,2),(-5,5))


def reference_plc(d):
    """Generate external/void/interface oriented facets from analytic plane equations, with no source IDs."""
    faces=[]; labels=[]
    desc=[(0,d.x[0],d.y,d.z,-1),(0,d.x[1],d.y,d.z,1),(1,d.y[0],d.x,d.z,-1),
          (1,d.y[1],d.x,d.z,1),(2,d.z[0],d.x,d.y,-1),(2,d.z[1],d.x,d.y,1),
          (0,d.hx[0],d.hy,d.z,1),(0,d.hx[1],d.hy,d.z,-1),(1,d.hy[0],d.hx,d.z,1),
          (1,d.hy[1],d.hx,d.z,-1),(1,d.grip[0],d.x,d.z,1),(1,d.grip[1],d.x,d.z,1)]
    for role,(axis,t,aa,bb,want) in enumerate(desc,1):
        a,b=[k for k in range(3) if k!=axis]
        for i in range(*aa):
            for j in range(*bb):
                if axis==2 and d.hx[0]<=i<d.hx[1] and d.hy[0]<=j<d.hy[1]:continue
                quad=[]
                for di,dj in ((0,0),(1,0),(1,1),(0,1)):
                    v=[0,0,0];v[axis]=t;v[a]=i+di;v[b]=j+dj;quad.append(tuple(v))
                for u,v,w in ((0,1,2),(0,2,3)):
                    if want != (-1 if axis==1 else 1):v,w=w,v
                    faces.append((quad[u],quad[v],quad[w]));labels.append(role)
    xyz=np.array(sorted({p for f in faces for p in f}),np.float64)
    lookup={tuple(x):i for i,x in enumerate(xyz)}
    f=np.array([[lookup[p] for p in row] for row in faces],np.int64)
    return xyz*.25,f,np.asarray(labels,np.int64)


def facekeys(f,n):
    s=np.sort(f,axis=1)
    return (s[:,0]*n+s[:,1])*n+s[:,2]


def signs(f):
    return np.where((f[:,0]>f[:,1])^(f[:,0]>f[:,2])^(f[:,1]>f[:,2]),-1,1)


def grouped(k):
    order=np.argsort(k,kind="stable")
    ks=k[order]
    s=np.r_[0,np.flatnonzero(ks[1:]!=ks[:-1])+1]; count=np.diff(np.r_[s,len(k)])
    return order,ks[s],s,count


def mesh_array(folder,meta,key):
    p=Path(folder)/(key+".npy"); item=meta["arrays"][key]
    must(p.is_file() and not p.is_symlink() and p.name==item["file"] and
         p.stat().st_size<=512*1024**2 and Hfile(p)==item["sha256"],"raw array integrity: "+key)
    a=np.load(p,mmap_mode="r",allow_pickle=False)
    must(a.dtype.kind in "iuf" and list(a.shape)==item["shape"] and a.dtype in
         [np.dtype(item["dtype"])] and a.nbytes==item["nbytes"],"raw array shape/type: "+key)
    return a


def coord_map(ref,v):
    lookup={tuple(r):i for i,r in enumerate(v)}
    must(len(lookup)==len(v),"coincident coordinates with distinct vertex IDs")
    z=np.array([lookup.get(tuple(row),-1) for row in ref],dtype=np.int64)
    must(np.all(z>=0),"missing exact original vertex")
    return z


def match_source(folder,d):
    folder=Path(folder); meta=json.loads((folder/"source.json").read_bytes())
    must(meta.get("schema")=="wf3b6b.plc.v1" and meta.get("protocol_sha256")==P_SHA and meta.get("units")=="h" and meta.get("h_metres")==H and meta.get("source_grid_spacing_h")==.25 and meta["status"]=="ok" and meta["case"]==("registered" if d==FORM else "engineering"),"wrong PLC source/status")
    arrays={k:mesh_array(folder,meta,k) for k in ("V","F","H","VM","FM","R","vertex_id","face_id","face_kind")}
    v=arrays["V"];f=arrays["F"];kind=arrays["face_kind"].reshape(-1)
    r,rf,rl=reference_plc(d); must(v.shape==r.shape and v.dtype==np.dtype("float64") and f.shape==rf.shape and
                                  f.dtype.kind in "iu" and f.min()>=0 and f.max()<len(v),"source V/F count, dtype, or bad index")
    take=coord_map(r,v); mapped=take[rf];n=len(v)
    ka=facekeys(f,n);kb=facekeys(mapped,n);oa=np.argsort(ka);ob=np.argsort(kb)
    must(len(np.unique(ka))==len(ka) and np.array_equal(ka[oa],kb[ob]) and
         np.array_equal(signs(f)[oa],signs(mapped)[ob]) and np.array_equal(kind[oa],rl[ob]),"source faces/directions/roles differ")
    for key,num,delta in [("vertex_id",len(v),0),("face_id",len(f),0),("VM",len(v),1),("FM",len(f),1)]:
        a=arrays[key];must(a.dtype.kind in "iu" and np.array_equal(a.reshape(-1),np.arange(num)+delta),"source identity: "+key)
    holes=([[1.,0.,0.]] if d==FORM else [[0.,0.,0.]])
    region=([[0.,-13.5,0.],[-1.,0.,0.],[0.,13.5,0.]] if d==FORM else [[.625,-1.625,0.],[.625,0.,0.],[.625,1.625,0.]])
    rr=np.column_stack((region,[1.,2.,3.],[-1.,-1.,-1.]))
    must(np.array_equal(arrays["H"],holes) and np.array_equal(arrays["R"],rr),"hole/region seeds or regional volume changed")
    return r,rf,rl,dict(non_solver_reference=True,original_vertices=len(r),original_faces=len(rf),
                        role_counts=np.bincount(rl,minlength=13)[1:].tolist(),source_receipt_sha256=Hfile(folder/"source.json"))


@lru_cache(maxsize=96000)
def rat(v):
    return Q.from_float(float(v))


def det3(a,b,c):
    return a[0]*(b[1]*c[2]-b[2]*c[1])-a[1]*(b[0]*c[2]-b[2]*c[0])+a[2]*(b[0]*c[1]-b[1]*c[0])


def rows_q(p):
    return [tuple(rat(x) for x in a) for a in p]


def sub(a,b):
    return tuple(x-y for x,y in zip(a,b,strict=True))


def exact_det(p):
    p=rows_q(p);return det3(*(sub(a,p[0]) for a in p[1:]))


def orient(p):
    a,b,c=(p[:,j,:]-p[:,0,:] for j in (1,2,3))
    out=np.einsum("ij,ij->i",a,np.cross(b,c))
    bound=128*np.finfo(float).eps*np.max(abs(a),axis=1)*np.max(abs(b),axis=1)*np.max(abs(c),axis=1)
    for i in np.flatnonzero(abs(out)<=bound):
        z=exact_det(p[i]); out[i]=float(z)
        must(not z or out[i]!=0,"underflow in tet volume")
    return out


def clip(poly,axis,bound,side):
    if not poly:return []
    ans=[];a=poly[-1];va=side*(a[axis]-bound)
    for b in poly:
        vb=side*(b[axis]-bound)
        if (va<0)!=(vb<0):
            u=va/(va-vb);ans.append(tuple(a[i]+u*(b[i]-a[i]) for i in (0,1)))
        if vb>=0:ans.append(b)
        a,va=b,vb
    return ans


def area2(poly):
    return abs(sum(a[0]*b[1]-a[1]*b[0] for a,b in zip(poly,poly[1:]+poly[:1])))


def hole_hit_exact(p,d=FORM):
    points=sorted(set((rat(a[0]),rat(a[1])) for a in p))
    def part(it):
        h=[]
        for v in it:
            while len(h)>1:
                a,b=h[-2:]
                if (b[0]-a[0])*(v[1]-a[1])-(b[1]-a[1])*(v[0]-a[0])>0:break
                h.pop()
            h.append(v)
        return h
    hull=part(points)[:-1]+part(reversed(points))[:-1]
    for axis,bound,side in [(0,d.hx[0],1),(0,d.hx[1],-1),(1,d.hy[0],1),(1,d.hy[1],-1)]:
        hull=clip(hull,axis,Q(bound,4),side)
    return bool(len(hull)>=3 and area2(hull)>0)


def cross_section(p,d):
    # A tet coplanar on its highest y contributes; a tet with 0=min y does not.
    y=p[:,:,1];ix=np.flatnonzero((y.min(axis=1)<0)&(y.max(axis=1)>=0))
    sums=[[],[]]
    for idx in ix:
        t=p[idx]; points=[tuple(t[k,[0,2]]) for k in range(4) if t[k,1]==0]
        for i,j in EDGES:
            if t[i,1]*t[j,1]<0:
                a,b=t[i],t[j];k=-a[1]/(b[1]-a[1]);points.append(tuple((a+k*(b-a))[[0,2]]))
        points=list(set(points))
        if len(points)<3:continue
        mx,my=np.mean(points,axis=0)
        poly=sorted(points,key=lambda xy:math.atan2(xy[1]-my,xy[0]-mx))
        for k,(cut,s) in enumerate([(d.hx[0]*.25,-1),(d.hx[1]*.25,1)]):
            pg=clip(poly,0,cut,s);sums[k].append(.5*float(area2(pg)))
    return [math.fsum(vv) for vv in sums]


def q_pass_exact(t):
    pp=rows_q(t);D=abs(det3(*(sub(s,pp[0]) for s in pp[1:])))
    S=sum((pp[i][k]-pp[j][k])**2 for i,j in EDGES for k in range(3))
    # (12*(3V)^(2/3))^3 >= (.01*S)^3; 3V = D/2.
    return 1728*(D/2)**2*100**3 >= S**3


def facet_q_upper(t):
    a,b,c=t;A=np.linalg.norm(np.cross(b-a,c-a))*.5
    S=sum(float(np.dot(x-y,x-y)) for x,y in [(a,b),(b,c),(c,a)])
    return 0. if S==0 else float(6*(A*np.sqrt(2*S/9))**(2/3)/S)


def graph_components(n,i,j):
    if n<1:return 0
    a=coo_matrix((np.ones(len(i),dtype=np.uint8),(i,j)),shape=(n,n)).tocsr()
    return int(connected_components(a,directed=False,return_labels=False))


def surface_checks(f,n):
    if not len(f):return dict(faces=0,components=0,euler=None,all_edges_opposite_twice=False)
    e=f[:,[(0,1),(1,2),(2,0)]].reshape(-1,2)
    key=e.min(axis=1)*n+e.max(axis=1);order,unique,s,c=grouped(key);tw=s[c==2]
    k0,k1=order[tw],order[tw+1];op=(e[k0,0]==e[k1,1])&(e[k0,1]==e[k1,0])
    return dict(faces=len(f),vertices=len(np.unique(f)),edges=len(unique),euler=int(len(np.unique(f))-len(unique)+len(f)),
                components=graph_components(len(f),k0//3,k1//3),all_edges_opposite_twice=bool(np.all(c==2) and np.all(op)))


def fraction_close(v,target):
    v=np.asarray(v); target=np.asarray(target)
    return bool(np.all(abs(v-target)<=1e-9*abs(target)))


def used_interior(v,t,d,srcids):
    used=np.zeros(len(v),dtype=bool);used[t.ravel()]=True
    inside=used.copy()
    for j,(a,b) in enumerate((d.x,d.y,d.z)):inside&=(v[:,j]>.25*a)&(v[:,j]<.25*b)
    x,y=v[:,:2].T
    inside&=((x<d.hx[0]*.25)|(x>d.hx[1]*.25)|(y<d.hy[0]*.25)|(y>d.hy[1]*.25))
    inside[srcids]=False
    central=inside&(y>d.grip[0]*.25)&(y<d.grip[1]*.25)
    thin=central&(x>d.hx[1]*.25)&(y>d.hy[0]*.25)&(y<d.hy[1]*.25)
    return central,dict(used=int(used.sum()),unused=int((~used).sum()),all_material_interior_non_plc=int(inside.sum()),
                       central_non_plc=int(central.sum()),low_interior_non_plc=int((inside&(y<d.grip[0]*.25)).sum()),
                       high_interior_non_plc=int((inside&(y>d.grip[1]*.25)).sum()),thin_wall_new_interior=int(thin.sum()),
                       thin_wall_min_normalized=v[thin].min(axis=0).tolist() if thin.any() else None,
                       thin_wall_max_normalized=v[thin].max(axis=0).tolist() if thin.any() else None)


def audit(v,t,tr,ref,d,dlim):
    v=np.asarray(v);t=np.asarray(t)
    must(t.ndim==2 and t.shape[1]==4 and 0<len(t)<=LIM and t.dtype.kind in "iu","bad/over-limit tetrahedron array")
    must(v.ndim==2 and v.shape[1]==3 and 4<=len(v)<=4*LIM and v.dtype==np.dtype("float64") and
         np.isfinite(v).all() and t.min()>=0 and t.max()<len(v),"bad vertex array/index")
    r,rf,roles=ref; target=d.expected();n=len(v); t=np.asarray(t,dtype=np.int64)
    z=coord_map(r,v);mf=z[rf];want=facekeys(mf,n);wsgn=signs(mf)
    must(len(np.unique(np.sort(t,axis=1),axis=0))==len(t),"repeated tetrahedron")
    p=v[t]; det=orient(p);pos,neg,zero=map(int,[(det>0).sum(),(det<0).sum(),(det==0).sum()])
    must(not zero and not (pos and neg),"mixed or zero tetrahedron orientation: positive=%d negative=%d zero=%d"%(pos,neg,zero))
    if neg:t=t[:,PERM];p=v[t]
    vols=abs(det)/6; total=float(vols.sum())
    must(np.isfinite(total) and total>0,"invalid volume")
    gates={}; out=dict(path="TV/TT incidence and coordinates, not engine face or point markers",tetrahedra=len(t),vertices=n,
                       raw_orientation={"positive":pos,"negative":neg,"zero":zero,"whole_arm_swap":bool(neg)})
    low=np.array([d.x[0],d.y[0],d.z[0]])*.25;hi=np.array([d.x[1],d.y[1],d.z[1]])*.25
    gates["finite_in_closed_outer_box"]=bool(((v>=low)&(v<=hi)).all())
    ymin=p[:,:,1].min(axis=1); ymax=p[:,:,1].max(axis=1);glo,ghi=np.asarray(d.grip)*.25
    cross=((ymin<glo)&(ymax>glo))|((ymin<ghi)&(ymax>ghi))
    reg=np.where(ymax<=glo,1,np.where(ymin>=ghi,3,2))
    tr=np.asarray(tr)
    tr_ok=tr.shape in ((len(t),),(len(t),1)) and tr.dtype.kind in "iuf" and np.isfinite(tr).all()
    label_ok=(tr.reshape(-1)==reg) if tr_ok else np.zeros(len(t),dtype=bool)
    gates["no_interface_crossing"]=not bool(cross.any())
    counts=np.bincount(reg,minlength=4)[1:]
    gates["all_regions_and_labels_exact"]=bool((counts>0).all() and label_ok.all())
    out["regions"]={"geometric_tet_counts":counts.tolist(),"crossing_tets":int(cross.sum()),"tr_mismatches":int((~label_ok).sum())}
    f=t[:,OUT].reshape(-1,3); fs=signs(f);own=np.repeat(np.arange(len(t)),4)
    order,unique,s,c=grouped(facekeys(f,n)); bnd=f[order[s[c==1]]];tw=s[c==2];a=order[tw];b=order[tw+1]
    gates["all_internal_faces_pair_oppositely"]=bool(np.all(c<=2) and np.all(fs[a]==-fs[b]))
    nodes=graph_components(len(t),own[a],own[b]);gates["one_connected_material"]=nodes==1
    boundary=surface_checks(bnd,n); gates["single_closed_oriented_genus_one_shell"]=bool(boundary["all_edges_opposite_twice"] and boundary["components"]==1 and boundary["euler"]==0)
    # Never use a generator-provided TF, original-face marker, or point-label match as an incidence certificate.
    j=np.searchsorted(unique,want);slot=np.minimum(j,len(unique)-1);hits=(j<len(unique))&(unique[slot]==want)
    num=np.where(hits,c[slot],0);first=order[s[slot]];sec=order[np.minimum(s[slot]+1,len(order)-1)]
    exterior=roles<=10;out_ok=(num==1)&(fs[first]==wsgn)
    gates["all_exact_original_outer_faces_no_extras"]=bool(out_ok[exterior].all() and len(bnd)==int(exterior.sum()))
    minus_side=np.where(roles==11,1,2);plus_side=minus_side+1
    # Relative to +y on each registered clamp interface, the outward face of the lower cell must point +y.
    pairs=(num==2)&(((fs[first]==wsgn)&(fs[sec]==-wsgn)&(reg[own[first]]==minus_side)&(reg[own[sec]]==plus_side))|
                     ((fs[sec]==wsgn)&(fs[first]==-wsgn)&(reg[own[sec]]==minus_side)&(reg[own[first]]==plus_side)))
    pairs &= label_ok[own[first]] & label_ok[own[sec]]
    gates["both_registered_interfaces_geometrically_two_sided"]=bool(pairs[~exterior].all())
    accepted=np.where(exterior,out_ok,pairs); areas=[];by_role=[]
    for k in range(1,13):
        ok=(roles==k)&accepted;g=v[f[first[ok]]]
        areas.append(float(.5*np.linalg.norm(np.cross(g[:,1]-g[:,0],g[:,2]-g[:,0]),axis=1).sum()))
        by_role.append(dict(role=k,original=int((roles==k).sum()),matched=int(ok.sum()),area_h2=areas[-1]))
    gates["each_signed_face_role_area"]=fraction_close(areas,target["areas"])
    out["faces"]=dict(material_components=nodes,exterior_topology=boundary,roles=by_role,
                       internal_face_count=int((c==2).sum()),nonmanifold_face_count=int((c>2).sum()),
                       internal_same_orientation_count=int((fs[a]==fs[b]).sum()))
    mx=p.max(axis=1);mn=p.min(axis=1);hx0,hx1=np.asarray(d.hx)*.25;hy0,hy1=np.asarray(d.hy)*.25
    possible=np.flatnonzero((mx[:,0]>hx0)&(mn[:,0]<hx1)&(mx[:,1]>hy0)&(mn[:,1]<hy1))
    if gates["finite_in_closed_outer_box"]:
        intrusions=[int(i) for i in possible if hole_hit_exact(p[i],d)]
        gates["no_tet_positive_volume_in_open_hole"]=not intrusions
        out["void"]={"broad_phase_total":len(p),"exact_projected_predicates":len(possible),"positive_intersections":len(intrusions),
                     "first_bad_tet_ids":intrusions[:12],"zero_contacts_are_not_intrusions":True}
    else:
        gates["no_tet_positive_volume_in_open_hole"]=False
        out["void"]={"positive_intersections":None,"reason":"cannot certify full-z equivalence: exterior box invalid"}
    rvol=np.bincount(reg,weights=vols,minlength=4)[1:]; com=np.sum(p.mean(axis=1)*vols[:,None],axis=0)/total
    cm_err=float(np.max(abs(com-target["centroid_h"]))*H);section=cross_section(p,d)
    gates["volume_and_all_three_physical_regions"]=fraction_close(total,target["volume"]) and fraction_close(rvol,target["region_volume"])
    gates["centroid_in_metres"]=cm_err<=1.e-9
    gates["thin_and_thick_mid_sections"]=fraction_close(section,target["section_x_low_high"])
    out["geometry"]=dict(volume_h3=total,region_volume_h3=rvol.tolist(),centroid_h=com.tolist(),centroid_max_abs_m=cm_err,
                         section_y0_low_high_x_area_h2=section,expected=target)
    lengths=np.stack([np.einsum("ij,ij->i",p[:,i]-p[:,j],p[:,i]-p[:,j]) for i,j in EDGES],axis=1)
    L=np.sqrt(lengths.max(axis=1));Qv=12*np.cbrt(3*vols)**2/lengths.sum(axis=1)
    diam=(mx-mn).max(axis=1);qok=Qv>=.01;dok=diam<=dlim
    for i in np.flatnonzero(abs(Qv-.01)<=1e-12):qok[i]=q_pass_exact(p[i])
    for i in np.flatnonzero(abs(diam-dlim)<=1e-12):dok[i]=all(rat(mx[i,k])-rat(mn[i,k])<=rat(dlim) for k in range(3))
    gates["every_q_at_least_0p01"]=bool(qok.all())
    gates["every_actual_dinf_within_arm_cap"]=bool(dok.all())
    def stats(x):
        return dict(min=float(x.min()),median=float(np.median(x)),p95=float(np.quantile(x,.95)),max=float(x.max()))
    out["quality"]=dict(q=stats(Qv),below_quality=int((~qok).sum()),first_bad_quality_ids=np.flatnonzero(~qok)[:12].tolist(),
                        diameter_infinity=stats(diam),diameter_euclidean=stats(L),arm_dinf_cap_h=dlim,above_dinf=int((~dok).sum()),
                        first_bad_diameter_ids=np.flatnonzero(~dok)[:12].tolist(),volume_h3=stats(vols))
    central,out["interior_nodes"]=used_interior(v,t,d,z)
    out["gates"]=gates;out["status"]="pass" if all(gates.values()) else "hold"
    return out,(v,t,np.flatnonzero(central))


def bary_exact(t,u):
    p=rows_q(t);r=sub(tuple(rat(x) for x in u),p[0])
    a,b,c=[sub(s,p[0]) for s in p[1:]];D=det3(a,b,c);must(D!=0,"degenerate candidate star cell")
    l=[det3(r,b,c)/D,det3(a,r,c)/D,det3(a,b,r)/D]
    return [Q(1)-sum(l)]+l


def hat_value(v,t,cell_ids,node,point):
    vals=[]
    for k in cell_ids:
        cell=t[k];x=v[cell]
        if (point<x.min(axis=0)).any() or (point>x.max(axis=0)).any():continue
        lam=bary_exact(x,point)
        if min(lam)>=0:
            loc=np.flatnonzero(cell==node);must(len(loc)==1,"hat star lost node identity")
            vals.append(lam[loc[0]])
    if not vals:return Q(0)
    must(min(vals)==max(vals),"hat inconsistent across incident original fine faces")
    return vals[0]


def new_hat(coarse,fine):
    cv,ct,ci=coarse;fv,ft,fi=fine
    ci=np.asarray(ci,dtype=np.int64);fi=np.asarray(fi,dtype=np.int64)
    # Exclude free-floating rows even when an individual pure-function fixture passes them as candidates.
    ci=np.intersect1d(ci,np.unique(ct));fi=np.intersect1d(fi,np.unique(ft))
    number_ok=len(fi)>len(ci);out=dict(coarse_used_central_nonplc=len(ci),fine_used_central_nonplc=len(fi),
        central_count_increased=number_ok,witness=None,strictly_interior_local_hat=False,not_a_nesting_or_convergence_claim=True)
    if not len(fi):out["status"]="hold";return out
    cp=cv[ct];cmin=cp.min(axis=1);cmax=cp.max(axis=1);centres=cp.mean(axis=1)
    # A bounding search over the actual coarse TT; do not replace their connectivity by a Delaunay triangulation.
    tree=cKDTree(centres);radius=float(np.linalg.norm(cp-centres[:,None,:],axis=2).max())+1e-10
    existing={tuple(u) for u in cv[np.unique(ct)]};ord_i=fi[np.lexsort((fi,fv[fi,2],fv[fi,1],fv[fi,0]))]
    searched=0
    for fnode in ord_i:
        point=fv[fnode]
        if tuple(point) in existing:continue
        searched+=1
        candidates=np.asarray(sorted(tree.query_ball_point(point,radius)),dtype=np.int64)
        candidates=candidates[((point>=cmin[candidates])&(point<=cmax[candidates])).all(axis=1)]
        if not len(candidates):continue
        for k in candidates:
            # All remaining true AABB candidates use the exact represented point and vertices; no float near-boundary omission.
            ws=bary_exact(cp[k],point)
            if min(ws)<Q(1,100000):continue
            vals=np.asarray([float(w) for w in ws]); res=max(abs(vals.sum()-1),np.max(abs(vals@cp[k]-point)))
            must(res<=1e-10,"exact barycentric solution failed binary reporting reconstruction")
            star=np.flatnonzero((ft==fnode).any(axis=1));nodes=np.unique(ft[star]);must(len(star)>0,"empty fine star")
            corners=[hat_value(fv,ft,star,fnode,v) for v in cp[k]]
            at=hat_value(fv,ft,star,fnode,point);delta=at-sum(w*g for w,g in zip(ws,corners,strict=True))
            out["witness"]=dict(fine_id=int(fnode),position_h=point.tolist(),coarse_tet_id=int(k),coarse_vertex_ids=ct[k].tolist(),
                coarse_corner_positions_h=cp[k].tolist(),exact_barycentric_as_float=vals.tolist(),sum_and_position_max_error_h=float(res),
                fine_hat_at_point=float(at),fine_hat_at_coarse_corners=list(map(float,corners)),
                residual=float(delta),fine_incident_tet_ids=star.tolist(),fine_incident_tets=ft[star].tolist(),
                fine_star_vertex_ids_and_positions_h=[[int(n),*fv[n].tolist()] for n in nodes],earlier_distinct_candidates_tested=searched-1)
            out["strictly_interior_local_hat"]=bool(at==1 and delta>=Q(1,1000));out["status"]="pass" if number_ok and out["strictly_interior_local_hat"] else "hold"
            return out
    out.update(status="hold",searched_without_interior_witness=searched)
    return out


def domain_qualified(gates):
    # A numerical size/quality failure is reported separately, but an open/wrong mesh cannot certify a material hat.
    exempt={"every_q_at_least_0p01","every_actual_dinf_within_arm_cap"}
    return bool(gates) and all(ok for k,ok in gates.items() if k not in exempt)


def audit_files(root,mode):
    root=Path(root);d=ENG if mode=="engineering" else FORM
    ref=match_source(root/"source",d);r,rf,rl,source=ref
    if d==FORM:
        must(len(rf)==12416 and int((rl<=10).sum())==11904 and int((rl==11).sum())==int((rl==12).sum())==256,"formal PLC cardinality differs")
    # Each input face is dyadic and stays protected; measure the a-priori quality ceiling separately.
    qbound=min(facet_q_upper(a) for a in r[rf])
    source["min_protected_face_quality_upper_bound"]=qbound
    must(qbound>=.01,"source triangle makes quality qualification impossible")
    result=dict(schema="wf3b6b.independent.v1",case=mode,protocol_sha256=P_SHA,source=source,
                arms={},cross={},no_mechanics=True,no_workstation_run=True)
    geometry={}
    for role,cap,flags in [("coarse",1.,"pYYq1.4a0.027777777777777776AQ"),("fine",.5,"pYYq1.4a0.003472222222222222AQ")]:
        folder=root/role
        try:
            if not (folder/"mesh.json").is_file():
                fail=folder/"failure.json";small={}
                if fail.is_file():
                    md=json.loads(fail.read_bytes())
                    small={k:md[k] for k in ("status","stage","error","reported_tet_count","reported_vertex_count") if k in md}
                result["arms"][role]=dict(status="not_verified",reason="no complete immutable mesh receipt",engine_diagnostic=small);continue
            md=json.loads((folder/"mesh.json").read_bytes()); must(md["status"]=="ok" and md["case"]==("engineering" if d==ENG else "registered")
                and md["arm"]==role and md["source_sha256"]==source["source_receipt_sha256"] and md["protocol_sha256"]==P_SHA
                and md["flags"]==flags and md["calls_requested"]==1,"mesh identity/flags/receipt mismatch")
            sm=json.loads((root/"source"/"source.json").read_bytes())
            must(md["argument_array_sha256"]=={k:sm["arrays"][k]["sha256"] for k in ("V","F","H","VM","FM","R")} and
                 md["engine"]=={"libigl":"2.6.1","tetgen":"1.6","binary_sha256":"411c200898e72e54bfacd2d957fd4cfd5caa4206b6b43dfa82979911f6dbcce4","stub_sha256":"bc1bff8268947df78a28a9d4d884fcba5f6efd6820d83e11435077277365d274"},"engine argument receipt does not match locked source and installed binary")
            must(set(md["arrays"])==set("TV TT TF TM TR TN PT FT".split()),"missing raw mesh array")
            ma={k:mesh_array(folder,md,k) for k in md["arrays"]};a,g=audit(ma["TV"],ma["TT"],ma["TR"],(r,rf,rl),d,cap)
            a["source_and_engine"]=dict(flags=flags,source_sha256=md["source_sha256"],raw_receipt_sha256=Hfile(folder/"mesh.json"),
                         engine=md["engine"],input_sha256=md["argument_array_sha256"],raw_arrays=md["arrays"],num_regions_reported=md["num_regions"])
            result["arms"][role]=a;geometry[role]=g
        except (KeyError,ValueError,TypeError,OSError,IndexError) as error:
            # Error messages from private filesystem/library are not fit for publication.
            msg=str(error) if isinstance(error,ValueError) else "incomplete or inconsistent mesh"
            result["arms"][role]=dict(status="hold",reason=msg[:240],error_type=type(error).__name__)
    if len(geometry)==2:
        qualified=all(domain_qualified(result["arms"][a]["gates"]) for a in geometry)
        h=new_hat(geometry["coarse"],geometry["fine"]) if qualified else {"status":"not_verified","reason":"independent topology/material-domain or true-support checks failed; no accepted same-domain basis comparison"}
        out={}
        for key in ("diameter_infinity","diameter_euclidean"):
            lo=result["arms"]["coarse"]["quality"][key]["max"];hi=result["arms"]["fine"]["quality"][key]["max"]
            out[key+"_fine_over_coarse"]=hi/lo
        result["cross"]={"new_central_hat":h,"measured_size_ratios":out}
    else:
        result["cross"]={"new_central_hat":{"status":"not_verified","reason":"need both actual TV/TT and a defined material domain"}}
    result["outcome"]="geometry_pilot_pass" if all(a["status"]=="pass" for a in result["arms"].values()) and result["cross"]["new_central_hat"]["status"]=="pass" else "hold"
    result["limits"]="One piecewise-linear synthetic domain; two CPU meshing calls, no second host, no force/contact/material or approximation error, no old asset or world writes."
    write_new(root/"report.json",result)
    print(result["outcome"],{k:v["status"] for k,v in result["arms"].items()},flush=True)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument("outdir");parser.add_argument("--engineering",action="store_true")
    args=parser.parse_args();audit_files(args.outdir,"engineering" if args.engineering else "registered")

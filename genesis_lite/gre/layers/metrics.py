"""Original-surface metrics for experimental learners. Never called by inference."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct

import igl
import numpy as np
import trimesh

from .grid import FACTOR, HI


@dataclass
class Intersections:
    columns: np.ndarray
    index: np.ndarray
    t: np.ndarray
    normal: np.ndarray

    @classmethod
    def read(cls, path: Path) -> Intersections:
        if not 12 <= path.stat().st_size <= 12+12*HI*HI+20*3000000:
            raise ValueError('GXR1 length')
        raw=path.read_bytes()
        magic,n,size=struct.unpack_from('<4sII',raw)
        if (magic!=b'GXR1' or n!=HI or len(raw)!=12+12*n*n+20*size or not 0<size<=3000000):
            raise ValueError('GXR1 metric version or size')
        count=np.empty(3*n*n,dtype='i4')
        off=12
        for i in range(len(count)):
            if off+4>len(raw):
                raise ValueError('truncated ray')
            length=struct.unpack_from('<I',raw,off)[0]
            if length%2 or length>size:
                raise ValueError('ray count')
            count[i]=length
            off+=4+20*length
        if off!=len(raw):
            raise ValueError('inconsistent sizes')
        col=np.repeat(np.arange(len(count)),count)
        start=np.arange(size)*5+col+4
        words=np.frombuffer(raw,dtype='<u4')
        t=words[np.stack([start,start+1],1)].copy().view('<f8').ravel()
        normal=words[start[:,None]+np.array([2,3,4])].copy().view('<f4')
        idx=np.arange(size)-np.repeat(np.cumsum(count)-count,count)
        axis=col//(n*n)
        if (not (np.isfinite(t).all() and np.isfinite(normal).all())
                or np.any((t<=0)|(t>=n-1))
                or np.any((np.diff(col)==0)&(np.diff(t)<=1.e-6))
                or np.any(np.abs((normal*normal).sum(1)-1)>1.e-4)
                or np.any(normal[np.arange(size),axis]*np.where(idx%2,1,-1)<=0)):
            raise ValueError('invalid intersections')
        return cls(col,idx,t,normal)

    def pairs(self, gap: bool) -> np.ndarray:
        # Exclude grazing silhouettes: opposite-facing surfaces with a real
        # gap or solid between them, traversed by the same ray.
        mask=(self.index[:-1]%2==int(gap)) & (self.columns[1:]==self.columns[:-1])
        opposing=(self.normal[1:]*self.normal[:-1]).sum(1)<-.5
        axis=self.columns//HI**2
        facing=np.abs(self.normal[np.arange(len(axis)),axis])>=.25
        return np.flatnonzero(mask & opposing & facing[1:] & facing[:-1])

    def multiple(self) -> tuple[np.ndarray,np.ndarray]:
        return np.unique(self.columns*24+(self.t/FACTOR).astype(int),return_counts=True)


def layers(ref: Intersections, pred: Intersections) -> dict:
    out={}
    # Compare the exact crossing multiplicity of each coarse interval.
    a,na=ref.multiple()
    b,nb=pred.multiple()
    ai=a[na>=2]
    bi=b[nb>=2]
    _,i,j=np.intersect1d(ai,bi,assume_unique=True,return_indices=True)
    good=int((na[na>=2][i]==nb[nb>=2][j]).sum())
    out.update(multi_ref=len(ai),multi_pred=len(bi),multi_correct=good)
    if len(ai)+len(bi):
        out['multi_f']=2*good/(len(ai)+len(bi))
    for kind,gap in [('thin',False),('gap',True)]:
        ids=ref.pairs(gap)
        low,high=ref.t[ids],ref.t[ids+1]
        w=high-low
        # Locate the two predicted events bracketing the reference midpoint.
        # Use one stride larger than the scan range to isolate columns.
        j=np.searchsorted(pred.columns*HI+pred.t,ref.columns[ids]*HI+(low+high)*.5)
        ok=(j>0)&(j<len(pred.t))
        j=j.clip(1,len(pred.t)-1)
        ok&=(pred.columns[j-1]==ref.columns[ids]) & (pred.columns[j]==ref.columns[ids])
        ok&=pred.index[j-1]%2==int(gap)
        overlap=np.minimum(high,pred.t[j])-np.maximum(low,pred.t[j-1])
        union=np.maximum(high,pred.t[j])-np.minimum(low,pred.t[j-1])
        hits=ok & (overlap>=.5*union)
        for key,max_w in [(kind,FACTOR),('sub_'+kind,1)]:
            select=(w>1e-5)&(w<max_w)
            total=int(select.sum())
            out[key+'_n']=total
            out[key+'_hits']=int(hits[select].sum())
            if total:
                out[key]=float(hits[select].mean())
    return out


def distances(a: trimesh.Trimesh,b: trimesh.Trimesh,length: float) -> tuple[np.ndarray,np.ndarray]:
    points,idx=trimesh.sample.sample_surface(a,8192,seed=123)
    d2,face,_=igl.point_mesh_squared_distance(points,np.asarray(b.vertices),np.asarray(b.faces))
    cos=(a.face_normals[idx]*b.face_normals[face]).sum(1)
    return np.sqrt(d2)/length, np.rad2deg(np.arccos(cos.clip(-1,1)))


def audit(mesh: trimesh.Trimesh) -> dict:
    """Offline CGAL diagnostics only. No repairs, no changes to a scored asset."""
    from igl.copyleft.cgal import remesh_self_intersections
    v,f=np.asarray(mesh.vertices),np.asarray(mesh.faces)
    nonmanifold=int((~igl.is_vertex_manifold(f)).sum())
    pairs=remesh_self_intersections(v,f,detect_only=True)[2]
    return dict(nonmanifold_vertices=nonmanifold,intersection_pairs=len(pairs))


def _boundary(mesh: trimesh.Trimesh):
    """Return the actual single-incident edges, component count and abnormal vertex count."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    edges = mesh.edges_unique[np.bincount(mesh.edges_unique_inverse) == 1]
    if not len(edges):
        return edges, 0, 0
    ids, rank, degree = np.unique(edges, return_inverse=True, return_counts=True)
    graph = coo_matrix((np.ones(len(edges), bool), rank.reshape(-1, 2).T), shape=(len(ids), len(ids)))
    count = connected_components(graph, directed=False, return_labels=False)
    return edges, int(count), int(np.count_nonzero(degree != 2))


def _boundary_recall(src, edges, dst, target):
    segments = src.vertices[edges]
    length = np.linalg.norm(segments[:, 1]-segments[:, 0], axis=1)
    if not (length > 0).all():
        raise ValueError("invalid boundary segment")
    cumulative = length.cumsum()
    steps = (np.arange(4096)+.5)*(cumulative[-1]/4096)
    at = np.searchsorted(cumulative, steps)
    t = 1-(cumulative[at]-steps)/length[at]
    points = segments[at, 0]*(1-t[:, None])+segments[at, 1]*t[:, None]
    squared = igl.point_mesh_squared_distance(points, np.asarray(dst.vertices), target)[0]
    return float(np.mean(squared <= .005**2))


def open_boundary_metrics(ref, mesh, d1_mm, d2_mm):
    """B11. Inputs in meters, surface distances in mm. Empty boundaries have no matched samples."""
    a, ref_count, ref_bad = _boundary(ref)
    b, count, bad = _boundary(mesh)
    if len(a) and len(b):
        r, p = _boundary_recall(ref, a, mesh, b), _boundary_recall(mesh, b, ref, a)
        boundary = 2*r*p/max(r+p, 1.e-15)
    else:
        boundary = 0. if len(a) or len(b) else None
    r1, p1 = float(np.mean(d1_mm <= 1)), float(np.mean(d2_mm <= 1))
    return dict(reference_boundaries=ref_count, reference_irregular=ref_bad,
                boundaries=count, irregular=bad, boundary_f5=boundary,
                recall5=float(np.mean(d1_mm <= 5)), precision5=float(np.mean(d2_mm <= 5)),
                f1=2*r1*p1/max(r1+p1, 1.e-15))


def mesh_metrics(ref: trimesh.Trimesh,pred: trimesh.Trimesh,*,check_geometry: bool=False) -> dict:
    length=float(ref.extents.max())
    if not np.isfinite(length) or length<=0:
        raise ValueError('invalid reference extent')
    p,pn=distances(pred,ref,length)
    r,rn=distances(ref,pred,length)
    valid=bool(pred.is_watertight and pred.is_winding_consistent and
               (pred.area_faces>=5e-13).all() and pred.volume>0)
    extra=audit(pred) if check_geometry else {}
    valid=valid and not any(extra.values())
    result=dict(**extra,valid=valid, faces=int(len(pred.faces)),pieces=int(pred.body_count),
                euler=int(pred.euler_number),match=bool(valid and pred.body_count==ref.body_count
                                                       and pred.euler_number==ref.euler_number),
                mean_pct=float(50*(p.mean()+r.mean())),p95_pct=float(100*np.percentile(np.r_[p,r],95)),
                degrees=float((pn.mean()+rn.mean())/2))
    for key,tol in [('f025',.0025),('f05',.005),('f1',.01)]:
        precision,recall=(p<tol).mean(),(r<tol).mean()
        result[key]=float(2*precision*recall/max(1.e-10,precision+recall)) if valid else 0.
    return result


def off_axis(mesh: trimesh.Trimesh) -> np.ndarray:
    """Eight unused camera directions aimed at the same box, first visible surface."""
    tree=igl.AABB()
    v,f=np.asarray(mesh.vertices),np.asarray(mesh.faces)
    tree.init(v,f)
    axis=np.linspace(-1.35,1.35,80)
    grid=np.stack(np.meshgrid(axis,axis),-1).reshape(-1,2)
    result=[]
    for k in range(8):
        azimuth=.37+k*2.399963
        z=(k+.5)/4-1
        front=np.array([np.cos(azimuth)*np.sqrt(1-z*z),np.sin(azimuth)*np.sqrt(1-z*z),z])
        right=np.array([-np.sin(azimuth),np.cos(azimuth),0])
        origins=grid@np.stack([right,np.cross(front,right)]) + 2.*front
        ids,t,_=tree.intersect_ray_first(v,f,origins,np.tile(-front,(len(grid),1)))
        result.append(np.where(ids<0,np.nan,t))
    return np.stack(result)


def views(ref: np.ndarray, pred: np.ndarray,length: float=1.6) -> dict:
    a,b=np.isfinite(ref),np.isfinite(pred)
    common=a&b
    iou=common.sum(1)/np.maximum((a|b).sum(1),1)
    result={'silhouette':float(iou.mean())}
    if common.any():
        result['view_depth_pct']=float(np.abs(pred[common]-ref[common]).mean()*100/length)
    return result

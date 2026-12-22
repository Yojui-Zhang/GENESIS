"""WF3b-6a: independently rebuild the material graph, projection, loads and solver.

No native solution or projection is opened until the reference has finished.
Run through scripts/test_world_weak_extension.sh; no production/world writes.
"""
import argparse
from collections import deque
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import struct
import time

import numpy as np
from scipy.sparse import coo_matrix, csr_matrix, diags, eye, kron
from scipy.sparse.linalg import cg

if __package__:
    from .check_world_elastic3 import quadrature, monomials, coefficients
else:
    from check_world_elastic3 import quadrature, monomials, coefficients

H = .2/69
E, NU = 2e11, .3
MU, LA = E/(2*(1+NU)), E*NU/((1+NU)*(1-2*NU))
BITS = np.arange(8)[:, None] >> np.arange(3) & 1
FACES = np.array([[1,2,3],[0,3,2],[0,1,3],[0,2,1]])
ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = "ff0009c33da72a8e7e17afe1389808f0979084567d9dc57ec04f606635eb5b16"
INDEX_SHA = "1073fd23a995e6a6d42f397ae9941343ae90463d22a04f44b0ca299abad4bd84"
OLD = {"17-flat-0":"6bf486fc3d168766378b63168751df4ebd6d21fb148c81e5bd899501004761e1",
       "29-flat-0":"1c8f44238e832328e023db0146d7d50a1a0ff1a32db584c8d4bf6653c6033871",
       "43-flat-0":"81e51f0ba82c78d0c0485ba1e6673cf480b77221f1bb5ebd22c52ae5b493977b"}
OLD_LOG = {"native.log":"eaad456df7b8f089ad702fe1c5baa4ea5abf878176f281ca88aeb3b3420577b4",
           "reference.log":"c62443513197cbb680b084f57f473fd8d1c977f098cc03ef0abb340fd8ab4b51"}
OLD_ROOT=ROOT/"workspace/wf/grid-u2L5NR7u"

def need(ok,msg):
    if not ok:
        raise ValueError(msg)

def sha(p):
    with Path(p).open("rb") as f:
        return hashlib.file_digest(f,"sha256").hexdigest()

def bounded_json(p,limit=4<<20):
    need(0 < p.stat().st_size <= limit,"invalid JSON size")
    def unique(items):
        d=dict(items); need(len(d)==len(items),"duplicate JSON key"); return d
    def bad(_): raise ValueError("nonfinite JSON")
    return json.loads(p.read_bytes(),object_pairs_hook=unique,parse_constant=bad)

def ints(f,n): return readarray(f,">i4",n)
def floats(f,n): return readarray(f,">f8",n)
def unpack(f,fmt): return struct.unpack(">"+fmt,f.read(struct.calcsize(">"+fmt)))
def readarray(f,dtype,n):
    v=np.fromfile(f,dtype,n); need(len(v)==n,"truncated binary")
    return v.astype(v.dtype.newbyteorder("="),copy=False)

def qshape(q):
    return np.prod(np.where(BITS,q[...,None,:],1-q[...,None,:]),axis=-1)

@dataclass
class Geometry:
    x: np.ndarray             # raw asset units, immutable ordered original IDs
    tet: np.ndarray           # apex first; right-handed
    mat: np.ndarray
    side: np.ndarray          # original exterior ID, internal sentinel -1
    nf: int
    orig: int=0

def load_geometry(path):
    need(0 < path.stat().st_size <= 128<<20,"geometry byte cap")
    with path.open("rb") as f:
        need(f.read(8)==b"WF6AG001","geometry schema")
        nv,nt,nf,origin=unpack(f,"4I"); scl,h=unpack(f,"2d")
        need(4<=nv<=500000 and 1<=nt<=200000 and 0<nf<=4*nt and origin<=nv,"geometry dimensions")
        need(scl==.1 and h==H,"units or pitch")
        x=floats(f,nv*3).reshape(-1,3); raw=ints(f,nt*6).reshape(-1,6)
        need(not f.read(1),"extra geometry data")
    return Geometry(x,raw[:,:4],raw[:,4],raw[:,5],nf,origin)

def face_groups(f,material=None):
    """Grouped undirected original vertex triples, preserving relative orientation."""
    need(np.all((f[:,0]!=f[:,1])&(f[:,0]!=f[:,2])&(f[:,1]!=f[:,2])),"repeated face ID")
    keys=np.sort(f,axis=1)
    if material is not None:keys=np.column_stack((material,keys))
    order=np.lexsort(keys[:,::-1].T)
    ks=keys[order]; first=np.r_[0,1+np.flatnonzero((ks[1:]!=ks[:-1]).any(axis=1))]
    counts=np.diff(np.r_[first,len(ks)])
    need(np.all(counts<=2),"nonmanifold triangle")
    a,b,c=f.T
    pos=((a>b).astype(int)+(a>c)+(b>c))%2
    i=order[first[counts==2]];j=order[first[counts==2]+1]
    need(np.all(pos[i]!=pos[j]),"triangle orientation")
    return order[first[counts==1]],i,j

def dense_by_first(labels):
    _,first,rev=np.unique(labels,return_index=True,return_inverse=True)
    seq=np.argsort(first); relabel=np.empty(len(first),int); relabel[seq]=np.arange(len(seq))
    return first[seq],relabel[rev.ravel()]

def canon(tri):
    return np.take_along_axis(tri,(np.argmin(tri,axis=1)[:,None]+np.arange(3))%3,axis=1)

class Topology:
    def __init__(self,g):
        self.g=g; x,t=g.x,g.tet
        need(np.isfinite(x).all() and np.asarray(t).ndim==2 and t.shape[1]==4 and
             t.min()>=0 and t.max()<len(x),"invalid original vertex IDs")
        need(np.all(g.mat>=0) and len(g.mat)==len(t) and len(g.side)==len(t),"invalid material tags")
        # Positive signed geometry; no absolute determinant may rescue a reversal.
        a=x[t]; delta=a[:,1:]-a[:,:1]
        jac=np.einsum("ij,ij->i",delta[:,0],np.cross(delta[:,1],delta[:,2]))
        need(np.isfinite(jac).all() and np.all(jac>0),"nonpositive integration tet")
        self.jac=jac*.001  # six times m^3 volume, just one scale conversion
        first,self.owner=dense_by_first(g.mat.astype(np.int64)*(len(x)+1)+t[:,0]);self.apex=t[first,0];self.pm=g.mat[first]
        need(np.all(self.pm[self.owner]==g.mat),"mixed material in one piece")
        self.base=np.floor((x[self.apex]+1)*34.5).astype(int)
        loc=(a+1)*34.5-self.base[self.owner,None,:]
        need(np.all((loc>=-1e-9)&(loc<=1+1e-9)),"tet outside owner cell")
        self.fraction=np.bincount(self.owner,weights=self.jac/(6*H**3))
        need(np.all((self.fraction>0)&(self.fraction<=1+1e-9)),"empty/overfilled material piece")
        boundary,left,right=face_groups(t[:,1:],g.mat);self.boundary=boundary
        need(g.nf==len(boundary) and np.array_equal(np.sort(g.side[boundary]),np.arange(g.nf))
             and np.all(g.side[left]==-1) and np.all(g.side[right]==-1),"invalid exterior surface binding")
        actual_ext,i,j=face_groups(t[:,FACES].reshape(-1,3),np.repeat(g.mat,4))
        need(np.array_equal(np.sort(actual_ext),np.sort(4*boundary)),"unmatched interior tet face")
        need(np.all(g.mat[i//4]==g.mat[j//4]),"cross-material shared ID")
        pair=np.sort(np.stack((self.owner[left],self.owner[right]),axis=1),axis=1)
        need(np.all(pair[:,0]!=pair[:,1]),"self adjacency")
        Eij=np.unique(pair,axis=0);self.edges=Eij
        self.adj=[[] for _ in self.base];parent=np.arange(8*len(self.base))
        def root(i):
            while parent[i]!=i:
                parent[i]=parent[parent[i]];i=parent[i]
            return i
        for i,j in Eij:
            diff=self.base[j]-self.base[i]
            need(np.sum(abs(diff))==1 and self.pm[i]==self.pm[j],"invalid face neighbor")
            d=int(np.flatnonzero(diff)[0]); self.adj[i].append(int(j));self.adj[j].append(int(i))
            for a in range(8):
                if BITS[a,d]==(1 if diff[d]>0 else 0):
                    parent[root(8*i+a)]=root(8*j+(a^(1<<d)))
        first,equiv=dense_by_first(np.array([root(i) for i in range(len(parent))]))
        orig=self.base[:,None,:]+BITS
        self.nodes=orig.reshape(-1,3)[first];self.cells=equiv.reshape(-1,8)
        need(np.array_equal(self.nodes[self.cells],orig),"corner identity drift")
        self.nmat=self.pm[first//8];need(np.all(self.nmat[self.cells]==self.pm[:,None]),"joined separate materials")
        self.fixed=(self.nodes[:,1]<=22)|(self.nodes[:,1]>=47)
        self.strong=self.fraction>=.10;self.healthy=np.zeros(len(self.nodes),bool)
        self.healthy[self.cells[self.strong].ravel()]=True
        self.inc=[[] for _ in self.nodes]
        for p,c in enumerate(self.cells):
            for n in c: self.inc[n].append(p)
        self.surface_order=boundary[np.argsort(g.side[boundary])]
        self.mat_ids=np.unique(self.pm)

def mapping(top,extend):
    """Only material topology, occupied fractions and physical clamp seen here."""
    n=len(top.nodes);host=np.full(n,-1,int);depth=host.copy(); rows=[];cols=[];vals=[]
    free_piece=(top.base[:,1]>=22)&(top.base[:,1]<47)
    for i,v in enumerate(top.nodes):
        pars=np.array([i]);w=np.ones(1)
        if extend and not top.healthy[i] and not top.fixed[i]:
            front={p for p in top.inc[i] if free_piece[p]}; seen=set(front); dist=0; chosen=False
            while front and not chosen:
                for p in sorted(front):
                    if not top.strong[p]: continue
                    hx=qshape(v-top.base[p]); on=hx!=0; pp=top.cells[p][on]
                    if len(pp) and np.all(top.healthy[pp]&~top.fixed[pp]&(top.nmat[pp]==top.nmat[i])):
                        host[i],depth[i]=p,dist;pars,w=pp,hx[on]; chosen=True;break
                if not chosen:
                    front={j for p in front for j in top.adj[p] if free_piece[j] and j not in seen}
                    seen.update(front);dist+=1
            need(chosen,"no legal strong host")
        rows.extend([i]*len(pars));cols.extend(pars);vals.extend(w)
    P=coo_matrix((vals,(rows,cols)),shape=(n,n)).tocsr();P.sort_indices()
    check_mapping(top,P,host)
    return P,host,depth

def check_mapping(top,P,host):
    master=host==-1
    need(P.shape==(len(master),len(master)) and np.isfinite(P.data).all() and
         np.max(np.abs(np.asarray(P.sum(axis=1)).ravel()-1))<=1e-12 and
         np.max(np.abs(P@top.nodes-top.nodes))<=1e-10,"constant/affine mapping")
    for i in range(len(master)):
        sl=slice(P.indptr[i],P.indptr[i+1]); j=P.indices[sl];w=P.data[sl]
        if master[i]:
            need(len(j)==1 and j[0]==i and w[0]==1,"nonidentity master")
        else:
            need(not top.fixed[i] and not top.healthy[i] and len(j)>0 and len(np.unique(j))==len(j)
                 and np.all(master[j]&top.healthy[j]&~top.fixed[j]&(top.nmat[j]==top.nmat[i])),
                 "inadmissible projection")


def stiffness(t):
    weights,bary=quadrature();g=t.g; moments=np.zeros((len(t.cells),27))
    for i in range(0,len(t.owner),256):
        s=slice(i,i+256); owners=t.owner[s]
        co=(g.x[g.tet[s]]+1)*34.5-t.base[owners,None,:]
        integrals=weights@monomials(bary@co)
        np.add.at(moments,owners,integrals*t.jac[s,None])
    blocks=moments@coefficients()
    ids=(3*t.cells[:,:,None]+np.arange(3)).reshape(-1,24)
    a,b=np.broadcast_arrays(ids[:,:,None],ids[:,None,:])
    return coo_matrix((blocks.ravel(),(a.ravel(),b.ravel())),shape=(3*len(t.nodes),)*2).tocsr()

def footprint(t,kind,q=None):
    """Independent check of physical manufactured domain; volume + inclusion + true faces."""
    if kind=="legacy":return {}
    limits={}
    for mid in t.mat_ids:
        ids=t.g.tet[t.g.mat==mid].ravel();a=(t.g.x[np.unique(ids)]+1)*34.5
        lo=a.min(0);hi=a.max(0); measured=t.jac[t.g.mat==mid].sum()/(6*H**3)
        need(np.isclose(measured,np.prod(hi-lo),atol=1e-10,rtol=1e-10),"manufactured enclosed volume")
        b=t.surface_order[t.g.mat[t.surface_order]==mid]
        tri=(t.g.x[t.g.tet[b,1:]]+1)*34.5
        face=(np.isclose(tri,lo,atol=1e-10,rtol=0).all(axis=1)|
              np.isclose(tri,hi,atol=1e-10,rtol=0).all(axis=1))
        need(np.all(face.any(1)),"nonrectangular manufactured outside")
        limits[int(mid)]=(lo,hi)
    if q is not None:
        expected=({0:([38.25,32,33],[38.25+1/16,34,35])} if kind=="orphan"
                  else {0:([32,20,33],[34+q,49,35])})
        if kind=="gap": expected[1]=([34+3/16,20,33],[37,49,35])
        need(set(limits)==set(expected),"manufactured materials")
        for a,b in expected.items():
            need(np.max(np.abs(np.asarray(limits[a])-b))<=1e-10,"manufactured dimensions")
    return limits

def loading(t,kind):
    """Integrate prescribed Cauchy traction on real exterior triangles, not K*u."""
    f=np.zeros((len(t.nodes),3));g=t.g
    if kind=="legacy":return f
    a=t.surface_order;own=t.owner[a]; tri=.1*g.x[g.tet[a,1:]]
    twice=np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]); norm=np.linalg.norm(twice,axis=1)
    need(np.all(norm>0),"degenerate surface")
    lateral=(np.abs(twice[:,1])<=1e-12*norm)&(g.mat[a]==0)&(t.base[own,1]>=22)&(t.base[own,1]<47)
    tri,own,twice=tri[lateral],own[lateral],twice[lateral]
    need(len(tri)>0,"missing actual traction faces")
    eps=2e-6/(25*H)
    traction=twice*np.array([LA,LA+2*MU,LA])*eps
    # Independent Duffy face rule (4x4); weights sum to one half.
    pt,w=np.polynomial.legendre.leggauss(4);pt=(pt+1)/2;w=w/2
    for i,r in enumerate(pt):
        for j,s in enumerate(pt):
            x=(1-r)*tri[:,0]+r*(1-s)*tri[:,1]+r*s*tri[:,2]
            loc=(x+.1)/H-t.base[own]
            add=qshape(loc)[:,:,None]*traction[:,None,:]*(w[i]*w[j]*r)
            np.add.at(f,t.cells[own].ravel(),add.reshape(-1,3))
    return f

def projected_solve(t,K,P,host,f,zero=False):
    master=host<0;T=kron(P[:,master],eye(3),format="csr");A=(T.T@K@T).tocsr()
    free=np.repeat(~t.fixed[master],3)
    u=np.zeros(A.shape[0]); keep=(t.fixed[master]&(t.nmat[master]==0))
    if not zero: u[1::3][keep]=np.where(t.nodes[master,1][keep]<=22,-1e-6,1e-6)
    ff=np.zeros_like(f) if zero else f
    rhs=(T.T@ff.ravel()-A@u)[free]; count=[0]; interior=A[free][:,free].tocsr()
    need(np.isfinite(interior.data).all() and np.all(interior.diagonal()>0),"empty or invalid free support")
    def step(_):count[0]+=1
    if np.any(rhs):
        u[free],status=cg(interior,rhs,rtol=1e-11,atol=0.,maxiter=2500,
                          M=diags(1/interior.diagonal()),callback=step)
        need(status==0,"independent PCG budget")
    full=(T@u).reshape(-1,3);full_force=(K@full.ravel()).reshape(-1,3)
    nrm=np.linalg.norm(rhs); resid=(T.T@(full_force-ff).ravel()).reshape(-1,3)
    locked=t.fixed[master];right=locked&(t.nodes[master,1]>=47)
    F=float(resid[right,1].sum());U=float(np.vdot(full,full_force)/2)
    nn=float(np.linalg.norm(resid[~locked]));bal=float(np.linalg.norm(resid[locked].sum(0)+ff.sum(0)))
    work=float(np.vdot(u.reshape(-1,3)[locked],resid[locked])+np.vdot(full,ff))
    gap=t.nmat!=0
    vals=dict(iterations=count[0],energy=U,reaction=F,residual=nn/nrm if nrm else nn,
              direct_free_residual=float(np.linalg.norm((full_force-ff)[~t.fixed])),
              work_error=abs(work-2*U)/(2*U) if U else abs(work),
              balance=bal/abs(F) if F else bal,second_max_u=float(np.max(abs(full[gap]),initial=0.)),
              second_max_force=float(np.max(abs(full_force[gap]),initial=0.)),
              second_energy=float(.5*np.vdot(full[gap],full_force[gap])))
    need(np.isfinite(full).all() and np.isfinite(full_force).all() and np.isfinite(list(vals.values())).all(),
         "nonfinite reference solve")
    return full,full_force,vals

def measure(t,u,kind):
    """Same sampling for A and B: original outer vertices and material tet vertices + centroids."""
    # Also check all four face barycentres anywhere on/in both physical clamps.
    weights=np.vstack((np.eye(4),np.full(4,.25),np.eye(4)[FACES].mean(axis=1)))
    samples=np.empty((len(t.owner),5,3));exact_sums=[0.,0.];clamp_max=0.
    for k in range(0,len(t.owner),1536):
        s=slice(k,k+1536);own=t.owner[s]
        xyz=weights@(.1*t.g.x[t.g.tet[s]]); loc=(xyz+.1)/H-t.base[own,None,:]
        v=np.einsum("bsi,bic->bsc",qshape(loc),u[t.cells[own]])
        samples[s]=v[:,:5]
        yi=(xyz[:,:,1]+.1)/H; act=(t.g.mat[s,None]==0)
        truth=np.zeros_like(v);truth[:,:,1]=np.clip((yi-34.5)*2e-6/25,-1e-6,1e-6)*act
        clamps=(yi<=22+1e-10)|(yi>=47-1e-10)
        clamp_max=max(clamp_max,float(np.max(abs(v[clamps]-truth[clamps]),initial=0.)))
        if kind!="legacy":
            exact_sums[0]+=np.sum((v[:,:5]-truth[:,:5])**2);exact_sums[1]+=np.sum(truth[:,:5]**2)
    ext=t.surface_order; surfidx=t.g.tet[ext,1:]; _,first=np.unique(surfidx.ravel(),return_index=True)
    surface=samples[ext,1:4].reshape(-1,3)[first]
    out=dict(grip_trace_max=clamp_max,analytic_u_rel=(float(np.sqrt(exact_sums[0]/exact_sums[1]))
             if exact_sums[1]>0 else None),material_l2_m=float(np.linalg.norm(samples)),
             surface_l2_m=float(np.linalg.norm(surface)))
    wall=None;overlap=None
    if kind=="legacy":
        tri=.1*t.g.x[surfidx];cent=tri.mean(1);x,y,z=cent.T
        dx=(x-3*H)/(2.9*3*H);dy=y/(1.2*3*H)
        on=(abs(z)<=.004)&(np.hypot(dx,dy)<=1.3)
        need(on.any(),"missing bore wall");sec=np.floor(np.arctan2(dy[on],dx[on])*4/np.pi).astype(int)%8
        tri_=tri[on];area=np.linalg.norm(np.cross(tri_[:,1]-tri_[:,0],tri_[:,2]-tri_[:,0]),axis=1)/2
        total=np.bincount(sec,weights=area,minlength=8);need(np.all(total>0),"empty wall sector")
        own=t.owner[ext[on]];loc=(cent[on]+.1)/H-t.base[own]
        factors=np.where(BITS,loc[:,None],1-loc[:,None]); grad=(2*BITS-1)*np.roll(factors,1,axis=2)*np.roll(factors,2,axis=2)/H
        du=u[t.cells[own]].transpose(0,2,1)@grad; strain=(du+du.transpose(0,2,1))/2
        dev=strain-np.trace(strain,axis1=1,axis2=2)[:,None,None]*np.eye(3)/3
        vm=2*MU*np.sqrt(1.5)*np.linalg.norm(dev,axis=(1,2))
        wall=np.bincount(sec,weights=area*vm,minlength=8)/total
        overlap=bool(tri_[:,:,0].max()>.032 and abs(tri_[:,:,1]).max()<.020)
        out.update(wall_sector_Pa=wall.tolist(),x_overlap_rejected=overlap)
    return out,samples,surface,wall

def relative(a,b):
    """Second operand is the fixed reference, including for A-vs-B."""
    a=np.asarray(a);b=np.asarray(b);num=float(np.linalg.norm(a-b));den=float(np.linalg.norm(b))
    return {"rel":num/den if den else None,"abs":num,"zero_reference":den==0}

def bore_x_hit(vertices,faces,center):
    # Independent YZ-projection of original triangles onto the bore-axis ray.
    tri=.1*np.asarray(vertices)[np.asarray(faces)]
    a=tri[:,0];e1=tri[:,1]-a;e2=tri[:,2]-a
    det=e1[:,1]*e2[:,2]-e1[:,2]*e2[:,1];use=abs(det)>1e-22
    a,e1,e2,det=a[use],e1[use],e2[use],det[use]
    yy=center[1]-a[:,1];zz=-a[:,2];u=(yy*e2[:,2]-zz*e2[:,1])/det
    v=(e1[:,1]*zz-e1[:,2]*yy)/det
    x=a[:,0]+u*e1[:,0]+v*e2[:,0]
    good=(u>=-1e-11)&(v>=-1e-11)&(u+v<=1+1e-11)&(x>center[0])
    hit=np.sort(x[good]);need(len(hit)>0,"bore ray missing")
    hit=hit[np.r_[True,np.diff(hit)>1e-10]]
    need(len(hit)==2,"unverified annular section")
    return float(hit[0]),float(hit[1])

def source_old(t,name):
    # Only read the original evidence for the three preregistered IDs.
    need(name in OLD,"unknown historical part")
    idx=ROOT/"workspace/ed/e4b/scores.json";need(sha(idx)==INDEX_SHA,"frozen scores")
    row,=[r for r in bounded_json(idx)["rows"] if r["id"]==name]
    root=idx.parent/name/"support/candidate"; rp=root/"report.json";need(sha(rp)==row["support"]["report"],"object receipt")
    r=bounded_json(rp); obj=root/"mesh.obj";need(sha(obj)==r["mesh_sha256"] and r["status"]=="PASS"
          and r["pin_check"]["status"]=="PASS" and r["world_commit"] is False,"original object")
    v=[];tri=[]
    for line in obj.read_text().splitlines():
        f=line.split()
        if not f:continue
        if f[0]=="v":v.append(tuple(map(float,f[1:4])))
        elif f[0]=="f":
            need(len(f)==4,"nontriangulated object");tri.append([int(s.split("/")[0])-1 for s in f[1:]])
    need(t.g.orig==len(v) and np.array_equal(t.g.x[:len(v)],v),"original OBJ vertex IDs")
    need(np.array_equal(canon(t.g.tet[t.surface_order,1:]),canon(np.asarray(tri))),"original oriented face IDs")
    for n,h in OLD_LOG.items():need(sha(OLD_ROOT/n)==h,"old log mismatch")
    old=OLD_ROOT/(name+".bin");need(sha(old)==OLD[name],"old geometry commitment")
    # Legacy .bin contains old u/P/force: skip them, never use them to compute hosts or accept a case.
    with old.open("rb") as f:
        nn,pp,nt=unpack(f,"3I");need((nn,pp,nt)==(len(t.nodes),len(t.base),len(t.owner)),"old counts")
        for xyz in t.nodes:
            need(np.array_equal(unpack(f,"3i"),xyz),"old background corner order")
            f.seek(24,1); nw,=unpack(f,"i");need(1<=nw<=8,"old row length");f.seek(12*nw,1)
        need(np.array_equal(ints(f,pp*8).reshape(-1,8),t.cells),"old eight-corner binding")
        ar=np.fromfile(f,dtype=[("owner",">i4"),("xyz",">f8",(4,3))],count=nt)
        need(np.array_equal(ar["owner"],t.owner) and np.array_equal(ar["xyz"],t.g.x[t.g.tet]),"original tet order/coordinates")
        f.seek(16,1);need(not f.read(1),"trailing legacy bytes")
    ray=bore_x_hit(v,tri,np.asarray(r["request"]["center"])[:2]*r["grid_pitch"]*.1)
    return {"legacy_sha256":OLD[name],"object_sha256":r["mesh_sha256"],"geometry_ids_checked":True,
            "actual_bore_positive_ray_m":list(ray),"actual_X_overlap":ray[0]>=.032}


def map_info(t,P,host,depth):
    rows=host>=0; q=(t.nodes[:,0]-34.)**2
    target=np.flatnonzero(np.all(t.nodes==[35,34,34],axis=1)&(t.nmat==0))
    return dict(changed=int(rows.sum()),protected_weak=int(np.sum(t.fixed&~t.healthy)),full_free_dofs=int(3*(~t.fixed).sum()),
        master_free_dofs=int(3*np.sum(~t.fixed&~rows)),max_depth=int(depth.max(initial=-1)),
        depth_counts={str(int(k)):int(np.sum(depth==k)) for k in np.unique(depth[rows])},
        probe_delta=float(abs((P@q-q)[target[0]])) if len(target)==1 else None,
        fixed_rows_exact=bool(np.all(host[t.fixed]==-1)),clamped_nodes=int(t.fixed.sum()))

def read_native(path,t,P,host,depth):
    with path.open("rb") as f:
        need(f.read(8)==b"WF6AN001","native result version");n,p,ne=unpack(f,"3I")
        need((n,p,ne)==(len(t.nodes),len(t.cells),len(t.edges)),"native graph dimensions")
        piece=np.fromfile(f,dtype=[("apex",">i4"),("base",">i4",(3,)),("cells",">i4",(8,)),("material",">i4"),("fraction",">f8")],count=p)
        need(len(piece)==p and np.array_equal(piece["apex"],t.apex) and np.array_equal(piece["base"],t.base)
             and np.array_equal(piece["cells"],t.cells) and np.array_equal(piece["material"],t.pm),
             "native material/basis incidence")
        df=float(np.max(abs(piece["fraction"]-t.fraction)))
        need(df<=1e-10 and np.array_equal(piece["fraction"]>=.10,t.strong),"native material volume/eligibility")
        edges=ints(f,2*ne).reshape(-1,2);need(np.array_equal(edges,t.edges),"disagreement in actual material edges")
        u=np.empty((n,3));ku=np.empty_like(u);ext=np.empty_like(u);weight_error=0
        for i in range(n):
            x,y,z,h,d,flag,m=unpack(f,"7i")
            need(1<=m<=8 and np.array_equal([x,y,z],t.nodes[i]) and h==host[i] and d==depth[i]
                 and flag==int(t.fixed[i])+2*int(t.healthy[i]),"native topology/host/clamp disagreement")
            raw=[unpack(f,"id") for _ in range(m)]; raw.sort()
            j=np.array([v[0] for v in raw]);w=np.array([v[1] for v in raw]);sl=slice(P.indptr[i],P.indptr[i+1])
            need(np.array_equal(j,P.indices[sl]) and np.isfinite(w).all(),"native mapping parent mismatch")
            weight_error=max(weight_error,float(np.max(abs(w-P.data[sl]))))
            u[i],ku[i],ext[i]=np.array(unpack(f,"9d")).reshape(3,3)
        need(not f.read(1) and weight_error<=1e-12 and all(np.isfinite(v).all() for v in (u,ku,ext)),
             "native row weights, finite or trailing")
    return u,ku,ext,dict(native_mapping_weight_max_abs=weight_error,native_volume_fraction_max_abs=df,
                         material_edges_exact=True,full_nodes_and_clamps_exact=True)

def require_field(cond,flags,name): flags[name]=bool(cond)

def ref_case(base,name,kind,q,formal):
    t=Topology(load_geometry(base/"geometry"/(name+".bin")))
    meta=source_old(t,name) if kind=="legacy" else {}
    shape=footprint(t,kind,q if formal else None)
    meta.update(nnodes=len(t.nodes),npieces=len(t.base),ntets=len(t.owner),outer_faces=t.g.nf,
         material_edges=len(t.edges),material_components=list(map(int,t.mat_ids)),geometry_sha256=sha(base/"geometry"/(name+".bin")))
    if shape:meta["bounds_lattice_by_material"]={str(k):[a.tolist(),b.tolist()] for k,(a,b) in shape.items()}
    ref={};meta["native_results_not_opened_during_reference"]=True
    if kind=="orphan":
        try:
            mapping(t,True)
        except ValueError as e:
            if str(e)!="no legal strong host":raise
            return t,meta,{},None,None,"no legal strong host"
        return t,meta,{},None,None,"incorrectly accepted"
    K=stiffness(t);f=loading(t,kind)
    if kind!="legacy":
        box=shape[0];S=np.prod((box[1]-box[0])[[0,2]]*H);eps=2e-6/(25*H)
        meta.update(analytic_force_N=float((LA+2*MU)*eps*S),analytic_energy_J=float(.5*(LA+2*MU)*eps**2*S*25*H))
    for arm in ("A","B"):
        try:
            P,host,depth=mapping(t,arm=="B");u,ku,s=projected_solve(t,K,P,host,f)
            zu,zku,zero=projected_solve(t,K,P,host,f,zero=True)
            s["zero_max"]=float(max(np.max(abs(zu)),np.max(abs(zku)),abs(zero["reaction"]),abs(zero["energy"])))
            mo,material,surface,wall=measure(t,u,kind);s.update(mo);s.update(map_info(t,P,host,depth))
            if kind!="legacy":
                s.update(analytic_reaction_rel=relative(s["reaction"],meta["analytic_force_N"])["rel"],
                         analytic_energy_rel=relative(s["energy"],meta["analytic_energy_J"])["rel"])
            ref[arm]=(P,host,depth,u,ku,s,material,surface,wall)
        except (ValueError,ArithmeticError) as e: ref[arm]=str(e)
    return t,meta,ref,K,f,None

def relok(d,atol=1e-5):
    return d["abs"]==0 if d["zero_reference"] else d["rel"]<=atol

def a_b(s0,s1,u0,u1,samp0,samp1,surf0,surf1,wall0,wall1,t):
    d={"full_free_coeff":relative(u1[~t.fixed],u0[~t.fixed]),"material_sample":relative(samp1,samp0),
       "original_surface":relative(surf1,surf0),"reaction":relative(s1["reaction"],s0["reaction"]),
       "energy":relative(s1["energy"],s0["energy"])}
    if wall0 is not None:d["wall_eight"]=relative(wall1,wall0)
    d["historical_shift_flag"]=(any(not relok(d[k],v) for k,v in (("reaction",.03),("energy",.03),("original_surface",.05),("wall_eight",.10)))
            if wall0 is not None else None)
    return d

def audit_case(base,name,kind,item,summary):
    t,meta,ref,K,f,orphan_reason=item; out=dict(geometry=meta,arms={}); local=summary[name];cases=out["arms"]
    if kind=="orphan":
        b=local["B"]; ok=(b["status"]=="rejected" and b["reason"]=="no legal strong host"
            and orphan_reason=="no legal strong host" and local["A"]["status"]=="not_requested"
            and all(not (base/"native"/(name+"."+arm+".bin")).exists() for arm in ("A","B")))
        out.update(passed=ok,negative="isolated_material_has_no_legal_host",native_b=b["status"],independent_b=orphan_reason)
        return out
    both=[];flags={}
    for arm in ("A","B"):
        nr=local[arm];v=ref[arm]; armflags={}
        if isinstance(v,str) or nr["status"]!="ok":
            # A rejected old arm is reported; it cannot masquerade as a solution.
            cases[arm]={"status":"not_solved","reference":v if isinstance(v,str) else "solved",
                        "native":nr["status"],"native_reason":nr.get("reason")};flags[arm]=False;continue
        P,host,depth,u,ku,s,mat,surf,wall=v
        nu,nku,nf,rm=read_native(base/"native"/(name+"."+arm+".bin"),t,P,host,depth)
        nm,nmat,nsurf,nwall=measure(t,nu,kind)
        need(all(np.isfinite(nr[k]) for k in ("energy","reaction","residual","balance","work_error","iterations","zero_max")),
             "nonfinite native checks")
        ns={k:nr[k] for k in ("energy","reaction","residual","direct_free_residual","balance","work_error",
                                "iterations","zero_max","grip_probe_max","changed","protected_weak","max_depth",
                                "full_free_dofs","master_free_dofs","probe_delta","second_max_u","second_max_force","second_energy")}
        ns.update(nm)
        # Recover native reaction/work independently from its raw pre-restriction KU and f.
        rei=np.asarray(P.T@(nku-nf));f_right=float(rei[t.fixed&(t.nodes[:,1]>=47),1].sum())
        e_raw=float(.5*np.vdot(nu,nku));work=float(np.vdot(nu,nf)+np.vdot(nu[t.fixed],rei[t.fixed]))
        compares=dict(full_free_coeff=relative(nu[~t.fixed],u[~t.fixed]),material_sample=relative(nmat,mat),
            original_surface=relative(nsurf,surf),reaction=relative(ns["reaction"],s["reaction"]),
            energy=relative(ns["energy"],s["energy"]),traction_vector=relative(nf,f),
            raw_right_vs_native=relative(f_right,ns["reaction"]),raw_energy_vs_native=relative(e_raw,ns["energy"]),
            raw_virtual_work=relative(work,2*e_raw))
        if wall is not None: compares["wall_eight"]=relative(nwall,wall)
        # Check complete identities, true residuals and actual material clamp traces in both assemblies.
        for k in ("reaction","energy","material_sample","original_surface","traction_vector"):
            require_field(relok(compares[k]),armflags,"assembly_"+k)
        for k in ("raw_right_vs_native","raw_energy_vs_native","raw_virtual_work"):
            require_field(relok(compares[k],1e-6),armflags,k)
        for src,met in (("reference",s),("native",ns)):
            require_field(met["iterations"]<=2500 and met["residual"]<=1e-8 and abs(met["balance"])<=1e-6 and
                          abs(met["work_error"])<=1e-6,armflags,src+"_equilibrium")
            require_field(met["zero_max"]==0 and met["grip_trace_max"]<=1e-18,armflags,src+"_zero_and_clamp")
        require_field(all(s[k]==ns[k] for k in ("changed","protected_weak","full_free_dofs","master_free_dofs")),
                      armflags,"native_intervention_count")
        prescribe=np.zeros((int(t.fixed.sum()),3)); fid=t.nodes[t.fixed,1];prescribe[:,1]=(np.where(fid<=22,-1e-6,1e-6)*(t.nmat[t.fixed]==0))
        require_field(np.array_equal(u[t.fixed],prescribe) and np.array_equal(nu[t.fixed],prescribe),
                      armflags,"exact_all_fixed_nodes")
        if kind!="legacy":
            ns.update(analytic_reaction_rel=relative(ns["reaction"],meta["analytic_force_N"])["rel"],
                      analytic_energy_rel=relative(ns["energy"],meta["analytic_energy_J"])["rel"])
            for src,met in (("reference",s),("native",ns)):
                require_field(all(met[k] is not None and met[k]<=1e-5 for k in ("analytic_reaction_rel","analytic_energy_rel","analytic_u_rel")),
                              armflags,src+"_analytic")
            if arm=="B" and kind in ("active","gap"):
                require_field(s["changed"]>0 and s["protected_weak"]>0 and s["probe_delta"] is not None
                     and s["probe_delta"]>=1 and ns["probe_delta"] is not None and abs(ns["probe_delta"])>=1,
                     armflags,"actual_intervention")
            if arm=="A" or kind=="inactive": require_field(s["changed"]==0,armflags,"identity_control")
            if kind=="gap":
                require_field(len(t.mat_ids)==2 and np.intersect1d(np.unique(t.cells[t.pm==0]),np.unique(t.cells[t.pm==1])).size==0
                    and all(v[k]==0. for k in ("second_max_u","second_max_force","second_energy") for v in (s,ns))
                    and not np.any(nu[t.nmat!=0]) and not np.any(nku[t.nmat!=0]),armflags,"gap_isolation")
        else:
            require_field(bool(local["x_overlap_rejected"]) and meta["actual_X_overlap"] and ns["x_overlap_rejected"] and s["x_overlap_rejected"],
                          armflags,"old_X_overlap_refusal")
        full_free_status=relok(compares["full_free_coeff"])
        cases[arm]=dict(status="solved",independent=s,native=ns,diagnostics=compares,topology=rm,
            gates=armflags,old_1e5_free_coefficient_agreement=full_free_status if kind=="legacy" else None)
        flags[arm]=all(armflags.values());both.append((s,ns,u,nu,mat,nmat,surf,nsurf,wall,nwall))
    if len(both)==2:
        a,b=both
        out["A_reference_sensitivity"]={k:a_b(a[i],b[i],a[2+i],b[2+i],a[4+i],b[4+i],a[6+i],b[6+i],a[8+i],b[8+i],t)
                                        for i,k in enumerate(("independent","native"))}
    out["passed"]=(all(flags.values()) and len(flags)==2) if kind!="legacy" else None
    out["diagnostic_complete"]=len(both)==2
    return out

def run(folder,mode):
    need(sha(ROOT/"docs/WF3B_6A_PROTOCOL.md")==PROTOCOL,"preregistration differs")
    names=["active","inactive","gap","orphan"]+(list(OLD) if mode=="formal" else [])
    preref={}; errors={};clock=time.monotonic()
    # Strong blinding boundary: no native summary/weights/predictions opened until every reference is attempted.
    for n in names:
        kind="legacy" if n in OLD else n
        try:
            preref[n]=ref_case(folder,n,kind,1/8 if n=="inactive" else 1/16,mode!="engineering")
        except (ValueError,ArithmeticError,OSError,KeyError) as e: errors[n]=str(e)
    header=bounded_json(folder/"native/summary.json")
    need(header.get("schema")=="wf3b.6a.native.v1" and header.get("mode")==mode and set(header["cases"])==set(names),"incorrect case cohort or native schema")
    summary=header["cases"]
    out={}; 
    for n in names:
        if n not in preref:
            out[n]={"passed":False if n not in OLD else None,"diagnostic_complete":False,"reason":errors[n]}
            continue
        try: out[n]=audit_case(folder,n,"legacy" if n in OLD else n,preref.pop(n),summary)
        except (ValueError,ArithmeticError,OSError,KeyError,struct.error) as e:
            out[n]={"passed":False if n not in OLD else None,"diagnostic_complete":False,"reason":str(e)}
    confirm=all(out[n].get("passed") is True for n in names[:4])
    repro=dict(schema="wf3b.6a.independent.v1",mode=mode,protocol_sha256=PROTOCOL,
        cases=out,manufactured_local_method_supported=confirm,old_full_acceptance="HOLD_0_of_3_unchanged",
        legacy_complete=(all(out[n].get("diagnostic_complete",False) for n in OLD) if mode=="formal" else None),
        engineering_only=(mode=="engineering"),elapsed_reference_audit_s=time.monotonic()-clock,
        sampled_h_below=False,physical_safety_or_contact_claim=False)
    with (folder/"independent.json").open("x") as w:
        def encode(v):
            if isinstance(v,np.generic):return v.item()
            raise TypeError("not a JSON scalar")
        json.dump(repro,w,default=encode,
                  ensure_ascii=True,allow_nan=False,sort_keys=True,separators=(",",":"));w.write("\n")
    print(json.dumps({"mode":mode,"manufactured_method":confirm,"historical_diagnostics":repro["legacy_complete"],
                      "old_full_acceptance":"HOLD_0_of_3_unchanged"},sort_keys=True))
    return repro

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("folder",type=Path)
    p.add_argument("--mode",choices=("engineering","manufactured","formal"),required=True)
    args=p.parse_args();run(args.folder,args.mode)


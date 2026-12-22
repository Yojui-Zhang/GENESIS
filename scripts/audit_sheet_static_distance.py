"""B41c independent, bounded static audit and sole source-locked research entry."""
import argparse
import ctypes
from collections import Counter
from fractions import Fraction as F
import hashlib
import itertools
import json
import math
import os
from pathlib import Path
import re
import resource
import signal
import shlex
import subprocess
import sys
from time import monotonic, sleep

import numpy as np
from scripts import audit_sheet_fixed_axes as old
from scripts import audit_sheet_swept_nodes as infra

ROOT=Path(__file__).resolve().parents[1]
PROTO='a59b37ef3d114ce4fd13b01cfc567bde59e9df0418ed9031c21cd914f056a8d9'
OLD_H='fd97cd8dbb62e67c011edaa57d180881be75aa6f26003548e0de44e82999428e'
START_H='4b2ec94e794e93821fd37bcc67f883c9784d449ca79afd508e229e1aaf089bc7'
END_H='af348f944d4b4d43ef5cff39303051f8dc7b9494eff0f93cafd6f1a302ca3abd'
META_H='e56cfb8d7c104293b6bf73c1538c19c9a9ab40b4452be20406bd230b4b944f86'
TRACE_B,TRACE_N,TOTAL_T=4<<20,8192,128<<20
CAPS={'nodes':2_000_000,'leaves':5_000_000,'near':250_000,'features':2_000_000}
req,save,loads,digest,canonical,rd=old.require,old.save,old.loads,old.digest,old.canonical,old.rat
add,sub,mul,dot,cross,norm2=old.add,old.sub,old.mul,old.dot,old.cross,old.norm2
up=lambda a:np.nextafter(a,np.inf)
down=lambda a:np.nextafter(a,-np.inf)

def source_files(portable=False):
    fs={'docs/G2_B41C_PROTOCOL.md','scripts/audit_sheet_static_distance.py','scripts/audit_sheet_fixed_axes.py','scripts/audit_sheet_swept_nodes.py',
        'scripts/test_sheet_static_distance.sh','scripts/build_b41_static_distance.py','tests/b41_static_reference.cpp','native/runtime/sheet_static_distance.hpp',
        'native/runtime/check.cpp','native/runtime/contact.cpp','native/runtime/sheet_contact.cpp'}
    todo=[ROOT/s for s in fs if s.endswith(('.cpp','.hpp'))];seen=set()
    while todo:
        p=todo.pop()
        if p in seen:continue
        seen.add(p);fs.add(str(p.relative_to(ROOT)))
        for n in re.findall(r'^\s*#\s*include\s*"([^"]+)"',p.read_text(),re.M):
            q=p.parent/n
            if q.is_file():todo.append(q)
    if not portable:fs.update(('tests/test_sheet_static_distance_audit.py','tests/test_b41_static_distance_native.py'))
    files={s:digest(ROOT/s) for s in sorted(fs)}
    anchored={'docs/G2_B41C_PROTOCOL.md':PROTO,'scripts/audit_sheet_swept_nodes.py':'1a0a5977380ab39e91a1cd4b40198c3208ebb93b769b4354b0a5522d580fe542','scripts/audit_sheet_fixed_axes.py':infra.AUDITOR,
              'native/runtime/contact_tree.hpp':old.FIXED['native/runtime/contact_tree.hpp'],'native/runtime/sheet_contact.cpp':old.FIXED['native/runtime/sheet_contact.cpp']}
    anchored.update({'native/runtime/sheet_static_distance.hpp':'5746478b19a246794f19be905a8df30f3c168f4167248d48d9ee5b27b46cd7ee','scripts/build_b41_static_distance.py':'402de0d8d10a861011a4fe8cacd0fd935809ddc146d54fc24f0726fd34eede8c'})
    if not portable:anchored['tests/test_b41_static_distance_native.py']='c3772b0fd72a0d572543d4c527a8b1f1e2775ab93639e0e69f63a483d27b72f7'
    req(all(files[k]==v for k,v in anchored.items()),'fixed input source changed')
    return files

def sgn(x):return (x>0)-(x<0)
def surd_sign(a,b,r):
    """Exact sign of a+b*sqrt(r) for rationals, including equality."""
    req(r>=0,'negative threshold radicand')
    if not r or not b:return sgn(a)
    if not a:return sgn(b)
    if sgn(a)==sgn(b):return sgn(a)
    return sgn(a)*sgn(a*a-b*b*r)

def threshold(d2,delta,tau2,which):
    req(d2>=0 and delta>0 and tau2>=0 and which in (-1,1),'invalid squared-distance policy')
    if which==-1 and delta*delta<tau2:return 1
    return surd_sign(d2-delta*delta-tau2,-2*which*delta,tau2)

def decision(d2,g,world):
    if world:
        tests=list(itertools.product((F(1,10**5),rd(old.GAP)),(F(1,5*10**9)**2*g.span2,rd(old.EPS)**2*g.span2,rd(g.fspan*old.EPS)**2)))
    else:tests=[(rd(g.fgap),rd(g.ftol)**2)]
    tags=[]
    for d,t2 in tests:
        tags.append('clear' if threshold(d2,d,t2,1)>0 else 'close' if threshold(d2,d,t2,-1)<0 else 'band')
    if not world and tags[0]=='clear' and d2<=rd(g.fgap+g.ftol)**2:return 'unverified'
    return tags[0] if len(set(tags))==1 else 'unverified'

def rational(s):
    req(isinstance(s,str) and len(s)<=4096 and re.fullmatch(r'-?\d+(?:/[1-9]\d*)?',s) is not None,'invalid rational encoding');return F(s)

class Geometry(old.Geometry):
    def __init__(self,a,b,f):
        super().__init__(a,b,f);self.rest=(self.a-self.origin)*(1./self.funit)
        self.span2=norm2(sub(old.vq(np.maximum(self.a.max(0),self.b.max(0))),old.vq(self.origin)))
        self.static=bool(self.a.dtype==self.b.dtype and self.a.shape==self.b.shape and np.array_equal(self.a.view(np.uint64),self.b.view(np.uint64)));self.mem={}
    def points(self,i,world):
        req(type(i) is int and 0<=i<len(self.f),'bad indexed face')
        k=(i,world)
        if k not in self.mem:self.mem[k]=[old.vq(p) for p in (self.a if world else self.rest)[self.f[i]]]
        return self.mem[k]
    def original_pair(self,i,j):
        req(self.static and i!=j and type(i) is int and type(j) is int and min(i,j)>=0 and max(i,j)<len(self.f) and not(set(self.f[i])&set(self.f[j])),'changed, identical or originally incident source pair')
    def valid_faces(self):
        # Rigorous interval proof for cross-products, with exact fallback on ambiguous faces.
        allbad=[]
        for w in (True,False):
            pts=(self.a if w else self.rest)[self.f];a,b,c=pts[:,0],pts[:,1],pts[:,2]
            el,eh=down(b-a),up(b-a);fl,fh=down(c-a),up(c-a)
            def pr(x,X,y,Y):return np.minimum.reduce([down(x*y),down(x*Y),down(X*y),down(X*Y)]),np.maximum.reduce([up(x*y),up(x*Y),up(X*y),up(X*Y)])
            low=np.zeros(len(pts))
            for k in range(3):
                i=(k+1)%3;j=(k+2)%3
                p,q=pr(el[:,i],eh[:,i],fl[:,j],fh[:,j]);r,s=pr(el[:,j],eh[:,j],fl[:,i],fh[:,i])
                dist=np.maximum(0,np.maximum(down(p-s),-up(q-r)));low=np.maximum(0,down(low+down(dist*dist)))
            f=(self.unit2*self.norm_floor if w else self.norm_floor)
            near=np.flatnonzero(low<=up(float(f*f)))
            for i in near:
                if norm2(old.normal(self.points(int(i),w)))<=f*f:allbad.append([int(i),'meters' if w else 'normalized'])
        return {'valid':not allbad,'faces':len(self.f),'invalid_faces':allbad[:16],'invalid_count':len(allbad)}

def bary_point(T,w):
    req(len(w)==3 and min(w)>=0 and sum(w)==1,'nonfeasible source barycentric coordinates')
    return old.weighted(T,w)

def support_certificate(A,B,w,z):
    p,q=bary_point(A,w),bary_point(B,z);n=sub(p,q);d2=norm2(n)
    rem=[dot(n,sub(sub(a,b),n)) for a in A for b in B]
    return d2,rem

def local_oracle(g,i,j,world):
    """Enumerate feasible vertex/plane, edge/plane, vertex/edge and interior edge/edge contacts.
    This is not the native Minkowski-subset search. A feasible minimum is accepted only after full KKT."""
    g.original_pair(i,j);A=g.points(i,world);B=g.points(j,world);best=None;calls=0
    def offer(x,y):
        nonlocal best
        if x is None or y is None:return
        d=norm2(sub(bary_point(A,x),bary_point(B,y)))
        if best is None or d<best[0]:best=(d,x,y)
    for rev in (False,True):
        X,Y=(B,A) if rev else (A,B); emit=(lambda w,z:offer(z,w)) if rev else offer
        n=old.normal(Y);nn=norm2(n)
        for k,p in enumerate(X):
            w=old.uw(k)
            if nn:
                calls+=1;pp=sub(p,mul(n,dot(sub(p,Y[0]),n)/nn));emit(w,old.bary(pp,*Y))
                calls+=1;e=sub(X[(k+1)%3],p);h=dot(n,e)
                if h:
                    a=dot(n,sub(Y[0],p))/h
                    if 0<=a<=1:emit(old.onedge(k,a),old.bary(add(p,mul(e,a)),*Y))
            for l,b in enumerate(Y):
                calls+=1;e=sub(Y[(l+1)%3],b);den=norm2(e)
                a=max(F(0),min(F(1),dot(sub(p,b),e)/den)) if den else F(0)
                emit(w,old.onedge(l,a))
    for k,p in enumerate(A):
        u=sub(A[(k+1)%3],p);uu=norm2(u)
        for l,q in enumerate(B):
            calls+=1;v=sub(B[(l+1)%3],q);vv=norm2(v);uv=dot(u,v);df=sub(p,q);den=uu*vv-uv*uv
            if not den:continue
            x=(uv*dot(v,df)-vv*dot(u,df))/den;y=(uu*dot(v,df)-uv*dot(u,df))/den
            if 0<=x<=1 and 0<=y<=1:offer(old.onedge(k,x),old.onedge(l,y))
    req(best is not None,'no feasible dual-source point');d2,x,y=best;e,rem=support_certificate(A,B,x,y);req(e==d2,'upper bound inconsistency')
    kkt=min(rem)>=0;state=decision(d2,g,world) if kkt else ('close' if decision(d2,g,world)=='close' else 'unverified')
    return dict(label=state,kkt=kkt,upper2=str(d2),exact_min2=str(d2) if kkt else None,min_kkt_residual=str(min(rem)),
                bary_a=list(map(str,x)),bary_b=list(map(str,y)),feature_trials=calls)

def domain_certificate(g,i,j,c,world):
    req(type(c['attempts']) is int and 0<=c['attempts']<=255 and type(c['kkt']) is bool,'unbounded feature claim or missing KKT')
    if not c['kkt']:
        req(not c.get('support') and not c.get('weights') and c['label']=='unverified','claimed classification without support');return dict(label='unverified',kkt=False)
    idx,w=c['support'],list(map(rational,c['weights']))
    req(type(idx) is list and 1<=len(idx)<=4 and len(idx)==len(w) and len(set(idx))==len(idx) and all(type(v) is int and 0<=v<9 for v in idx) and min(w)>=0 and sum(w)==1,'invalid active set')
    x=[sum((z for v,z in zip(idx,w) if v//3==a),F(0)) for a in range(3)];y=[sum((z for v,z in zip(idx,w) if v%3==b),F(0)) for b in range(3)]
    req(list(map(rational,c['bary_a']))==x and list(map(rational,c['bary_b']))==y,'marginal barycentrics differ from native support')
    d2,r=support_certificate(g.points(i,world),g.points(j,world),x,y)
    req(min(r)>=0 and rational(c['min2'])==d2,'KKT, support identity or exact squared distance is false')
    state=decision(d2,g,world)
    req(c['label']==state or c['label']=='unverified','unsupported exact-bound label')
    return dict(label=c['label'],independent_policy=state,exact_min2=str(d2),min_kkt_residual=str(min(r)),kkt=True)

def legacy_axes(g,i,j,world):
    xyz=(g.a if world else g.rest);A=xyz[g.f[i]];B=xyz[g.f[j]]
    v=lambda p:tuple(map(float,p));a,b=tuple(map(v,A)),tuple(map(v,B));ea,eb=old.edges(a),old.edges(b);na,nb=cross(ea[0],ea[1]),cross(eb[0],eb[1])
    margin=(old.GAP+g.fspan*old.EPS) if world else (g.fgap+g.ftol);ans=[]
    dirs=[('axis'+str(k),tuple(float(k==d) for d in range(3))) for k in range(3)]
    dirs+=[('normal_a',na),('normal_b',nb)]
    for k in range(3):
        dirs+=[('ae'+str(k),cross(na,ea[k])),('be'+str(k),cross(nb,eb[k]))]
        dirs+=[('ee'+str(k)+str(l),cross(ea[k],eb[l])) for l in range(3)]
    for name,axis in dirs:
        n=norm2(axis);aa=[dot(q,axis) for q in a];bb=[dot(q,axis) for q in b]
        gap=max(min(aa)-max(bb),min(bb)-max(aa));skip=not name.startswith('axis') and n<1e-44
        certified=(min(aa)>max(bb)+margin or min(bb)>max(aa)+margin) if name.startswith('axis') else (not skip and gap>margin*math.sqrt(n))
        aq=old.vq(axis);n2=norm2(aq);p1=[dot(pt,aq) for pt in g.points(i,world)];p2=[dot(pt,aq) for pt in g.points(j,world)]
        precise=max(min(p1)-max(p2),min(p2)-max(p1))
        # This is the source-projection gap divided by the norm, not a Euclidean minimum.
        strict=n2>0 and precise>0 and precise*precise>rd(margin)**2*n2
        ans.append(dict(name=name,axis_hex=[z.hex() for z in axis],norm2_hex=float(n).hex(),raw_projection_gap_hex=float(gap).hex(),source_projection_gap_exact=str(precise),source_axis_norm2_exact=str(n2),strict_source_direction_at_float_gate=bool(strict),skipped=skip,native_style_separated=bool(certified)))
    return ans

class Spatial:
    """Independent Python reconstruction of the reference's split: raw face-box centers, ID ties, <=8 leaves."""
    def __init__(self,g,deadline):
        self.fb=[];self.margin=[]
        for pts in (g.a,g.rest):
            tr=pts[g.f];self.fb.append(np.stack([tr.min(1),tr.max(1)],axis=1))
        ext=np.maximum(g.a.max(0),g.b.max(0))-g.origin;ss=0.
        for x in ext:y=up(x);ss=up(ss+up(y*y))
        self.margin=[up(up(old.GAP)+up(up(math.sqrt(ss))*up(old.EPS))),up(g.fgap+g.ftol)]
        ctr=(self.fb[0][:,0]+self.fb[0][:,1])*.5;self.nodes=[];children=[];ranges=[];boxes=[];self.ix=[]
        def build(ids):
            i=len(self.nodes);self.nodes.append(None);children.append((-1,-1));ranges.append((0,0));boxes.append(None);start=len(self.ix)
            if i%256==0:infra.die_clock(deadline)
            if len(ids)<=8:
                self.ix.extend(sorted(map(int,ids)));b=np.array([[v[ids,0].min(0),v[ids,1].max(0)] for v in self.fb])
            else:
                q=ctr[ids];k=int(np.argmax(q.max(0)-q.min(0)));o=ids[np.lexsort((ids,q[:,k]))];m=len(o)//2
                l=build(o[:m]);r=build(o[m:]);children[i]=(l,r);b=np.stack([np.minimum(boxes[l][:,0],boxes[r][:,0]),np.maximum(boxes[l][:,1],boxes[r][:,1])],axis=1)
            boxes[i]=b;ranges[i]=(start,len(self.ix));return i
        build(np.arange(len(g.f)));self.nodes=children;self.ranges=ranges;self.boxes=np.asarray(boxes);self.ix=np.asarray(self.ix,int)
        req(np.array_equal(np.sort(self.ix),np.arange(len(g.f))),'independent partition omits or duplicates original faces')
    def split(self,i,j):
        l,r=self.nodes[i];p,q=self.nodes[j];a,b=self.ranges[i];c,d=self.ranges[j]
        if i==j and l>=0:return [(l,l),(l,r),(r,r)]
        if l>=0 and (p<0 or b-a>=d-c):return [(l,j),(r,j)]
        if p>=0:return [(i,p),(i,q)]
        return []

def arr_file(p,dtype):
    p=Path(p);dt=np.dtype(dtype);sz=p.stat().st_size;req(sz%dt.itemsize==0,'truncated reference stream')
    return np.memmap(p,dtype=dt,mode='r') if sz else np.empty(0,dtype=dt)

def boxsafe(a,b,mar):
    diff=np.maximum(0,np.maximum(down(a[:,0]-b[:,1]),down(b[:,0]-a[:,1])))
    acc=np.zeros(len(diff));sq=np.maximum(0,down(diff*diff))
    for i in range(3):acc=np.maximum(0,down(acc+sq[:,i]))
    return acc>up(mar*mar)

def directions_ok(g,aa,bb,normals,world,margin):
    pts=g.a if world else g.rest;A=pts[g.f[aa]];B=pts[g.f[bb]];nrm=np.zeros(len(aa))
    for k in range(3):nrm=up(nrm+up(normals[:,k]*normals[:,k]))
    threshold0=up(margin*up(np.sqrt(nrm)));plus=np.isfinite(nrm)&(nrm>0);minus=plus.copy()
    for i in range(3):
        for j in range(3):
            dif=A[:,i]-B[:,j];lo=np.zeros(len(aa));hi=lo.copy()
            for k in range(3):
                dl=down(dif[:,k]);dh=up(dif[:,k]);v=normals[:,k];left=np.where(v>=0,dl,dh);right=np.where(v>=0,dh,dl)
                lo=down(lo+down(left*v));hi=up(hi+up(right*v))
            plus&=lo>threshold0;minus&=hi< -threshold0
    return plus|minus

def inspect_global(g,p,meta,deadline,limits):
    blocks=arr_file(p/'blocks.bin',[('ij','<u4',(2,)),('tag','<u4'),('n','<u4')]);q=arr_file(p/'pairs.bin',[('ij','<u4',(2,)),('code','<u4')])
    axes=arr_file(p/'directions.bin',[('ij','<u4',(2,)),('axes','<f8',(2,3))]);tree=Spatial(g,deadline)
    total=len(g.f)*(len(g.f)-1)//2;box_pairs=0;pending=0;tokens=0;m=0;visited=0
    st=[(0,0)];pool={};far_a=[];far_b=[]
    for r in blocks:
        if tokens%512==0:infra.die_clock(deadline)
        tokens+=1;i,j=map(int,r['ij']);tag,used=int(r['tag']),int(r['n'])
        while st and st[-1]!=(i,j):
            u,v=st.pop();children=tree.split(u,v);visited+=1;req(children,'invalid sparse partition (missing/duplicate/overlapping terminal)');st.extend(reversed(children))
        req(st and st.pop()==(i,j),'duplicate or unreachable reference terminal')
        visited+=int(tag!=0);a,b=tree.ranges[i];c,d=tree.ranges[j];represented=(b-a)*(b-a-1)//2 if i==j else (b-a)*(d-c)
        if tag==0:req(used==0,'pending node consumed unexpected leaves');pending+=represented
        elif tag==1:
            req(i!=j and used==0,'invalid separated subtree');far_a.append(i);far_b.append(j);box_pairs+=represented
        else:
            req(tag in (2,3) and not tree.split(i,j) and 0<=used<=represented and (tag==3 or used==represented),'invalid leaf-terminal charge')
            key=(b-a,d-c,i==j)
            if key not in pool:
                pool[key]=np.triu_indices(b-a,1) if i==j else (np.repeat(np.arange(b-a),d-c),np.tile(np.arange(d-c),b-a))
            u,v=pool[key];seen=q['ij'][m:m+used]
            req(len(seen)==used and np.array_equal(seen[:,0],tree.ix[a+u[:used]]) and np.array_equal(seen[:,1],tree.ix[c+v[:used]]),'corrupt original face-pair identity/order')
            m+=used;pending+=represented-used
    req(not st and m==len(q)==meta['leaf_charges'] and tokens==meta['terminal_entries'] and len(q)<=limits['leaves'] and visited==meta['node_tests']<=limits['nodes'] and meta['potential_expensive']<=limits['near'] and meta['support_trials']<=limits['features'],'sparse root partition/instrumentation mismatch')
    far_a=np.asarray(far_a,dtype=int);far_b=np.asarray(far_b,dtype=int)
    for t in range(0,len(far_a),4096):
        infra.die_clock(deadline);l=far_a[t:t+4096];r=far_b[t:t+4096]
        for k in (0,1):req(np.all(boxsafe(tree.boxes[l,k],tree.boxes[r,k],tree.margin[k])),'unsubstantiated whole-node Euclidean lower bound')
    z=0;cnt=Counter();nearids=[]
    for t in range(0,len(q),4096):
        infra.die_clock(deadline);part=q[t:t+4096];a,b=part['ij'].T;codes=part['code'];inc=np.zeros(len(a),bool)
        for i in range(3):
            for j in range(3):inc|=g.f[a,i]==g.f[b,j]
        req(np.array_equal(codes==1,inc) and np.all((1<=codes)&(codes<=4)),'face adjacency or coded proof type mismatch')
        for k in (0,1):
            mask=codes==2;req(np.all(boxsafe(tree.fb[k][a[mask]],tree.fb[k][b[mask]],tree.margin[k])),'false per-face Euclidean AABB evidence')
        zz=codes==3;count=int(zz.sum());v=axes[z:z+count];req(np.array_equal(part['ij'][zz],v['ij']),'absent/misaligned fixed direction')
        for k in (0,1):req(np.all(directions_ok(g,a[zz],b[zz],v['axes'][:,k],k==0,tree.margin[k])),'false strict dual source support plane')
        z+=count;nearids.extend(map(tuple,part['ij'][codes==4].tolist()))
        for typ in (1,2,3,4):cnt[typ]+=int(np.sum(codes==typ))
    req(z==len(axes) and cnt[3]+cnt[4]==meta['potential_expensive']<=limits['near'] and len(nearids)<=limits['near'] and total==box_pairs+len(q)+pending,'unaccounted original unordered pairs')
    return dict(total=total,block_pairs=box_pairs,block_records=len(far_a),shared=cnt[1],box_leaf=cnt[2],axis_leaf=cnt[3],
                exact_queue_length=cnt[4],spatial_pending=pending,leaf_charges=len(q),node_tests=meta['node_tests'],costly_trials=meta['support_trials'],spatial_stop=meta['stop']),nearids

def global_child(folder,start,anchor,p,exe,seconds,limits=CAPS):
    ts=monotonic();deadline=ts+seconds;total_guaranteed=None
    try:
        g=Geometry.read(folder,start,anchor);req(g.static,'global static classifier rejects an entire moving input');total_guaranteed=len(g.f)*(len(g.f)-1)//2
        valid=g.valid_faces();req(valid['valid'],'unqualified originally degenerate face(s)')
        launch=[str(exe),'global',str(start),str(p),str(max(.005,(deadline-monotonic())*.45)),*[str(limits[k]) for k in ('nodes','leaves','near','features')]]
        owner=os.getpid();cmd=subprocess.run(launch,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=max(.05,deadline-monotonic()),preexec_fn=lambda:die_with_verifier(owner))
        req(cmd.returncode==0,'independent spatial helper failure');meta=loads(cmd.stdout);base,pairs=inspect_global(g,p,meta,deadline,limits)
        states=Counter();nf=0;near_w=None;band_w=None;exact_rows=0;reason=None
        with (p/'exact.jsonl').open('x') as f:
            for i,j in pairs:
                if monotonic()>deadline-.15:reason='independent exact time';break
                if nf+base['costly_trials']+78>limits['features']:reason='independent support quota';break
                if f.tell()>32*(1<<20):reason='independent exact evidence size';break
                w,n=[local_oracle(g,i,j,k) for k in (True,False)];nf+=w['feature_trials']+n['feature_trials']
                action=w['label'] if w['label']==n['label'] else 'unverified'
                if action=='close':
                    x=list(map(rational,w['bary_a']));y=list(map(rational,w['bary_b']));d2=norm2(sub(bary_point(g.points(i,False),x),bary_point(g.points(j,False),y)))
                    if decision(d2,g,False)!='close':action='unverified'
                row=dict(i=i,j=j,meters=w,normalized=n,label=action);states[action]+=1;exact_rows+=1
                f.write(json.dumps(row,sort_keys=True,separators=(',',':'))+'\n')
                if action=='band' and band_w is None:band_w=row
                if action=='close':near_w=row;break
        omitted=base['spatial_pending']+len(pairs)-exact_rows+states['unverified']
        closed=base['block_pairs']+base['shared']+base['box_leaf']+base['axis_leaf']+states['clear']+states['close']+states['band']
        req(closed+omitted==base['total'],'final pair accounting mismatch')
        state='close' if near_w else 'unverified' if omitted else 'band' if band_w else 'clear'
        rec=dict(valid=state!='unverified',label=state,coverage_complete=omitted==0,classified_or_shared_pairs=closed,unresolved_or_unvisited_pairs=omitted,
                 evidence_scope='every terminal and real leaf retained; a strict feasible close witness need not be the global minimum',
                 exact_class_counts=dict(states),exact_feature_trials=nf,total_charged_feature_trials=nf+base['costly_trials'],first_close=near_w,first_band=band_w,
                 pending_exact_list_offset=exact_rows,stop_reason=reason or meta['stop'] or None,face_regularity=valid,**base)
        rec['evidence_sha256']={x:digest(p/x) for x in ('blocks.bin','pairs.bin','directions.bin','exact.jsonl')}
    except (ValueError,ArithmeticError,TimeoutError,MemoryError,OSError,subprocess.TimeoutExpired) as e:
        rec=dict(valid=False,label='unverified',coverage_complete=False,total=total_guaranteed,unresolved_or_unvisited_pairs=total_guaranteed,reason=str(e)[:220])
    rec['elapsed_s']=monotonic()-ts;rec['peak_rss_bytes']=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
    if rec['peak_rss_bytes']>512*(1<<20) or rec['elapsed_s']>seconds:rec.update(valid=False,label='unverified',reason='independent audit resource cap')
    save(p/'report.json',rec)

def verify_trace(path,g,anchor,deadline,*,native_tests=5_000_000,baseline_tests=None,first_exe=None,source=None):
    ts=monotonic();checked=seen=0;first=None;counts=Counter();trials=[0,0];last=0;actions=[];footer={}
    try:
        req(path.is_file() and not path.is_symlink() and path.stat().st_size<=TRACE_B and digest(path)==anchor,'missing, oversized or changed native trace')
        with path.open() as f:
            header=loads(f.readline());req(header==dict(type='header',schema='b41c.static-distance-trace.v1',max_bytes=TRACE_B,max_certs=TRACE_N),'wrong header or bounds')
            for line in f:
                req(monotonic()<deadline,'independent trace wall cap')
                row=loads(line)
                if row.get('type')=='end':
                    req(not footer,'duplicate closure');footer=row;continue
                req(not footer and row.get('type')=='pair' and row['seq']==seen and row['first'] is (seen==0) and seen<TRACE_N,'trace order, origin, flag or limit')
                i,j=row['i'],row['j'];visit=row['visit'];g.original_pair(i,j);seen+=1
                req(row['a']==row['b']=='garment' and row['probe']==1 and old.hexnum(row['t'])==0 and type(visit) is int and last<visit<=native_tests,'wrong layer, phase or visit');last=visit
                for key,val in [('unit',g.funit),('gap_norm',g.fgap),('tol_norm',g.ftol),('clearance_m',old.GAP),('tol_m',g.fspan*old.EPS)]:
                    req(old.hexnum(row[key])==val,'wrong scale: '+key)
                for world in (True,False):
                    lim=g.norm_floor*(g.unit2 if world else 1)
                    if any(row[k]['kkt'] for k in ('world','normalized')):
                        req(all(norm2(old.normal(g.points(face,world)))>lim*lim for face in (i,j)),'unqualified face for exact claim')
                w=domain_certificate(g,i,j,row['world'],True);n=domain_certificate(g,i,j,row['normalized'],False)
                act=row['action'];req(act in ('unverified','clear','close','band') and (act=='unverified' or w['label']==n['label']==act),'unsupported combined outcome')
                if act=='clear':
                    req(rational(n['exact_min2'])>rd(g.fgap+g.ftol)**2,'actual normalized margin not strictly separated')
                if act=='close':
                    x=list(map(rational,row['world']['bary_a']));y=list(map(rational,row['world']['bary_b']))
                    d2=norm2(sub(bary_point(g.points(i,False),x),bary_point(g.points(j,False),y)))
                    U=rd(old.hexnum(row['distance_upper_bound_m']));squared=rational(w['exact_min2'])
                    req(0<=U<min(F(1,100000),rd(old.GAP)) and decision(d2,g,False)=='close' and all(threshold(squared,U,t,-1)<=0 for t in (F(1,5*10**9)**2*g.span2,rd(old.EPS)**2*g.span2,rd(g.fspan*old.EPS)**2)),'unsupported same-source close or nonconservative upper')
                if seen==1:
                    labels=[('coord',k,-1) for k in range(3)]+[('face_a',-1,-1),('face_b',-1,-1)]
                    for k in range(3):labels.extend([('ae',k,-1),('be',-1,k)]+[('ee',k,l) for l in range(3)])
                    computed=legacy_axes(g,i,j,False);supplied=row['legacy_axes'];req(len(supplied)==len(computed)==len(labels)==20,'incomplete original-axis set')
                    for desc,target,data in zip(labels,computed,supplied):
                        req((data['family'],data['i'],data['j'])==desc and all(old.hexnum(k)==float.fromhex(v) for k,v in zip(data['axis'],target['axis_hex'])) and len(data['axis'])==3 and
                            old.hexnum(data['norm2'])==float.fromhex(target['norm2_hex']) and old.hexnum(data['projected_gap'])==float.fromhex(target['raw_projection_gap_hex']) and
                            data['active'] is (not target['skipped']) and data['separated'] is target['native_style_separated'] and not data['separated'],'wrong source-axis identity, projection or original decision')
                    req(first_exe is not None and source is not None and monotonic()<deadline,'no independent first-blocker reconstruction')
                    cp=subprocess.run([str(first_exe),'first',str(source)],stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=deadline-monotonic(),check=True)
                    order=loads(cp.stdout);req(order['i']==i and order['j']==j and order['visit']==visit and baseline_tests==visit,'original visit order or A stopping count mismatch')
                    oi=[local_oracle(g,i,j,k) for k in (True,False)]
                    for check,pair in zip(oi,(w,n)):
                        if pair['kkt']:req(check['kkt'] and check['exact_min2']==pair['exact_min2'],'independent geometric-feature minimizer mismatch')
                    first=dict(i=i,j=j,visit=visit,t=0,source_order=order,unit_hex=g.funit.hex(),gap_norm_hex=g.fgap.hex(),tol_norm_hex=g.ftol.hex(),
                        original_normalized_axes=computed,meters_axes_diagnostic=legacy_axes(g,i,j,True),meters=oi[0],normalized=oi[1],native_action=act,
                        original_finite_directions_insufficient_at_this_pair=(act=='clear' and w['kkt'] and n['kkt'] and not any(v['strict_source_direction_at_float_gate'] for v in computed)))
                req(not actions or actions[-1]['action']=='clear','traversal continued after non-clear blocker')
                counts[act]+=1;trials[0]+=row['world']['attempts'];trials[1]+=row['normalized']['attempts']
                actions.append({'i':i,'j':j,'visit':visit,'action':act});checked+=1
        req(footer.get('complete') is True and footer['unrecorded']==0 and footer['certs']==footer['attempted']==checked and
            [footer['world_trials'],footer['normalized_trials']]==trials and all(counts[k]==footer[k] for k in ('clear','close','band','unverified')) and
            type(footer['exact_seconds']) in (float,int) and 0<=footer['exact_seconds']<=15,'incomplete or inconsistent trace closure')
        if not g.static:req(checked==0,'new branch touched genuinely moving input')
        req(monotonic()<deadline,'independent trace wall cap')
        return dict(valid=True,checked=checked,first=first,actions=actions,costs=footer,action_counts=dict(counts),elapsed_s=monotonic()-ts)
    except (OSError,ValueError,TypeError,KeyError,IndexError,ZeroDivisionError,subprocess.SubprocessError,TimeoutError) as e:
        return dict(valid=False,checked=checked,seen=seen,first=first,action_counts=dict(counts),reason=str(e)[:190],elapsed_s=monotonic()-ts)

def native_witness(g,raw):
    r=old.check_fail(g,raw)
    if not r['valid'] or not g.static:return r
    try:
        i,j=r['face_a'],r['face_b'];x=list(map(rational,r['barycentric_a_rational']));y=list(map(rational,r['barycentric_b_rational']))
        qs=[norm2(sub(bary_point(g.points(i,k),x),bary_point(g.points(j,k),y))) for k in (True,False)]
        req(all(decision(q,g,k)=='close' for k,q in zip((True,False),qs)),'strict dual-domain upper plus tolerance not certified')
        r['same_points_strict_dual']=True
    except (ValueError,TypeError,KeyError) as e:r.update(valid=False,reason=str(e)[:160])
    return r

require=req

def native(exe,folder,start,d,tag,flags,remaining):
    d.mkdir(mode=0o700);tr=d/'trace.jsonl';anchor=old.files_anchor(folder,start)
    cap=min(TRACE_B,remaining) if tag=='B' else TRACE_B
    env=os.environ.copy()
    for n in ('GENESIS_B41_AXIS_TRACE','GENESIS_B41_NODE_TRACE','GENESIS_B41_STATIC_TRACE'):env.pop(n,None)
    if tag=='B':env['GENESIS_B41_STATIC_TRACE']=str(tr)
    opts=dict([('--max-tests','5000000')]+list(zip(flags[::2],flags[1::2])))
    cmd=[str(exe),str(folder),'--sheet-from',str(start),'--sheet-self','--clearance','1e-5']
    for k,v in opts.items():cmd.extend((k,v))
    def limit():resource.setrlimit(resource.RLIMIT_FSIZE,(cap,cap))
    ts=monotonic();state='NOT_EXECUTED';error='';rc=None;raw={};stdout=stderr=b''
    if cap>=256:
        try:
            p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,preexec_fn=limit)
            try:stdout,stderr=p.communicate(timeout=max(.01,15-(monotonic()-ts)))
            except subprocess.TimeoutExpired:p.kill();stdout,stderr=p.communicate();raise
            if monotonic()-ts>15:raise subprocess.TimeoutExpired(cmd,15)
            rc=p.returncode
            if rc==1:state='REJECTED'
            elif rc in (0,2,3):
                raw=loads(stdout.decode('utf8'))
                require(raw.get('format')=='sheet-clearance-v1' and raw['status']=={0:'PASS',2:'FAIL',3:'UNVERIFIED'}[rc]
                        and raw['scope']=='inter-layer-and-nonincident-self' and raw['pairs']==[] and len(raw['self'])==1
                        and raw['self'][0]['a']==raw['self'][0]['b']=='garment','invalid native output')
                state=raw['status']
            else:state='REJECTED';error='native exit '+str(rc)
        except subprocess.TimeoutExpired:state='UNVERIFIED';error='native 15s timeout'
        except (OSError,ValueError,KeyError,UnicodeError) as e:state='REJECTED';error=str(e)[:160]
    else:error='global trace budget exhausted before B call'
    wall=monotonic()-ts
    for name,val in (('stdout',stdout),('stderr',stderr)):
        with (d/name).open('xb') as f:f.write(val)
    require(old.files_anchor(folder,start)==anchor,'input changed inside native call')
    return dict(status=state,rc=rc,error=error,wall_s=wall,raw=raw,binary=digest(exe),anchor=anchor,
                stdout_sha256=digest(d/'stdout'),stderr_sha256=digest(d/'stderr'),
                trace_sha256=digest(tr) if tr.is_file() else None,trace_bytes=tr.stat().st_size if tr.is_file() else 0)


# Diagnostic invocation of the *existing candidate component*, not an independent solver, not a historical
# native call. It sees just the two purchased source triangles and fixed threshold, never oracle output.
COMPONENT=r'''#include "sheet_static_distance.hpp"
#include <iostream>
int main(){using namespace b41c; Source world; double gn,tn;
 for(int k=0;k<3;++k)if(!(std::cin>>world.lo[k]>>world.hi[k]))return 2;
 if(!(std::cin>>world.delta>>world.tau>>gn>>tn))return 2;
 Json::Value result(Json::arrayValue);
 for(int w=0;w<2;++w){Tri a,b;for(Tri* o:{&a,&b})for(auto& v:*o)for(auto& z:v)if(!(std::cin>>z))return 2;
  auto c=closest(Pair(a,b));auto policy=w?normalized(gn,tn):physical(world);auto label=c.valid?classify(c.d2,policy):"unverified";
  if(w&&label=="clear"&&c.d2<=sq(exact(gn+tn)))label="unverified";
  result.append(info(c,label));}
 std::cout<<wire(result);return 0;
}'''

def build_component(out):
    flags=['-std=c++17','-O2','-ffp-contract=off','-fno-fast-math']
    env=dict(os.environ);prefix=env.get('GENESIS_B41C_JSONCPP_PREFIX')
    if prefix:
        p=Path(prefix);pc=list(p.glob('lib*/pkgconfig/jsoncpp.pc'))+list(p.glob('lib/*/pkgconfig/jsoncpp.pc'))+list(p.glob('share/pkgconfig/jsoncpp.pc'))
        req(len(pc)==1,'unconfirmed private component dependency');env.update(PKG_CONFIG_PATH='',PKG_CONFIG_LIBDIR=str(pc[0].parent))
    cf=shlex.split(subprocess.check_output(['pkg-config','--cflags','jsoncpp'],text=True,env=env))
    lf=shlex.split(subprocess.check_output(['pkg-config','--libs','jsoncpp'],text=True,env=env))
    if prefix:lf.append('-Wl,-rpath,'+subprocess.check_output(['pkg-config','--variable=libdir','jsoncpp'],text=True,env=env).strip())
    subprocess.run(['g++',*flags,'-I'+str(ROOT/'native/runtime'),*cf,'-x','c++','-','-o',str(out),*lf],input=COMPONENT,text=True,check=True,env=env,timeout=80)

def component_check(exe,g,first_pair,known):
    i,j=first_pair;vals=[x for k in range(3) for x in (g.origin[k],np.maximum(g.a.max(0),g.b.max(0))[k])]+[old.GAP,g.fspan*old.EPS,g.fgap,g.ftol]
    for k in (True,False):
        pts=g.a if k else g.rest
        for face in (i,j):vals.extend(pts[g.f[face]].flatten().tolist())
    env=dict(os.environ);env.pop('GENESIS_B41_STATIC_TRACE',None)
    raw=subprocess.run([str(exe)],input=(' '.join(format(float(z),'.17g') for z in vals)+'\n').encode(),capture_output=True,env=env,timeout=15,check=True).stdout
    rows=loads(raw);req(len(rows)==2,'incomplete direct component diagnostics')
    checks=[domain_certificate(g,i,j,rec,k) for rec,k in zip(rows,(True,False))]
    req(all(z['kkt'] and z['exact_min2']==ref['exact_min2'] for z,ref in zip(checks,known)),'direct candidate component vs feature-oracle discrepancy')
    return dict(source_pair=[i,j],component_stdout_sha256=hashlib.sha256(raw).hexdigest(),candidate_domains=rows,dual_KKT_from_source=checks,
                scope='direct public synthetic component only; not an additional original checker call, no change to legacy first-pass dispatch')

def die_with_verifier(parent):
    # Linux PR_SET_PDEATHSIG, invoked only in the child between fork and exec. If the parent
    # has already gone, exit immediately. The actual standalone reference has no descendants.
    libc=ctypes.CDLL(None,use_errno=True)
    if libc.prctl(1,int(signal.SIGKILL),0,0,0)!=0 or os.getppid()!=parent:os._exit(98)

def kill_owned_tree(proc):
    # Only our direct independent verifier. Its single reference helper is tied to its lifetime
    # by PR_SET_PDEATHSIG; both also remain inside the outer study's supervised process group.
    if proc.poll() is None:proc.kill()

class Study:
    def __init__(self,d,build,reference):
        self.out=d;self.bins={'A':build/'old-check','B':build/'distance-check'};self.ref=reference
        self.component=d/'static-component';self.component_calls=0;self.component_s=0.;self.calls=self.trace_bytes=0;self.audit_sec=self.trace_s=self.cover_s=self.witness_s=self.ready_s=0.;self.native_s={'A':0.,'B':0.}
    def observe(self,d,start,code,g,flags=(),invalid=False):
        anchor=old.files_anchor(d,start);item=self.out/'calls'/('%04d'%self.calls);item.mkdir();self.calls+=1;arms={};frame_origin=self.audit_sec
        for tag in ('A','B'):
            p=item/tag;r=native(self.bins[tag],d,start,p,tag,flags,TOTAL_T-self.trace_bytes);self.trace_bytes+=r['trace_bytes'];self.native_s[tag]+=r['wall_s']
            req(r['anchor']==anchor and self.trace_bytes<=TOTAL_T,'native source identity or aggregate trace allowance')
            if tag=='B':
                t=monotonic();remaining=min(90-(self.audit_sec-frame_origin),300-self.audit_sec)
                if invalid and not r['trace_bytes'] and r['status']=='REJECTED':r['audit']=dict(valid=True,checked=0,pre_kernel_rejection=True,action_counts={})
                elif remaining<=0:r['audit']=dict(valid=False,checked=0,reason='independent time limit')
                else:r['audit']=verify_trace(p/'trace.jsonl',g,r['trace_sha256'],t+remaining,native_tests=r['raw'].get('triangle_tests',0),baseline_tests=arms['A']['raw'].get('triangle_tests'),first_exe=self.ref,source=start)
                dt=monotonic()-t;self.audit_sec+=dt;self.trace_s+=dt
                if dt>remaining:r['audit'].update(valid=False,reason='independent time limit')
            if r['status']=='FAIL':
                t=monotonic()
                try:r['witness_audit']=native_witness(g,r['raw']) if g is not None and self.audit_sec-frame_origin<90 and self.audit_sec<300 else dict(valid=False,reason='source or audit time unavailable')
                except (IndexError,TypeError,ArithmeticError,ValueError) as e:r['witness_audit']=dict(valid=False,reason=str(e)[:120])
                dt=monotonic()-t;self.audit_sec+=dt;self.witness_s+=dt
                if self.audit_sec-frame_origin>90 or self.audit_sec>300:r['witness_audit'].update(valid=False,reason='independent time limit')
            valid=(tag=='A' or r['audit']['valid']) and (r['status']!='FAIL' or r['witness_audit']['valid'])
            r['checked_status']=r['status'] if valid else 'UNVERIFIED';r['raw_directory']=str(p.relative_to(self.out));save(p/'receipt.json',r);arms[tag]=r
        return dict(code=code,inputs=anchor,origin_audit_seconds=frame_origin,**arms)
    def cover(self,d,start,label,c):
        elapsed=self.audit_sec-c['origin_audit_seconds'];rem=min(90-elapsed,300-self.audit_sec)
        if rem<=.1:return dict(valid=False,label='unverified',coverage_complete=False,reason='per-frame or cumulative audit time limit')
        folder=self.out/'coverage'/label;folder.mkdir();t=monotonic();peak=0;reason=None
        args=[sys.executable,'-B','-m','scripts.audit_sheet_static_distance','--coverage-child',str(d),str(start),json.dumps(c['inputs']),str(folder),str(self.ref),str(max(.01,rem-.08))]
        with (folder/'stderr').open('xb') as ferr:
            proc=subprocess.Popen(args,stdout=subprocess.DEVNULL,stderr=ferr,start_new_session=False)
            try:
                while proc.poll() is None:
                    rss=infra.tree_rss(proc.pid);peak=max(peak,rss)
                    if monotonic()-t>rem or rss>512*(1<<20):
                        reason='independent process tree 512 MiB or original time limit';kill_owned_tree(proc);break
                    sleep(.025)
                rc=proc.wait()
            finally:
                if proc.poll() is None:kill_owned_tree(proc);proc.wait()
        dt=monotonic()-t;self.cover_s+=dt;self.audit_sec+=dt
        if rc==0 and (folder/'report.json').is_file():r=loads((folder/'report.json').read_text())
        else:r=dict(valid=False,label='unverified',coverage_complete=False,reason=reason or 'independent worker exited before source proof')
        if dt>rem or self.audit_sec>300 or reason:r.update(valid=False,label='unverified',coverage_complete=False,reason=reason or 'independent elapsed limit')
        r.update(outer_wall_s=dt,sampled_process_tree_peak_rss_bytes=peak,raw_directory=str(folder.relative_to(self.out)))
        return r

def controls(registered):
    """Public analytical mechanisms. Engineering changes lengths, offsets, orientation parameters and boundary span."""
    s=.125 if registered else .171875;delta=old.GAP;corner=(2/3 if registered else .69)*delta
    prefs=[]
    def addcase(name,geo,goal,*,other=None,faces=None,meta=None,flags=()):
        a=np.asarray(geo,dtype='f8').reshape(-1,3);f=np.arange(len(a)).reshape(-1,3) if faces is None else np.asarray(faces)
        prefs.append(dict(name=name,a=a,b=(a.copy() if other is None else np.asarray(other).reshape(-1,3)),f=f,goal=goal,meta=meta or {},flags=flags))
    def corners(g):return np.array([[(0,0,0),(-s,0,0),(0,-s,0)],[(g,g,g),(g+s,g,g),(g,g+s,g)]],dtype=float)
    pos=corners(corner)
    addcase('three-coordinate-corners',pos,'activate',meta={'corner_g':corner})
    addcase('swapped-winding',pos[::-1,::-1,:],'activate',meta={'corner_g':corner})
    addcase('corner-strict-close',corners((.5 if registered else .375)*delta),'close')
    addcase('zero-corner',corners(0),'zero')
    A=[[-s,-s,0],[s,-s,0],[0,s,0]]
    addcase('interior-edge-through-face',[A,[[-s/8,0,-s],[s/8,0,s],[s/2,s/2,s]]],'penetration')
    addcase('coplanar-cross',[A,[[0,-s,0],[s,s/2,0],[-s,s/2,0]]],'zero')
    addcase('coincident-distinct-source-ids',[A,A],'zero')
    addcase('original-id-edge',A+[[0,-s, s]],'shared',faces=[[0,1,2],[1,0,3]])
    h=delta*(2.125 if registered else 2.4)
    rot=lambda x,y,z:(.6*x-.8*y,.8*x+.6*y,z)
    addcase('skew-edge-edge',[[rot(-s,0,0),rot(s,0,0),rot(0,-s,-s)],[rot(0,-s,h),rot(0,s,h),rot(s,0,h+s)]],'skew')
    addcase('point-face-interior',[A,[[0,0,h],[s/8,0,h+s/2],[0,s/8,h+s/2]]],'pointface')
    # Two remote triangle extrema fix the exact original box, independent of target heights.
    extent=2. if registered else 1.5
    L=extent;guard=[[[-L,-L,-L],[-L+s,-L,-L],[-L,-L+s,-L]],[[L,L,L],[L-s,L,L],[L,L-s,L]]]
    def planes(v):return np.array([A,[[x,y,v] for x,y,_ in A]]+guard)
    span2=F(12)*rd(L)**2;eps=F(1,5*10**9);nom=F(1,100000)
    for direction,label in [(-1,'lower'),(0,'nominal'),(1,'upper')]:
        guess=float(nom)+direction*float(eps)*math.sqrt(float(span2))
        def side(v):return sgn(rd(float(v))-nom) if not direction else threshold(rd(float(v))**2,nom,eps**2*span2,direction)
        lo=hi=guess
        while side(lo)>=0:lo=math.nextafter(lo,-math.inf)
        while side(math.nextafter(lo,math.inf))<0:lo=math.nextafter(lo,math.inf)
        while side(hi)<=0:hi=math.nextafter(hi,math.inf)
        while side(math.nextafter(hi,-math.inf))>0:hi=math.nextafter(hi,-math.inf)
        for v,sig,ident in [(lo,-1,'below'),(hi,1,'above')]:
            addcase('ulp-'+label+'-'+ident,planes(v),'ulp',meta={'h':v,'sign':sig,'boundary':direction,'span2':str(span2)})
    addcase('known-band',planes(delta),'band',meta={'h':delta,'span2':str(span2)})
    mixed=list(planes(delta))+[[[x+3*s,y,0] for x,y,_ in A],[[x+3*s,y,delta/4] for x,y,_ in A]]
    addcase('band-at-one-place-close-at-another',mixed,'local_not_global')
    addcase('large-legal-translation',pos+(2**19 if registered else 2**16),'translated')
    addcase('large-domain-rejected',pos+(2**26 if registered else 2**23),'reject')
    move=np.array([s/16,-s/8,0.])
    addcase('moving-input-disabled',pos,'dynamic',other=pos+move)
    addcase('one-original-leaf-charge',pos,'budget',flags=('--max-tests','1'))
    addcase('one-original-motion-probe',pos,'budget',other=pos+move,flags=('--max-probes','1'))
    addcase('degenerate-original',[[[0,0,0],[s,0,0],[2*s,0,0]],[[0,0,h],[s,0,h],[0,s,h]]],'degenerate')
    return prefs

def evaluate(st,registered):
    items=[]
    for idx,v in enumerate(controls(registered)):
        t=monotonic();p=st.out/'geometry'/('%03d'%idx);start=old.geometry_artifacts(p,v['a'],v['b'],v['f']);anchor=old.files_anchor(p,start)
        goal=v['goal'];g=Geometry.read(p,start,anchor);st.ready_s+=monotonic()-t
        c=st.observe(p,start,v['name'],g,v['flags'],goal=='reject');a,b=c['A'],c['B'];ar,br=a['status'],b['status'];aud=b['audit'];m=v['meta'];checks={'individual_trace_or_input_refusal':aud['valid']}
        pair=None;cover=None;public_min=None;disabled=lambda:old.strip_time(a['raw'])==old.strip_time(b['raw']) and not aud.get('checked',0)
        if goal not in ('shared','dynamic','reject','budget','degenerate'):
            t=monotonic();pair=[local_oracle(g,0,1,k) for k in (True,False)];st.audit_sec+=monotonic()-t
            checks['two_independently_certified_pair_minima']=all(z['kkt'] for z in pair)
        if goal in ('close','zero','penetration','skew','pointface') and pair is not None and aud.get('checked')==0:
            t=monotonic()
            try:c['direct_component_only']=component_check(st.component,g,(0,1),pair);checks['new_component_directly_checked_despite_original_short_circuit']=True
            except (OSError,KeyError,TypeError,ValueError,subprocess.SubprocessError) as e:c['direct_component_only']={'error':str(e)[:160]};checks['new_component_directly_checked_despite_original_short_circuit']=False
            dt=monotonic()-t;st.component_calls+=1;st.component_s+=dt;st.audit_sec+=dt
        if goal not in ('dynamic','reject','budget','degenerate'):
            cover=st.cover(p,start,'s%03d'%idx,c)
        if goal=='activate':
            public_min=3*rd(m['corner_g'])**2
            checks.update(first_original_unknown_new_actual_separation=ar=='UNVERIFIED' and br=='PASS' and aud.get('action_counts')=={'clear':1},all_source_nonincident_pairs_clear=bool(cover['valid'] and cover['label']=='clear' and cover['coverage_complete'] and cover['total']==1),
                          correct_meter_min2=rational(pair[0]['exact_min2'])==public_min,original_limited_directions_attributed=bool((aud.get('first') or {}).get('original_finite_directions_insufficient_at_this_pair')))
        elif goal in ('close','zero','penetration'):
            checks.update(feasible_strict_close_in_both_raw_arms=all(z['checked_status']=='FAIL' for z in (a,b)),true_static_violation=cover['valid'] and cover['label']=='close')
            if goal!='close':checks['actual_zero']=all(rational(z['exact_min2'])==0 for z in pair)
            if goal=='penetration':checks['genuine_proper_edge_to_interior_face']=sorted(sum(q!='0' for q in pair[0][f]) for f in ('bary_a','bary_b'))==[2,3]
        elif goal=='shared':checks.update(original_identifiers_exclude_actual_leaf=cover['valid'] and cover['label']=='clear' and cover['shared']==1 and cover['leaf_charges']==1,source_unchanged=ar==br=='PASS' and disabled())
        elif goal in ('skew','pointface'):
            checks.update(strict_clear_source_min=pair[0]['label']==pair[1]['label']=='clear',non_vertex_true_feature=sorted(sum(q!='0' for q in pair[0][f]) for f in ('bary_a','bary_b'))==([2,2] if goal=='skew' else [1,3]),global_clear=cover['valid'] and cover['label']=='clear')
        elif goal in ('ulp','band','local_not_global'):
            checks['strict_grants_only_when_proven']=not (br=='PASS' and ar!='PASS' and not (cover['valid'] and cover['label']=='clear')) and not (br=='FAIL' and not b.get('witness_audit',{}).get('valid'))
            if goal=='ulp':
                h=rd(m['h']);span=rational(m['span2']);q=F(1,100000);s=m['boundary']
                fn=lambda z:sgn(z-q) if not s else threshold(z*z,q,F(1,5*10**9)**2*span,s)
                nxt=rd(math.nextafter(float(h),math.inf if m['sign']<0 else -math.inf))
                checks['actual_boundary_bracket_and_span']=g.span2==span and fn(h)==m['sign'] and fn(nxt)!=m['sign']
            elif goal=='band':checks['exact_local_and_global_band_not_acceptance']=pair[0]['label']==pair[1]['label']=='band' and cover['valid'] and cover['label']=='band' and ar==br=='UNVERIFIED'
            else:checks['local_band_does_not_identify_whole_minimum']=pair[0]['label']==pair[1]['label']=='band' and cover['valid'] and cover['label']=='close' and br=='FAIL'
        elif goal=='translated':
            checks.update(original_format_retained=ar!='REJECTED' and br!='REJECTED',physical_actual_min_clear=pair[0]['label']==pair[1]['label']=='clear' and cover['valid'] and cover['label']=='clear',no_wrong_native_close=br!='FAIL')
        elif goal=='dynamic':checks['moving_input_no_new_dispatch']=not g.static and ar==br and disabled()
        elif goal=='budget':checks['original_budget_remains_unverified']=ar==br=='UNVERIFIED' and all('budget' in z['raw'].get('incomplete','').lower() for z in (a,b)) and disabled()
        elif goal=='degenerate':checks['no_new_acceptance_for_invalid_material_face']=not g.valid_faces()['valid'] and ar==br and ar in ('UNVERIFIED','REJECTED') and not aud.get('action_counts',{}).get('clear',0)
        elif goal=='reject':checks['public_domain_rejected']=ar==br=='REJECTED' and np.max(abs(v['a']))>1e6 and not aud.get('checked',0)
        else:raise ValueError('unknown control')
        c.update(ordinal=idx,goal=goal,raw_A=ar,raw_B=br,whole_independent_cover=cover,pair_oracle=pair,analytical_min2=str(public_min) if public_min is not None else None,
                 control_parameters=m,checks={k:bool(z) for k,z in checks.items()},passed=all(checks.values()))
        items.append(c)
    return dict(registered=registered,items=items,all_hard_controls=all(x['passed'] for x in items),scope='Public mechanisms, symmetry and ULP boundaries are not independent garments; component tests and original first-pass witnesses are distinct from actual static branch grants.')

def build_checks(d):
    x=loads((d/'build.json').read_text())
    req(x.get('schema')=='b41c.private-matched-build.v1' and x['protocol_sha256']==PROTO and x.get('candidate_trace_env')=='GENESIS_B41_STATIC_TRACE','unrecognized build')
    req(digest(d/'overlay.diff')==x['overlay_diff_sha256'] and {'-ffp-contract=off','-fno-fast-math'}<=set(x['common_compile_flags']),'compiler or overlay mismatch')
    req(digest(ROOT/'native/runtime/contact_tree.hpp')==x['tree_sha256'] and digest(ROOT/'native/runtime/sheet_contact.cpp')==x['original_source_sha256'] and
        digest(d/'sheet_contact.b41c.cpp')==x['overlay_source_sha256'] and all(digest(d/k)==x['binaries'][k] for k in ('old-check','distance-check')),'fixed native inputs, copy or binaries mismatch')
    return x

def historical(st):
    priv=ROOT/'workspace/reuse/b41b-formal-vZUAVmDO/study/geometry';hist=ROOT/'docs/results_reuse/g2_b41b_history.json'
    req(digest(hist)==OLD_H,'changed original B41b roster');rows=loads(hist.read_text())['rows'][57:60]
    req(len(rows)==3 and [v['ordinal'] for v in rows]==[57,58,59] and [v['seed'] for v in rows]==[17,29,43] and len({v['id'] for v in rows})==1,'unexpected registered history')
    frames=[]
    for k,(stage,mesh_h,old_ticks) in enumerate((('before',START_H,555997),('after',END_H,555215))):
        dirs=[priv/('h%03d'%r['ordinal'])/str(k) for r in rows];anc=dict(start=mesh_h,end=mesh_h,metadata=META_H);original=[]
        for r,p in zip(rows,dirs):
            oldrun=r['stages'][stage];req(oldrun['inputs']==anc==old.files_anchor(p,p/'mesh.obj') and r['face_count']==19599,'unconfirmed source, metadata or run mapping')
            original.append(old.strip_time(oldrun['A']['raw']))
        req(original[0]==original[1]==original[2] and original[0]['status']=='UNVERIFIED' and original[0]['probes']==1 and original[0]['triangle_tests']==old_ticks,'archived old baseline not identical')
        p=dirs[0];f=p/'mesh.obj';g=Geometry.read(p,f,anc);total=len(g.f)*(len(g.f)-1)//2;req(total==192050601,'wrong frame denominator')
        c=st.observe(p,f,stage,g);c['native_A_identical_to_all_three_prior_raw_except_time']=old.strip_time(c['A']['raw'])==original[0]
        coverage=st.cover(p,f,'h-'+stage,c);c['whole_independent_cover']=coverage;B=c['B'];au=B['audit'];cert='UNKNOWN'
        if c['native_A_identical_to_all_three_prior_raw_except_time'] and au['valid'] and B['checked_status']=='PASS' and au['checked']>0 and coverage['label']=='clear' and coverage['valid'] and coverage['coverage_complete']:cert='NEW_CERTIFIED_STATIC_CLEAR'
        elif c['native_A_identical_to_all_three_prior_raw_except_time'] and au['valid'] and B['checked_status']=='FAIL' and B.get('witness_audit',{}).get('same_points_strict_dual'):cert='NEW_FEASIBLE_STATIC_CLOSE'
        c.update(frame=stage,all_unordered_face_pairs=total,faces=len(g.f),old_triangle_tests=old_ticks,formal_static_adjudication=cert,first_native_original_blocker=au.get('first'),represented_ordinals=[r['ordinal'] for r in rows])
        frames.append(c);save(st.out/'history-rows'/(stage+'.json'),c)
    req(digest(hist)==OLD_H,'original manifest changed')
    return dict(unique_frames=2,garments=1,native_AB_calls=4,history_links=[dict(ordinal=r['ordinal'],seed=r['seed'],stage=v['frame'],frame_inputs=v['inputs'],actual_A=v['A']['raw_directory'],actual_B=v['B']['raw_directory'],adjudication=v['formal_static_adjudication']) for r in rows for v in frames],frames=frames,
        counts=dict(Counter(v['formal_static_adjudication'] for v in frames)),prior_history_sha256=OLD_H,motion_retested=False,passed_original_B41=False)

def run_inner(d,lock,mode,engineering_build=None):
    begin=monotonic();port=mode=='replica';registered=mode!='engineering'
    for sub in ('calls','geometry','history-rows','coverage'):(d/sub).mkdir(mode=0o700)
    hashes=source_files(port);common=source_files(True);req(canonical(hashes)==lock,'fixed source anchor mismatch')
    save(d/'sources.json',hashes);save(d/'portable-sources.json',common)
    build=engineering_build or d/'build'
    if engineering_build is None:subprocess.run([sys.executable,'-B','-m','scripts.build_b41_static_distance',str(build)],check=True,timeout=180)
    x=build_checks(build);ref=d/'static-reference';flags=['-std=c++17','-O2','-ffp-contract=off','-fno-fast-math','-Wall','-Wextra']
    subprocess.run(['g++',*flags,str(ROOT/'tests/b41_static_reference.cpp'),'-o',str(ref)],check=True,timeout=60)
    build_component(d/'static-component');hcomp=digest(d/'static-component');href=digest(ref);ready=monotonic()-begin;installed=ROOT/'build/runtime/bin/genesis-check';shared=None if port else digest(installed)
    save(d/'build-anchor.json',dict(build_json=digest(build/'build.json'),binaries=x['binaries'],reference=href,reference_source=hashes['tests/b41_static_reference.cpp'],reference_flags=flags,component_diagnostic_binary=hcomp,component_source_sha256=hashlib.sha256(COMPONENT.encode()).hexdigest(),
        installed_checker_sha256=shared,compiler=x.get('compiler'),target=x.get('target'),jsoncpp=x.get('jsoncpp_version'),python=sys.version.split()[0],numpy=np.__version__))
    st=Study(d,build,ref);t=monotonic();syn=evaluate(st,registered);syn.update(wall_s=monotonic()-t,source_sha256=lock,portable_source_sha256=canonical(common),mode=mode)
    syn['source_shapes_sha256']=canonical([i['inputs'] for i in syn['items']]);save(d/'synthetic.json',syn);hs=digest(d/'synthetic.json')
    print(json.dumps(dict(synthetic=hs,all_hard_controls=syn['all_hard_controls'],n=len(syn['items']),mode=mode)),flush=True)
    res=dict(schema='B41c.study.v1',mode=mode,protocol_sha256=PROTO,source_sha256=lock,portable_source_sha256=canonical(common),synthetic_sha256=hs,synthetic_gates=syn['all_hard_controls'],synthetic_n=len(syn['items']),history_result='NOT_EXECUTED')
    if mode=='run' and syn['all_hard_controls']:
        gate=d/'release-history.json';end=monotonic()+min(620,max(0.,1080.-(monotonic()-begin)))
        while not gate.is_file() and monotonic()<end:sleep(.25)
        if gate.is_file():
            req(loads(gate.read_text())=={'source':lock,'protocol':PROTO,'synthetic':hs} and digest(ref)==href and canonical(source_files())==lock and build_checks(build)['binaries']==x['binaries'],'false independent release')
            t=monotonic();h=historical(st);save(d/'history.json',h);res.update(history_wall_s=monotonic()-t,history_result='observed',history_sha256=digest(d/'history.json'),static_counts=h['counts'],actual_historical_calls=h['native_AB_calls'])
        else:res['history_result']='NOT_EXECUTED: no independent release before deadline'
    elif mode=='run':res['history_result']='NOT_EXECUTED: registered control gate failed'
    elif mode=='replica':res['history_result']='NOT_AUTHORIZED: independent synthetic controls only'
    req(digest(ref)==href and digest(d/'static-component')==hcomp and canonical(source_files(port))==lock and build_checks(build)['binaries']==x['binaries'] and (port or digest(installed)==shared),'sources/binaries changed')
    res.update(locked_sources_unchanged=True,private_build_ready_s=ready,native_wall_s=st.native_s,preparation_wall_s=st.ready_s,independent_trace_wall_s=st.trace_s,
               synthetic_direct_component_calls=st.component_calls,synthetic_direct_component_wall_s=st.component_s,independent_witness_wall_s=st.witness_s,independent_global_cover_wall_s=st.cover_s,independent_total_wall_s=st.audit_sec,trace_bytes=st.trace_bytes,call_pairs=st.calls,total_inner_wall_s=monotonic()-begin)
    save(d/'result.json',res);print(json.dumps(res,sort_keys=True),flush=True)

PROTOCOL=PROTO
tree_rss,dir_bytes,bytehex=infra.tree_rss,infra.dir_bytes,infra.bytehex

def supervise(d,lock,mode,engineering_build=None):
    old.mkdirfresh(d);(d/'tmp').mkdir();caps={'wall_s':300 if mode=='replica' else 1200,'rss_bytes':2<<30,'artifact_bytes':(256 if mode=='replica' else 512)<<20}
    env=dict(os.environ,TMPDIR=str(d/'tmp'),CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
    cpu=sorted(os.sched_getaffinity(0))[:2];require(bool(cpu),'no private CPU budget');os.sched_setaffinity(0,cpu)
    args=['/usr/bin/time','-f','%e\\t%M\\t%x','-o',str(d/'outer.time'),sys.executable,'-B','-m','scripts.audit_sheet_static_distance','--inner',str(d),lock,mode]
    if engineering_build:args.append(str(engineering_build))
    start=monotonic();peak=largest=0;reason='exited'
    with (d/'stdout').open('xb') as f,(d/'stderr').open('xb') as e,(d/'outer-samples.tsv').open('x') as z:
        p=subprocess.Popen(args,cwd=ROOT,env=env,stdout=f,stderr=e,start_new_session=True)
        try:
            z.write('elapsed_s\tsum_rss_bytes\tlogical_artifact_bytes\n')
            while p.poll() is None:
                t=monotonic()-start;rss=tree_rss(os.getpid());size=dir_bytes(d);peak=max(peak,rss);largest=max(largest,size)
                z.write('%.4f\t%d\t%d\n'%(t,rss,size));z.flush()
                if t>=caps['wall_s'] or rss>=caps['rss_bytes'] or size>=caps['artifact_bytes']:
                    reason='resource_or_wall_limit';os.killpg(p.pid,signal.SIGKILL);break
                sleep(.2)
            rc=p.wait(timeout=5)
        finally:
            if p.poll() is None:os.killpg(p.pid,signal.SIGKILL);p.wait()
    n=dir_bytes(d);m=dict(caps=caps,cpu_count=len(cpu),sampling_s=.2,wall_s=monotonic()-start,exit_code=rc,reason=reason,sampled_tree_peak_rss_bytes=peak,max_sampled_artifact_bytes=largest,
                          bytes_before_metrics=n,completed_side_receipts=sum(1 for _ in (d/'calls').glob('*/*/receipt.json')),completed_historical_rows=sum(1 for _ in (d/'history-rows').glob('*.json')),
                          historical_native_calls_expected=4 if mode=='run' else 0,result_sha256=digest(d/'result.json') if (d/'result.json').is_file() else None)
    save(d/'metrics.json',m)
    if rc:raise SystemExit(rc)

def main():
    argv=sys.argv[1:];os.umask(0o077)
    if argv and argv[0]=='--coverage-child':
        fol,st,anc,out,exe,seconds=argv[1:];global_child(Path(fol),Path(st),loads(anc),Path(out),Path(exe),float(seconds));return
    if argv and argv[0]=='--inner':
        run_inner(Path(argv[1]),argv[2],argv[3],Path(argv[4]) if len(argv)>4 else None);return
    parser=argparse.ArgumentParser(description=__doc__);sub=parser.add_subparsers(dest='action',required=True)
    pp=sub.add_parser('source-lock',help='hash local source closure; no models or samples');pp.add_argument('--portable',action='store_true');pp.add_argument('--manifest',action='store_true')
    for k in ('run','engineering','replica','release-history'):
        pp=sub.add_parser(k);pp.add_argument('newdir',type=Path);pp.add_argument('--source-sha256',required=True)
        if k=='release-history':pp.add_argument('--synthetic-sha256',required=True)
        if k=='engineering':pp.add_argument('--private-build',type=Path)
    x=parser.parse_args()
    if x.action=='source-lock':
        d=source_files(x.portable);print((json.dumps(d,sort_keys=True,separators=(',',':')) if x.manifest else canonical(d)));return
    require(bytehex(x.source_sha256),'invalid source digest');p=x.newdir.resolve()
    if x.action=='release-history':
        require(p.is_dir() and canonical(source_files())==x.source_sha256 and digest(p/'synthetic.json')==x.synthetic_sha256,'wrong source or synthetic receipt')
        s=loads((p/'synthetic.json').read_text())
        require(s['mode']=='run' and s['registered'] and s['all_hard_controls'] and s['source_sha256']==x.source_sha256,'unmet registered hard gate')
        tmp=p/'release.pending';save(tmp,dict(source=x.source_sha256,protocol=PROTOCOL,synthetic=x.synthetic_sha256));os.link(tmp,p/'release-history.json');return
    work=x.private_build.resolve() if x.action=='engineering' and x.private_build else None
    supervise(p,x.source_sha256,x.action,work)

if __name__=='__main__':main()

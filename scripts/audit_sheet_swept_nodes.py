"""Opt-in B41b: independent source-coordinate audit of node sweeps; no asset data leave this machine."""
import argparse
import ast
from functools import lru_cache
from fractions import Fraction as Q
import hashlib
import json
import math
import os
from pathlib import Path
import re
import resource
import signal
import subprocess
import sys
from time import monotonic, sleep

import numpy as np
from scripts import audit_sheet_fixed_axes as old

ROOT=Path(__file__).resolve().parents[1]
PROTOCOL='0de99ac8cd83acd22312cfe4dcea138a85deec6472dadeb8b1cecbbdbcea5be5'
AUDITOR='5771bc71d727b0cfd8e160eba94cac7bc08b4f40bc5bc2da99a267d03e095776'
require,loads,save,digest,canonical=old.require,old.loads,old.save,old.digest,old.canonical
TRACE_N,TRACE_B,TOTAL_T=8192,4<<20,128<<20
up=lambda x: np.nextafter(x,np.inf)
down=lambda x: np.nextafter(x,-np.inf)

def source_files(portable=False):
    names={'docs/G2_B41B_PROTOCOL.md','scripts/audit_sheet_swept_nodes.py','scripts/audit_sheet_fixed_axes.py',
           'scripts/test_sheet_swept_nodes.sh','scripts/build_b41_swept_nodes.py','native/runtime/sheet_swept_nodes.hpp',
           'native/runtime/check.cpp','native/runtime/contact.cpp','native/runtime/sheet_contact.cpp'}
    todo=[ROOT/s for s in names if s.endswith(('.cpp','.hpp'))]; seen=set()
    while todo:
        p=todo.pop()
        if p in seen:continue
        seen.add(p);names.add(str(p.relative_to(ROOT)))
        for rel in re.findall(r'^\s*#\s*include\s*"([^"]+)"',p.read_text(),re.M):
            x=p.parent/rel
            if x.is_file():todo.append(x)
    if not portable:
        names.update(('tests/test_sheet_swept_nodes_audit.py','tests/test_b41_swept_nodes_native.py'))
        todo=[ROOT/'scripts'/f for f in ('audit_qef_samples.py','probe_patch_qef.py','audit_sheet_self.py')];seen=set()
        while todo:
            p=todo.pop()
            if p in seen:continue
            seen.add(p);names.add(str(p.relative_to(ROOT)))
            for n in ast.walk(ast.parse(p.read_text())):
                if isinstance(n,ast.Import):mods=[a.name for a in n.names];roots=[p.parent,ROOT,ROOT/'scripts']
                elif isinstance(n,ast.ImportFrom):
                    mods=[n.module] if n.module else [a.name for a in n.names]
                    roots=[p.parents[n.level-1]] if n.level else [p.parent,ROOT,ROOT/'scripts']
                else:continue
                for mod in mods:
                    q=Path(*mod.split('.'))
                    for b in roots:
                        m=[f for f in ((b/q).with_suffix('.py'),b/q/'__init__.py') if f.is_file() and ROOT in f.parents]
                        if m:todo.extend(m);break
    out={n:digest(ROOT/n) for n in sorted(names)}
    for n,h in {'docs/G2_B41B_PROTOCOL.md':PROTOCOL,'scripts/audit_sheet_fixed_axes.py':AUDITOR,
                'native/runtime/sheet_contact.cpp':old.FIXED['native/runtime/sheet_contact.cpp'],
                'native/runtime/contact_tree.hpp':old.FIXED['native/runtime/contact_tree.hpp']}.items():
        require(out[n]==h,'fixed source mismatch: '+n)
    return out

def rd(x):return Q.from_float(float(x))
def finite64(x):return old.hexnum(x)
def bytehex(x):return isinstance(x,str) and re.fullmatch('[0-9a-f]{64}',x) is not None
def die_clock(end):
    if end is not None and monotonic()>end:raise TimeoutError('independent verifier time budget')
    if resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024 >= 512*(1<<20):raise MemoryError('independent verification 512 MiB process RSS')

def enclosure(v,w,t,world):
    """Independent scalar specification lifted to all actual vertices; ordered outward interval operations."""
    if t==0:return v,v
    if world:
        if t==1:return w,w
        lo=down(down((1-t)*v)+down(t*w));hi=up(up((1-t)*v)+up(t*w));same=v==w
    else:
        lo=down(v+down(t*w));hi=up(v+up(t*w));same=w==0
    return np.where(same,v,lo),np.where(same,v,hi)

class ExactCoordinates:
    """Integer dyadics in a common scale. No floating-point extremum is used as source truth."""
    def __init__(self,a,b,delta=False):
        d1=[float(x).as_integer_ratio() for x in a.flat];d2=[float(x).as_integer_ratio() for x in b.flat]
        self.d=max(max(y for _,y in d1),max(y for _,y in d2))
        self.a=np.asarray([x*(self.d//y) for x,y in d1],dtype=object).reshape(a.shape)
        z=np.asarray([x*(self.d//y) for x,y in d2],dtype=object).reshape(a.shape)
        self.dv=z if delta else z-self.a
    def bounds(self,ids,k,l,r):
        den=max(l.denominator,r.denominator)
        x=self.a[ids,k]*den;d=self.dv[ids,k]
        e=x+d*(l.numerator*(den//l.denominator));f=x+d*(r.numerator*(den//r.denominator))
        return Q(min(np.min(e),np.min(f)),self.d*den),Q(max(np.max(e),np.max(f)),self.d*den)

class SourceTree:
    """Re-derive the original rest-state binary median descendants, without reading candidate nodes."""
    def __init__(self,g,deadline=None):
        self.g=g;self.f=g.f;self.rest=(g.a-g.origin)*(1./g.funit)
        self.delta=(g.b-g.a)*(1./g.funit)
        self.speed=math.sqrt(float(np.max((self.delta[:,0]**2+self.delta[:,1]**2)+self.delta[:,2]**2)))
        sums=(self.rest[g.f[:,0]]+self.rest[g.f[:,1]])+self.rest[g.f[:,2]];centers=sums*(1./3)
        self.nodes=[];self.leaves=[]
        def build(ids,start):
            if len(self.nodes)%128==0:die_clock(deadline)
            k=len(self.nodes);node={'fs':ids,'first':start,'last':start+len(ids),'l':None,'r':None};self.nodes.append(node)
            if len(ids)<=6:
                self.leaves.extend(sorted(map(int,ids)));return k
            pts=centers[ids];d=int(np.argmax(pts.max(0)-pts.min(0)))
            p=ids[np.lexsort((ids,sums[ids,d]))];m=len(p)//2
            node['l']=build(p[:m],start);node['r']=build(p[m:],start+m);return k
        build(np.arange(len(g.f),dtype=np.int64),0)
        require(len(self.leaves)==len(g.f) and sorted(self.leaves)==list(range(len(g.f))),'failed independent tree closure')
        self._verts=lru_cache(maxsize=1024)(lambda i:np.unique(self.f[self.nodes[i]['fs']].reshape(-1)))
        self._box=lru_cache(maxsize=4096)(self._calcbox)
        self._mid=lru_cache(maxsize=1024)(self._midbox)
        self._ex={};self._exact=lru_cache(maxsize=4096)(self._exbox)
        ss=0.
        for h,z in zip(np.maximum(g.a.max(0),g.b.max(0)),g.origin):
            dist=up(float(h)-float(z));ss=up(ss+up(dist*dist))
        self.mworld=up(up(old.GAP)+up(up(math.sqrt(ss))*up(old.EPS)))
        self.mnorm=up(g.fgap+g.ftol)
    def _calcbox(self,i,l,r,k,world):
        ids=self._verts(i); a,b=(self.g.a,self.g.b) if world else (self.rest,self.delta)
        p,q=a[ids,k],b[ids,k];u,v=enclosure(p,q,l,world);x,y=enclosure(p,q,r,world)
        return float(min(np.min(u),np.min(x))),float(max(np.max(v),np.max(y)))
    def _exbox(self,i,l,r,k,world):
        if world not in self._ex:
            self._ex[world]=ExactCoordinates(self.g.a,self.g.b) if world else ExactCoordinates(self.rest,self.delta,True)
        return self._ex[world].bounds(self._verts(i),k,l,r)
    def _midbox(self,i,t):
        ids=self._verts(i);p=self.rest[ids]+self.delta[ids]*t;return p.min(0),p.max(0)
    def old_apart(self,i,j,t,bound):
        l,h=self._mid(i,t);m,n=self._mid(j,t)
        return bool(np.any((l>n+bound)|(h<m-bound)))
    def encloses(self,b,c):
        x,y=self.nodes[b],self.nodes[c];return x['first']<=y['first'] and y['last']<=x['last']
    def path(self,i,j,t,bound):
        """Return positions in the original DFS; reject impossible order or already-excluded ancestors."""
        path=[];a=b=0;anc=[]
        while True:
            require(not self.old_apart(a,b,t,bound),'old broad box already excluded this node or ancestor')
            anc.append((a,b))
            if (a,b)==(i,j):return tuple(path),tuple(anc)
            x,y=self.nodes[a],self.nodes[b]
            if a==b and x['l'] is not None:
                children=[(x['l'],x['l']),(x['r'],x['r']),(x['l'],x['r'])]
            elif x['l'] is not None and (y['l'] is None or len(x['fs'])>=len(y['fs'])):
                children=[(x['l'],b),(x['r'],b)]
            elif y['l'] is not None:children=[(a,y['l']),(a,y['r'])]
            else:raise ValueError('unreachable original node pair')
            matches=[(k,p,q) for k,(p,q) in enumerate(children) if self.encloses(p,i) and self.encloses(q,j)]
            require(len(matches)==1,'node pair is not in original self-order');k,a,b=matches[0];path.append(k)
    def certificate(self,c):
        i,j=c['i'],c['j'];require(all(type(v) is int and 0<=v<len(self.nodes) for v in (i,j)) and i!=j,'node identity')
        require(self.nodes[i]['l'] is not None or self.nodes[j]['l'] is not None,'leaf-leaf shortcut prohibited')
        l,r,t,h=[finite64(c[k]) for k in ('lo','hi','t','half')];ql,qr,qt,qh=map(rd,(l,r,t,h));w=qr-ql
        require(0<=ql<qr<=1 and qh>0 and qt-qh==ql and qt+qh==qr and w.numerator==1 and w.denominator&(w.denominator-1)==0 and w>=Q(1,4096) and (ql/w).denominator==1,'invalid original time cell')
        k,s=c['axis'],c['sign'];require(type(k) is type(s) is int and k in (0,1,2) and s in (1,-1),'wrong axis/sign')
        bound=self.g.fgap+self.g.ftol+(self.speed+self.speed)*h
        require(finite64(c['old_bound'])==bound and finite64(c['margin_m'])==self.mworld and finite64(c['margin_norm'])==self.mnorm,'incorrect unit, tolerance or old movement bound')
        path,anc=self.path(i,j,t,bound)
        for world,key,margin in ((True,'meters',self.mworld),(False,'normalized',self.mnorm)):
            v=c[key];require(type(v) is list and len(v)==4,'wrong extent shape')
            actual=tuple(map(finite64,v)); boxes=self._box(i,l,r,k,world)+self._box(j,l,r,k,world)
            require(boxes==actual,'claimed bound differs from all descendants and both endpoint intervals')
            a,b,u,vv=map(rd,actual)
            ea,eb=self._exact(i,ql,qr,k,world);ec,ed=self._exact(j,ql,qr,k,world)
            require(a<=ea<=eb<=b and u<=ec<=ed<=vv,'box not outward on exact source trajectories')
            lower=(ec-eb if s==1 else ea-ed);fsep=(actual[2]-actual[1] if s==1 else actual[0]-actual[3])
            require(lower>(self.g.margin if world else rd(self.g.fgap)+rd(self.g.ftol)) and down(fsep)>margin,'strict same-axis separation not proved')
        return (t,h),path,anc

def verify_trace(path,g,anchor,deadline=None):
    out={'valid':False,'checked':0,'seen':0,'footer':None,'by_axis':{},'source_partition_faces':0,
         'root_interval_certificates':0,'covered_collapse_face_at_half':False}
    counts={x:0 for x in ('x+','x-','y+','y-','z+','z-')}; tr=None
    try:
        require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=TRACE_B and digest(path)==anchor,'missing or unanchored trace')
        tr=None;tree_id=None;parts=[];footer=None;seq=0;last_probe=-1;last_time=None;previous_path=None;prior_cuts=set()
        active_probe_count=0;distinct_cuts=set()
        with path.open(encoding='utf8',newline='') as f:
            for num,line in enumerate(f):
                die_clock(deadline)
                require(line.endswith('\n') and len(line)<65536,'truncated/oversize trace record')
                c=loads(line);kind=c.get('type')
                if num==0:
                    require(kind=='header' and c.get('schema')=='b41b.swept-node-trace.v1' and c.get('max_certs')==TRACE_N and c.get('max_bytes')==TRACE_B,'wrong trace protocol or budget');continue
                require(footer is None,'records after footer')
                if kind=='end':footer=c;continue
                if kind=='tree':
                    require(tr is None and g is not None and c.get('first_face')==0 and c.get('layer')=='garment','bad original tree layer')
                    tr=SourceTree(g,deadline)
                    require(c.get('faces')==len(g.f) and c.get('nodes')==len(tr.nodes),'bad original partition sizes')
                    tree_id=c['id'];require(type(tree_id) is int and tree_id==0,'invalid original tree id for single source layer');continue
                if kind=='part':
                    vs=c.get('faces');require(tr is not None and seq==0 and c.get('tree')==tree_id and c.get('first')==len(parts) and type(vs) is list and 0<len(vs)<=192 and all(type(i) is int for i in vs),'bad partition sequence')
                    require(vs==tr.leaves[len(parts):len(parts)+len(vs)],'wrong tree, missing face or changed median split')
                    parts.extend(vs);continue
                require(kind=='cert' and tr is not None and len(parts)==len(g.f) and seq<TRACE_N and type(c.get('seq')) is int and c['seq']==seq,'bad certificate sequence/partial original partition')
                require(c['a']==c['b']=='garment' and c['tree_a']==c['tree_b']==tree_id,'wrong layer or source tree')
                probe=c['probe'];require(type(probe) is int and probe>=last_probe and probe>0,'invalid probe sequence')
                out['seen']+=1;time,path0,anc=tr.certificate(c)
                if probe!=last_probe:
                    active_probe_count+=1;last_time=time;previous_path=None;prior_cuts=set()
                require(time==last_time and (previous_path is None or previous_path<path0) and not any(x in prior_cuts for x in anc),'wrong stage, impossible DFS order or ancestor already excluded')
                identity=(time,c['i'],c['j']);require(identity not in distinct_cuts,'duplicate node/time grant')
                distinct_cuts.add(identity);prior_cuts.add(anc[-1]);last_probe=probe;previous_path=path0
                if time==(.5,.5):out['root_interval_certificates']+=1
                if time[0]-time[1]<=.5<=time[0]+time[1] and (3 in tr.nodes[c['i']]['fs'] or 3 in tr.nodes[c['j']]['fs']):out['covered_collapse_face_at_half']=True
                counts['xyz'[c['axis']]+('+' if c['sign']==1 else '-')]+=1;seq+=1;out['checked']=seq
        out['footer']=footer;out['source_partition_faces']=len(parts);out['by_axis']=counts;out['active_probe_count']=active_probe_count
        require(footer is not None and footer.get('complete') is True and footer.get('unrecorded')==0 and footer.get('certs')==seq,'incomplete or cut trace')
        for k in ('certs','considered','old_interval_node_checks','old_interval_survivors','interval_leaf_pairs','refits','refit_vertices','refit_nodes','partitions','skipped','unrecorded'):
            require(type(footer.get(k)) is int and footer[k]>=0,'invalid counters '+k)
        require(footer['old_interval_node_checks']>=footer['old_interval_survivors']>=footer['considered']>=seq and footer['skipped']==footer['considered']-seq,'inconsistent real node accounting')
        require(footer['partitions']==int(tr is not None) and (not seq or len(parts)==len(g.f)) and (tr is None or len(parts)==len(g.f)),'incomplete original face enumeration')
        out['valid']=True
    except (ValueError,KeyError,IndexError,TypeError,ArithmeticError,TimeoutError,MemoryError,OSError) as exc:out['reason']=str(exc)[:240]
    finally:
        if tr is not None:
            for attr in ('_verts','_exact','_box','_mid'):
                getattr(tr,attr).cache_clear();setattr(tr,attr,None)
            tr._ex.clear()
    return out

def all_areas(g,stop):
    count=0;depth=0;result={'valid':False,'total':len(g.f),'checked':0}
    def walk(a,b,level):
        nonlocal count,depth
        count+=1;depth=max(depth,level)
        if count%32==1:die_clock(stop)
        m=old.blend(a,b,Q(1,2));n=old.normal(m)
        if old.nondeg(a,b,n,g.unit2*g.norm_floor):return True
        return level<12 and walk(a,m,level+1) and walk(m,b,level+1)
    try:
        for f in range(len(g.f)):
            a,b=g.triangle(f)
            if not walk(a,b,0):raise ValueError('face area did not stay provably positive')
            result['checked']+=1
        result['valid']=True
    except (ValueError,TimeoutError,ArithmeticError,MemoryError) as exc:result['reason']=str(exc)
    result.update(subinterval_tests=count,max_depth=depth)
    return result

def coverage(folder,start,anchor,output):
    begin=monotonic();deadline=begin+90.
    try:
        g=old.Geometry.read(folder,start,anchor)
        area=all_areas(g,deadline);rem=max(.001,deadline-monotonic())
        rec=old.verify_cover(g,seconds=rem)
        rec['pair_cover_valid']=rec['valid'];rec['all_original_faces_nondegenerate']=area;rec['valid']=bool(rec['valid'] and area['valid'])
    except (ValueError,TimeoutError,ArithmeticError,MemoryError,OSError) as e:rec={'valid':False,'reason':str(e)}
    rec['end_to_end_inner_wall_s']=monotonic()-begin;save(output,rec)

def triangles(count,zvals=None,sz=1/512):
    a=np.zeros((count,3,3),float)
    a[:,:,2]=(np.arange(count)/100. if zvals is None else np.asarray(zvals,float))[:,None]
    a[:,1,0]=sz;a[:,2,1]=sz
    return a

def bracket(delta,eps,span2):
    """Two neighboring binary64 values strictly bracketing the actual physical threshold."""
    def gt(x):
        h=rd(x)-delta
        return h>0 and h*h>eps*eps*span2
    x=float(delta)+float(eps)*math.sqrt(float(span2))
    while gt(x):x=float(down(x))
    while not gt(float(up(x))):x=float(up(x))
    return x,float(up(x))

def controls(registered):
    """Public analytical cases. Engineering values do not construct the registered inputs."""
    count=32 if registered else 40;step=.01 if registered else .015625;sz=1/512 if registered else 1/256
    xfar,dist=(4.,4.) if registered else (5.,3.);dr=1. if registered else .75
    def case(name,a,b,goal,flags=(),indices=None,**kw):
        a=np.asarray(a,dtype=float).reshape(-1,3);b=np.asarray(b,dtype=float).reshape(-1,3)
        f=np.arange(len(a),dtype=int).reshape(-1,3) if indices is None else np.asarray(indices,dtype=int)
        return dict(name=name,a=a,b=b,faces=f,goal=goal,flags=list(flags),**kw)
    z=(np.arange(count,dtype=float)/100. if registered else np.arange(count)*step);A=triangles(count,z,sz);A[count//2:,:,0]+=xfar
    B=A.copy();B[count//2:,:,0]+=dist;first=case('local_stationary_remote_fast',A,B,'active')
    yield first
    P=triangles(count,z,sz);D=np.array([dr,dr,0.]);U=P+D
    yield case('orthogonal_common_motion',P,U,'active')
    perm=np.arange(count)[::-1]; f=np.arange(count*3).reshape(-1,3)[perm]
    yield case('reordered_same_geometry',P,U,'active_symmetry',indices=f)
    offset=(2.**26 if registered else 2.**21)*np.array([1.,-1.,1.])
    yield case('offset_outside_legacy_source_domain',P+offset,U+offset,'domain_reject')
    legal_offset=(2.**19 if registered else 2.**17)*np.array([1.,-1.,1.])
    yield case('legal_large_translation',P+legal_offset,U+legal_offset,'active_symmetry')
    yield case('motion_along_separation_union_overlaps',P,P+np.array([0.,0.,2*dr]),'no_root_cut')
    yield case('two_actual_leaves_before_tick',P[:8],U[:8],'same_ticks')
    yield case('one_leaf_before_tick',P[:4],U[:4],'same_ticks')
    yield case('static_at_start',P,P,'same_ticks')
    yield case('static_at_end',U,U,'same_ticks')
    small=triangles(2,[0,0],sz)
    for tag,h,what in [('strict_half',old.GAP*(.5 if registered else .375),'fail'),('exact_delta',old.GAP,'boundary')]:
        pair=small.copy();pair[1,:,2]=h;yield case(tag,pair,pair+D,what)
    # Two sentinel planes fix the total span; the two central faces use the exact adjacent floats.
    shift=.25 if registered else .375
    S=rd(shift+sz)**2*2+4;g0=max(rd(old.GAP),Q(1,10**5));e0=max(rd(old.EPS),Q(1,5*10**9))
    hlow,hhigh=bracket(g0,e0,S)
    for tag,h,upper in [('below_physical_margin_ulp',hlow,False),('above_physical_margin_ulp',hhigh,True)]:
        zz=[-1.,-.008,-.007,-.006,-.005,-.004,-.003,0.,h,.003,.004,.005,.006,.007,.008,1.]
        pp=triangles(len(zz),zz,sz);yield case(tag,pp,pp+np.array([shift,shift,0]),'ulp',h=h,upper=upper)
    frac=1/3 if registered else 3/8;a=triangles(2,[0.,-frac],sz);b=a.copy();b[1,:,2]+=1.
    yield case('signed_crossing_between_frames',a,b,'true_cross')
    # For eight tiny partner faces per side the rest-state centroid split is along z.
    m=8 if registered else 10
    t=triangles(2*m,[0.]*m+[-frac]*m,sz)
    t[:,:,0]+=(np.arange(2*m)%m)[:,None]*(2*sz+.001)
    v=t.copy();v[m:,:,2]+=1.
    yield case('crossing_in_internal_pair',t,v,'true_cross')
    for tsec in (0.,.5,1.):
        w=t+(v-t)*tsec;yield case('crossing_safe_frame_'+str(tsec),w,w,'same_ticks')
    v=t.copy();v[m,0,2]+=1.
    yield case('single_extreme_descendant_moves',t,v,'unsafe_no_grant')
    shared=np.array([[0,0,0],[sz,0,0],[0,sz,0],[sz,sz,0]])
    yield case('true_shared_edge',shared,shared+D,'same_ticks',indices=[[0,1,2],[1,3,2]])
    yield case('coincident_positions_different_ids',small,small,'fail')
    far=U.copy();far[3,1,0]-=2*sz
    yield case('far_collapse_not_material_validity',P,far,'far_collapse')
    # At t=.5 A collapses onto y-axis and the translating B actually meets it at that time.
    c=.125 if registered else .25
    v0=np.array([[0,0,0],[-.5,0,0],[0,c,0],[-c/4,c/8,-.5],[c/4,c/8,-.5],[0,c*.75,-.5]],float);v1=v0.copy();v1[1,0]=.5;v1[3:,2]=.5
    yield case('close_intermediate_collapse',v0,v1,'near_collapse')
    for flag in ('--max-tests','--max-probes'):yield {**first,'name':'tiny_'+flag[6:],'goal':'budget','flags':[flag,'1']}
    invalid=small.copy();invalid[0,0,0]=np.nan
    yield case('nonfinite_refused',invalid,invalid,'reject')

def native(exe,folder,start,d,tag,flags,remaining):
    d.mkdir(mode=0o700);tr=d/'trace.jsonl';anchor=old.files_anchor(folder,start)
    cap=min(TRACE_B,remaining) if tag=='B' else TRACE_B
    env=os.environ.copy()
    for n in ('GENESIS_B41_AXIS_TRACE','GENESIS_B41_NODE_TRACE'):env.pop(n,None)
    if tag=='B':env['GENESIS_B41_NODE_TRACE']=str(tr)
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

class Study:
    def __init__(self,out,build):
        self.out=out;self.bins={'A':build/'old-check','B':build/'nodes-check'};self.calls=0;self.trace_bytes=0;self.audit_sec=0.;self.trace_s=0.;self.witness_s=0.;self.cover_s=0.;self.ready_s=0.
        self.native_s={'A':0.,'B':0.}
    def read_call(self,folder,start,code,g,flags=(),invalid_control=False):
        item=self.out/'calls'/('%04d'%self.calls);item.mkdir();self.calls+=1;pair={};anchor=old.files_anchor(folder,start)
        for tag in ('A','B'):
            path=item/tag;r=native(self.bins[tag],folder,start,path,tag,flags,TOTAL_T-self.trace_bytes)
            self.trace_bytes+=r['trace_bytes'];self.native_s[tag]+=r['wall_s']
            require(r['anchor']==anchor and self.trace_bytes<=TOTAL_T,'origin or aggregate trace cap')
            t=monotonic();deadline=t+max(0,300-self.audit_sec)
            if tag=='B':
                if invalid_control and r['status']=='REJECTED' and not r['trace_bytes']:
                    r['audit']=dict(valid=True,checked=0,seen=0,scope='bad input rejected before native node kernel')
                elif self.audit_sec>=300:r['audit']=dict(valid=False,checked=0,reason='aggregate 300s verifier cap')
                else:r['audit']=verify_trace(path/'trace.jsonl',g,r['trace_sha256'],deadline)
                taken=monotonic()-t;self.trace_s+=taken;self.audit_sec+=taken
                if self.audit_sec>300:r['audit'].update(valid=False,reason='aggregate verifier cap exhausted')
            if r['status']=='FAIL':
                t=monotonic()
                r['witness_audit']=old.check_fail(g,r['raw']) if g is not None and t<deadline else dict(valid=False,reason='no source/time for independent feasible witness')
                taken=monotonic()-t;self.witness_s+=taken;self.audit_sec+=taken
                if self.audit_sec>300:r['witness_audit'].update(valid=False,reason='aggregate verifier cap exhausted')
            valid=(tag=='A' or r['audit']['valid']) and (r['status']!='FAIL' or r['witness_audit']['valid'])
            r['raw_directory']=str(path.relative_to(self.out));r['checked_status']=r['status'] if valid else 'UNVERIFIED';save(path/'receipt.json',r);pair[tag]=r
        return dict(code=code,inputs=anchor,**pair)
    def cover(self,folder,start,item,anchor):
        rem=min(90,300-self.audit_sec)
        if rem<=0:return {'valid':False,'reason':'aggregate 300s verifier cap'}
        target=self.out/'coverage'/item;ts=monotonic()
        try:
            p=subprocess.run([sys.executable,'-B','-m','scripts.audit_sheet_swept_nodes','--coverage-child',str(folder),str(start),json.dumps(anchor),str(target)],
                                 stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=rem)
            r=loads(target.read_text()) if p.returncode==0 and target.is_file() else {'valid':False,'reason':'coverage process failed'}
        except subprocess.TimeoutExpired:r={'valid':False,'reason':'independent 90s or total 300s limit'}
        dt=monotonic()-ts;self.cover_s+=dt;self.audit_sec+=dt;r['outer_wall_s']=dt
        if dt>rem or self.audit_sec>300:r.update(valid=False,reason='outside coverage limit')
        return r

def evaluate(st,registered):
    items=[]
    for num,k in enumerate(controls(registered)):
        begin=monotonic();d=st.out/'geometry'/('%03d'%num);start=old.geometry_artifacts(d,k['a'],k['b'],k['faces']);anchor=old.files_anchor(d,start)
        goal=k['goal'];invalid=goal=='reject';g=None if invalid else old.Geometry.read(d,start,anchor);st.ready_s+=monotonic()-begin
        rec=st.read_call(d,start,k['name'],g,k['flags'],invalid_control=invalid);a,b=rec['A'],rec['B'];A=a['status'];B=b['checked_status'];aud=b['audit']
        gates={'valid_source_trace_or_refusal':aud['valid']};f=aud.get('footer') or {};gt=f.get('certs',0);ts=lambda z:z['raw'].get('triangle_tests')
        def side_eq():return A==B and old.strip_time(a['raw'])==old.strip_time(b['raw'])
        if goal in ('active','active_symmetry','same_ticks','no_root_cut'):
            cv=st.cover(d,start,'synthetic-%02d.json'%num,anchor);rec['full_pair_cover']=cv
            gates.update(two_original_pass=A==B=='PASS',all_pairs_time_and_areas=cv['valid'])
            if goal.startswith('active'):
                gates.update(real_internal_node_early_exclusions=gt>0 and aud['checked']==gt,actual_triangle_charges_reduced=type(ts(b)) is int and type(ts(a)) is int and ts(b)<ts(a))
            if goal=='same_ticks':gates.update(no_extra_node_cut=gt==0,original_output_and_tick_count=side_eq())
            if goal=='no_root_cut':gates.update(no_new_certificate_for_intersecting_full_swept_boxes=aud.get('root_interval_certificates')==0)
        elif goal in ('fail','true_cross'):
            gates['both_original_source_feasible_close_witness']=all(z['checked_status']=='FAIL' and z['witness_audit']['valid'] for z in (a,b))
            if goal=='true_cross':
                gates['strict_interior_not_a_static_frame']=all(0<z.get('witness_audit',{}).get('t',-1)<.5 for z in (a,b))
        elif goal=='boundary':
            gates.update(near_threshold_no_new_grant=gt==0,original_boundary_retained=A==B and B in ('UNVERIFIED','REJECTED'))
        elif goal=='ulp':
            phys_h=rd(k['h']);rec['actual_gap_hex']=k['h'].hex();rec['above_physical_margin']=bool(k['upper'])
            gates['calculated_adjacent_float_side']=(phys_h>g.margin)==k['upper']
            gates['no_unfounded_proximity']=all(z['checked_status'] in ('UNVERIFIED','PASS') and z['status']!='FAIL' for z in (a,b))
            if B=='PASS' and A!='PASS':
                cv=st.cover(d,start,'synthetic-%02d.json'%num,anchor);rec['full_pair_cover']=cv;gates['no_unproved_promotion_at_ulp']=cv['valid']
        elif goal=='unsafe_no_grant':gates['single_extreme_source_not_ignored']=A in ('FAIL','UNVERIFIED') and B in ('FAIL','UNVERIFIED')
        elif goal=='far_collapse':
            aa,bb=g.triangle(3);n=old.normal(old.blend(aa,bb,Q(1,2)));rec['exact_mid_face_area2_zero']=old.norm2(n)==0
            gates.update(exact_collapse=rec['exact_mid_face_area2_zero'],both_old_legal_distance_only=A==B=='PASS',a_new_swept_box_contains_the_remote_collapsing_face=aud.get('covered_collapse_face_at_half') is True)
        elif goal=='near_collapse':
            gates['original_near_degenerate_refusal']=A==B=='UNVERIFIED' and all('degenerate' in z['raw'].get('incomplete','').lower() for z in (a,b))
        elif goal=='budget':gates['actual_same_budget_exhausted']=A==B=='UNVERIFIED' and all('budget' in z['raw'].get('incomplete','') for z in (a,b))
        elif goal=='domain_reject':
            gates['finite_but_outside_original_mesh_domain_rejected_before_tree']=A==B=='REJECTED' and gt==0 and max(np.abs(k['a']).max(),np.abs(k['b']).max())>1.e6
        elif goal=='reject':gates['nonfinite_refused']=A==B=='REJECTED'
        else:raise ValueError('unregistered control goal')
        rec.update(ordinal=num,goal=goal,checks={k:bool(v) for k,v in gates.items()},passed=all(gates.values()));items.append(rec)
    return dict(registered=registered,all_hard_controls=all(r['passed'] for r in items),items=items,
                scope='public analytical controls, reordered and shifted variants are not independent samples')

def history_audit_summary(hist):
    from collections import Counter
    states,invalid,failures=Counter(),Counter(),Counter();eligible=[];n=genuine=valid=0
    for row in hist['rows']:
        for stage,z in row['stages'].items():
            a,b=z['A'],z['B'];audit=b['audit'];n+=1;valid+=int(audit['valid'])
            states['|'.join((stage,a['status'],b['status'],b['checked_status']))]+=1
            if not audit['valid']:invalid[audit.get('reason','missing reason')]+=1
            if b.get('error'):failures[b['error']]+=1
            if b['raw'].get('incomplete'):failures[b['raw']['incomplete']]+=1
            if audit['valid']:genuine+=audit['checked']
            if stage=='motion' and row['eligible']:
                eligible.append(dict(ordinal=row['ordinal'],seed=row['seed'],geometry=z['inputs'],candidate=b['status'],checked=b['checked_status'],
                    original=a['status'],trace_valid=audit['valid'],fully_checked_cuts=audit['checked'] if audit['valid'] else None,
                    raw_incomplete=b['raw'].get('incomplete'),native_error=b.get('error'),trace_reason=audit.get('reason'),
                    global_verification=row.get('independent_global_cover',{}).get('valid'),change=row['change']))
    return dict(actual_B_side_traces=n,complete_independent_traces=valid,invalid_trace_reasons=dict(invalid),
        cuts_from_fully_valid_traces=genuine,states_and_checked=dict(states),native_limits_or_errors=dict(failures),eligible_motion=eligible,
        comparison_only=bool(hist['scientific_comparability']),scope='Legacy class/static/t0 comparability does not establish dynamic trace validity; incomplete output is unverified.')

def build_checks(d):
    x=loads((d/'build.json').read_text())
    require(x.get('schema')=='b41b.private-matched-build.v1' and x['protocol_sha256']==PROTOCOL and x['candidate_trace_env']=='GENESIS_B41_NODE_TRACE','unrecognized native build')
    require(digest(d/'overlay.diff')==x['overlay_diff_sha256'] and {'-ffp-contract=off','-fno-fast-math'}<=set(x['common_compile_flags']),'compiler or overlay receipt mismatch')
    for f in ('contact_tree.hpp','sheet_contact.cpp'):
        require(digest(ROOT/'native/runtime'/f)==x['original_sha256'][f] and digest(d/'candidate'/f)==x['overlay_sha256'][f],'source/overlay digest mismatch: '+f)
    for f in ('contact.cpp','check.cpp'):
        require((ROOT/'native/runtime'/f).read_bytes()==(d/'candidate'/f).read_bytes(),'not a single-variable private build')
    require(all(digest(d/k)==x['binaries'][k] for k in ('old-check','nodes-check')),'wrong private binaries')
    return x

def run_inner(d,lock,mode,engineering_build=None):
    begin=monotonic();port=mode=='replica';registered=mode!='engineering'
    for s in ('calls','geometry','history-rows','coverage'):(d/s).mkdir(mode=0o700)
    hashes=source_files(port);common=source_files(True);require(canonical(hashes)==lock,'source not externally anchored')
    save(d/'sources.json',hashes);save(d/'portable-sources.json',common)
    build=engineering_build or d/'build'
    if engineering_build is None:subprocess.run([sys.executable,'-B','-m','scripts.build_b41_swept_nodes',str(build)],check=True,timeout=200)
    x=build_checks(build);ready=monotonic()-begin;installed=ROOT/'build/runtime/bin/genesis-check'
    shared=digest(installed) if not port else None
    save(d/'build-anchor.json',dict(sha256=digest(build/'build.json'),binaries=x['binaries'],installed_checker=shared,
                               compiler=x.get('compiler'),target=x.get('target'),jsoncpp=x.get('jsoncpp_version'),python=sys.version.split()[0],numpy=np.__version__))
    st=Study(d,build);t=monotonic();syn=evaluate(st,registered);syn.update(wall_s=monotonic()-t,source_sha256=lock,portable_source_sha256=canonical(common),mode=mode)
    save(d/'synthetic.json',syn);hs=digest(d/'synthetic.json');print(json.dumps({'synthetic':hs,'all_hard_controls':syn['all_hard_controls'],'mode':mode}),flush=True)
    res={'schema':'B41b.study.v1','mode':mode,'protocol_sha256':PROTOCOL,'source_sha256':lock,'portable_source_sha256':canonical(common),'synthetic_sha256':hs,'synthetic_gates':syn['all_hard_controls'],'synthetic_n':len(syn['items']),'history_result':'NOT_EXECUTED'}
    if mode=='run' and syn['all_hard_controls']:
        limit=monotonic()+min(600,max(0.,1100.-(monotonic()-begin)));gate=d/'release-history.json'
        while not gate.is_file() and monotonic()<limit:sleep(.25)
        if gate.is_file():
            require(loads(gate.read_text())=={'source':lock,'protocol':PROTOCOL,'synthetic':hs} and canonical(source_files())==lock and build_checks(build)['binaries']==x['binaries'],'invalid history release')
            t=monotonic();hist=old.historical(st);res['history_wall_s']=monotonic()-t;summary=history_audit_summary(hist);hist['independent_trace_summary']=summary;res['history_B_trace_counts']={'complete':summary['complete_independent_traces'],'attempted':summary['actual_B_side_traces']};save(d/'history.json',hist)
            res.update(history_result='observed',history_sha256=digest(d/'history.json'),counts=hist['counts'],scientific_comparability=hist['scientific_comparability'])
        else:res['history_result']='NOT_EXECUTED: no independent release before deadline'
    elif mode=='run':res['history_result']='NOT_EXECUTED: registered synthetic hard gate failed'
    elif mode=='replica':res['history_result']='NOT_AUTHORIZED: second machine synthetic only'
    require(canonical(source_files(port))==lock and build_checks(build)['binaries']==x['binaries'] and (port or digest(installed)==shared),'changed sources or binaries')
    res.update(locked_sources_unchanged=True,private_build_ready_s=ready,native_wall_s=st.native_s,preparation_wall_s=st.ready_s,independent_trace_wall_s=st.trace_s,independent_witness_wall_s=st.witness_s,
               independent_global_cover_wall_s=st.cover_s,independent_total_wall_s=st.audit_sec,trace_bytes=st.trace_bytes,call_pairs=st.calls,total_inner_wall_s=monotonic()-begin)
    if 'counts' in res:
        for out,field in [('attributable_new_clearance','independent_new_pass'),('attributable_new_proximity','independent_new_fail')]:
            res[out]=res['counts'][field] if res['scientific_comparability'] else None
    save(d/'result.json',res);print(json.dumps(res,sort_keys=True),flush=True)

def tree_rss(pid):
    """Only our own process and its children: no enumeration of other users' processes."""
    todo=[pid];seen=set();rss=0
    while todo:
        k=todo.pop()
        if k in seen:continue
        seen.add(k)
        try:
            rss+=int(Path('/proc/%s/statm'%k).read_text().split()[1])*os.sysconf('SC_PAGE_SIZE')
            todo.extend(map(int,Path('/proc/%s/task/%s/children'%(k,k)).read_text().split()))
        except (FileNotFoundError,ProcessLookupError):pass
    return rss

def dir_bytes(d):
    total=0
    for pp,ds,fs in os.walk(d,followlinks=False):
        for name in fs:
            try:total+=(Path(pp)/name).lstat().st_size
            except FileNotFoundError:pass
    return total

def supervise(d,lock,mode,engineering_build=None):
    old.mkdirfresh(d);(d/'tmp').mkdir();caps={'wall_s':300 if mode=='replica' else 1200,'rss_bytes':2<<30,'artifact_bytes':(256 if mode=='replica' else 512)<<20}
    env=dict(os.environ,TMPDIR=str(d/'tmp'),CUDA_VISIBLE_DEVICES='',OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',MKL_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1')
    cpu=sorted(os.sched_getaffinity(0))[:2];require(bool(cpu),'no private CPU budget');os.sched_setaffinity(0,cpu)
    args=['/usr/bin/time','-f','%e\\t%M\\t%x','-o',str(d/'outer.time'),sys.executable,'-B','-m','scripts.audit_sheet_swept_nodes','--inner',str(d),lock,mode]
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
                          historical_native_calls_expected=360 if mode=='run' else 0,result_sha256=digest(d/'result.json') if (d/'result.json').is_file() else None)
    save(d/'metrics.json',m)
    if rc:raise SystemExit(rc)

def main():
    argv=sys.argv[1:];os.umask(0o077)
    if argv and argv[0]=='--coverage-child':
        fol,st,anc,out=argv[1:];coverage(Path(fol),Path(st),loads(anc),Path(out));return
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

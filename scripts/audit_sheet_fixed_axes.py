"""Opt-in independent B41a adjudication. Never supplies an oracle/trace to either checker."""
import argparse
import ast
import hashlib
import json
import math
import os
from pathlib import Path
from fractions import Fraction as Q
from itertools import combinations
import signal
import subprocess
import sys
from time import monotonic, sleep

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
PROTOCOL = 'cbe839cadc9f511ba5b82f508ec54c41a0d28c60dba7687b9cc804c6d0dcaf78'
BASE = '5fe83df1d7bcee328f8c1c73f533438c75e16eb42a1613abee1f4344d23bbb93'
B33 = 'a4b480a3f7e6ec10120e27f307a2c023f766c5df6f2a9ae7001d9d27253bf283'
B41 = 'a8dab582f4b84650ea151fb7341bd0945034c95806b391b45214ab7687538f54'
FIXED = {'docs/G2_B41A_PROTOCOL.md': PROTOCOL,
         'native/runtime/sheet_contact.cpp': '5a07f3525ea9dc84df8f18846bcdf361044132d5dc386767ace39d74dba76569',
         'native/runtime/contact_tree.hpp': '9d362f76c851f8ed7792bd593ad59e04566aa123a4be0d4833f3887c01892e5e'}
GAP = 1e-5
EPS = 2e-10
FLOOR = 1e-12
TRACE_N, TRACE_B, TOTAL_T = 8192, 4 << 20, 128 << 20
WIDE, NEAR, NARROW, DEPTH = 40_000_000, 250_000, 2_000_000, 12
STATES = ('PASS', 'FAIL', 'UNVERIFIED', 'REJECTED', 'NOT_EXECUTED')
TAGS = ('ae', 'be', 'ee')


def require(value, message):
    if not value:
        raise ValueError(message)


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        for data in iter(lambda: f.read(1 << 20), b''):
            h.update(data)
    return h.hexdigest()


def strict_pairs(pairs):
    d = {}
    for k, v in pairs:
        require(k not in d, 'duplicate JSON key')
        d[k] = v
    return d


def loads(text):
    return json.loads(text, object_pairs_hook=strict_pairs, parse_constant=lambda s: require(False, 'nonfinite JSON'))


def save(path, obj):
    with Path(path).open('x', encoding='utf-8') as f:
        json.dump(obj, f, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)
        f.write('\n')


def canonical(obj):
    return hashlib.sha256((json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False)+'\n').encode()).hexdigest()


def add(a,b): return tuple(x+y for x,y in zip(a,b))
def sub(a,b): return tuple(x-y for x,y in zip(a,b))
def mul(a,s): return tuple(x*s for x in a)
def dot(a,b): return a[0]*b[0]+a[1]*b[1]+a[2]*b[2]
def cross(a,b): return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def norm2(a): return dot(a,a)
def edges(t):return [sub(t[(i+1)%3],t[i]) for i in range(3)]
def normal(t):return cross(sub(t[1],t[0]),sub(t[2],t[0]))
def blend(a,b,t):return [add(p,mul(sub(q,p),t)) for p,q in zip(a,b)]
def rat(x):return Q.from_float(float(x))
def vq(a):return tuple(map(rat,a))


def ceil_sqrt(x, bits=120):
    """Rational upper bound: no dependence on libm rounding."""
    require(x>=0,'sqrt sign')
    m=x.numerator << (2*bits); n=x.denominator; k=math.isqrt(m//n)
    return Q(k+(k*k*n<m), 1<<bits)


def parse_obj(path):
    v,f=[],[]
    with Path(path).open() as stream:
        for ln in stream:
            a=ln.split()
            if not a:continue
            if len(a)==4 and a[0]=='v':v.append([float(x) for x in a[1:]])
            elif len(a)==4 and a[0]=='f':f.append([int(x)-1 for x in a[1:]])
            else:raise ValueError('unsupported OBJ line')
    v=np.asarray(v,dtype=np.float64);f=np.asarray(f,dtype=np.int64)
    require(v.ndim==2 and v.shape[1]==3 and f.ndim==2 and f.shape[1]==3 and len(f)>0,'invalid OBJ dimensions')
    require(np.isfinite(v).all() and f.min()>=0 and f.max()<len(v) and np.all(np.diff(np.sort(f,axis=1),axis=1)>0),'invalid OBJ point/face')
    return v,f


def write_obj(path, pts, faces):
    with Path(path).open('x') as fd:
        np.savetxt(fd,pts,fmt='v %.17g %.17g %.17g')
        np.savetxt(fd,np.asarray(faces)+1,fmt='f %d %d %d')


class Geometry:
    """One explicit sheet, all coordinates in original metres, IDs never merged."""
    def __init__(self,a,b,face):
        self.a=np.asarray(a,dtype=np.float64);self.b=np.asarray(b,dtype=np.float64);self.f=np.asarray(face,dtype=np.int64)
        require(self.a.shape==self.b.shape and self.a.ndim==2 and self.a.shape[1]==3 and np.isfinite(self.a).all() and np.isfinite(self.b).all(),'geometry range')
        require(self.f.ndim==2 and self.f.shape[1]==3 and self.f.min()>=0 and self.f.max()<len(self.a),'bad topology')
        amin,amax=self.a.min(0),self.a.max(0);bmin,bmax=self.b.min(0),self.b.max(0)
        self.origin=np.minimum(amin,bmin);upper=np.maximum(amax,bmax)
        aa=sub(vq(amax),vq(amin));bb=sub(vq(bmax),vq(bmin));sp=sub(vq(upper),vq(self.origin))
        self.unit2=max(norm2(aa),norm2(bb))
        self.margin=max(Q(1,100000),rat(GAP))+ceil_sqrt(norm2(sp))*max(Q(1,5_000_000_000),rat(EPS))
        self.norm_floor=max(Q(1,10**12),rat(FLOOR))
        # Separate, non-authoritative operation-order provenance check of the claimed float axis.
        self.funit=max(math.sqrt(dot(amax-amin,amax-amin)),math.sqrt(dot(bmax-bmin,bmax-bmin)))
        require(math.isfinite(self.funit) and self.funit>1e-8,'invalid normalization scale')
        self.fspan=math.sqrt(dot(upper-self.origin,upper-self.origin))
        self.fgap=GAP/self.funit;self.ftol=self.fspan*EPS/self.funit
        self._cache={}

    @classmethod
    def read(cls, folder, start, anchor):
        require(files_anchor(folder,start)==anchor,'start/end/metadata source changed')
        a,fa=parse_obj(start);b,fb=parse_obj(folder/'mesh.obj')
        require(np.array_equal(fa,fb),'changed original face order')
        meta=loads((folder/'report.json').read_text())
        need=dict(id='garment',first_vertex=0,first_face=0,vertices=len(a),faces=len(fa))
        require(meta=={'links':[need],'meters_per_unit':1},'unexpected source layer or units')
        return cls(a,b,fa)

    def triangle(self,i):
        require(type(i) is int and 0<=i<len(self.f),'original face ID outside source')
        if i not in self._cache:
            self._cache[i]=([vq(x) for x in self.a[self.f[i]]],[vq(x) for x in self.b[self.f[i]]])
        return self._cache[i]

    def face_pair(self,i,j):
        a,b=self.triangle(i);c,d=self.triangle(j)
        require(i!=j and not set(self.f[i]) & set(self.f[j]),'wrong/incident original face pair')
        return a,b,c,d

    def float_face(self,i,t):
        # Replay only direction identity, not the proof. No supplied geometry is trusted.
        ix=self.f[i]; inv=1./self.funit
        return [tuple(p) for p in ((self.a[ix]-self.origin)*inv+((self.b[ix]-self.a[ix])*inv)*t)]


def files_anchor(folder,start):
    return {k:digest(v) for k,v in [('start',start),('end',folder/'mesh.obj'),('metadata',folder/'report.json')]}


def projected(a0,a1,b0,b1,n,m):
    """All 18 pair projections via same-sign extrema; exact rationals on original geometry."""
    f=norm2(n)
    if not f:return False
    projs=[([dot(x,n) for x in a],[dot(y,n) for y in b]) for a,b in ((a0,b0),(a1,b1))]
    plus=min(min(x)-max(y) for x,y in projs);minus=min(min(y)-max(x) for x,y in projs)
    low=max(plus,minus)
    return low>0 and low*low>m*m*f


def nondeg(t0,t1,p,floor):
    a,b=sub(t0[1],t0[0]),sub(t0[2],t0[0]);c,d=sub(t1[1],t1[0]),sub(t1[2],t1[0])
    coeff=[cross(a,b),mul(add(cross(a,d),cross(c,b)),Q(1,2)),cross(c,d)]
    q=[dot(p,x) for x in coeff];low=max(min(q),-max(q))
    return low>0 and low*low>floor*floor*norm2(p)


def hexnum(s):
    require(isinstance(s,str) and len(s)<=36 and s.lower().lstrip('+-').startswith('0x') and 'p' in s.lower(),'not a finite hex binary64')
    f=float.fromhex(s);require(math.isfinite(f),'nonfinite hex');return f


def vec3(seq):
    require(isinstance(seq,list) and len(seq)==3,'direction dimensions');return tuple(map(hexnum,seq))


def verify_certificate(g,r):
    require(r['type']=='cert' and r['a']==r['b']=='garment','wrong layer identities')
    i,j=r['i'],r['j'];a,b,c,d=g.face_pair(i,j)
    lo,hi,t,half=[hexnum(r[k]) for k in ('lo','hi','t','half')]
    qlo,qhi,qt,qh=map(rat,(lo,hi,t,half))
    width=qhi-qlo
    require(0<=qlo<qhi<=1 and qt-qh==qlo and qt+qh==qhi and qh>0,'invalid interval')
    require(width.numerator==1 and width.denominator&(width.denominator-1)==0 and width>=Q(1,4096) and (qlo/width).denominator==1,'not an original subdivision')
    require(all(hexnum(r[k])==m for k,m in [('unit',g.funit),('gap_norm',g.fgap),('tol_norm',g.ftol)]),'normalization metadata differs from source')
    mid_a,mid_b=g.float_face(i,t),g.float_face(j,t);na,nb=normal(mid_a),normal(mid_b);ea,eb=edges(mid_a),edges(mid_b)
    ax,pa,pb=[vec3(r[k]) for k in ('axis','normal_a','normal_b')];kind,ia,ib=r['family'],r['edge_a'],r['edge_b']
    require(na==pa and nb==pb,'midpoint normal not from named face')
    require((kind in ('ae','ee') and type(ia) is int and 0<=ia<3) or (kind=='be' and ia is None),'edge A slot')
    require((kind in ('be','ee') and type(ib) is int and 0<=ib<3) or (kind=='ae' and ib is None),'edge B slot')
    expect=cross(na,ea[ia]) if kind=='ae' else cross(nb,eb[ib]) if kind=='be' else cross(ea[ia],eb[ib])
    require(expect==ax and norm2(vq(ax))>g.norm_floor**2,'axis recipe/protection mismatch')
    a0,a1,b0,b1=blend(a,b,qlo),blend(a,b,qhi),blend(c,d,qlo),blend(c,d,qhi)
    require(nondeg(a0,a1,vq(pa),g.unit2*g.norm_floor) and nondeg(b0,b1,vq(pb),g.unit2*g.norm_floor),'nondegeneracy not certified in source coordinates')
    require(projected(a0,a1,b0,b1,vq(ax),g.margin),'fixed direction/strict original separation not established')
    return (i,j,qlo,qhi,kind)


def verify_trace(path, geometry, expected, *, max_bytes=TRACE_B, time_limit=None):
    """Fail closed: missing/truncated/altered/partially validated trace cannot certify a promotion."""
    result={'valid':False,'checked':0,'seen':0,'families':{},'footer':None}
    try:
        require(path.is_file() and not path.is_symlink() and 0<path.stat().st_size<=max_bytes,'missing/oversize trace')
        require(digest(path)==expected,'trace changed since external seal')
        with path.open(encoding='utf8',newline='') as f:
            seq=0;foot=None;families={k:0 for k in TAGS};seen=set()
            for line_number,line in enumerate(f):
                if time_limit is not None and monotonic()>time_limit:raise TimeoutError('trace audit budget')
                require(line.endswith('\n') and len(line)<=32768,'truncated or oversize trace row')
                o=loads(line)
                if not line_number:
                    require(o.get('type')=='header' and o.get('schema')=='b41a.fixed-axis-trace.v1' and o.get('max_certs')==TRACE_N and o.get('max_bytes')==TRACE_B,'invalid trace header/cap');continue
                require(foot is None,'trailing trace data')
                if o.get('type')=='end':foot=o;continue
                require(type(o.get('seq')) is int and o['seq']==seq and seq<TRACE_N,'missing/duplicated/oversize certificate sequence')
                result['seen']+=1
                key=verify_certificate(geometry,o);require(key[:4] not in seen,'duplicate use of original face/interval');seen.add(key[:4])
                families[key[-1]]+=1;seq+=1;result['checked']=seq
            require(foot is not None,'missing trace footer')
            result['footer']=foot;result['families']=families
            require(all(type(foot.get(k)) is int and foot[k]>=0 for k in ('certs','unrecorded','considered','degenerate_or_unproved','endpoint_enclosures','axis_full_proofs')) and isinstance(foot.get('grants'),dict) and all(type(foot['grants'].get(k)) is int for k in TAGS),'invalid accounting types')
            require(foot.get('certs')==seq and foot.get('complete') is True and foot.get('unrecorded')==0 and foot.get('grants')==families,'trace completeness/counters mismatch')
            require(type(foot.get('considered')) is int and foot['considered']>=seq,'invalid considered count')
            for k in TAGS:require(type(foot.get('attempts',{}).get(k)) is int and foot['attempts'][k]>=families[k],'invalid axis-attempt count')
        result['valid']=True
    except (ValueError,OSError,TypeError,KeyError,AssertionError,TimeoutError,OverflowError) as exc:
        result['reason']=str(exc)[:260]
    return result

def bary(p,x,y,z):
    a,b,r=sub(y,x),sub(z,x),sub(p,x);aa,ab,bb=norm2(a),dot(a,b),norm2(b)
    den=aa*bb-ab*ab
    if not den:return None
    v=(dot(r,a)*bb-dot(r,b)*ab)/den;w=(dot(r,b)*aa-dot(r,a)*ab)/den
    return (1-v-w,v,w) if v>=0 and w>=0 and v+w<=1 else None

def uw(i):return tuple(Q(int(i==j)) for j in range(3))
def onedge(i,t):return tuple((1-t if j==i else t if j==(i+1)%3 else Q(0)) for j in range(3))
def weighted(t,w):return tuple(sum(w[k]*t[k][d] for k in range(3)) for d in range(3))

def closest_witness(a,b):
    """Actual feasible convex barycentric points, not an optimizer's reported objective."""
    best=None
    def take(u,v):
        nonlocal best
        if u is None or v is None:return
        assert sum(u)==sum(v)==1 and min((*u,*v))>=0
        ds=norm2(sub(weighted(a,u),weighted(b,v)))
        if best is None or ds<best[0]:best=(ds,u,v)
    for reverse in (False,True):
        x,y=(b,a) if reverse else (a,b)
        reg=(lambda u,v: take(v,u)) if reverse else take
        n=normal(y);nn=norm2(n)
        for i,p in enumerate(x):
            u=uw(i)
            if nn:
                pp=sub(p,mul(n,dot(sub(p,y[0]),n)/nn));reg(u,bary(pp,*y))
                e=sub(x[(i+1)%3],p);dv=dot(n,e)
                if dv:
                    s=dot(n,sub(y[0],p))/dv
                    if 0<=s<=1:reg(onedge(i,s),bary(add(p,mul(e,s)),*y))
            for j,q in enumerate(y):
                v=sub(y[(j+1)%3],q);vv=norm2(v)
                t=max(Q(0),min(Q(1),dot(sub(p,q),v)/vv)) if vv else Q(0)
                reg(u,onedge(j,t))
    for i,p in enumerate(a):
        u=sub(a[(i+1)%3],p);aa=norm2(u)
        for j,q in enumerate(b):
            v=sub(b[(j+1)%3],q);bb=norm2(v);ab=dot(u,v);d=sub(p,q)
            den=aa*bb-ab*ab
            if not den:continue
            s=(ab*dot(v,d)-bb*dot(u,d))/den;t=(aa*dot(v,d)-ab*dot(u,d))/den
            if 0<=s<=1 and 0<=t<=1:take(onedge(i,s),onedge(j,t))
    require(best is not None,'no feasible pair');return best

def check_fail(g,report):
    try:
        w=report['self'][0]['witness'];i,j,t=w['face_a'],w['face_b'],rat(w['t'])
        require(0<=t<=1,'invalid witness time')
        a,b,c,d=g.face_pair(i,j);ds,u,v=closest_witness(blend(a,b,t),blend(c,d,t))
        ub=rat(w['distance_upper_bound'])
        require(0<=ub<min(rat(GAP),Q(1,100000)) and ds<=ub**2,'strict bound unsupported by a source point-pair')
        return {'valid':True,'face_a':i,'face_b':j,'t':float(t),'constructed_upper_bound_m':float(np.nextafter(float(ceil_sqrt(ds)),np.inf)) if ds else 0.0,
                'squared_constructed_distance_exact_m2':str(ds),
                'barycentric_a_rational':[str(k) for k in u],'barycentric_b_rational':[str(k) for k in v]}
    except (ValueError,KeyError,TypeError,IndexError,OverflowError) as e:return {'valid':False,'reason':str(e)[:240]}

def directions(a,b):
    x,y=normal(a),normal(b);e,f=edges(a),edges(b)
    yield from ((Q(1),Q(0),Q(0)),(Q(0),Q(1),Q(0)),(Q(0),Q(0),Q(1)),x,y)
    yield from (cross(x,r) for r in e);yield from (cross(y,r) for r in f)
    yield from (cross(r,s) for r in e for s in f)

def verify_cover(g,seconds=90,max_wide=WIDE,max_near=NEAR,max_narrow=NARROW,max_depth=DEPTH):
    t0=monotonic();deadline=t0+seconds;n=len(g.f);total=n*(n-1)//2
    rec=dict(all_unordered_pairs=total,wide_seen=0,excluded_shared_id=0,excluded_global_aabb=0,
             near=0,proved_near=0,unproved_near=0,tests=0,depth_max=0,valid=False,peak_rss_bytes=0)
    def check():
        if monotonic()>deadline:raise TimeoutError('independent cover time')
        import resource
        mem=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss*1024
        rec['peak_rss_bytes']=max(mem,rec['peak_rss_bytes'])
        if mem>512*(1<<20):raise MemoryError('independent cover working memory')
    def prove(a,b,c,d,level):
        check()
        rec['depth_max']=max(rec['depth_max'],level);m=blend(a,b,Q(1,2));n=blend(c,d,Q(1,2))
        ok_area=nondeg(a,b,normal(m),g.unit2*g.norm_floor) and nondeg(c,d,normal(n),g.unit2*g.norm_floor)
        for axis in directions(m,n) if ok_area else ():
            if rec['tests']>=max_narrow:raise OverflowError('independent narrow budget')
            rec['tests']+=1
            if rec['tests']%64==1:check()
            if norm2(axis) and projected(a,b,c,d,axis,g.margin):return True
        if level>=max_depth:return False
        return prove(a,m,c,n,level+1) and prove(m,b,n,d,level+1)
    try:
        check()
        if total>max_wide:raise OverflowError('independent broad-pair budget')
        lo=np.minimum(g.a[g.f].min(1),g.b[g.f].min(1));hi=np.maximum(g.a[g.f].max(1),g.b[g.f].max(1))
        margin=np.nextafter(float(g.margin),np.inf)
        upper=np.nextafter(hi+margin,np.inf);require(np.isfinite(upper).all(),'AABB overflow')
        pending=[]
        for i in range(n-1):
            if i%32==0:check()
            F=g.f[i+1:];rec['wide_seen']+=len(F)
            shared=np.zeros(len(F),dtype=bool)
            for original in g.f[i]:
                shared|=(F[:,0]==original)|(F[:,1]==original)|(F[:,2]==original)
            far=np.any((upper[i]<lo[i+1:])|(upper[i+1:]<lo[i]),axis=1)
            near=np.flatnonzero(~shared & ~far)+i+1
            rec['excluded_shared_id']+=int(shared.sum())
            rec['excluded_global_aabb']+=int((~shared & far).sum());rec['near']+=len(near)
            if rec['near']>max_near:raise OverflowError('near-pair budget')
            pending.extend((i,int(j)) for j in near)
        require(rec['wide_seen']==total==rec['near']+rec['excluded_global_aabb']+rec['excluded_shared_id'],'pair coverage mismatch')
        for i,j in pending:
            check();a,b,c,d=g.face_pair(i,j)
            if prove(a,b,c,d,0):rec['proved_near']+=1
            else:
                rec['unproved_near']+=1
                raise ArithmeticError('subinterval not independently covered')
        check();rec['valid']=rec['proved_near']==rec['near']
    except (ArithmeticError,ValueError,MemoryError,TimeoutError) as exc:rec['reason']=str(exc)
    rec['remaining_unverified_pairs']=total-rec['excluded_shared_id']-rec['excluded_global_aabb']-rec['proved_near']
    rec['elapsed_s']=monotonic()-t0
    return rec

def coverage_child(folder,start,anchor,out):
    try:rec=verify_cover(Geometry.read(folder,start,anchor))
    except (ValueError,OSError,MemoryError) as exc:rec={'valid':False,'reason':str(exc)}
    save(out,rec)

def geometry_artifacts(folder,a,b,faces):
    folder.mkdir(mode=0o700)
    save(folder/'report.json',dict(links=[dict(id='garment',first_vertex=0,first_face=0,vertices=len(a),faces=len(faces))],meters_per_unit=1))
    write_obj(folder/'start.obj',a,faces);write_obj(folder/'mesh.obj',b,faces)
    return folder/'start.obj'

def control_inputs(formal):
    """Engineering controls differ; registered values are called only after a source lock."""
    d=GAP;v=np.array
    base=v([[0.,0,0],[1.,0,0],[0.,1,0]]);faces=v([[0,1,2],[3,4,5]])
    def case(name,a,b,c,e,goal,kind=None,flags=(),idx=faces):
        return dict(name=name,a=np.vstack((a,c)),b=np.vstack((b,e)),faces=idx,goal=goal,kind=kind,flags=list(flags))
    step=v([1.,0.,0.]) if formal else v([.625,.25,0])
    gap=(4 if formal else 6)*d;A=base.copy() if formal else base*1.25;s=A[1,0]
    B=v([[gap,s,0],[s,gap,0],[s,s,0]])
    i1=case('new_in_plane',A,A+step,B,B+step,'pass','in_plane')
    U=v([[-1.,0,0],[1.,0,0],[0,1.,-1.]])
    h=(2 if formal else 4)*d;V=v([[0.,-1.,h],[0.,1.,h],[1.,0.,1+h]])
    c,z=(3/5,4/5) if formal else (5/13,12/13);p,q=(5/13,12/13) if formal else (7/25,24/25)
    rot=v([[c,-z,0],[z,c,0],[0,0,1]],float)@v([[1,0,0],[0,p,-q],[0,q,p]],float)
    U=U@rot.T;V=V@rot.T
    i2=case('new_edge_edge',U,U+step,V,V+step,'pass','ee')
    for orig in (i1,i2):
        yield orig
        yield {**orig,'name':orig['name']+'_symmetry','faces':faces[::-1,::-1].copy()}
    root=1/3 if formal else 3/8
    high=v([0,0,1-root]);low=v([0,0,-root]);qbase=base if formal else base*1.125
    yield case('signed_swap_between_frames',qbase,qbase,qbase+low,qbase+high,'fail')
    for t in (0.,.5,1.):
        f=qbase+low+t*v([0.,0,1]);yield case('safe_control_frame_'+str(t),qbase,qbase,f,f,'pass')
    one=v([[.13,.17,.5*d],[3.1,2.,.8],[3.6,2.7,1.]]) if formal else v([[.23,.19,.4*d],[3.1,2.,1.1],[3.6,2.7,1.2]])
    yield case('one_vertex_interior',qbase,qbase,one,one,'fail')
    for tag,h,status in [('half',.5*d,'fail'),('equal',d,'ambiguous'),('near_equal',np.nextafter(d,np.inf),'ambiguous')]:
        other=qbase+v([0,0,h]);yield case(tag,qbase,qbase+step,other,other+step,status)
    yield case('coincident_not_incident',qbase,qbase,qbase,qbase,'fail')
    P=v([[0.,0,0],[1.,0,0],[0.,1.,0],[1.,1.,0]])*(1 if formal else .75)
    yield dict(name='true_shared_edge',a=P,b=P+step,faces=v([[0,1,2],[1,3,2]]),goal='pass',kind=None,flags=[])
    a,b=(.25,.125) if formal else (.375,.1875)
    A0=v([[0.,0,0],[-a,0,0],[0,-b,0]]);A1=v([[0.,0,0],[1-a,0,0],[0,1-b,0]])
    other=v([[.78,.78,0],[1.,.78,0],[.78,1.,0]])
    yield case('interior_face_collapse',A0,A1,other,other,'collapse')
    V=qbase.copy();V[2,2]=1e-16;V+=v([0,0,d/2])
    yield case('nearly_parallel_axes',qbase,qbase+step,V,V+step,'fail')
    for flag in ('--max-tests','--max-probes'):
        yield {**i1,'name':'budget_'+flag[6:],'goal':'budget','kind':None,'flags':[flag,'1']}
    bad=qbase.copy();bad[0,2]=np.nan
    yield case('nonfinite_input',bad,bad,qbase,qbase,'reject')

def source_files():
    mins=['scripts/audit_sheet_fixed_axes.py','scripts/build_b41_interval_axes.py','tests/test_sheet_fixed_axes_audit.py',
          'tests/test_b41_interval_axes_native.py','native/runtime/sheet_interval_axes.hpp','native/runtime/check.cpp',
          'native/runtime/contact.cpp','scripts/audit_sheet_self.py','scripts/test_sheet_fixed_axes.sh']
    wanted=set(mins)|set(FIXED)
    wanted.update(str(p.relative_to(ROOT)) for p in (ROOT/'native/runtime').glob('*.hpp'))
    todo=[ROOT/'scripts/audit_qef_samples.py',ROOT/'scripts/probe_patch_qef.py',ROOT/'scripts/audit_sheet_self.py'];done=set()
    while todo:
        p=todo.pop()
        if p in done:continue
        done.add(p);wanted.add(str(p.relative_to(ROOT)))
        for n in ast.walk(ast.parse(p.read_text())):
            if isinstance(n,ast.Import):names=[a.name for a in n.names];roots=[p.parent,ROOT,ROOT/'scripts']
            elif isinstance(n,ast.ImportFrom):
                names=[n.module] if n.module else [a.name for a in n.names]
                roots=[p.parents[n.level-1]] if n.level else [p.parent,ROOT,ROOT/'scripts']
            else:continue
            for mod in names:
                rel=Path(*mod.split('.'))
                for base in roots:
                    zz=base/rel;matches=[q for q in (zz.with_suffix('.py'),zz/'__init__.py') if q.is_file() and ROOT in q.parents]
                    if matches:todo.extend(matches);break
    out={s:digest(ROOT/s) for s in sorted(wanted)}
    for k,v in FIXED.items():require(out[k]==v,'frozen source mismatch '+k)
    return out

def native_call(exe,folder,start,save_dir,kind,options,remaining):
    """The child receives only the same public OBJ/metadata; traces are output-only."""
    import resource
    env=os.environ.copy();env.pop('GENESIS_B41_AXIS_TRACE',None)
    save_dir.mkdir(mode=0o700);tr=save_dir/'trace.jsonl';anchor=files_anchor(folder,start)
    args=dict([('--max-tests','5000000')]+list(zip(options[::2],options[1::2])))
    cmd=[str(exe),str(folder),'--sheet-from',str(start),'--sheet-self','--clearance','1e-5']
    for k,v in args.items():cmd.extend([k,v])
    cap=min(TRACE_B,remaining) if kind=='B' else TRACE_B
    if kind=='B':env['GENESIS_B41_AXIS_TRACE']=str(tr)
    def limit_file():resource.setrlimit(resource.RLIMIT_FSIZE,(cap,cap))
    begin=monotonic();status='NOT_EXECUTED';err='';rc=None;data={};stdout=b'';stderr=b''
    if cap>=256:
        try:
            p=subprocess.Popen(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,preexec_fn=limit_file)
            try:stdout,stderr=p.communicate(timeout=max(.01,15-(monotonic()-begin)))
            except subprocess.TimeoutExpired:
                p.kill();stdout,stderr=p.communicate();raise
            rc=p.returncode
            if monotonic()-begin>15:raise subprocess.TimeoutExpired(cmd,15)
            if rc==1:status='REJECTED'
            elif rc in (0,2,3):
                data=loads(stdout.decode('utf-8'))
                require(data.get('format')=='sheet-clearance-v1' and data['status']=={0:'PASS',2:'FAIL',3:'UNVERIFIED'}[rc]
                        and data.get('scope')=='inter-layer-and-nonincident-self' and data.get('pairs')==[]
                        and len(data['self'])==1 and data['self'][0]['a']==data['self'][0]['b']=='garment','invalid native status/schema')
                status=data['status']
            else:err='native exit '+str(rc);status='REJECTED'
        except subprocess.TimeoutExpired:err='native 15s timeout';status='UNVERIFIED'
        except (ValueError,KeyError,OSError,UnicodeError) as e:err=str(e)[:200];status='REJECTED'
    else:err='global trace budget exhausted before B call'
    wall=monotonic()-begin
    for name,blob in [('stdout',stdout),('stderr',stderr)]:
        with (save_dir/name).open('xb') as f:f.write(blob)
    require(files_anchor(folder,start)==anchor,'input changed during a native call')
    return dict(status=status,error=err,rc=rc,wall_s=wall,raw=data,anchor=anchor,binary=digest(exe),
                stdout_sha256=digest(save_dir/'stdout'),stderr_sha256=digest(save_dir/'stderr'),
                trace_sha256=digest(tr) if tr.is_file() else None,trace_bytes=tr.stat().st_size if tr.is_file() else 0)

def strip_time(report):return {k:v for k,v in report.items() if k!='elapsed_ms'}

class Study:
    def __init__(self,out,build):
        self.out=out;self.bins={'A':build/'old-check','B':build/'axes-check'};self.trace_bytes=0;self.audit_sec=0.;self.calls=0
        self.native_s={'A':0.,'B':0.};self.ready_s=0.
        for q in self.bins.values():require(q.is_file() and not q.is_symlink(),'invalid private checker')
    def read_call(self,folder,start,code,g,flags=(),invalid_control=False):
        item=self.out/'calls'/('%04d'%self.calls);item.mkdir(mode=0o700);self.calls+=1
        out={};anchor=files_anchor(folder,start)
        for k in ('A','B'):
            d=item/k
            r=native_call(self.bins[k],folder,start,d,k,flags,TOTAL_T-self.trace_bytes)
            self.native_s[k]+=r['wall_s'];self.trace_bytes+=r['trace_bytes']
            assert self.trace_bytes<=TOTAL_T and r['anchor']==anchor
            t=monotonic();clock=t+max(0,300-self.audit_sec)
            if k=='B':
                if invalid_control and r['status']=='REJECTED' and not r['trace_bytes']:
                    r['audit']={'valid':True,'checked':0,'families':{},'scope':'invalid input rejected before geometric kernel'}
                elif self.audit_sec>=300:r['audit']={'valid':False,'reason':'aggregate verification cap'}
                else:r['audit']=verify_trace(d/'trace.jsonl',g,r['trace_sha256'],time_limit=clock)
            if r['status']=='FAIL':
                r['witness_audit']=check_fail(g,r['raw']) if g is not None and monotonic()<clock else {'valid':False,'reason':'no valid geometry or audit timeout'}
            self.audit_sec+=monotonic()-t
            if self.audit_sec>300 and k=='B':r['audit'].update(valid=False,reason='aggregate verification cap')
            valid=(k=='A' or r['audit']['valid']) and (r['status']!='FAIL' or r['witness_audit']['valid'])
            r['checked_status']=r['status'] if valid else 'UNVERIFIED'
            r['raw_directory']=str(d.relative_to(self.out));save(d/'receipt.json',r);out[k]=r
        out['code']=code;out['inputs']=anchor
        return out
    def cover(self,folder,start,item,anchor):
        left=min(90.,300-self.audit_sec)
        if left<=0:return {'valid':False,'reason':'aggregate verification cap'}
        path=self.out/'coverage'/item
        t=monotonic()
        try:
            p=subprocess.run([sys.executable,'-B','-m','scripts.audit_sheet_fixed_axes','--coverage-child',str(folder),str(start),json.dumps(anchor),str(path)],timeout=left,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)
            rec=loads(path.read_text()) if not p.returncode and path.exists() else {'valid':False,'reason':'independent child failed'}
        except subprocess.TimeoutExpired:rec={'valid':False,'reason':'independent 90 s or total 300 s deadline'}
        wall=monotonic()-t;self.audit_sec+=wall
        rec['outer_wall_s']=wall
        if wall>left or self.audit_sec>300:rec.update(valid=False,reason='independent time cap')
        return rec

def synthetic(study,formal):
    items=[]
    for idx,k in enumerate(control_inputs(formal)):
        t=monotonic();d=study.out/'geometry'/('%03d'%idx);s=geometry_artifacts(d,k['a'],k['b'],k['faces'])
        anchor=files_anchor(d,s);invalid=k['goal']=='reject'
        if invalid:g=None
        else:g=Geometry.read(d,s,anchor)
        study.ready_s+=monotonic()-t
        row=study.read_call(d,s,k['name'],g,k['flags'],invalid_control=invalid)
        o,xx=row['A'],row['B'];status=xx['checked_status'];goal=k['goal'];hard=[]
        verified=xx['audit']['valid'];hard.append(('trace/invalid-input guard',verified))
        if goal=='pass':
            hard.append(('required pass',status=='PASS'))
            cv=study.cover(d,s,'synthetic-%02d.json'%idx,anchor);row['full_pair_cover']=cv;hard.append(('independent whole source cover',cv['valid']))
        elif goal=='fail':
            hard.append(('both actual feasible close witnesses',all(y['status']=='FAIL' and y['witness_audit'].get('valid') for y in (o,xx))))
        elif goal=='ambiguous':
            hard.append(('threshold retained as unknown',o['status'] in ('UNVERIFIED','REJECTED') and status in ('UNVERIFIED','REJECTED')))
        elif goal=='budget':
            hard.append(('actual budget exhaustion, no grant',all(y['status']=='UNVERIFIED' and 'budget' in y['raw'].get('incomplete','') for y in (o,xx))))
        elif goal=='reject':hard.append(('invalid coordinates refused',o['status']==status=='REJECTED'))
        elif goal=='collapse':
            # Broad phase may settle far geometry; never allow an added certificate
            # containing an actual collapse. Its exact all-time nondegeneracy is checked above.
            al,be=(Q(1,4),Q(1,8)) if formal else (Q(3,8),Q(3,16))
            trace=(study.out/xx['raw_directory']/'trace.jsonl')
            offending=False
            if trace.is_file():
                for ln in trace.open():
                    v=loads(ln)
                    if v.get('type')=='cert' and 0 in (v['i'],v['j']):
                        lo,hi=map(lambda p:rat(hexnum(p)),(v['lo'],v['hi']))
                        offending|=any(lo<=root<=hi for root in (al,be))
            hard.append(('no new prune spanning a real collapsed face',not offending and (status!='PASS' or o['status']=='PASS')))
        if k['kind']:
            fam=xx['audit'].get('families',{});target=('ae','be') if k['kind']=='in_plane' else ('ee',)
            hard.append(('required new family genuinely exercised',sum(fam.get(x,0) for x in target)>0))
            a,b,c,e=g.face_pair(0,1);m=blend(a,b,Q(1,2));n=blend(c,e,Q(1,2))
            hard.append(('old normals cannot separate path',not any(projected(a,b,c,e,axis,g.margin) for axis in (normal(m),normal(n)))))
        # Material orientation labels/filenames are supplied only to the external judge after a call.
        row.update(ordinal=idx,goal=goal,checks={k:bool(v) for k,v in hard},passed=all(v for _,v in hard));items.append(row)
    return {'items':items,'all_hard_controls':all(q['passed'] for q in items),'registered':formal,
            'source':'exact source-coordinate barycentric witnesses, fixed-axis and independent all-pair cover; reused symmetry cases'}


def checked_build(build):
    x=loads((build/'build.json').read_text())
    require(x['schema']=='b41a.private-matched-build.v1' and x['protocol_sha256']==PROTOCOL and x['one_insertion'] is True,'unidentified private build')
    source=(ROOT/'native/runtime/sheet_contact.cpp').read_bytes()
    hook=b'                if(::b41a::extra(a,b,i,j,pair,t,half,unit,gap,tolerance,x,y,x0,y0,x1,y1))return false;\n'
    marker=b'                   separated(x0,y0,x1,y1,normal(y),gap+tolerance))return false;\n'
    modified=(build/'sheet_contact.b41a.cpp').read_bytes()
    require(source.count(marker)==1 and modified==source.replace(marker,marker+hook) and digest(build/'sheet_contact.b41a.cpp')==x['overlay_source_sha256'],'unregistered edit to original native traversal')
    require(digest(build/'overlay.diff')==x['overlay_diff_sha256'] and all(digest(build/q)==x['binaries'][q] for q in ['old-check','axes-check']),'build receipt changed')
    require({'-fno-fast-math','-ffp-contract=off'}<=set(x['common_compile_flags']),'unsafe build flags')
    return x

def historical(st):
    sys.path.insert(0,str(ROOT/'scripts'))
    from audit_qef_samples import replay
    from probe_patch_qef import apply,measured_positions
    base,control,record=[ROOT/s for s in ('workspace/p20/audit.json','workspace/p22/b33/audit.json','workspace/p25/b41.json')]
    require([digest(p) for p in (base,control,record)]==[BASE,B33,B41],'historical anchors do not match')
    hist=loads(record.read_text())
    old={(r['seed'],r['id']):r for r in hist['cases']};require(len(old)==60,'old cohort')
    rowref={(r['seed'],r['id']):r for r in loads(control.read_text())['cases']};rows=[]
    counts={k:0 for k in ['legacy_class_match','unchanged_static_AB','original_t0_fail_valid','eligible','independent_new_pass','independent_new_fail']}
    it=iter(replay(base,control)); prep=0.
    for index in range(60):
        beg=monotonic();row,_,pl,links,top,mesh,moves=next(it);seed,name=row['seed'],row['id'];key=(seed,name);oldrow=old.pop(key);qref=rowref[key]
        source_dir=control.parent/(str(seed)+'-'+name)
        files={k:digest(p) for k,p in [('old_obj',source_dir/'mesh.obj'),('proposals',source_dir/'report.json'),('crossings',pl),('links',links)]}
        require(files=={'old_obj':qref['mesh'],'proposals':qref['report'],'crossings':row['payload'],'links':row['predicted']},'changed QEF row provenance')
        new,status=apply(mesh,moves,measured_positions(top),2/(top.edges.side-1))
        require(status=='measured' and top.edges.side==64 and np.array_equal(new.faces,mesh.faces),'changed historical geometry')
        p=st.out/'geometry'/('h%03d'%index);p.mkdir();md={'links':[dict(id='garment',first_vertex=0,first_face=0,vertices=len(mesh.vertices),faces=len(mesh.faces))],'meters_per_unit':1}
        pa,pb=p/'0',p/'1'
        for fold,pts in [(pa,mesh.vertices),(pb,new.vertices)]:
            fold.mkdir();save(fold/'report.json',md);write_obj(fold/'mesh.obj',np.asarray(pts)*row['scale'],mesh.faces)
        history_row={'ordinal':index,'id':name,'seed':seed,'source_sha256':files,'scale':row['scale'],'face_count':len(mesh.faces),'stages':{}}
        prep+=monotonic()-beg
        for stage,folder,start in [('before',pa,pa/'mesh.obj'),('after',pb,pb/'mesh.obj'),('motion',pb,pa/'mesh.obj')]:
            beg=monotonic();anchor=files_anchor(folder,start);g=Geometry.read(folder,start,anchor);prep+=monotonic()-beg
            cc=st.read_call(folder,start,stage,g)
            cc['old_status']=oldrow[stage]['status']
            cc['old_incomplete']=oldrow[stage].get('incomplete')
            cc['old_counts']={k:oldrow[stage].get(k) for k in ('triangle_tests','probes')}
            history_row['stages'][stage]=cc
        h=history_row['stages'];a,b,m=h['before'],h['after'],h['motion'];as0=[z['A']['status'] for z in (a,b,m)]
        match=as0==[oldrow[k]['status'] for k in ('before','after','motion')]
        same=all(z['A']['status']==z['B']['status'] and strip_time(z['A']['raw'])==strip_time(z['B']['raw']) and z['B']['audit']['valid'] and z['B']['audit'].get('checked')==0 for z in (a,b))
        counts['legacy_class_match']+=int(match);counts['unchanged_static_AB']+=int(same)
        if as0[0]=='FAIL':
            valid_t0=all(x['witness_audit']['valid'] and x['raw']['self'][0]['witness']['t']==0 for z in (a,m) for x in (z['A'],z['B']) if x['status']=='FAIL')
            counts['original_t0_fail_valid']+=int(valid_t0 and all(z['B']['status']=='FAIL' for z in (a,m)))
        eligible=[oldrow[k]['status'] for k in ('before','after','motion')]==['PASS','PASS','UNVERIFIED']
        counts['eligible']+=int(eligible);history_row.update(eligible=eligible,legacy_class_match=match,static_equal=same)
        final='no_new_evidence'
        if eligible and match and same:
            if m['B']['checked_status']=='PASS' and m['B']['audit']['checked']>0:
                cv=st.cover(pb,pa/'mesh.obj','h%03d.json'%index,m['inputs']);history_row['independent_global_cover']=cv
                final='new_certified_clearance' if cv['valid'] else 'raw_pass_not_independently_verified'
                counts['independent_new_pass']+=int(cv['valid'])
            elif m['B']['checked_status']=='FAIL' and m['B']['witness_audit']['valid']:
                final='new_verified_proximity_witness';counts['independent_new_fail']+=1
            elif m['B']['status']=='PASS':final='raw_pass_not_independently_verified'
        history_row['change']=final;rows.append(history_row);save(st.out/'history-rows'/('%02d.json'%index),history_row)
    require(not old and next(it,None) is None and [digest(x) for x in (base,control,record)]==[BASE,B33,B41],'cohort changed or not exhausted')
    st.ready_s+=prep
    return {'rows':rows,'counts':counts,'passed_original_B41':False,
            'legacy_anchors':{'base':BASE,'b33':B33,'report':B41,'historical_binary':hist['binary']},
            'scientific_comparability':counts['legacy_class_match']==counts['unchanged_static_AB']==60 and counts['eligible']==3 and counts['original_t0_fail_valid']==54,
            'untested_status':'not a deployment or full cloth result'}

def mkdirfresh(d):
    require(not d.exists() and d.parent.is_dir(),'requires new path in an existing private research root')
    d.mkdir(mode=0o700)

def run_inner(d,lock,formal=True,engineering_build=None):
    t0=monotonic();build=d/'build'
    for fold in ('geometry','calls','coverage','history-rows'):(d/fold).mkdir()
    expected=source_files();require(canonical(expected)==lock,'external pre-run source commitment mismatch')
    save(d/'sources.json',expected)
    if engineering_build is None:
        subprocess.run([sys.executable,'-B','-m','scripts.build_b41_interval_axes',str(build)],cwd=ROOT,check=True,timeout=200)
    else:build=engineering_build
    compiled=checked_build(build);build_to_ready=monotonic()-t0
    from importlib.metadata import version, PackageNotFoundError
    import platform
    versions={}
    for name in ('numpy','scipy','trimesh','libigl','psutil','pydantic'):
        try:versions[name]=version(name)
        except PackageNotFoundError:versions[name]=None
    save(d/'python-environment.json',dict(python=sys.version.split()[0],machine=platform.machine(),packages=versions))
    shared_bin=digest(ROOT/'build/runtime/bin/genesis-check')
    save(d/'build-anchor.json',{'sha256':digest(build/'build.json'),'binaries':compiled['binaries'],'current_installed_bin':shared_bin})
    st=Study(d,build);t=monotonic();synth=synthetic(st,formal);synth['wall_s']=monotonic()-t;synth['source_sha256']=lock
    save(d/'synthetic.json',synth);sh=digest(d/'synthetic.json')
    print(json.dumps({'synthetic':sh,'all_hard_controls':synth['all_hard_controls'],'formal':formal}),flush=True)
    result={'schema':'B41a.study.v1','source_sha256':lock,'protocol_sha256':PROTOCOL,'synthetic_sha256':sh,'synthetic_gates':synth['all_hard_controls'],
            'synthetic_n':len(synth['items']),'historical_runs_expected':360,'history_result':'NOT_EXECUTED','registered':formal}
    if formal and synth['all_hard_controls']:
        # Independent architecture review must release this particular sealed synthetic result.
        gate=d/'release-history.json';deadline=monotonic()+min(480, max(0,1100-(monotonic()-t0)))
        while not gate.is_file() and monotonic()<deadline:sleep(.25)
        if gate.is_file():
            require(loads(gate.read_text())=={'protocol':PROTOCOL,'source':lock,'synthetic':sh},'invalid release of blind historical stage')
            require(canonical(source_files())==lock and checked_build(build)['binaries']==compiled['binaries'],'source changed before history')
            hb=monotonic();history=historical(st);result['historical_stage_wall_s']=monotonic()-hb
            save(d/'history.json',history);result.update(history_sha256=digest(d/'history.json'),counts=history['counts'],scientific_comparability=history['scientific_comparability'],history_result='observed')
        else:result['history_result']='NOT_EXECUTED: no internal release before cutoff'
    elif formal:result['history_result']='NOT_EXECUTED: registered synthetic hard gate failed'
    result.update(source_check_plus_private_build_ready_s=build_to_ready,private_build_wall_s=compiled['wall_s'],native_wall_s_by_arm=st.native_s,independent_trace_witness_cover_wall_s=st.audit_sec,data_preparation_wall_s=st.ready_s,trace_bytes=st.trace_bytes,total_call_pairs=st.calls,
                  controls_and_history_wall_s=monotonic()-t0,locked_sources_unchanged=canonical(source_files())==lock)
    require(result['locked_sources_unchanged'] and checked_build(build)['binaries']==compiled['binaries'] and digest(ROOT/'build/runtime/bin/genesis-check')==shared_bin,'source/binary changed at end')
    if result.get('counts'):
        result['attributable_verified_new_clearance']=result['counts']['independent_new_pass'] if result.get('scientific_comparability') else None
        result['attributable_verified_new_proximity']=result['counts']['independent_new_fail'] if result.get('scientific_comparability') else None
    save(d/'result.json',result);print(json.dumps(result,sort_keys=True),flush=True)

def supervision(d,lock):
    import psutil
    mkdirfresh(d)
    temp=d/'tmp';temp.mkdir()
    env=dict(os.environ,TMPDIR=str(temp),OMP_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',NUMEXPR_NUM_THREADS='1',CUDA_VISIBLE_DEVICES='',PYTHONDONTWRITEBYTECODE='1')
    allowed=sorted(os.sched_getaffinity(0))[:2]
    require(bool(allowed),'no allowed CPU');os.sched_setaffinity(0,allowed)
    args=['/usr/bin/time','-f','%e\\t%M\\t%x','-o',str(d/'outer.time'),sys.executable,'-B','-m','scripts.audit_sheet_fixed_axes','--inner',str(d),lock]
    o=(d/'stdout').open('xb');e=(d/'stderr').open('xb');start=monotonic()
    p=subprocess.Popen(args,cwd=ROOT,stdout=o,stderr=e,env=env,start_new_session=True)
    parent=psutil.Process(os.getpid());peak=sz=high_size=0;reason='exited'
    try:
        with (d/'outer-samples.tsv').open('x') as f:
            f.write('wall_s\tsum_rss_bytes\tlogical_new_bytes\n')
            while p.poll() is None:
                rss=0
                for proc in [parent]+parent.children(recursive=True):
                    try:rss+=proc.memory_info().rss
                    except psutil.Error:pass
                sz=0
                for here,ds,fs in os.walk(d,followlinks=False):
                    for fi in fs:
                        try:sz+=(Path(here)/fi).lstat().st_size
                        except OSError:pass
                elapsed=monotonic()-start;peak=max(rss,peak);high_size=max(sz,high_size)
                f.write('%.4f\t%d\t%d\n'%(elapsed,rss,sz));f.flush()
                if rss>=2<<30 or sz>=512<<20 or elapsed>=1200:
                    reason='resource_or_wall_limit';os.killpg(p.pid,signal.SIGKILL);break
                sleep(.2)
        rc=p.wait(timeout=4)
    finally:
        if p.poll() is None:
            os.killpg(p.pid,signal.SIGKILL);p.wait()
        o.close();e.close()
    size=sum(q.stat().st_size for q in d.rglob('*') if q.is_file() and not q.is_symlink())
    metrics=dict(wall_s=monotonic()-start,exit_code=rc,sampled_tree_peak_rss_bytes=peak,max_sampled_artifact_bytes=high_size,bytes_before_metrics=size,
                 caps={'wall_s':1200,'rss_bytes':2<<30,'bytes':512<<20},reason=reason,sampling_seconds=.2,cpu_count=len(allowed),
                 result_sha256=digest(d/'result.json') if (d/'result.json').is_file() else None,
                 historical_denominator_native_calls=360,completed_historical_rows=len(list((d/'history-rows').glob('*.json'))),
                 completed_native_side_receipts=sum(1 for _ in (d/'calls').glob('*/*/receipt.json')))
    save(d/'metrics.json',metrics)
    if rc:raise SystemExit(rc)

def main():
    # Private child modes are not additional research entrants.
    args=sys.argv[1:]
    if args and args[0]=='--coverage-child':
        folder,start,anchor,out=args[1:];coverage_child(Path(folder),Path(start),loads(anchor),Path(out));return
    if args and args[0]=='--inner':
        run_inner(Path(args[1]),args[2]);return
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest='cmd',required=True)
    sub.add_parser('source-lock',help='print the canonical source SHA; no samples or models accessed')
    for k in ['run','release-history','engineering']:
        pp=sub.add_parser(k,help={'run':'one new preregistered run (supervised)','release-history':'only after independent review of both frozen source and successful synthetic report','engineering':'distinct small non-confirmation examples only'}[k])
        pp.add_argument('newdir',type=Path)
        pp.add_argument('--source-sha256',required=True)
        if k=='release-history':pp.add_argument('--synthetic-sha256',required=True)
        if k=='engineering':pp.add_argument('--private-build',type=Path)
    a=p.parse_args();os.umask(0o077)
    if a.cmd=='source-lock':print(canonical(source_files()));return
    d=a.newdir.resolve()
    if a.cmd=='run':supervision(d,a.source_sha256)
    elif a.cmd=='release-history':
        require(d.is_dir() and digest(d/'synthetic.json')==a.synthetic_sha256 and canonical(source_files())==a.source_sha256,'wrong source or synthetic receipt')
        s=loads((d/'synthetic.json').read_text())
        require(s['all_hard_controls'] and s['registered'] and s['source_sha256']==a.source_sha256,'synthetic hard gate not satisfied')
        f=d/'release.pending';save(f,{'protocol':PROTOCOL,'source':a.source_sha256,'synthetic':a.synthetic_sha256})
        os.link(f,d/'release-history.json')
    else:
        mkdirfresh(d);run_inner(d,a.source_sha256,False,a.private_build.resolve() if a.private_build else None)

if __name__=='__main__':main()

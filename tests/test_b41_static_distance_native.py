"""B41c opt-in engineering checks, no historical meshes or registered confirmation controls."""
import json
import math
import os
import shlex
import subprocess
from fractions import Fraction as Q
from pathlib import Path

import pytest
from scripts import build_b41_static_distance as build

G=.00031
def load(p):return json.loads(p.read_text())
def records(p):return [json.loads(s) for s in p.read_text().splitlines()]
@pytest.fixture(scope='session')
def bins(tmp_path_factory):
    b=os.environ.get('GENESIS_B41C_TEST_BUILD')
    if b:p=Path(b)
    else:
        p=tmp_path_factory.mktemp('b41c-checkers')/'build';build.build(p)
    j=load(p/'build.json');assert j['project_sources']['native/runtime/sheet_static_distance.hpp']==build.digest(build.HELPER)
    assert all(j['binaries'][s]==build.digest(p/s) for s in ('old-check','distance-check'))
    return p
def corner(mult=1.):
    # Unlike the confirmation data: asymmetrical edge lengths and corner displacements,
    # nonzero offsets, a different gap. The public corner-vs-corner idea is reused.
    x,y,z=.039,-.088,.012
    v=[(x,y,z),(x-.173,y,z),(x,y-.207,z)]
    p=(x+.64*G*mult,y+.65*G*mult,z+.69*G*mult);v.extend([p,(p[0]+.141,p[1],p[2]),(p[0],p[1]+.217,p[2])])
    return v,[(0,1,2),(3,4,5)]
def asset(root,x,f,y=None):
    root.mkdir(mode=0o700)
    for nm,pts in [('start.obj',x),('mesh.obj',x if y is None else y)]:
        with (root/nm).open('x') as fd:
            for q in pts:fd.write('v %.17g %.17g %.17g\n'%q)
            for q in f:fd.write('f %d %d %d\n'%tuple(i+1 for i in q))
    (root/'report.json').write_text(json.dumps(dict(links=[dict(id='garment',first_vertex=0,first_face=0,vertices=len(x),faces=len(f))],meters_per_unit=1)))
def run(bins,d,arm,trace=None,options=()):
    env=os.environ.copy();env.pop('GENESIS_B41_STATIC_TRACE',None)
    if trace is not None:env['GENESIS_B41_STATIC_TRACE']=str(trace)
    p=subprocess.run([str(bins/('old-check' if arm=='A' else 'distance-check')),str(d),'--sheet-self','--sheet-from',str(d/'start.obj'),'--clearance',str(G),*options],
                     env=env,capture_output=True,timeout=15)
    return p.returncode,json.loads(p.stdout) if p.stdout else None
def scientific(x):return {k:v for k,v in x.items() if k!='elapsed_ms'}
def vector(ps,w):return tuple(sum(vv*Q(pp[k]) for pp,vv in zip(ps,w)) for k in (0,1,2))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def proof(x,F,c,domain):
    p=c[domain];assert p['kkt'] and 1<=p['attempts']<=255
    A=[x[q] for q in F[c['i']]];B=[x[q] for q in F[c['j']]]
    E=[(n//3,n%3) for n in p['support']];W=list(map(Q,p['weights']));aa,bb=[list(map(Q,p[k])) for k in ('bary_a','bary_b')]
    assert min(aa+bb+W)>=0 and sum(aa)==sum(bb)==sum(W)==1
    assert aa==[sum(w for (i,_),w in zip(E,W) if i==k) for k in (0,1,2)] and bb==[sum(w for (_,j),w in zip(E,W) if j==k) for k in (0,1,2)]
    n=sub(vector(A,aa),vector(B,bb));d=dot(n,n);assert Q(p['min2'])==d
    rem=[dot(n,sub(sub(tuple(map(Q,a)),tuple(map(Q,b))),n)) for a in A for b in B]
    assert min(rem)>=0 and all(rem[s]==0 for s,w in zip(p['support'],W) if w)
    return d

def test_frozen_old_source_objects_and_private_reversible_hook(bins):
    b=load(bins/'build.json');src=build.SHEET.read_text();obs=(bins/'sheet_contact.b41c.cpp').read_text()
    assert b['registered_edit_count']==4 and b['original_source_sha256']==build.digest(build.SHEET)==build.PINS[build.SHEET]
    assert b['tree_sha256']==build.digest(build.TREE)==build.PINS[build.TREE]
    assert obs==build.overlay(src) and b['overlay_source_sha256']==build.digest(bins/'sheet_contact.b41c.cpp')
    for old,new in reversed(build.EDITS):obs=obs.replace(new,old,1)
    assert obs==src and b['overlay_diff_sha256']==build.digest(bins/'overlay.diff')
    assert {'-fno-fast-math','-ffp-contract=off'}<=set(b['common_compile_flags'])
    assert not any('sheet_interval_axes' in k or 'sheet_swept_nodes' in k for k in b['project_sources'])
    assert any(q.endswith('/boost/rational.hpp') for q in b['system_dependencies'])
    for old,new in build.EDITS:
        for wrong in (src.replace(old,'',1),src+old):
            with pytest.raises(ValueError):build.overlay(wrong)

def test_real_first_blocker_mutable_no_geometry_dual_exact(bins,tmp_path):
    x,f=corner();d=tmp_path/'asset';asset(d,x,f)
    ra,a=run(bins,d,'A');rb,b=run(bins,d,'B',tmp_path/'trace')
    assert ra==3 and a['status']=='UNVERIFIED' and a['self'][0]['unresolved_interval']==[0,0]
    assert rb==0 and b['status']=='PASS' and a['triangle_tests']==b['triangle_tests']
    head,c,footer=records(tmp_path/'trace');assert head['schema']=='b41c.static-distance-trace.v1'
    assert c['seq']==0 and c['first'] and c['action']=='clear' and c['visit']==a['triangle_tests'] and c['probe']==a['probes']==1 and float.fromhex(c['t'])==0
    assert len(c['legacy_axes'])==20 and not any(k['separated'] for k in c['legacy_axes'])
    assert footer['complete'] and footer['certs']==footer['clear']==footer['attempted']==1 and footer['unrecorded']==0
    minimum=dot(sub(tuple(map(Q,x[0])),tuple(map(Q,x[3]))),sub(tuple(map(Q,x[0])),tuple(map(Q,x[3]))))
    assert proof(x,f,c,'world')==minimum>Q(G)**2
    unit=math.sqrt(sum((max(p[k] for p in x)-min(p[k] for p in x))**2 for k in (0,1,2)));inv=1./unit;lo=[min(p[k] for p in x) for k in (0,1,2)]
    norm=[tuple((v[k]-lo[k])*inv for k in (0,1,2)) for v in x]
    assert proof(norm,f,c,'normalized')>Q(float.fromhex(c['gap_norm']))**2
    assert footer['world_trials']==c['world']['attempts'] and footer['normalized_trials']==c['normalized']['attempts']

def test_true_static_band_retains_ambiguity(bins,tmp_path):
    # Exact binary64 axis distance equals the actual requested double gap, within nonzero original tau.
    v=[(0.,-.11,0.),(.175,-.11,0.),(0.,.09,0.)];x=v+[(a,b,G) for a,b,c in v];f=[(0,1,2),(3,4,5)]
    d=tmp_path/'band';asset(d,x,f);ra,a=run(bins,d,'A');rb,b=run(bins,d,'B',tmp_path/'trace')
    assert ra==rb==3 and scientific(a)==scientific(b)
    _,c,tail=records(tmp_path/'trace')
    assert c['action']=='band' and proof(x,f,c,'world')==Q(G)**2 and c['world']['label']==c['normalized']['label']=='band'
    assert tail['band']==tail['certs']==1 and not tail['clear'] and not tail['close']

def test_fixed_local_pair_but_moving_whole_input_disables_all_extra_paths(bins,tmp_path):
    x,f=corner();x+= [(3.,1.,-1.),(3.2,1.,-1.),(3.,1.3,-1.)];f.append((6,7,8))
    y=x[:];y[8]=(3.03125,1.35,-.94)
    d=tmp_path/'moving';asset(d,x,f,y);ops=('--max-probes','16')
    ra,a=run(bins,d,'A',options=ops);rb,b=run(bins,d,'B',tmp_path/'trace',ops)
    assert ra==rb and scientific(a)==scientific(b)
    r=records(tmp_path/'trace');assert len(r)==2 and r[-1]['attempted']==r[-1]['certs']==0

def test_initial_old_true_witness_is_not_claimed_by_exact_branch(bins,tmp_path):
    x,f=corner(.21);d=tmp_path/'close';asset(d,x,f)
    ra,a=run(bins,d,'A');rb,b=run(bins,d,'B',tmp_path/'trace')
    assert ra==rb==2 and scientific(a)==scientific(b) and b['self'][0]['witness']['distance_upper_bound']<G
    assert records(tmp_path/'trace')[-1]['certs']==0

@pytest.mark.parametrize('flag,count',[('--max-tests','triangle_tests'),('--max-probes','probes')])
def test_tiny_budgets_are_shared_and_never_restarted(bins,tmp_path,flag,count):
    x,f=corner();d=tmp_path/'asset'
    if flag=='--max-probes':y=x.copy();y[1]=(y[1][0]+.08,*y[1][1:]);asset(d,x,f,y)
    else:asset(d,x,f)
    ops=(flag,'1')
    for side in 'AB':
        rc,r=run(bins,d,side,tmp_path/(side+'-trace'),ops)
        assert rc==3 and r['status']=='UNVERIFIED' and r[count]==1 and 'budget' in r['incomplete']
    assert records(tmp_path/'B-trace')[-1]['certs']==0

def test_trace_must_be_fresh_and_nonfinite_input_rejected(bins,tmp_path):
    x,f=corner();d=tmp_path/'a';asset(d,x,f);marker=tmp_path/'keep';marker.write_text('private sentinel')
    for path in (None,marker):
        rc,r=run(bins,d,'B',path);assert rc==3 and 'certificate' in r['incomplete']
    assert marker.read_text()=='private sentinel'
    x[0]=(math.nan,0.,0.);bad=tmp_path/'bad';asset(bad,x,f)
    for side in 'AB':
        rc,r=run(bins,bad,side,tmp_path/(side+'-trace'));assert rc==1 and r is None

def test_rational_feature_primitive_limits_and_trace_caps(tmp_path):
    # This calls the NEW mechanism directly even when an old CLI witness would short-circuit first.
    code=r'''
#include "sheet_static_distance.hpp"
#include <cassert>
using namespace b41c;
struct T{Mesh mesh;};struct S{T tree;Source original;};
int main(int argc,char**argv){
 assert(argc==3);
 const R g(1,8),t(1,256);Limits s{g,g,sq(t),sq(t)};
 assert(classify(sq(g+t),s)=="band"&&classify(sq(g-t),s)=="band");
 const R tiny(1,Z(1)<<100);
 assert(classify(sq(g+t+tiny),s)=="clear"&&classify(sq(g-t-tiny),s)=="close");
 assert(!close_enough(R(0),R(1,4),R(1)) && !separated(R(1,64),g,R(0)));
 const double negzero=-0.;std::vector<Vec>za{{0.,0.,0.}},zb{{negzero,0.,0.}};assert(!same(za,zb)&&same(za,za));
 Tri A{{{0,0,0},{2,0,0},{0,2,0}}};
 Tri B{{{.25,.25,.0625},{.375,.25,.3125},{.25,.375,.375}}};
 Pair p(A,B);auto vv=closest(p);assert(vv.valid&&vv.d2==R(1,256)&&vv.ba[0]>0&&vv.ba[1]>0&&vv.ba[2]>0&&vv.bb[0]==1);
 assert(distance_at(p,vv)==vv.d2&&!closest(p,0).valid);
 Tri E{{{-1,0,0},{1,0,0},{0,-1,-1}}},F{{{0,-1,.1875},{0,1,.1875},{1,0,1.125}}};
 auto edge=closest(Pair(E,F));assert(edge.valid&&edge.d2==R(9,256)&&edge.ba[0]==R(1,2)&&edge.ba[1]==R(1,2)&&edge.bb[0]==R(1,2)&&edge.bb[1]==R(1,2));
 Tri C{{{.25,.25,-.5},{.25,.25,.5},{.5,.3125,.5625}}};
 auto pierce=closest(Pair(A,C));assert(pierce.valid&&pierce.d2==0);
 Tri M{{{-2,-1,0},{2,-1,0},{0,2,0}}},N{{{-2,1,0},{2,1,0},{0,-2,0}}};
 auto coplanar=closest(Pair(M,N));assert(coplanar.valid&&coplanar.d2==0);
 Tri D{{{0,0,0},{1,0,0},{2,0,0}}};
 Pair degenerate(D,B);assert(!degenerate.area_ok(R(1,Z(1)<<55)));
 assert(exact(std::numeric_limits<double>::denorm_min())==R(1,Z(1)<<1074));
 auto xyz=A;for(auto& v:xyz)for(double& a:v)a+=1048576.;
 auto zyx=B;for(auto& v:zyx)for(double& a:v)a+=1048576.;
 assert(closest(Pair(xyz,zyx)).d2==vv.d2);
 S sa,sb;sa.tree.mesh.faces={{{0,1,2}}};sb.tree.mesh.faces={{{0,1,2}}};
 sa.original={true,A.data(),{-1,-1,-1},{2,2,1},.1875,.000003};sb.original={true,B.data(),{-1,-1,-1},{2,2,1},.1875,.000003};
 Json::Value fields;fields["a"]="one";fields["b"]="two";
 assert(examine(sa,sb,0,0,0.,.1875,.000003,1.,123,1,fields,A,B)==Outcome::close);
 assert(fields["witness"]["distance_upper_bound"].asDouble()>=.0625&&fields["witness"]["distance_upper_bound"].asDouble()<.1875);
 {Journal j(argv[1]);Json::Value o;bool stopped=false;try{for(U i=0;i<=cert_cap;++i)j.record(o);}catch(const std::length_error&){stopped=true;}
 assert(stopped&&!j.complete&&j.unrecorded==1&&j.certs==cert_cap);}
 {Journal j(argv[2]);Json::Value o;o["padding"]=std::string(20000,'x');bool stopped=false;
 try{for(int i=0;i<300;++i)j.record(o);}catch(const std::length_error&){stopped=true;}assert(stopped&&!j.complete&&j.certs>0&&j.certs<cert_cap);}
}'''
    env=os.environ.copy();prefix=env.get('GENESIS_B41C_JSONCPP_PREFIX');cf=[];lf=[]
    if prefix:
        p=Path(prefix);pc=list(p.glob('lib*/pkgconfig/jsoncpp.pc'))+list(p.glob('lib/*/pkgconfig/jsoncpp.pc'))+list(p.glob('share/pkgconfig/jsoncpp.pc'));assert len(pc)==1
        env.update(PKG_CONFIG_PATH='',PKG_CONFIG_LIBDIR=str(pc[0].parent));cf=['-I'+str(p/'include')]
        lib=subprocess.check_output(['pkg-config','--variable=libdir','jsoncpp'],env=env,text=True).strip();lf=['-L'+lib,'-Wl,-rpath,'+lib]
    cf+=shlex.split(subprocess.check_output(['pkg-config','--cflags','jsoncpp'],env=env,text=True))
    lf+=shlex.split(subprocess.check_output(['pkg-config','--libs','jsoncpp'],env=env,text=True));exe=tmp_path/'exact-features'
    subprocess.run(['g++',*build.FLAGS,'-I'+str(build.N),*cf,'-x','c++','-','-o',str(exe),*lf],input=code,text=True,env=env,check=True,timeout=90)
    env['GENESIS_B41_STATIC_TRACE']=str(tmp_path/'main');n=tmp_path/'count';b=tmp_path/'bytes'
    subprocess.run([str(exe),str(n),str(b)],env=env,check=True,timeout=15)
    _,p,e=records(tmp_path/'main');assert p['action']=='close' and e['certs']==e['close']==1
    assert records(n)[-1]['certs']==8192 and records(n)[-1]['complete'] is False
    assert 0<records(b)[-1]['certs']<8192 and records(b)[-1]['complete'] is False
    assert max(n.stat().st_size,b.stat().st_size)<=4*1024*1024

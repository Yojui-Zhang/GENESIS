"""Opt-in B41b native engineering controls. None constructs the registered 32-face controls."""
import hashlib
import json
import math
import os
import subprocess
from fractions import Fraction as Q
from pathlib import Path

import pytest
from scripts import build_b41_swept_nodes as builder

def read(path):return json.loads(path.read_text())
def dig(path):return hashlib.sha256(path.read_bytes()).hexdigest()
@pytest.fixture(scope='session')
def binaries(tmp_path_factory):
    p=os.environ.get('GENESIS_B41B_TEST_BUILD')
    if p:out=Path(p)
    else:
        out=tmp_path_factory.mktemp('matched-native')/'build'
        builder.build(out)
    d=read(out/'build.json')
    assert d['schema']==builder.SCHEMA and d['protocol_sha256']==builder.PINS[builder.PROTO]
    assert all(d['binaries'][k]==dig(out/k) for k in ('old-check','nodes-check'))
    assert d['project_sources']['native/runtime/sheet_swept_nodes.hpp']==dig(builder.HEADER)
    return out

def tri(x,y,z,side=.018):
    return [(x,y,z),(x+side,y,z),(x,y+.7*side,z)]
def add(p,v):return tuple(a+b for a,b in zip(p,v))
def layers(n=26,moving=True):
    start=[];end=[];faces=[]
    for i in range(n):
        x=.12 if i<n//2 else 2.5
        z=.083*i
        a=tri(x,-.13,z)
        step=(0.,0.,0.) if not moving or i<n//2 else (1.75,.20,0.)
        faces.append(tuple(range(len(start),len(start)+3)))
        start+=a;end += [add(p,step) for p in a]
    return start,end,faces
def aset(path,g):
    a,b,f=g;path.mkdir(mode=0o700)
    for nm,vv in [('start.obj',a),('mesh.obj',b)]:
        with (path/nm).open('x') as w:
            for v in vv:w.write('v %.17g %.17g %.17g\n'%v)
            for q in f:w.write('f %d %d %d\n'%tuple(i+1 for i in q))
    (path/'report.json').write_text(json.dumps(dict(links=[dict(id='garment',first_vertex=0,first_face=0,vertices=len(a),faces=len(f))],meters_per_unit=1)))
def execute(bins,root,side,trace=None,extra=(),gap=.00043):
    env=os.environ.copy();env.pop('GENESIS_B41_NODE_TRACE',None)
    if trace is not None:env['GENESIS_B41_NODE_TRACE']=str(trace)
    prog='old-check' if side=='A' else 'nodes-check'
    cp=subprocess.run([str(bins/prog),str(root),'--sheet-from',str(root/'start.obj'),'--sheet-self','--clearance',str(gap),*extra],
                      env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=15)
    return cp.returncode,json.loads(cp.stdout) if cp.stdout else None
def logs(path):return [json.loads(q) for q in path.read_text().splitlines()]
def sci(d):return {k:v for k,v in d.items() if k!='elapsed_ms'}
def four(v):return tuple(Q(float.fromhex(x)) for x in v)
def leaf_sets(permut):
    nodes=[]
    def rec(f):
        i=len(nodes);nodes.append(set(f))
        if len(f)>6:
            mid=len(f)//2;rec(f[:mid]);rec(f[mid:])
        return i
    rec(permut);return nodes

def test_matched_odr_closed_build_and_original_unchanged(binaries):
    b=read(binaries/'build.json');assert b['original_sha256']==builder.BASE
    for name in (builder.TREE,builder.SHEET):
        orig=(builder.N/name).read_text()
        patched=(binaries/'candidate'/name).read_text()
        assert dig(builder.N/name)==builder.BASE[name] and patched==builder.overlay(name,orig)
        for old,new in reversed(builder.EDITS[name]):patched=patched.replace(new,old)
        assert patched==orig
    for k in ('check.cpp','contact.cpp'):assert (binaries/'candidate'/k).read_bytes()==(builder.N/k).read_bytes()
    expect=b['tree_definition_by_translation_unit']
    for name in ('contact','sheet_contact'):
        assert expect['A-'+name]==['$ROOT/native/runtime/contact_tree.hpp']
        assert expect['B-'+name]==['$OUT/candidate/contact_tree.hpp']
    assert expect['A-check']==expect['B-check']==[]
    assert not any('sheet_interval_axes' in q for q in b['project_sources'])
    assert dig(binaries/'overlay.diff')==b['overlay_diff_sha256']
    assert {'-fno-fast-math','-ffp-contract=off'}<=set(b['common_compile_flags'])

def test_rejects_duplicate_or_missing_edit_anchors():
    for fn,ed in builder.EDITS.items():
        orig=(builder.N/fn).read_text()
        for mark,_ in ed:
            for wrong in (orig.replace(mark,'',1),orig+mark):
                with pytest.raises(ValueError):builder.overlay(fn,wrong)

def test_true_internal_swept_separation_and_signed_source(tmp_path,binaries):
    x,y,F=g=layers();folder=tmp_path/'asset';aset(folder,g)
    ca,a=execute(binaries,folder,'A');cb,b=execute(binaries,folder,'B',tmp_path/'trace')
    assert ca==cb==0 and a['status']==b['status']=='PASS'
    assert b['triangle_tests']<a['triangle_tests']
    rows=logs(tmp_path/'trace');tree=[r for r in rows if r['type']=='tree'];parts=[r for r in rows if r['type']=='part']
    assert rows[0]['schema']=='b41b.swept-node-trace.v1' and len(tree)==1 and tree[0]['id']==tree[0]['first_face']==0
    faces=[]
    for p in parts:
        assert p['first']==len(faces);faces+=p['faces']
    assert sorted(faces)==list(range(len(F)))
    sets=leaf_sets(faces);assert len(sets)==tree[0]['nodes']
    certs=[r for r in rows if r['type']=='cert'];end=rows[-1]
    assert end['complete'] and end['unrecorded']==0 and len(certs)==end['certs']>0
    assert end['old_interval_node_checks']>=end['old_interval_survivors']>=end['considered']>=end['certs']
    assert end['partitions']==1 and end['refits']>=1 and end['refit_vertices']==len(x)*end['refits']
    assert end['refit_nodes']==len(sets)*end['refits'] and end['interval_leaf_pairs']<=b['triangle_tests']
    for seq,c in enumerate(certs):
        assert c['seq']==seq and c['a']==c['b']=='garment' and c['tree_a']==c['tree_b']==0
        time,half,lo,hi=[Q(float.fromhex(c[k])) for k in ('t','half','lo','hi')]
        assert lo==time-half and hi==time+half and 0<=lo<hi<=1
        i,j=c['i'],c['j'];d=c['axis'];sg=c['sign'];assert i!=j and max(len(sets[i]),len(sets[j]))>6
        al,ah,bl,bh=four(c['meters']);nl,nh,ml,mh=four(c['normalized'])
        def extrema(ids):
            pts=[(1-t)*Q(x[v][d])+t*Q(y[v][d]) for t in (lo,hi) for u in ids for v in F[u]]
            return min(pts),max(pts)
        A=extrema(sets[i]);B=extrema(sets[j])
        assert al<=A[0]<=A[1]<=ah and bl<=B[0]<=B[1]<=bh
        rm=Q(float.fromhex(c['margin_m']));rn=Q(float.fromhex(c['margin_norm']))
        assert (bl-ah if sg==1 else al-bh)>rm and (ml-nh if sg==1 else nl-mh)>rn

def test_leaf_leaf_counts_and_static_untouched(tmp_path,binaries):
    # Under this engineering geometry the 22-face envelope test is already taken
    # care of by the original large-cluster bound before reaching nonleaf/leaf pairs.
    for n,mov in ((5,True),(22,True),(22,False)):
        root=tmp_path/(str(n)+str(mov));aset(root,layers(n,mov))
        _,a=execute(binaries,root,'A');_,b=execute(binaries,root,'B',tmp_path/('n'+str(n)+str(mov)))
        assert sci(a)==sci(b) and a['status']=='PASS'
        z=logs(tmp_path/('n'+str(n)+str(mov)))[-1]
        assert z['certs']==z['considered']==z['refits']==z['partitions']==0
        if not mov:assert z['old_interval_node_checks']==z['interval_leaf_pairs']==0
        else:assert z['interval_leaf_pairs']>0

def test_true_between_frame_witness_not_masked(tmp_path,binaries):
    x,y,F=layers(19)
    p=tri(.12,-.13,.0)
    x[:3]=p;y[:3]=p
    x[3:6]=[add(u,(0,0,-.0375)) for u in p];y[3:6]=[add(u,(0,0,.0625)) for u in p]
    root=tmp_path/'asset';aset(root,(x,y,F))
    for side in ('A','B'):
        rc,z=execute(binaries,root,side,tmp_path/(side+'.trace'))
        assert rc==2 and z['status']=='FAIL'
        w=z['self'][0]['witness'];assert {w['face_a'],w['face_b']}=={0,1} and abs(w['t']-3/8)<.005
        assert 0<=w['distance_upper_bound']<.00043

@pytest.mark.parametrize('key,count',[('--max-probes','probes'),('--max-tests','triangle_tests')])
def test_no_budget_reset_and_empty_certificate(tmp_path,binaries,key,count):
    root=tmp_path/'asset';aset(root,layers())
    for s in ('A','B'):
        rc,z=execute(binaries,root,s,tmp_path/(s+'.trace'),(key,'1'))
        assert rc==3 and z['status']=='UNVERIFIED' and z[count]==1 and 'budget' in z['incomplete']
    assert logs(tmp_path/'B.trace')[-1]['certs']==0

def test_missing_and_existing_trace_never_authorize_unlogged_prune(tmp_path,binaries):
    root=tmp_path/'asset';aset(root,layers())
    marker=tmp_path/'preexisting';marker.write_bytes(b'private sentinel\n')
    for dest in (None,marker):
        rc,z=execute(binaries,root,'B',dest)
        assert rc==3 and z['status']=='UNVERIFIED' and 'recorded' in z['incomplete']
    assert marker.read_bytes()==b'private sentinel\n'

def test_nonfinite_data_rejected_before_new_node_logic(tmp_path,binaries):
    root=tmp_path/'invalid';x,y,F=layers(9);x[4]=(math.nan,0.,0.);aset(root,(x,y,F))
    for s in ('A','B'):
        rc,z=execute(binaries,root,s,tmp_path/(s+'.trace'))
        assert rc==1 and z is None
    assert logs(tmp_path/'B.trace')[-1]['certs']==0

def test_component_dual_frames_large_offset_time_ambiguity_and_caps(tmp_path):
    # Private intentionally inconsistent frames are defensive COMPONENT controls, not a real asset.
    code=r'''
#include "sheet_swept_nodes.hpp"
#include <cassert>
using namespace b41b;
struct N{int first,last,left,right;};
struct T{Mesh mesh;std::vector<Vec>rest;};
struct S{T tree;std::vector<Vec>delta;SourceView physical;};
int main(int argc,char**argv){
    assert(argc==3 && fp_ok());
    const double q=std::ldexp(1.,27),z=std::nextafter(q,INFINITY);
    auto a=metres(q,z,.375);assert(a.ok()&&a.lo<=q&&a.hi>=z);
    assert(metres(q,z,0).lo==q&&metres(q,z,1).hi==z);
    assert(metres(q,q,.125).lo==q && !metres(q,z,.3).ok() && !normalized(0,INFINITY,.5).ok());
    assert(!strict(2,3,1)&&!strict(2,std::nextafter(3.,0.),1)&&strict(2,3.25,1));
    assert(!std::isfinite(physical_margin({-1e308,0,0},{1e308,0,0},.001)));
    std::vector<Vec> aa(3,{0.,0.,0.}),bb(3,{2.,0.,0.}),crossed(3,{-1.,0.,0.});
    std::vector<int> ids(8);for(int i=0;i<8;i++)ids[i]=i;
    std::vector<N> n{{0,8,1,2},{0,4,-1,-1},{4,8,-1,-1}};
    S s,t;s.tree.mesh.faces.assign(8,{0,1,2});t.tree.mesh.faces=s.tree.mesh.faces;
    s.tree.rest=aa;t.tree.rest=aa;s.delta.resize(3);t.delta.resize(3);
    s.physical=source(0,"aa",0,3,aa.data(),aa.data(),{0,0,0},{2,1,1},.001);
    t.physical=source(1,"bb",8,3,bb.data(),bb.data(),{0,0,0},{2,1,1},.001);
    auto callback=[](int,int){return false;};
    {auto g=visitor(callback,s,t,.5,.5,.001,1e-9,9,1);assert(!g.guard(0,0,n,ids,n,ids));} // physical alone
    t.tree.rest=crossed;
    {auto g=visitor(callback,s,t,.5,.5,.001,1e-9,9,2);assert(!g.guard(0,0,n,ids,n,ids));} // opposite signs
    t.tree.rest=bb;t.physical.start=aa.data();t.physical.end=aa.data();
    {auto g=visitor(callback,s,t,.5,.5,.001,1e-9,9,3);assert(!g.guard(0,0,n,ids,n,ids));} // normalized alone
    // Both groups move along their separation direction: swept union intervals overlap.
    std::vector<Vec> Aend(3,{4.,0.,0.}),Bend(3,{6.,0.,0.});
    s.tree.rest=aa;t.tree.rest=bb;s.delta=Aend;t.delta=Aend;s.physical.end=Aend.data();
    t.physical.start=bb.data();t.physical.end=Bend.data();
    {auto g=visitor(callback,s,t,.5,.5,.001,1e-9,9,4);assert(!g.guard(0,0,n,ids,n,ids));}
    // A new, shorter interval for precisely those same nodes must compute fresh boxes.
    {auto g=visitor(callback,s,t,.125,.125,.001,1e-9,9,5);assert(g.guard(0,0,n,ids,n,ids));}
    {Journal j(argv[1]);Json::Value r;bool stopped=false;
     try{for(U i=0;i<cert_cap+1;i++)j.record(r);}catch(const std::length_error&){stopped=true;}
     assert(stopped&&j.certs==cert_cap&&j.unrecorded==1&&!j.complete);}
    {Journal j(argv[2]);Json::Value r;r["padding"]=std::string(20000,'x');bool stopped=false;
     try{for(int i=0;i<300;i++)j.record(r);}catch(const std::length_error&){stopped=true;}
     assert(stopped&&0<j.certs&&j.certs<cert_cap&&j.unrecorded==1&&!j.complete);}
}'''
    import shlex
    env=os.environ.copy()
    pr=env.get('GENESIS_B41B_JSONCPP_PREFIX');cf=[];lf=[]
    if pr:
        p=Path(pr).resolve();pcs=list(p.glob('lib*/pkgconfig/jsoncpp.pc'))+list(p.glob('lib/*/pkgconfig/jsoncpp.pc'))+list(p.glob('share/pkgconfig/jsoncpp.pc'));assert len(pcs)==1
        env['PKG_CONFIG_LIBDIR']=str(pcs[0].parent);env['PKG_CONFIG_PATH']=''
        lib=subprocess.check_output(['pkg-config','--variable=libdir','jsoncpp'],text=True,env=env).strip()
        cf=['-I'+str(p/'include')];lf=['-L'+lib,'-Wl,-rpath,'+lib]
    cf+=shlex.split(subprocess.check_output(['pkg-config','--cflags','jsoncpp'],text=True,env=env))
    lf+=shlex.split(subprocess.check_output(['pkg-config','--libs','jsoncpp'],text=True,env=env))
    path=tmp_path/'fixture'
    subprocess.run(['g++',*builder.FLAGS,'-I'+str(builder.N),*cf,'-x','c++','-','-o',str(path),*lf],input=code,text=True,check=True,timeout=80,env=env)
    env['GENESIS_B41_NODE_TRACE']=str(tmp_path/'positive')
    n=tmp_path/'count';b=tmp_path/'bytes'
    subprocess.run([str(path),str(n),str(b)],env=env,check=True,timeout=15)
    assert logs(tmp_path/'positive')[-1]['certs']==1
    assert logs(n)[-1]['certs']==8192 and not logs(n)[-1]['complete']
    assert not logs(b)[-1]['complete'] and b.stat().st_size<=4*1024*1024 and n.stat().st_size<=4*1024*1024

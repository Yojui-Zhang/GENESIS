"""Development geometries only; never run the registered controls or historical assets."""
import copy
import hashlib
import json
from fractions import Fraction as F
from pathlib import Path
import numpy as np
import pytest

from scripts import audit_sheet_fixed_axes as a


@pytest.fixture
def separated_geometry():
    A=np.array([[0.,0,0],[.75,0,0],[0,.75,0]])
    B=np.array([[.003,.75,0],[.75,.003,0],[.75,.75,0]])
    t=np.vstack([A,B]);return a.Geometry(t,t+[.75,.125,0],[[0,1,2],[3,4,5]])

def mock(g):
    t=.5;x,y=g.float_face(0,t),g.float_face(1,t);n,m=a.normal(x),a.normal(y);ax=a.cross(n,a.edges(x)[1])
    H=lambda z:float(z).hex()
    return dict(type='cert',seq=0,a='garment',b='garment',i=0,j=1,lo=H(0),hi=H(1),t=H(t),half=H(.5),
                family='ae',edge_a=1,edge_b=None,axis=[H(v) for v in ax],normal_a=[H(v) for v in n],normal_b=[H(v) for v in m],
                unit=H(g.funit),gap_norm=H(g.fgap),tol_norm=H(g.ftol))

def trace_rows(g):
    return [{'type':'header','schema':'b41a.fixed-axis-trace.v1','max_certs':a.TRACE_N,'max_bytes':a.TRACE_B},mock(g),
            {'type':'end','considered':1,'complete':True,'certs':1,'unrecorded':0,'degenerate_or_unproved':0,'endpoint_enclosures':2,'axis_full_proofs':1,'attempts':dict(ae=2,be=0,ee=0),'grants':dict(ae=1,be=0,ee=0)}]

def trace_file(tmp_path,rows,term=True):
    p=tmp_path/'new.audit';p.write_text('\n'.join(json.dumps(r) for r in rows)+('\n' if term else ''))
    return p

def test_external_trace_and_geometry(tmp_path,separated_geometry):
    g=separated_geometry;rows=trace_rows(g);p=trace_file(tmp_path,rows)
    out=a.verify_trace(p,g,a.digest(p))
    assert out['valid'] and out['checked']==1 and out['families']==dict(ae=1,be=0,ee=0)
    assert not a.verify_trace(p,g,'0'*64)['valid'] and not a.verify_trace(p,g,a.digest(p),max_bytes=20)['valid']
    assert not a.verify_trace(p,g,a.digest(p),time_limit=-1)['valid']

@pytest.mark.parametrize('field,bad',[
 ('family','bogus'),('a','x'),('b','other'),('i',1),('j',3),('edge_a',2),('edge_b',1),('seq',2),
 ('hi','0x1.8p-1'),('t','0x1.0p-9'),('half','0x0p+0'),('axis',['0x1p+1']*3),('axis',['nan']*3),
 ('normal_b',['0x1p+0']*3),('normal_a',['0x0p+0']*3),('tol_norm','0x0p+0'),('gap_norm','0x1p-7'),('unit','0x1p+1')])
def test_bad_certificate_refused(tmp_path,separated_geometry,field,bad):
    rows=trace_rows(separated_geometry);rows[1][field]=bad;p=trace_file(tmp_path,rows)
    assert not a.verify_trace(p,separated_geometry,a.digest(p))['valid']

@pytest.mark.parametrize('mode',['no_footer','no_header','reordered','truncated','removed','dupe','wrong_count','fake_complete','wrong_header_cap','extra'])
def test_incomplete_cannot_promote(tmp_path,separated_geometry,mode):
    r=trace_rows(separated_geometry)
    if mode=='no_footer':r.pop()
    if mode=='no_header':r.pop(0)
    if mode=='reordered':r=r[::-1]
    if mode=='removed':r.pop(1)
    if mode=='dupe':
        d=copy.deepcopy(r[1]);d['seq']=1;r.insert(2,d);r[-1]['certs']=2;r[-1]['grants']['ae']=2
    if mode=='wrong_count':r[-1]['certs']=0
    if mode=='fake_complete':r[-1]['unrecorded']=1
    if mode=='wrong_header_cap':r[0]['max_certs']=100_000
    if mode=='extra':r.append({})
    p=trace_file(tmp_path,r,mode!='truncated')
    assert not a.verify_trace(p,separated_geometry,a.digest(p))['valid']

def test_malformed_json_nan_duplicates():
    for s in ('{"x":0,"x":1}', '{"bad":NaN}'):
        with pytest.raises(ValueError):a.loads(s)

def test_source_anchor_and_idx(tmp_path,separated_geometry):
    g=separated_geometry;s=a.geometry_artifacts(tmp_path/'g',g.a,g.b,g.f);d=s.parent;anchor=a.files_anchor(d,s)
    assert a.Geometry.read(d,s,anchor).f.tolist()==g.f.tolist()
    with (d/'mesh.obj').open('a') as f:f.write('\n')
    with pytest.raises(ValueError):a.Geometry.read(d,s,anchor)
    (d/'report.json').write_text('{"units":"mm"}')
    with pytest.raises(ValueError):a.Geometry.read(d,s,a.files_anchor(d,s))

def test_projection_requires_all_nine_and_same_sign_both_ends():
    n=(F(1),F(0),F(0));q=lambda coords:[(F(x),F(i),F(0)) for i,x in enumerate(coords)]
    x=q([0,2,5]);y=q([1,3,6])
    assert not a.projected(x,x,y,y,n,F(1,10))
    z=q([8,9,10]);w=q([-8,-9,-10])
    assert a.projected(x,x,z,z,n,F(1)) and not a.projected(x,x,z,w,n,F(1))

def test_strict_equality_and_one_ulp():
    p=[(F(0),F(0),F(0))]*3; n=(F(1),F(0),F(0));u=F(1,8)
    for delta,expected in [(float(u),False),(np.nextafter(float(u),-np.inf),False),(np.nextafter(float(u),np.inf),True)]:
        b=[(a.rat(delta),F(0),F(0))]*3
        assert a.projected(p,p,b,b,n,u)==expected

def test_hidden_zeros_require_bernstein():
    a0=[(F(0),0,0),(F(-3,8),0,0),(0,F(-3,16),0)]
    a1=[(0,0,0),(F(5,8),0,0),(0,F(13,16),0)]
    mid=a.blend(a0,a1,F(1,2));p=a.normal(mid)
    assert all(a.dot(a.normal(x),p)>0 for x in (a0,mid,a1))
    assert not a.nondeg(a0,a1,p,F(1,10**11))

def test_coverage_full_denominator_and_caps(separated_geometry):
    g=separated_geometry;r=a.verify_cover(g,max_wide=10,max_near=6,max_narrow=300)
    assert r['valid'] and r['all_unordered_pairs']==1 and r['proved_near']==1 and r['remaining_unverified_pairs']==0
    for kw in [dict(max_wide=0),dict(max_near=0),dict(max_narrow=0),dict(seconds=-1)]:
        assert not a.verify_cover(g,**kw)['valid']

def test_cover_rejects_degenerate_neighbour_even_if_separable():
    aa=np.array([[0.,0,0],[-.375,0,0],[0,-.1875,0]])
    bb=np.array([[0.,0,0],[.625,0,0],[0,.8125,0]])
    q=np.array([[.55,.57,0],[.59,.57,0],[.55,.61,0]])
    g=a.Geometry(np.vstack([aa,q]),np.vstack([bb,q]),[[0,1,2],[3,4,5]])
    r=a.verify_cover(g,max_depth=4)
    assert r['near']==1 and not r['valid'] and r['remaining_unverified_pairs']==1

def test_original_id_not_coordinate_identity():
    p=np.array([[0.,0,0],[1,0,0],[0,1,0],[1,1,0]])
    shared=a.Geometry(p,p,[[0,1,2],[1,3,2]])
    r=a.verify_cover(shared);assert r['valid'] and r['excluded_shared_id']==1
    v=np.vstack([p[:3],p[:3]]);g=a.Geometry(v,v,[[0,1,2],[3,4,5]])
    r=a.verify_cover(g,max_depth=0);assert not r['valid'] and r['excluded_shared_id']==0 and r['near']==1

def test_certified_witness_and_source_face_not_just_proximity_estimate():
    A=np.array([[0.,0.,0],[1.,0,0],[0.,1.,0]])
    B=np.array([[.15,.15,-1.],[.15,.15,2.],[.2,.3,.2]])
    allpts=np.vstack([A,B]);g=a.Geometry(allpts,allpts,[[0,1,2],[3,4,5]])
    raw={'self':[{'witness':dict(face_a=0,face_b=1,t=.375,distance_upper_bound=1e-8)}]}
    result=a.check_fail(g,raw)
    assert result['valid'] and result['constructed_upper_bound_m']==0 and sum(map(F,result['barycentric_a_rational']))==1
    for k,val in [('face_b',0),('t',1.1),('distance_upper_bound',1.)]:
        rr=copy.deepcopy(raw);rr['self'][0]['witness'][k]=val;assert not a.check_fail(g,rr)['valid']

def test_nearest_edge_pair_midpoints():
    x=[(F(-2),0,0),(F(2),0,0),(0,1,-1)];y=[(0,F(-2),1),(0,F(2),1),(1,0,2)]
    d,u,v=a.closest_witness(x,y)
    assert d==1 and u==(F(1,2),F(1,2),0) and v==(F(1,2),F(1,2),0)

def test_independent_bounds_cannot_round_down():
    for q in [F(0),F(9,64),F(2),F(1,13),F(1,2**245)]:
        t=a.ceil_sqrt(q);assert t*t>=q and (t==0 or (t-F(1,2**120))**2<q)

def test_bad_obj_syntax_nonfinite_rejected(tmp_path):
    p=tmp_path/'a';p.write_text('v nan 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n')
    with pytest.raises(ValueError):a.parse_obj(p)
    p.write_text('v 0 0 0\nv 1 0 0\nv 0 1 0\nf -1 2 3\n')
    with pytest.raises(ValueError):a.parse_obj(p)

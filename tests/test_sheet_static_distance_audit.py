"""Separate engineering values; no registered objects, old reports, or production checks are opened."""
import copy
from fractions import Fraction as F
import json
import math
from pathlib import Path
import struct
import subprocess
from time import monotonic

import numpy as np
import pytest
from scripts import audit_sheet_static_distance as s

@pytest.fixture(scope='module')
def exe(tmp_path_factory):
    e=tmp_path_factory.mktemp('source')/'ref'
    subprocess.run(['g++','-std=c++17','-O2','-ffp-contract=off','-fno-fast-math',str(s.ROOT/'tests/b41_static_reference.cpp'),'-o',str(e)],check=True)
    return e

def corners():
    size=.234375;h=.000008375
    a=np.array([(0,0,0),(-size,0,0),(0,-size,0),(h,h,h),(h+size,h,h),(h,h+size,h)],float)
    return s.Geometry(a,a,[[0,1,2],[3,4,5]])

@pytest.mark.parametrize('d,g,r,k,expected',[
    (4,1,1,1,0),(9,1,1,1,1),(1,1,1,1,-1),(1,2,1,-1,0),(0,2,1,-1,-1),(4,2,1,-1,1),
    (0,1,4,-1,1),(0,1,1,-1,0),(1,1,0,1,0),(F(1,16),F(1,2),F(1,16),-1,0)])
def test_exact_irrational_boundary(d,g,r,k,expected):
    assert s.threshold(F(d),F(g),F(r),k)==expected

def test_surd_decisions_without_cancellation():
    for a,b,r,x in [(1,-1,2,-1),(-1,1,2,1),(-2,1,4,0),(2,0,8,1),(-3,-1,6,-1)]:
        assert s.surd_sign(F(a),F(b),F(r))==x

def test_true_min_or_upper_never_reversed():
    g=corners()
    for meter in (True,False):
        v=s.local_oracle(g,0,1,meter);assert v['kkt'] and F(v['min_kkt_residual'])==0 and v['label']=='clear'
        assert F(v['upper2'])==F(v['exact_min2'])
    h=F.from_float(float(g.a[3][0]))
    assert F(s.local_oracle(g,0,1,True)['exact_min2'])==3*h*h
    x=[F(0),F(1),F(0)];y=[F(1),F(0),F(0)];d,r=s.support_certificate(g.points(0,True),g.points(1,True),x,y)
    assert d>3*h*h and min(r)<0

def doc(g):
    q=s.local_oracle(g,0,1,True)
    return dict(kkt=True,attempts=1,label=q['label'],support=[0],weights=['1'],bary_a=['1','0','0'],bary_b=['1','0','0'],min2=q['exact_min2'])

@pytest.mark.parametrize('name,bad',[('weights',['-1']),('weights',['2']),('support',[9]),('support',[0,0]),('support',[3]),('bary_a',['0','1','0']),('min2','0'),('label','close'),('kkt',False),('attempts',256)])
def test_reject_inexact_candidate_certificate(name,bad):
    g=corners();v=doc(g);assert s.domain_certificate(g,0,1,v,True)['kkt']
    v[name]=bad
    with pytest.raises(ValueError):s.domain_certificate(g,0,1,v,True)

def test_coplanar_and_genuine_interior_edge_face():
    g=corners();g.a[3:]=g.a[:3]
    same=s.Geometry(g.a,g.a,g.f);assert F(s.local_oracle(same,0,1,True)['exact_min2'])==0
    a=[(-.4,-.2,0),(.4,-.2,0),(0,.5,0),(-.08,0,-.5),(.1,0,.4),(.16,.2,.4)]
    q=s.local_oracle(s.Geometry(a,a,g.f),0,1,True)
    assert q['exact_min2']=='0' and sorted(sum(F(k)>0 for k in q[w]) for w in ('bary_a','bary_b'))==[2,3]

def test_wrong_original_face_and_motion():
    g=corners()
    for new in [s.Geometry(g.a,g.a+.02,g.f),s.Geometry(g.a,g.a,[[0,1,2],[1,4,5]])]:
        with pytest.raises(ValueError):s.local_oracle(new,0,1,True)
    for i,j in [(-1,1),(1,1),(2,0)]:
        with pytest.raises(ValueError):s.local_oracle(g,i,j,False)

def preparation(tmp_path,count=11):
    q=np.array([[0,0,0],[.03125,0,0],[0,.046875,0]])
    a=np.concatenate([q+[.09375*i,0,.015625*i] for i in range(count)]);f=np.arange(3*count).reshape(count,3)
    d=tmp_path/'geometry';p=s.old.geometry_artifacts(d,a,a,f);return d,p,s.old.files_anchor(d,p)

def spatial(tmp_path,exe,kind,lim):
    d,p,H=preparation(tmp_path);out=tmp_path/'proof';out.mkdir();g=s.Geometry.read(d,p,H)
    cp=subprocess.run([str(exe),'global',str(p),str(out),'10',*[str(lim[k]) for k in ('nodes','leaves','near','features')]],capture_output=True,check=True)
    meta=s.loads(cp.stdout);f=out/'blocks.bin';v=f.read_bytes()
    if kind=='missing':f.write_bytes(v[16:])
    elif kind=='duplicate':f.write_bytes(v[:16]+v)
    elif kind=='wrong_root':f.write_bytes(struct.pack('<4I',0,0,1,0))
    elif kind=='wrong_charge':
        z=out/'pairs.bin';q=z.read_bytes();z.write_bytes(struct.pack('<I',1000)+q[4:])
    elif kind=='bad_adjacent':
        z=out/'pairs.bin';q=z.read_bytes();z.write_bytes(q[:8]+struct.pack('<I',1)+q[12:])
    return g,out,meta

@pytest.mark.parametrize('flaw',['missing','duplicate','wrong_root','wrong_charge','bad_adjacent'])
def test_partition_omissions_and_bad_witnesses_rejected(tmp_path,exe,flaw):
    g,o,m=spatial(tmp_path,exe,flaw,s.CAPS)
    with pytest.raises((ValueError,IndexError)):s.inspect_global(g,o,m,monotonic()+10,s.CAPS)

def test_complete_ordered_product_with_fewer_direct_leaves(tmp_path,exe):
    g,o,m=spatial(tmp_path,exe,None,s.CAPS)
    base,near=s.inspect_global(g,o,m,monotonic()+10,s.CAPS)
    assert not near and base['total']==55 and base['box_leaf']+base['block_pairs']==55 and 0<base['leaf_charges']<55

@pytest.mark.parametrize('var,val',[('nodes',1),('leaves',3)])
def test_actual_caps_keep_all_unseen_frontier(tmp_path,exe,var,val):
    lim=dict(s.CAPS,**{var:val});g,o,m=spatial(tmp_path,exe,None,lim)
    r,unused=s.inspect_global(g,o,m,monotonic()+10,lim)
    assert r['spatial_pending']>0 and r['spatial_pending']+r['leaf_charges']+r['block_pairs']==55

def test_wrong_source_anchor_is_rejected(tmp_path,exe):
    d,p,h=preparation(tmp_path);bad=dict(h,end='0'*64);out=tmp_path/'proof';out.mkdir()
    s.global_child(d,p,bad,out,exe,3);j=s.loads((out/'report.json').read_text())
    assert j['label']=='unverified' and not j['valid']

def test_wrong_or_truncated_native_trace(tmp_path):
    g=corners();p=tmp_path/'nonformal.jsonl'
    header=dict(type='header',schema='b41c.static-distance-trace.v1',max_certs=8192,max_bytes=4<<20)
    end=dict(type='end',complete=True,unrecorded=0,certs=0,attempted=0,clear=0,close=0,band=0,unverified=0,world_trials=0,normalized_trials=0,exact_seconds=0.)
    def run(v,external=None):
        p.write_text(''.join(json.dumps(x)+'\n' for x in v));return s.verify_trace(p,g,external or s.digest(p),monotonic()+3)
    assert run([header,end])['valid']
    for invalid in [[header],[dict(header,max_certs=10000),end],[header,dict(end,certs=1)],[header,dict(end,complete=False)],[header,end,end]]:
        assert not run(invalid)['valid']
    assert not run([header,end],'e'*64)['valid']
    for k,val in [('i',2),('j',0),('t','0x1p-1'),('a','other'),('probe',2),('visit',0),('unit','0x1p0')]:
        v=dict(type='pair',seq=0,first=True,i=0,j=1,t='0x0p0',a='garment',b='garment',visit=2,probe=1)
        v.update({k:val});assert not run([header,v,end])['valid']

def test_portable_is_code_and_protocol_only():
    h=s.source_files(True);assert len(h)>=12 and all(not k.startswith('workspace/') and '/results' not in k and not k.endswith('.obj') for k in h)
    assert h['docs/G2_B41C_PROTOCOL.md']==s.PROTO

def test_nonorthogonal_normalized_edge_weights_cannot_be_swapped():
    # Distinct irregular coordinates and a translated origin make the true two edge parameters unequal.
    t=[[[-.28,.11,-.04],[.40,-.15,-.04],[.19,-.12,-.27]], [[-.11,-.23,-.03991],[.18,.31,-.03991],[.27,.13,.21]]]
    a=np.array(t).reshape(-1,3);g=s.Geometry(a,a,np.arange(6).reshape(2,3))
    for world in (True,False):
        ans=s.local_oracle(g,0,1,world);assert ans['kkt'] and ans['label']=='clear' and F(ans['min_kkt_residual'])==0
        assert all(sum(F(x)>0 for x in ans[key])==2 for key in ('bary_a','bary_b'))
        assert ans['bary_a']!=ans['bary_b']

def test_bound_feature_count_cannot_be_reported_as_single_leaf(tmp_path,exe):
    g,o,m=spatial(tmp_path,exe,None,s.CAPS)
    m['potential_expensive']+=1
    with pytest.raises(ValueError):s.inspect_global(g,o,m,monotonic()+10,s.CAPS)

def test_diagnostics_refuse_io_without_calling_checker(tmp_path):
    # This source-bound reference fixture is different from both the registered and engineering run corpus.
    g=corners();ids,far=g.f[0],g.f[1];A=g.a[ids];B=g.a[far]
    for k in (True,False):
        w=s.local_oracle(g,0,1,k);assert all(F(w[t][0])==1 for t in ('bary_a','bary_b'))
    with pytest.raises(FileNotFoundError):s.component_check(tmp_path/'absent',g,(0,1),[])

def test_equal_coordinates_with_different_ieee_sign_are_not_new_static_input():
    g=corners();a=g.a.copy();b=a.copy();a[0,0]=0.;b[0,0]=-0.
    assert np.array_equal(a,b) and not s.Geometry(a,b,g.f).static
    assert s.Geometry(b,b.copy(),g.f).static

def test_individual_limit_terminates_only_our_two_process_subtree(tmp_path):
    import os,sys,time
    marker=tmp_path/'child';code="import subprocess,sys,time,pathlib,os;from scripts.audit_sheet_static_distance import die_with_verifier;owner=os.getpid();p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(10)'],preexec_fn=lambda:die_with_verifier(owner));pathlib.Path(sys.argv[1]).write_text(str(p.pid));time.sleep(10)"
    proc=subprocess.Popen([sys.executable,'-c',code,str(marker)],start_new_session=True)
    try:
        end=monotonic()+3
        while not marker.is_file() and monotonic()<end:time.sleep(.01)
        assert marker.is_file();child=int(marker.read_text())
        s.kill_owned_tree(proc);assert proc.wait(timeout=2)<0
        p=Path('/proc/%d/stat'%child)
        for _ in range(100):
            if not p.exists():break
            try:
                if p.read_text().split(') ',1)[1].split()[0]=='Z':break
            except FileNotFoundError:break
            time.sleep(.01)
        else:pytest.fail('child was left executing')
    finally:
        if proc.poll() is None:s.kill_owned_tree(proc);proc.wait()

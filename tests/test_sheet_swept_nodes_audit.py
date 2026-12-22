"""Non-confirmation independent tests. Deliberately different dimensions/inputs from B41b controls."""
import copy
from fractions import Fraction as F
import json
import math

import numpy as np
import pytest

from scripts import audit_sheet_fixed_axes as prev
from scripts import audit_sheet_swept_nodes as study


def fixture(shift=True):
    n=28;d=study.triangles(n,np.arange(n)*.01875,1/196)
    g=prev.Geometry(d.reshape(-1,3),(d+([1.375,.8125,0] if shift else [0,0,0])).reshape(-1,3),np.arange(3*n).reshape(-1,3))
    return g,study.SourceTree(g)


def witness(t,i=None,j=None):
    x=t.nodes[0];i=x['l'] if i is None else i;j=x['r'] if j is None else j
    lo,hi=0.,1.;k=2
    hx=lambda x:float(x).hex()
    return {'type':'cert','a':'garment','b':'garment','tree_a':0,'tree_b':0,'seq':0,'i':i,'j':j,'axis':k,'sign':1,
            'lo':hx(lo),'hi':hx(hi),'t':hx(.5),'half':hx(.5),'probe':3,'margin_m':hx(t.mworld),'margin_norm':hx(t.mnorm),
            'old_bound':hx(t.g.fgap+t.g.ftol+(t.speed+t.speed)*.5),
            'meters':list(map(hx,t._box(i,lo,hi,k,True)+t._box(j,lo,hi,k,True))),
            'normalized':list(map(hx,t._box(i,lo,hi,k,False)+t._box(j,lo,hi,k,False)))}


def example(t):
    return [dict(type='header',schema='b41b.swept-node-trace.v1',max_bytes=4194304,max_certs=8192),
            dict(type='tree',id=0,layer='garment',first_face=0,faces=len(t.f),nodes=len(t.nodes)),
            dict(type='part',tree=0,first=0,faces=t.leaves.copy()),witness(t),
            dict(type='end',complete=True,certs=1,unrecorded=0,considered=1,old_interval_node_checks=2,old_interval_survivors=2,
                 interval_leaf_pairs=0,refits=1,refit_vertices=len(t.g.a),refit_nodes=len(t.nodes),partitions=1,skipped=0)]


def verify(rows,g,path,*,wrong_hash=False):
    text=''.join(json.dumps(r,sort_keys=True)+'\n' for r in rows);path.write_text(text)
    return study.verify_trace(path,g,('0'*64 if wrong_hash else prev.digest(path)))


def test_partition_exact_and_true_certificate(tmp_path):
    g,t=fixture();p=tmp_path/'trace';r=verify(example(t),g,p)
    assert r['valid'] and r['checked']==1 and r['by_axis']['z+']==1
    for i,n in enumerate(t.nodes):
        assert set(t.leaves[n['first']:n['last']])==set(n['fs'])
        if n['l'] is not None:
            left,right=t.nodes[n['l']],t.nodes[n['r']]
            assert len(left['fs'])==len(n['fs'])//2 and not(set(left['fs'])&set(right['fs']))
            assert set(left['fs'])|set(right['fs'])==set(n['fs'])
        else:assert len(n['fs'])<=6
    assert len(t.leaves)==28


@pytest.mark.parametrize('op',['header','cap','truncate','duplicate','part_missing','part_repeat','wrong_leaf','wrong_id','wrong_sign','wrong_axis',
    'wrong_t','tree_anchor','wrong_extreme','wrong_unit','old_bound','raw_not_norm','counter','footer_missing','hash','extra_line','wrong_layer','coherent_forged_tree_id','wrong_source'])
def test_corrupt_evidence_rejected(tmp_path,op):
    g,t=fixture();r=example(t);z=r[3];path=tmp_path/'tr'
    if op=='header':r[0]['schema']='other'
    elif op=='cap':r[0]['max_certs']+=1
    elif op=='truncate':r.pop(2)
    elif op=='duplicate':r.insert(4,copy.deepcopy(z))
    elif op=='part_missing':r[2]['faces'].pop()
    elif op=='part_repeat':r[2]['faces'][0]=r[2]['faces'][1]
    elif op=='wrong_leaf':r[2]['faces'][2],r[2]['faces'][-2]=r[2]['faces'][-2],r[2]['faces'][2]
    elif op=='wrong_id':z['i']=500
    elif op=='wrong_sign':z['sign']=-1
    elif op=='wrong_axis':z['axis']=0
    elif op=='wrong_t':z['t']=float(.375).hex()
    elif op=='tree_anchor':z['tree_b']=9
    elif op=='wrong_extreme':z['meters'][0]=float(-1.2).hex()
    elif op=='wrong_unit':z['margin_m']=float(0.).hex()
    elif op=='old_bound':z['old_bound']=float(10.).hex()
    elif op=='raw_not_norm':z['normalized']=z['meters']
    elif op=='counter':r[-1]['certs']=2
    elif op=='footer_missing':r.pop()
    elif op=='extra_line':r.append({'type':'end'})
    elif op=='wrong_layer':z['b']='other'
    elif op=='coherent_forged_tree_id':r[1]['id']=r[2]['tree']=z['tree_a']=z['tree_b']=11
    elif op=='wrong_source':g.a[-1,2]+=.75
    rr=verify(r,g,path,wrong_hash=op=='hash')
    assert not rr['valid'] and rr['reason']


def test_two_leaves_may_not_avoid_work_and_probe_ancestry():
    g,t=fixture();a=next(i for i,x in enumerate(t.nodes) if x['l'] is None);b=a+1
    if t.nodes[b]['l'] is not None:b=t.nodes[b]['l']
    with pytest.raises(ValueError,match='leaf-leaf|unreachable|self-order'):t.certificate(witness(t,a,b))
    bad=witness(t);bad['i'],bad['j']=bad['j'],bad['i']
    with pytest.raises(ValueError,match='self-order'):t.certificate(bad)


def test_preexisting_midpoint_guard_not_a_new_proof():
    g,t=fixture(False)
    with pytest.raises(ValueError,match='already excluded'):t.certificate(witness(t))


def test_wrong_order_or_second_probe_alias(tmp_path):
    g,t=fixture();r=example(t);a=copy.deepcopy(r[3]);a['seq']=1;r.insert(4,a);r[-1]['certs']=r[-1]['considered']=2
    assert not verify(r,g,tmp_path/'tr')['valid']


def test_vertex_covered_at_both_true_endpoints_and_roots():
    a=np.array([[2**25+2**-17,2.,-3.],[2**25-2**-14,1.,6.],[-7.,-4.,-2.]],float)
    b=a+np.array([[.3125,.75,-.25],[-.625,0.,.5],[.25,-.375,0.]])
    comb=study.ExactCoordinates(a,b)
    for k in range(3):
        l,r=F(3,16),F(9,16);x,y=comb.bounds([0,1,2],k,l,r)
        ref=[study.rd(A[k])*(1-t)+study.rd(B[k])*t for t in (l,r) for A,B in zip(a,b)]
        assert x==min(ref) and y==max(ref)
        for t in (l,r):
            u,h=study.enclosure(a[:,k],b[:,k],float(t),True)
            for i,v in enumerate([study.rd(a[j,k])*(1-t)+study.rd(b[j,k])*t for j in range(3)]):
                assert study.rd(u[i])<=v<=study.rd(h[i])


def test_real_extra_descendant_inhibits_false_positive():
    g,t=fixture();r=witness(t);src=g.b.copy();original=int(t.nodes[r['i']]['fs'][0]);src[g.f[original,1],2]=g.b[:,2].max()+.7
    changed=prev.Geometry(g.a,src,g.f);other=study.SourceTree(changed)
    with pytest.raises(ValueError):other.certificate(r)
    ids=other._verts(other.nodes[0]['l']);assert g.f[original,1] in ids


def test_bracket_is_actual_adjacent_binary64():
    span=F(11,3);d=F(1,100000);e=F(1,5000000000);a,b=study.bracket(d,e,span)
    assert np.nextafter(a,np.inf)==b and (study.rd(a)-d)**2<=e*e*span<(study.rd(b)-d)**2


def test_constancy_of_partition_under_leaf_order_not_original_face_identity(tmp_path):
    g,t=fixture();alt=prev.Geometry(g.a,g.b,g.f[::-1]);tree=study.SourceTree(alt)
    assert t.leaves!=tree.leaves
    for n in tree.nodes:
        assert sorted(n['fs'])==sorted(tree.leaves[n['first']:n['last']])
    assert not verify(example(t),alt,tmp_path/'old-source-trace')['valid']


def test_area_collapse_in_open_interval_not_certified():
    g,t=fixture();a=g.a.copy();b=a.copy();i=g.f[7];b[i[1]]=2*b[i[0]]-b[i[1]]
    assert not study.all_areas(prev.Geometry(a,b,g.f),None)['valid']
    x=study.all_areas(g,None);assert x['valid'] and x['checked']==len(g.f)


def test_source_lock_and_cli_are_synthetic_portable_only():
    d=study.source_files(True)
    assert 'docs/G2_B41B_PROTOCOL.md' in d and 'scripts/audit_sheet_fixed_axes.py' in d
    assert not any(k.startswith(('workspace/','docs/results','genesis_lite/')) or k.endswith(('audit_qef_samples.py','probe_patch_qef.py','sheet_interval_axes.hpp')) for k in d)
    assert len(set(d))==len(d)


def test_engineering_values_not_confirmatory():
    controls=list(study.controls(False));assert controls[0]['a'].shape==(120,3)
    assert {'true_cross','far_collapse','near_collapse','ulp','same_ticks','active'}<={r['goal'] for r in controls}
    assert len({r['name'] for r in controls})==len(controls)

@pytest.mark.parametrize('action',['partial','declared_over_limit','double_footer','zero_t','end_point_lies','too_short','wrong_exported_source','expired'])
def test_engineering_log_transport_and_budget(tmp_path,action):
    g,t=fixture();r=example(t);p=tmp_path/'log'
    if action=='partial':r[-1].update(complete=False,unrecorded=1)
    elif action=='declared_over_limit':r[0]['max_bytes']+=1
    elif action=='double_footer':r.append(r[-1])
    elif action=='zero_t':r[3]['half']=(0.).hex()
    elif action=='end_point_lies':r[3]['normalized'][3]=float(np.nextafter(float.fromhex(r[3]['normalized'][3]),-np.inf)).hex()
    elif action=='too_short':r=r[0:1]
    elif action=='wrong_exported_source':r[1]['first_face']=4
    if action=='expired':
        verify(r,g,p);res=study.verify_trace(p,g,prev.digest(p),deadline=-1.)
    else:res=verify(r,g,p)
    assert not res['valid'] and res['reason']


def test_before_cli_limit_big_offset_mathematical_scope_only():
    g,_=fixture();p=g.a+np.array([2.**26,-2.**26,2.**26]);q=g.b+np.array([2.**26,-2.**26,2.**26])
    assert np.abs(p).max()>1e6  # This is an independent arithmetic fixture, not a supported native OBJ.
    gg=prev.Geometry(p,q,g.f);t=study.SourceTree(gg);c=witness(t)
    key,path,anc=t.certificate(c)
    assert key==(.5,.5) and path and anc


def test_no_proof_at_closed_or_overlapping_swept_extents():
    g,_=fixture();shift=np.array([0.,0.,1.]);t=study.SourceTree(prev.Geometry(g.a,g.a+shift,g.f))
    with pytest.raises(ValueError,match='strict|bound'):t.certificate(witness(t))


def test_false_budget_or_incomplete_does_not_promote_comparable_history():
    row={'stages':{},'eligible':True,'ordinal':0,'seed':999,'change':'raw_pass_not_independently_verified'}
    a={'status':'UNVERIFIED'};b={'status':'PASS','checked_status':'UNVERIFIED','audit':{'valid':False,'checked':7,'reason':'cut footer'},'raw':{}}
    row['stages']['motion']={'A':a,'B':b,'inputs':{'start':'unit-risk'}}
    res=study.history_audit_summary({'rows':[row],'scientific_comparability':True})
    assert res['comparison_only'] and res['complete_independent_traces']==0 and res['cuts_from_fully_valid_traces']==0
    assert res['eligible_motion'][0]['candidate']=='PASS' and res['eligible_motion'][0]['checked']=='UNVERIFIED'

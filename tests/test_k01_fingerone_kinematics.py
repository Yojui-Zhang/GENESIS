"""Disjoint artificial construction and micro-harness checks only.
Does not read official source/fixture or run any F/D/O nominal cases.
"""
import argparse
import copy
import importlib.util
import math
import sys
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sp=importlib.util.spec_from_file_location('k01',ROOT/'scripts/k01_fingerone_study.py');k=importlib.util.module_from_spec(sp);sp.loader.exec_module(k)
IDS=('A01','A02','A03','A04','A05','A06','A07','A08')


def fixture():
    names=['art-root','art-base','art-upper','art-middle','art-lower','art-tip']
    chain={'frames':names,'base_fixed_id':'art-base-offset','base_origin':[.13,-.04,.21],'joints':[], 'tip_fixed_id':'art-tip-offset','tip_origin':[-.02,.01,.05]}
    for i,(origin,axis) in enumerate((([.02,.01,-.03],[0.,0.,1.]),([.04,-.02,.10],[-1.,0.,0.]),([.03,.02,-.02],[0.,1.,0.]))):
        chain['joints'].append({'id':f'art-joint-{i}','type':'revolute','parent':names[i+1],'child':names[i+2],'origin':origin,'origin_rpy':[0.,0.,0.],'axis':axis,'limit':[-1.6,1.6]})
    h=k.sha(k.enc({'synthetic_binding':chain}));base=k.request(h,chain,[0.,0.,0.]);rot=k.request(h,chain,[math.pi/2,0.,0.]);bad=k.request(h,chain,[2.,0.,0.]);wrong_source=copy.deepcopy(base);wrong_source['source_sha256']='0'*64;wrong_unit=copy.deepcopy(base);wrong_unit['unit']='deg';wrong_axis=copy.deepcopy(base);wrong_axis['chain']['joints'][1]['axis']=[1.,0.,0.]
    point={'tip':[[1,10,0,1],[1,5,0,1],[3,10,0,1]],'elbow':{'status':'UNKNOWN'}};bad_point=copy.deepcopy(point);bad_point['hidden_branch']='not-permitted'
    return h,chain,{'A01':base,'A02':rot,'A03':bad,'A04':wrong_source,'A05':wrong_unit,'A06':wrong_axis,'A07':point,'A08':bad_point}


def hand_frames(turned):
    names=['art-root','art-base','art-upper','art-middle','art-lower','art-tip'];I=[[1.,0.,0.],[0.,1.,0.],[0.,0.,1.]];Z=[[0.,-1.,0.],[1.,0.,0.],[0.,0.,1.]]
    p=[[0.,0.,0.],[.13,-.04,.21],[.15,-.03,.18],[.17,.01,.28],[.15,.04,.26],[.14,.02,.31]] if turned else [[0.,0.,0.],[.13,-.04,.21],[.15,-.03,.18],[.19,-.05,.28],[.22,-.03,.26],[.20,-.02,.31]]
    return [{'id':n,'position_m':v,'rotation':Z if turned and i>=2 else I} for i,(n,v) in enumerate(zip(names,p))]


def independent_precheck(h,chain,items):
    assert tuple(items)==IDS and len(IDS)==8
    b=items['A01'];assert b['source_sha256']==h and b['unit']=='rad' and b['chain']==chain and b['q_rad']==[0.,0.,0.]
    for id in ('A01','A02','A03'):
        r=items[id];assert r['source_sha256']==h and r['unit']=='rad' and r['chain']==chain
        outside=sum(not(j['limit'][0]<=a<=j['limit'][1]) for j,a in zip(chain['joints'],r['q_rad']));assert outside==int(id=='A03')
    assert items['A02']['q_rad']==[math.pi/2,0.,0.] and chain['joints'][0]['axis']==[0.,0.,1.]
    assert set(f for f in b if items['A04'][f]!=b[f])=={'source_sha256'} and items['A04']['source_sha256']=='0'*64
    assert set(f for f in b if items['A05'][f]!=b[f])=={'unit'} and items['A05']['unit']=='deg'
    copy_axis=copy.deepcopy(items['A06']);assert copy_axis['chain']['joints'][1]['axis']==[1.,0.,0.];copy_axis['chain']['joints'][1]['axis']=[-1.,0.,0.];assert copy_axis==b
    assert items['A07']['tip']==[[1,10,0,1],[1,5,0,1],[3,10,0,1]] and tuple(map(tuple,items['A07']['tip'])) not in (k.PSTAR,k.POUT)
    z=copy.deepcopy(items['A08']);assert z.pop('hidden_branch')=='not-permitted' and z==items['A07']
    return {'ids':list(IDS),'count':8,'verified_before_any_native_or_policy_call':True,'fault_layers':{'A01':'native valid identity','A02':'native valid shifted local Z','A03':'native single out-of-limit','A04':'source pin only','A05':'unit tag only','A06':'axis binding only','A07':'policy outside registered exact domain','A08':'policy unauthorized field'},'official_source_open_count':0}


def run(binary,out):
    out.mkdir(mode=0o700,exist_ok=False);h,chain,items=fixture();proof=independent_precheck(h,chain,items);k.put(out/'construction.json',k.enc(proof));pids=[];scores=[]
    for id in IDS:
        req=items[id];folder=out/id
        if id in ('A01','A02','A03'):
            assert k.authorise(req,h,chain)[0]
            code,raw,err,pid=k.call_proc([binary],k.enc(req),folder);pids.append(pid)
            if id=='A03':ok=code!=0 and not raw;result={'scope':'native rejected single out-of-limit','exit':code,'legitimate_pose':False}
            else:
                ok=code==0
                if ok:result=k.compare_frames(k.dec(raw),hand_frames(id=='A02'),False)
                else:result={'exit':code}
        elif id in ('A04','A05','A06'):
            permit,detail=k.authorise(req,h,chain);folder.mkdir();k.put(folder/'input.bin',k.enc(req));ok=not permit;result={'scope':'source guard','native_invocations':0,'detail':detail}
        else:
            code,raw,err,pid=k.call_proc([sys.executable,'-B',str(ROOT/'scripts/k01_fingerone_study.py'),'--policy'],k.enc(req),folder);pids.append(pid)
            if id=='A07':ok=code==0 and k.dec(raw)=={'status':'UNKNOWN_OUT_OF_DOMAIN','candidates_rad':[]};result={'scope':'outside proof domain','exit':code}
            else:ok=code!=0 and not raw;result={'scope':'hidden field rejected','exit':code}
        rec={'id':id,'pass':bool(ok),'result':result};k.put(folder/'score.json',k.enc(rec));scores.append(rec);print(id,'PASS' if ok else 'FAIL',flush=True);assert ok,id
    assert len(scores)==8 and len(pids)==len(set(pids))==5
    k.put(out/'summary.json',k.enc({'artificial_only':True,'cases':8,'matched':8,'native_calls':3,'policy_calls':2,'source_guard_denials':3,'pids':pids,'results':scores,'official_source_reads':0,'formal_rows_run':0}));print('8/8 disjoint artificial controls; no formal cases')

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--binary',required=True,type=Path);p.add_argument('--out',required=True,type=Path);a=p.parse_args();run(a.binary.resolve(),a.out)

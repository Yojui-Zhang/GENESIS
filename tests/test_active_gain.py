import os,subprocess,json,struct
from pathlib import Path
import pytest
from scripts.study_active_gain import configuration,support,policy,train_check,check_test,cap_bounds,contains
def test_unrelated_support_and_two_sign_conservative_state():
    z=support([913,912,880],400)
    assert z[0] is None and z[1] is not None and contains(z,.6)
    q=support([-1,-1,-1],400)
    assert q==[(-4.,-.125),(.125,4.)] and policy(900,900,'A')==400
def test_policy_ignores_unknown_and_retains_full_support():
    p=os.environ.get('I1_ACTIVE_GAIN_BIN')
    if not p:pytest.skip('set I1_ACTIVE_GAIN_BIN')
    wire=b''.join(struct.pack('>iiii',a,a+1,-1,0) for a in (0,2,4));r=subprocess.run([str(Path(p)/'actor'),'A'],input=wire,capture_output=True)
    assert r.returncode==0 and len(r.stdout)==186
    assert struct.unpack_from('>i',r.stdout,0)==(8,) and struct.unpack_from('>i',r.stdout,52)==(400,)
    g=r.stdout[104:138];assert cap_bounds(g)==[(-4.,-.125),(.125,4.)]
def test_disjoint_physical_caches_and_both_parent_barrier(tmp_path):
    p=os.environ.get('I1_ACTIVE_GAIN_BIN')
    if not p:pytest.skip('set I1_ACTIVE_GAIN_BIN')
    p=Path(p);c=configuration(1100.,2.75,1,False);trained={}
    def call(stage,path,request):
        r=subprocess.run([str(p/'world'),stage,str(path),str(p/'actor')],input=json.dumps(request).encode(),capture_output=True,timeout=10)
        assert r.returncode==0,r.stderr.decode();return json.loads(r.stdout)
    for a in 'APN':
        path=tmp_path/(a+'.sqlite');r=call('train',path,dict(config=c,method=a));trained[a]=train_check(path,c,a,r)
    # Different underlying mass/geometry from every registered confirmation root.
    h=configuration(1600.,2.75,1,False);stem=tmp_path/'unrelated';caps=[dict(method=a,gain=trained[a]['final_gain'],origin=trained[a]['origin']) for a in 'APN']
    r=call('test',stem,dict(plus_config=h,minus_config=h,caps=caps))
    data,_=check_test([Path(str(stem)+'-plus.sqlite'),Path(str(stem)+'-minus.sqlite')],[h,h],r,trained)
    assert set(data)=={'A','P','N'} and r['external_barrier']==[3,3,2,2]

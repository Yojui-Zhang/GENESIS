import json,os,struct,subprocess
from pathlib import Path
import pytest
from scripts.study_dual_control import inspect,optimal_second,reference

def test_disjoint_full_support_effect_and_terminal_balance():
    g=struct.pack('>ddddBB',-.38,-.35,.35,.38,3,1)
    result,known,_,_=reference(g,1090,'A',[1100,1099,1094,1090],[])
    assert result==[23,9,-32] and known==1
    q=struct.pack('>ddddBB',-.7,-.6,.6,.7,3,1)
    result,known,_,_=reference(q,1070,'A',[1100,1101,1096,1070],[])
    assert 5*result[0]+result[1]<0 and known==2 and sum(result)==0
def test_disjoint_true_actor_and_t5_negative_coefficient():
    d=os.environ.get('I1_DUAL_BIN')
    if not d:pytest.skip('set I1_DUAL_BIN')
    g=struct.pack('>ddddBB',-.7,-.6,.6,.7,3,1);qs=(1100,1101,1096,1070)
    frame=g+struct.pack('>h',1070)+b''.join(struct.pack('>iiii',2*k,2*k+1,m,0) for k,m in enumerate(qs))
    p=subprocess.run([str(Path(d)/'actor'),'A'],input=frame,capture_output=True)
    assert p.returncode==0 and len(p.stdout)==270
    assert p.stdout[136+4+52]==2 and struct.unpack('>i',p.stdout[136:140])[0]>0
def test_disjoint_actual_A0_precommits(tmp_path):
    d=os.environ.get('I1_DUAL_BIN')
    if not d:pytest.skip('set I1_DUAL_BIN')
    d=Path(d);p=tmp_path/'other.sqlite'
    q=dict(method='A',side=1,distance_mm=1100.,goal=1090)
    r=subprocess.run([str(d/'world-unit'),'unit',str(p),str(d/'actor'),'unused','unused'],input=json.dumps(q).encode(),capture_output=True,timeout=10)
    assert r.returncode==0,r.stderr.decode()
    source=dict(name='unit-only',sha='unit-file',origin='unit-receipt',signed=struct.pack('>ddddBB',0.,0.,.35,.38,2,1).hex(),m=2.75,side=1,lo=.35,hi=.38)
    z=inspect(p,source,q,json.loads(r.stdout));assert z['terminal_hit'] and z['actual_forces_mN']==[23,9,-32]
def test_formal_binary_no_unit_or_empty_source_creation(tmp_path):
    d=os.environ.get('I1_DUAL_BIN')
    if not d:pytest.skip('set I1_DUAL_BIN')
    d=Path(d);p=tmp_path/'not-created.sqlite';report=tmp_path/'unrelated.json';report.write_text('{}')
    r=subprocess.run([str(d/'world'),'run',str(p),str(d/'actor'),str(tmp_path),str(report)],input=b'{"source":"root-01","offered_sha":"unverified"}',capture_output=True)
    assert r.returncode==2 and not p.exists()
    r=subprocess.run([str(d/'world'),'unit',str(p),str(d/'actor'),'unused','unused'],input=b'{}',capture_output=True)
    assert r.returncode==2 and not p.exists()

from pathlib import Path
import json
import os
import resource
import subprocess
import sys
import pytest
from scripts.study_genesis_gain import NA, capsule, lower_vertex, predicted, call, snap, newconf
from scripts.study_genesis_bridge import clone
import struct

def test_interval_independent_and_known_endpoint():
    # Disjoint exact inputs vs robust interval. Force grid is 50mN.
    cap=struct.pack('>BBhhhhhBB',3,1,1670,5,41,31,0,10,0)
    v=lower_vertex(1670,5,41,.2)
    assert all(k>0 for b,u,k in v)
    assert predicted(cap,1617,0,v)[0]==-750
    assert predicted(cap,1617,2,v)[0] in (-750,-800)
    cap=struct.pack('>BBhhhhhBB',3,1,1670,NA,NA,NA,0,10,0)
    assert predicted(cap,1670,0,[])[0]==-1000
    assert predicted(cap,1670,2,lower_vertex(1670,NA,NA,.2))[0]==-1000

def test_1350_threshold_is_positive_without_programmed_mass():
    cap=struct.pack('>BBhhhhhBB',3,1,1350,NA,NA,NA,0,10,0)
    assert predicted(cap,1431,3,[])[0]==2000
    if os.environ.get('I2_GAIN_BIN'):
        goal=struct.pack('>BBhhhhhBB',4,1,1350,NA,NA,NA,1431,10,0)
        p=subprocess.run([os.path.join(os.environ['I2_GAIN_BIN'],'actor')],input=b'F'+goal+b'\x03',capture_output=True)
        assert p.returncode==0 and int.from_bytes(p.stdout[:4],'big',signed=True)==2000

def test_disjoint_transaction_and_no_future_access(tmp_path):
    z=os.environ.get('I2_GAIN_BIN')
    if not z:pytest.skip('set I2_GAIN_BIN to native artifact')
    bin=Path(z); c=newconf(.84,1,.007,(4,)); a=tmp_path/'base';ids=set()
    x=call(bin,a,dict(phase='acquire',config=c,price=10,buyer=0),ids);base=snap(a); h=x['head']
    assert x['pending_at4'] and len(base[0])==6 and len(base[1])==7
    valid=dict(phase='teach',config=c,parent_chain=h,owner=c['actor_id'],goal_mm=1553)
    for req,rc,reason in [(dict(valid,parent_chain='absent'),2,'BAD_PRIVATE_PARENT'),
                          (dict(valid,owner='Other'),2,'BAD_BINDING'),
                          (dict(phase='finish',config=c,parent_chain=h,method=0),3,'missing E02 exact private parent')]:
        assert reason in call(bin,a,req,ids,rc);assert snap(a)==base
    t=call(bin,a,valid,ids);taught=snap(a);assert t['head']==h and taught[1][:-1]==base[1] and taught[0]==base[0]
    assert 'DUPLICATE_PRIVATE_STAGE' in call(bin,a,dict(valid,goal_mm=1501),ids,2) and snap(a)==taught
    f=call(bin,a,dict(phase='finish',config=c,parent_chain=h,method=0),ids)
    assert bytes.fromhex(f['actor_calls'][0]['wire'])==b'F'+taught[1][-1][7]+bytes([0])
    assert snap(a)[0][:6]==base[0] and snap(a)[0][-1][6]==-1000

def test_disjoint_end_to_end(tmp_path):
    z=os.environ.get('I2_GAIN_BIN')
    if not z:pytest.skip('set I2_GAIN_BIN to native artifact')
    def limits():resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
    script="from scripts.study_genesis_gain import *; a=run(Path(sys.argv[1]),Path(sys.argv[2]),[('dev',.89,-1,-.006,(),10,0,(1411,1511),(0,1,2,3)),('dev',1.68,1,.009,(2,),110,0,(1555,),(0,2))]);print(len(a[0]),a[4])"
    p=subprocess.run([sys.executable,'-B','-S','-c',script,str(tmp_path/'try'),z],capture_output=True,preexec_fn=limits)
    assert p.returncode==0,p.stderr
    assert p.stdout.split()[0]==b'10'

import os
from pathlib import Path
import resource
import struct
import subprocess
import sys
import pytest
from scripts.study_online_forecast import init, setup

def blank(kind=0):
    b=bytearray(214);struct.pack_into('>4d',b,0,*init(kind));struct.pack_into('>h',b,200,-1);return bytes(b)
def frame(kind,learning,motor,cap,k,mm):return bytes([kind,learning])+struct.pack('>h',motor)+cap+struct.pack('>iiii',2*k,2*k+1,mm,0)
def go(bin,pkt):
    r=subprocess.run([str(bin/'actor')],input=pkt,capture_output=True,check=True);assert len(r.stdout)==214;return r.stdout

def test_memory_timing_active_vs_frozen_and_absent(tmp_path):
    name=os.environ.get('I1_ONLINE_BIN')
    if not name:pytest.skip('set I1_ONLINE_BIN')
    b=Path(name);w0=blank();a=go(b,frame(0,1,80,w0,0,1700));d=go(b,frame(0,1,-40,a,1,1680))
    changed=go(b,frame(0,1,40,d,2,1670));no=go(b,frame(0,0,40,d,2,1670));missing=go(b,frame(0,1,40,d,2,-1))
    assert a[:32]==d[:32]==w0[:32] and changed[:32]!=d[:32] and no[:32]==missing[:32]==d[:32]
    assert changed[210:213]==bytes((1,1,2)) and missing[208]==0
    after=go(b,frame(0,1,20,missing,3,1670))
    assert after[:32]==missing[:32] and after[208]==1
    # Flip only a legal training label, not a future sample; the next weights differ.
    other=go(b,frame(0,1,40,d,2,1690));assert other[:32]!=changed[:32]
    assert subprocess.run([str(b/'actor')],input=frame(0,1,40,d,4,1670),capture_output=True).returncode!=0

def test_disjoint_interleaved_SQL_and_native_read_stream(tmp_path):
    name=os.environ.get('I1_ONLINE_BIN')
    if not name:pytest.skip('set I1_ONLINE_BIN')
    def lim():resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
    cmd="""from scripts.study_online_forecast import *
from pathlib import Path
z=Path(sys.argv[1]);b=Path(sys.argv[2]);c,u,f,ms=setup(877,'mask');c['mass_kg']=1.43;c['beacon_x_m']=-1.72
q=dict(config=c,motor=u,contact=f,masked=[4,8],arms=armset('train'));log=(z/'c.txt').open('w')
r,w,h=episode(z,b,q,877,'dev',set(),log,[0,0]);log.close()
assert all(z['scores']['all']['n']==15 and z['scores']['all']['answered']==13 for z in r['arms'].values())
assert r['arms']['nl']['actual_weight_changes']>0 and r['arms']['frozen0']['actual_weight_changes']==0
print('OK')"""
    p=subprocess.run([sys.executable,'-B','-S','-c',cmd,str(tmp_path),name],capture_output=True,preexec_fn=lim)
    assert p.returncode==0,p.stderr;assert p.stdout==b'OK\n'

def test_hidden_contact_constructed_from_prior_own_only():
    a=setup(991,'train');b=setup(991,'reverse');assert len(a[1])==15 and a[2][0]==0
    assert a[2][1:]==[v//2 for v in a[1]]
    assert all(b[2][k]==((-1 if k>=7 else 1)*b[1][k-1]//2) for k in range(1,16))
    c=setup(991,'noiseA');d=setup(991,'noiseB')
    assert c[:2]==d[:2] and [k for k in range(16) if c[2][k]!=d[2][k]]==[6]

def test_disjoint_train_to_frozen_weights_only_and_twin(tmp_path):
    name=os.environ.get('I1_ONLINE_BIN')
    if not name:pytest.skip('set I1_ONLINE_BIN')
    def lim():resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
    cmd="""from scripts.study_online_forecast import *
z=launch(Path(sys.argv[1]),Path(sys.argv[2]),[1977],('reverse','noiseA','noiseB'),False)
assert len(z['episodes'])==5 and len(z['twins'])==1
train,rev,_,_,fo=z['episodes']
assert train['arms']['nl']['final_w']==rev['arms']['nl_frozen']['init_w']==fo['arms']['nl_trained']['init_w']
assert rev['arms']['nl_frozen']['actual_weight_changes']==0
print('OK')"""
    p=subprocess.run([sys.executable,'-B','-S','-c',cmd,str(tmp_path/'d'),name],capture_output=True,preexec_fn=lim)
    assert p.returncode==0,p.stderr
    assert p.stdout==b'OK\n'

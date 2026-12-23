import os
from pathlib import Path
import resource
import subprocess
import sys
import pytest
from scripts.study_world_impulse import wire, pack, H, BODIES, BODY_SHA, hx, at

def test_units_timing_noncanonical_collisions_and_pinned_registry():
    assert hx(BODIES.read_bytes())==BODY_SHA and pack(b'ab',b'c')!=pack(b'a',b'bc')
    assert wire(-3.)==b'\x02\xff\xff' and wire(.125)==b'\x01\x00\x7d'
    s=(100,-.5,.75,-.25);t,z,v,g=at(s,130);assert (t,z,v,g)==(130,-.15625,.625,-.25)
def test_disjoint_two_retired_writers_new_mass_and_coast_replay(tmp_path):
    bins=[os.environ.get(k) for k in ('I2_OBSERVER_BIN','I2_CUTOVER_BIN','I2_IMPULSE_BIN')]
    if not all(bins):pytest.skip('set three research binary directories')
    def limits():resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
    script="""from scripts.study_world_impulse import *
from scripts.study_world_observer import call
from scripts.study_world_cutover import run as oldrun
ob,co,b,p=map(Path,sys.argv[1:]);q=dict(z=1.413,v=.141,g=-.42,side=1,binding='disjoint-o03-authored-body')
f=p/'disjoint.sqlite';call(ob,'prepare',f,q)
con=tuple(q.values());oldrun(co,p,p/'initial',[(con,hx(f.read_bytes()),f.name)])
src=p/'initial/0-active.sqlite';old,raw=original(src,hx(src.read_bytes()),con);out=p/'test';out.mkdir()
ids=set();sessions=set()
with (out/'log').open('x') as log:
    pp=case(b,src,out,old,raw,con,4,1000,2,'primary',ids,sessions,log,True)
    neg=case(b,src,out,old,raw,con,4,1000,2,'missing',ids,sessions,log)
assert pp['replayed_clock_receipts']==2 and pp['rejected_clock_key_collisions']==2 and pp['retired_true_session_denied']
assert len(ids)==4 and pp['impulse_receipts']==1 and neg['impulse_receipts']==0 and src.read_bytes()==raw
print('OK')"""
    r=subprocess.run([sys.executable,'-B','-S','-c',script,*bins,str(tmp_path)],capture_output=True,preexec_fn=limits)
    assert r.returncode==0,r.stderr.decode();assert r.stdout==b'OK\n'

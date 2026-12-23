import os
from pathlib import Path
import resource
import subprocess
import sys
import pytest
from scripts.study_world_observer import checkpins, Q, VALID

def test_frozen_world_sources_and_query_counts():
    checkpins();assert len(Q)==17 and len(VALID)==4

def test_disjoint_projection_world_and_foreign_clone(tmp_path):
    name=os.environ.get('I2_OBSERVER_BIN')
    if not name:pytest.skip('set I2_OBSERVER_BIN')
    def lim():resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
    script="""from scripts.study_world_observer import *
import shutil
b=Path(sys.argv[1]);base=Path(sys.argv[2])
c=(1.43,.17,-.48,1);out=run(b,base/'new',[c],False)
assert out['requests']==68 and out['data_projected']==16 and out['outcomes']['DENY']==48
p=base/'one.sqlite';q=dict(binding='isolated-disjoint',z=1.21,v=.32,g=-.47,side=1)
init=call(b,'prepare',p,q);other=base/'other.sqlite';shutil.copyfile(p,other)
rq={**q,'previous_epoch':'','old':init['old']};err=call(b,'view',other,rq,2)
assert err=='O01: old trusted cursor changed' and p.read_bytes()==other.read_bytes()
print('OK')"""
    p=subprocess.run([sys.executable,'-B','-S','-c',script,name,str(tmp_path)],capture_output=True,preexec_fn=lim)
    assert p.returncode==0,p.stderr;assert p.stdout==b'OK\n'

import os
from pathlib import Path
import resource
import subprocess
import sys
import pytest
from scripts.study_world_cutover import H, n
from scripts.study_world_observer import checkpins

def test_hash_fields_have_boundaries_and_source_unchanged():
    checkpins();assert H(b'ab',b'c')!=H(b'a',b'bc') and len(n(6))==8
def test_fencing_real_opened_version_and_disjoint_durable_coast(tmp_path):
    ob=os.environ.get('I2_OBSERVER_BIN');co=os.environ.get('I2_CUTOVER_BIN')
    if not ob or not co:pytest.skip('set I2_OBSERVER_BIN and I2_CUTOVER_BIN')
    def limits():resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
    cmd="""from scripts.study_world_cutover import *
from scripts.study_world_observer import call
b=Path(sys.argv[1]);ob=Path(sys.argv[2]);p=Path(sys.argv[3]);q=dict(z=1.413,v=.141,g=-.42,side=1,binding='separate-v2-cutover-fixture')
f=p/'disjoint.sqlite';call(ob,'prepare',f,q)
r=run(b,p,p/'test', [((q['z'],q['v'],q['g'],1,q['binding']),hx(f.read_bytes()),f.name)])
assert r['actual_new_v2_coasts']==2 and r['actual_legacy_sql_fence_rejections']==7
print('OK')"""
    p=subprocess.run([sys.executable,'-B','-S','-c',cmd,co,ob,str(tmp_path)],capture_output=True,preexec_fn=limits)
    assert p.returncode==0,p.stderr;assert p.stdout==b'OK\n'

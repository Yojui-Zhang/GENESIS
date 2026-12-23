import os
import resource
import subprocess
import sys
import pytest
from scripts.study_world_experience import UNKNOWN, KEY, SC4, H

def test_unknown_and_new_world_root_are_not_an_unbound_scalar():
    assert len(UNKNOWN)==3 and H(SC4,KEY,b'old',UNKNOWN)!=H(SC4,KEY,b'new',UNKNOWN)
def test_new_owned_disjoint_root_cold_query_and_corrupt_control(tmp_path):
    bins=[os.environ.get(k) for k in ('I2_OBSERVER_BIN','I2_CUTOVER_BIN','I2_EXPERIENCE_BIN')]
    if not all(bins):pytest.skip('set all three native binary directories')
    def limits():resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
    script="""from scripts.study_world_experience import *
from scripts.study_world_observer import call
from scripts.study_world_cutover import run as oldrun
import sqlite3
o,c,b,p=map(Path,sys.argv[1:]);f=p/'different.sqlite'
q=dict(z=1.334,v=.139,g=-.460,side=1,binding='disjoint-cold-private-O04');con=tuple(q.values())
call(o,'prepare',f,q);oldrun(c,p,p/'initial',[(con,hx(f.read_bytes()),f.name)])
source=p/'initial/0-active.sqlite';old,orig=original(source,hx(source.read_bytes()),con);d=p/'work';d.mkdir();ids=set();ss=set()
with (d/'log').open('x') as log:
    r,cfg,db=one(b,source,d,old,orig,con,9,1000,'live',False,ids,ss,log,True)
    fcfg=one(b,source,d,old,orig,con,9,2000,'discard',True,ids,ss,log,False)[0]
assert r['equal_info_decision']==r['choice'] and fcfg['concurrent_RO']==[10,0,0]
bad=p/'altered.sqlite';shutil.copyfile(db,bad)
with sqlite3.connect(bad) as cx:cx.execute("UPDATE o4_B SET private_bytes=X'FFFF'")
original_bytes=bad.read_bytes();reject=native(b,'corrupt',bad,cfg)
assert reject['denied_corrupt'] and reject['actor_pid']==0 and bad.read_bytes()==original_bytes and hx(db.read_bytes())==r['DB_sha']
print('OK')"""
    r=subprocess.run([sys.executable,'-B','-S','-c',script,*bins,str(tmp_path)],capture_output=True,preexec_fn=limits)
    assert r.returncode==0,r.stderr.decode();assert r.stdout==b'OK\n'

from contextlib import closing
from pathlib import Path
import os
import resource
import struct
import subprocess
import sys
import pytest
from scripts.study_intervention_choice import best, otp, wire

def test_lossless_relative_page_and_tie_break():
    for parent,leaf in ((b'parent',b'longer-than-parent'),(b'longer parent',b'db'),(b'',b'only')):
        q=otp(leaf,parent,len(leaf));assert otp(q,parent,len(leaf))==leaf
    assert best([3,3,3,3,3],5,(0,4))==0
    assert best([3,3,3,3,3],5,range(5))==2

def test_goal_changes_selection_not_expected_physical_effect():
    name=os.environ.get('I1_CHOICE_BIN')
    if not name:pytest.skip('set I1_CHOICE_BIN')
    b=Path(name)/'actor';motor=[-24,24,24,-24,0];rr=[1777,1774,1779,1780,1779,1777]
    hist=b''.join(wire(2*k,rr[k])+struct.pack('>h',u) for k,u in enumerate(motor))
    pkt=lambda g: b'D'+bytes([0])+struct.pack('>h4d',g,1.,.1,-.07,-.127)+hist+wire(10,rr[-1])
    r=subprocess.run([str(b)],input=pkt(1741)+pkt(1808),capture_output=True,check=True)
    assert len(r.stdout)==88 and r.stdout[:40]==r.stdout[44:84] and r.stdout[40:44]!=r.stdout[84:88]
    bad=bytearray(pkt(1741));bad[-13]=8
    assert subprocess.run([str(b)],input=bad,capture_output=True).returncode!=0

def test_disjoint_real_policy_and_counterfactual_sql_siblings(tmp_path):
    name=os.environ.get('I1_CHOICE_BIN')
    if not name:pytest.skip('set I1_CHOICE_BIN')
    def lim():resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
    cmd="""from scripts.study_intervention_choice import *
out=Path(sys.argv[1]);b=Path(sys.argv[2])
w={'nl':[.8,.11,-.08,.025],'rls':[.9,.09,-.16,-.06],'law':[-.84,-.15,0.,0.]}
with (out/'index').open('x') as h:
 r,frames=episode(b,out,0,2037,1.31,-1,-36,w,[(1577,1),(1611,2)],h,[0,0],set(),sha((b/'actor').read_bytes()))
assert len(r['true_leaves'])==5 and all(len(a['decisions'])==2 for a in r['arms'].values()) and len(frames)==6
print('OK')"""
    p=subprocess.run([sys.executable,'-B','-S','-c',cmd,str(tmp_path),name],capture_output=True,preexec_fn=lim)
    assert p.returncode==0,p.stderr;assert p.stdout==b'OK\n'

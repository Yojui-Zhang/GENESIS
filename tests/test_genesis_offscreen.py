import os
from pathlib import Path
import resource
import struct
import subprocess
import sys
import pytest
from scripts.study_genesis_gain import call,newconf
from scripts.study_genesis_offscreen import snap, history_states, optimum

def test_legal_interval_unknown_amplitude_and_grid_boundary():
    # A disjoint, nonregistered intervention: t8,+120mN → t12 105mm, v=60mm/s.
    public=[(12,1365,0),(14,1305,0)]
    v=history_states(5,1470,1500,60,public)
    assert v and min(q for _,q in v)<=60<=max(q for _,q in v)
    assert optimum([(-165.,60.)],False)==-540
    assert optimum([(0.,0.)],False)==0

def test_nominal_family_alias_does_not_justify_free_revelation():
    # Disjoint g and rail starting reading, same first observation can have different velocity.
    s=history_states(3,1600,1700,200,[(12,1510,0)])
    assert sorted(q for _,q in s)==[40,120]
    ss=history_states(3,1600,1700,200,[(12,1510,0),(14,1470,0)])
    assert [q for _,q in ss]==[40]

def test_phase_binding_default_unauthorized_and_no_late_teaching(tmp_path):
    z=os.environ.get('I2_OFFSCREEN_BIN')
    if not z:pytest.skip('set I2_OFFSCREEN_BIN')
    b=Path(z);d=tmp_path/'p';c=newconf(1.,1,0,());ids=set()
    teacher=call(b,d,dict(phase='teach',config=c,goal_mm=1450),ids);old=snap(d)
    req=dict(config=c,phase='prepare',parent_chain=teacher['head'])
    assert 'BAD_OP' in call(b,d,dict(req,goal_mm=1511),ids,2)
    assert 'BAD_PHASE_PARENT' in call(b,d,dict(req,parent_chain='incorrect'),ids,2)
    assert old==snap(d)
    pre=call(b,d,req,ids); before=snap(d)
    assert 'BAD_PHASE_PARENT' in call(b,d,dict(phase='resume',config=c,method=0,parent_chain=pre['head']),ids,2)
    assert before==snap(d)

def test_disjoint_world_and_negative_originals(tmp_path):
    z=os.environ.get('I2_OFFSCREEN_BIN')
    if not z:pytest.skip('set I2_OFFSCREEN_BIN')
    def limits():resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
    script="from scripts.study_genesis_offscreen import *; q=run(Path(sys.argv[1]),Path(sys.argv[2]),[1450],[(8,-120)],False);print(len(q['results']),q['offscreen_actor_invocations'])"
    p=subprocess.run([sys.executable,'-B','-S','-c',script,str(tmp_path/'try'),z],capture_output=True,preexec_fn=limits)
    assert p.returncode==0,p.stderr
    assert p.stdout==b'5 0\n'

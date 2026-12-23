import os,subprocess
from pathlib import Path
import pytest
from scripts.study_branching_mount_world import canon,exact_ticket,expected_tip
def test_historical_tip_not_latest():
    known={1:dict(branch=1),2:dict(branch=8),4:dict(branch=8),5:dict(branch=13),6:dict(branch=13)}
    assert expected_tip(8,6,known)==4 and expected_tip(13,4,known)==0 and expected_tip(8,3,known)==2
def test_ticket_changes_with_global_gen_even_same_parent():
    _,a,_=exact_ticket(b'ep',b'r',b'q',3,15,9,761)
    _,b,_=exact_ticket(b'ep',b'r',b'q',3,16,9,761)
    assert a!=b and canon(b'ab',b'c')!=canon(b'a',b'bc')
def test_real_receiver_never_accepts_zero_cue():
    folder=os.environ.get('I2_BRANCH_BIN')
    if not folder:pytest.skip('set I2_BRANCH_BIN')
    p=str(Path(folder)/'actor')
    assert subprocess.run([p,'cue'],input=b'\0',capture_output=True).returncode==3
    r=subprocess.run([p,'observe'],input=bytes.fromhex('010453'),capture_output=True);assert r.returncode==0 and r.stdout.hex()=='010453'

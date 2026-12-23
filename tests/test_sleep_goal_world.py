import os,struct,subprocess
from pathlib import Path
import pytest
from scripts.study_sleep_goal_world import canon,local,choice,intwire,three
def test_disjoint_simple_protocol():
    assert local(2.7)==pytest.approx(1.535) and choice(None,531)==0 and intwire(-200)=='01'
    assert canon(b'ab',b'c')==b'\0\0\0\2ab\0\0\0\1c'
def test_actual_actor_teach_and_two_stage_self_brake_unrelated():
    folder=os.environ.get('I2_SLEEP_BIN')
    if not folder:pytest.skip('set I2_SLEEP_BIN')
    p=Path(folder)/'actor'
    t=subprocess.run([str(p),'teach'],input=struct.pack('>H',391),capture_output=True);assert t.returncode==0 and t.stdout==b'\x01\x87'
    a=subprocess.Popen([str(p),'wake'],stdin=subprocess.PIPE,stdout=subprocess.PIPE);a.stdin.write(b'\x01\xf4'+three(.7));a.stdin.flush();assert a.stdout.read(1)==b'\1'
    a.stdin.write(b'R');a.stdin.flush();assert a.stdout.read(1)==b'\2'
    a.stdin.write(three(.519));a.stdin.flush();assert a.stdout.read(2)==struct.pack('>h',19)
    a.stdin.write(three(.515));a.stdin.flush();assert a.stdout.read(2)==struct.pack('>h',15);a.stdin.close();assert a.wait()==0
def test_mask_not_fake_signed_result():
    folder=os.environ.get('I2_SLEEP_BIN')
    if not folder:pytest.skip('set I2_SLEEP_BIN')
    p=Path(folder)/'actor';p=subprocess.run([str(p),'wake'],input=b'\xff\xff'+three(.768)+b'R'+three(.741)+three(.742),capture_output=True)
    assert p.returncode==0 and p.stdout==bytes.fromhex('00007fff7fff')

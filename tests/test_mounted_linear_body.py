import os,subprocess,sys
from pathlib import Path
import pytest
from scripts.study_mounted_linear_body import choice,independent_range,nearest_mm

def test_unrelated_policy_and_missing_input():
    assert choice(None,430)==0 and choice(480,521)==0 and choice(550,800)==200 and choice(890,620)==-200
def test_source_frame_not_a_signed_global_sensor():
    assert abs(independent_range(.4,96)-.765)<1e-12
    assert abs(independent_range(2.4,97)-1.565)<1e-12 and nearest_mm(.1235)==124
def test_native_policy_blocks_on_result_and_initial_only():
    b=os.environ.get('I2_MOUNTED_BIN')
    if not b:pytest.skip('set I2_MOUNTED_BIN')
    p=subprocess.Popen([str(Path(b)/'actor')],stdin=subprocess.PIPE,stdout=subprocess.PIPE);p.stdin.write(bytes.fromhex('028a01028e'));p.stdin.flush()
    assert p.stdout.read(1)==b'\0';p.stdin.write(bytes.fromhex('010287'));p.stdin.close();assert p.stdout.read()==b'\xff\xfd' and p.wait()==0
    a=subprocess.run([str(Path(b)/'actor')],input=bytes.fromhex('01f402ffff'),capture_output=True);assert a.stdout==b'\0' and a.returncode==72


def test_nonexistent_disjoint_material_never_creates_native_root(tmp_path):
    b=os.environ.get('I2_MOUNTED_BIN')
    if not b:pytest.skip('set I2_MOUNTED_BIN')
    import json
    db=tmp_path/'never-created.sqlite'
    q=json.dumps(dict(method='S',mount=97,goal=672,instance='disjoint-incorrect-part',stage='deny-foreign')).encode()
    r=subprocess.run([str(Path(b)/'world'),str(db),str(tmp_path),str(tmp_path/'foreign_material'),str(tmp_path/'absent_geometry'),str(Path(b)/'actor')],input=q,capture_output=True)
    assert r.returncode==0 and json.loads(r.stdout)['denied_pre_root'] and not db.exists()

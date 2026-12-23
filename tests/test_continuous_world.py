import os,subprocess,json,shutil,sqlite3,struct
from pathlib import Path
import pytest
from scripts.study_continuous_world import cmd,read_db,audit_composite,audit_wires
from scripts.world_individual_cli import invoke,MAT,GEO,ROOT
from scripts.study_world_observer import hx
ASSETS=Path('/home/6T_HDD/GENESIS_Model')
def bin():
    x=os.environ.get('I2_V01_BIN')
    if not x:pytest.skip('set I2_V01_BIN')
    return Path(x)
def test_disjoint_actual_typed_batch_and_old_trigger_preflight(tmp_path):
    p=tmp_path/'different-goal.sqlite';b=bin();base=dict(instance='V01-unit-different-clock',material='uniform-800')
    def call(create,ops):
        r=subprocess.run([str(b/'world-unit'),str(p),str(ASSETS),str(MAT),str(GEO),str(ROOT/'docs/I2_V01_MATERIALS.json'),str(b/'actor')],
                         input=json.dumps(dict(base,create=create,ops=ops)).encode(),capture_output=True,timeout=20)
        assert r.returncode==0,r.stderr.decode()
        return json.loads(r.stdout)
    warm=call(True,[cmd('boot'),cmd('clock','c3',tick=3),cmd('clock','c4',tick=4),cmd('wrong-source','invalid-r0'),cmd('sense','r0'),cmd('propose','probe'),cmd('follow-deadline','dwell'),cmd('propose','brake'),
        cmd('clock','post-probe',tick=80),cmd('sense','peak'),cmd('propose','restore'),cmd('follow-deadline','restore-wait'),
        cmd('propose','restore-brake'),cmd('clock','post-rest',tick=156),cmd('sense','rest'),cmd('teach','different-teach',goal=875),cmd('stop')])
    assert all(y['success']==(y['op']!='wrong-source') for y in warm['ops']),[(y['op'],y.get('rejected')) for y in warm['ops'] if not y['success']]
    token=next(y['request_token'] for y in warm['ops'] if y['key']=='different-teach')
    # A disjoint engineering copy of this OTHER goal/clock, never a formal life-line; no new calibration.
    withdrawal_copy=tmp_path/'unit-withdrawal-copy.sqlite';shutil.copyfile(p,withdrawal_copy)
    def other(ops):
        r=invoke(b,ASSETS,withdrawal_copy,dict(base,create=False,ops=ops));assert r.returncode==0,r.stderr.decode();return json.loads(r.stdout)
    z=other([cmd('boot'),cmd('prepare','unit-dry'),cmd('revoke','unit-withdraw'),cmd('submit-prepared','unit-stale'),cmd('stop')])
    assert [x['success'] for x in z['ops']]==[True,True,True,False,True]
    assert z['ops'][3]['before']==z['ops'][3]['after'] and z['ops'][2]['before']['W']==z['ops'][2]['after']['W']
    unknown=other([cmd('clock','rev-sleep1',tick=161),cmd('clock','rev-sleep2',tick=162),cmd('boot'),cmd('sense','rev-fresh'),
                   cmd('propose','unit-abstain'),cmd('clock','rev-end',tick=199),cmd('clock','rev-delivery',tick=200),cmd('sense','rev-terminal'),cmd('stop')])
    assert all(x['success'] for x in unknown['ops'])
    abstain=next(x for x in unknown['ops'] if x['key']=='unit-abstain')
    assert abstain['proposal_kind']==0 and abstain['before']['W']==abstain['after']['W'] and abstain['after']['B']==abstain['before']['B']+1
    zz=read_db(withdrawal_copy,base['instance'],800)
    assert audit_composite(zz,875)['decision'][0]['kind']==0 and audit_wires([warm,z,unknown],zz)['stale_candidates']==1
    cold=call(False,[cmd('replay-exact','old-teach',token=token),cmd('clock','sleep1',tick=161),cmd('clock','sleep2',tick=162),cmd('boot'),cmd('sense','fresh-unit'),cmd('forge-zero','bad-zero'),
                    cmd('fault-propose','different-choose'),cmd('follow-deadline','different-wait'),cmd('propose','different-brake'),cmd('clock','different-end',tick=200),cmd('sense','terminal-unit'),cmd('stop')])
    assert all(y['success']==(y['op']!='forge-zero') for y in cold['ops']),[(y['op'],y.get('rejected')) for y in cold['ops'] if not y['success']]
    select=next(x for x in cold['ops'] if x['key']=='different-choose');assert select['proposal_dwell']==37 and select['rollback_preserved'] and cold['final']['tick']==200
    assert warm['writer_pid']!=cold['writer_pid'] and warm['final']==cold['initial']
    a=read_db(p,base['instance'],800);assert audit_composite(a,875)['decision'][0]['selected_dwell']==37
    assert audit_wires([warm,cold],a)==dict(actor_proposals=7,legal_reads=5,acknowledgments=13,teacher_deliveries=1,stale_candidates=0)
    # Missing trigger on a disjoint test copy fails closed before a mutable opener.
    broken=tmp_path/'missing-fence.sqlite';shutil.copyfile(p,broken)
    with sqlite3.connect(broken) as d:d.execute('DROP TRIGGER v01_immutable_d')
    old=broken.read_bytes();r=invoke(b,ASSETS,broken,dict(base,create=False,ops=[]))
    assert r.returncode==2 and broken.read_bytes()==old
def test_genuine_old_default_read_and_mutual_rejection(tmp_path):
    b=bin();old=ROOT/'runs/private-world-receipts/o09/main-custody/only-world.sqlite'
    src=old.read_bytes();p=tmp_path/'old-closed-bitcopy.sqlite';p.write_bytes(src)
    r=subprocess.run([str(b/'legacy-world'),str(p),str(ASSETS),str(MAT),str(GEO),str(b/'actor')],input=b'{"command":"inspect"}',capture_output=True,timeout=15)
    assert r.returncode==0,r.stderr.decode()
    j=json.loads(r.stdout);assert j['generation']==10 and j['heads']==[2,9,10] and 'actor_pid' not in j
    assert p.read_bytes()==src and old.read_bytes()==src
    r=invoke(b,ASSETS,p,dict(instance='V01-unit-reject-old',material='uniform-400',create=False,ops=[]))
    assert r.returncode==2 and p.read_bytes()==src
def test_private_actor_has_no_world_arguments():
    b=bin();r=subprocess.run([str(b/'actor'),'fake-density-tag'],input=b'B'+bytes(40),capture_output=True);assert r.returncode!=0

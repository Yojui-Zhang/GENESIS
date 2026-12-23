"""Disjoint V02 contract only; never invokes scripts.study_commitment_world.run."""
import os,shutil,subprocess,json
from fractions import Fraction as F
from pathlib import Path
import pytest
from scripts.study_commitment_world import (cmd,read_db,audit_composite,audit_wires,expected_proposal,planner,
                                               canonical_teacher,support,corners,goal,get,mark,options,initial2,put)
from scripts.world_individual_cli import ROOT,VMAT,MAT,GEO,invoke
ASSETS=Path('/home/6T_HDD/GENESIS_Model')
def binpath():
    x=os.environ.get("I2_V02_BIN")
    if not x:pytest.skip("set I2_V02_BIN")
    return Path(x)

def test_v02_legal_sametick_then_new_obligation_scope(tmp_path):
    binary=binpath();p=tmp_path/'unit-different-targets.sqlite';base=dict(instance='V02-unit-different-clock',material='uniform-800',profile='V02')
    def call(path,create,ops,unit=False):
        q=dict(base,create=create,ops=ops)
        if unit:
            r=subprocess.run([str(binary/'world-unit'),str(path),str(ASSETS),str(MAT),str(GEO),str(VMAT),str(binary/'actor')],
                   input=json.dumps(q).encode(),capture_output=True,timeout=20)
        else:r=invoke(binary,ASSETS,path,q)
        tag=len(list(tmp_path.glob("wire-*.json")))
        (tmp_path/f"wire-{tag:02}.json").write_bytes(r.stdout)
        (tmp_path/f"wire-{tag:02}.stderr").write_bytes(r.stderr)
        assert r.returncode==0,r.stderr.decode();return json.loads(r.stdout)
    warm=call(p,True,[cmd('boot'),cmd('clock','c3',tick=3),cmd('clock','c4',tick=4),cmd('sense','r0'),
        cmd('propose','probe'),cmd('follow-deadline','dwell'),cmd('propose','brake'),cmd('clock','peak-t',tick=80),cmd('sense','peak'),
        cmd('propose','restore'),cmd('follow-deadline','restore-wait'),cmd('propose','restore-brake'),cmd('clock','rest-t',tick=156),cmd('sense','rest'),cmd('stop')])
    assert all(o['success'] for o in warm['ops'])
    clone=tmp_path/'unit-authorized-withdrawal-copy.sqlite';shutil.copyfile(p,clone)
    already=tmp_path/'unit-already-stopped-copy.sqlite';shutil.copyfile(p,already)
    a=[dict(id=8,goal=875,deadline=220,value=2),dict(id=17,goal=850,deadline=270,value=5)]
    # Teach and then use same-tick previously legally delivered RETURN; no post-teaching
    # R here. This is a disjoint goal/clock not any scheduled formal root.
    normal=call(p,False,[cmd('boot'),cmd('teach-commitments','teach-new',goals=a,quota=800),
                        cmd('forge-zero','unit-zero'),cmd('fault-serve-next','direct-same-tick'),
                        cmd('finish-service','finish',tick=290),cmd('stop')],unit=True)
    assert all(x['success']==(x['op']!='forge-zero') for x in normal['ops']),[(x['op'],x.get('rejected')) for x in normal['ops'] if not x['success']]
    taught=next(x for x in normal['ops'] if x['key']=='teach-new')
    raw=bytes.fromhex(taught['after']['private']);assert raw[45]==raw[42]==0
    assert planner(raw,156)[4]!=0
    start=next(x for x in normal['ops'] if x['key']=='direct-same-tick');assert start['proposal_kind']==1 and start['rollback_preserved']
    assert start['before']['tick']==156
    # Same legitimate semantic values, different ID and input order. New external
    # teacher actually echoes its different ID/list tuple; actor observes only canonical semantics.
    z=[dict(a[1],id=61),dict(a[0],id=42)]
    stale=call(clone,False,[cmd('boot'),cmd('teach-commitments','reordered-goals',goals=z,quota=800),cmd('prepare','old'),cmd('revoke','withdraw'),
                            cmd('submit-prepared','stale'),cmd('stop')])
    assert [x['success'] for x in stale['ops']]==[True,True,True,True,False,True]
    other=next(x for x in stale['ops'] if x['key']=='reordered-goals')
    assert other['after']['private']==taught['after']['private']
    # Teacher ID/list wire differs, true actor T frame/candidate/ACK are identical.
    def frame(r,op):
        return [(w['in'],w['out']) for w in r['wires'] if bytes.fromhex(w['in'])[:1]==op]
    assert frame(normal,b'T')==frame(stale,b'T') and len(frame(normal,b'T'))==1
    expected=expected_proposal(raw,156)
    assert frame(stale,b'P')[0]==( (b'P'+(156).to_bytes(2,'big')).hex(),
        (bytes((expected[0][0],))+expected[0][1].to_bytes(2,'big',signed=True)+expected[0][2].to_bytes(2,'big')+expected[1]).hex())
    assert frame(stale,b'P')[0] in frame(normal,b'P')
    assert stale['ops'][3]['before']['W']==stale['ops'][3]['after']['W'] and stale['ops'][4]['before']==stale['ops'][4]['after'] and 'stale' in stale['ops'][4]['rejected']
    executed=[warm,normal]
    if next(x for x in normal['ops'] if x['key']=='finish')['more']:
        final=call(p,False,[cmd('boot'),cmd('serve-next','second-cold'),cmd('finish-service','done',tick=290),cmd('stop')]);assert all(x['success'] for x in final['ops']);executed.append(final)
    old=taught['request_token']
    conflict=call(p,False,[cmd('replay-exact','historical-unit',token=old),
                            cmd('conflict-commitments','another-lawful-goal',token=old,goals=[dict(a[0],value=3),a[1]],quota=800)])
    assert [x['success'] for x in conflict['ops']]==[True,False] and not conflict['wires']
    assert conflict['ops'][0]['historical'] and conflict['ops'][1]['rejected']=='duplicate changed private material'
    assert all(x['before']==x['after'] for x in conflict['ops'])
    executed.append(conflict)
    # Both new semantic goals are already in the old RETURN band. Do not
    # allow the stale pre-teaching sample to earn credit or spend one J.
    overlaps=[dict(id=50,goal=834,deadline=220,value=2),dict(id=51,goal=836,deadline=270,value=3)]
    zz=call(already,False,[cmd('boot'),cmd('teach-commitments','teach-overlap',goals=overlaps,quota=400),
            cmd('propose','pre-R-direct'),cmd('serve-next','pre-R-macro'),
            cmd('clock','new-stationary-tick',tick=157),cmd('sense','new-legitimate-sample'),
            cmd('serve-next','close-no-J'),cmd('finish-service','done-overlap',tick=290),cmd('stop')])
    for op in zz['ops']:
        neg=op['key'] in ('pre-R-direct','pre-R-macro');assert op['success']!=neg
        if neg:assert op['before']==op['after'] and op['rejected']=='fresh post-teaching R required for already-at-goal commitment'
    zref=audit_composite(read_db(already,base['instance'],800,2));zw=audit_wires([warm,zz],zref)
    assert len(zref['credits'])==2 and all(x['tick']==157 for x in zref['credits'])
    assert get(bytes.fromhex(zref['final_B']),48)==0 and zw['P']==5 # 4 warm + 1 B-only closure
    q=read_db(p,base['instance'],800,2);x=audit_composite(q)
    assert len(x['credits'])>=1 and bytes.fromhex(x['final_B'])[41]==4
    assert audit_wires(executed,x)['teachers']==1
    assert audit_wires([warm,stale],audit_composite(read_db(clone,base['instance'],800,2)))['stale']==1
    assert len(corners(support(bytes.fromhex(x['final_B']))))>0
    # Reject a malformed teacher whose IDs repeat, with no new world state.
    # Existing state is closed too, but canonical ID parsing must reject before actor.
    bad=call(p,False,[cmd('boot'),cmd('teach-commitments','invalid-ids',goals=[a[0],dict(a[1],id=8)],quota=400),cmd('stop')])
    assert not bad['ops'][1]['success'] and bad['ops'][1]['before']==bad['ops'][1]['after']
    # Genuine V02 DB cannot be opened using V01 profile even with exact instance.
    before=p.read_bytes();r=invoke(binary,ASSETS,p,dict(base,profile='V01',create=False,ops=[]))
    assert r.returncode!=0 and p.read_bytes()==before

def test_frozen_old_v01_read_only_and_cross_profile(tmp_path):
    binary=binpath();src=ROOT/'runs/private-world-receipts/v01/main-custody/V01-world-00.sqlite'
    raw=src.read_bytes();p=tmp_path/'old-v01-copy.sqlite';p.write_bytes(raw)
    base=dict(instance='V01-world-00',material='uniform-400',create=False,ops=[cmd('inspect')])
    r=invoke(binary,ASSETS,p,base);assert r.returncode==0,r.stderr.decode()
    out=json.loads(r.stdout);assert out['initial']==out['final'] and not out['wires'] and out['ops'][0]['success']
    assert p.read_bytes()==raw and src.read_bytes()==raw
    r=invoke(binary,ASSETS,p,dict(base,profile='V02'));assert r.returncode!=0 and p.read_bytes()==raw

def test_rejected_clock_crossing_pending(tmp_path):
    binary=binpath();p=tmp_path/'unit-warm-deadline.sqlite'
    q=dict(instance='V02-unit-clock-contract',material='uniform-400',profile='V02',create=True,
          ops=[cmd('boot'),cmd('clock','first',tick=7),cmd('clock','read-time',tick=8),cmd('sense','initial'),
               cmd('propose','warm-start'),cmd('clock','too-late',tick=84),cmd('follow-deadline','due'),cmd('propose','brake'),cmd('stop')])
    r=invoke(binary,ASSETS,p,q);assert r.returncode==0,r.stderr.decode();ops=json.loads(r.stdout)['ops']
    x=next(o for o in ops if o['key']=='too-late')
    assert not x['success'] and x['before']==x['after'] and 'horizon' in x['rejected']

def test_v02_three_stopped_service_samples_after_real_cold(tmp_path):
    # Different low body, teacher numbers and clock than all six scheduled roots;
    # this contract specifically exercises all three storage slots (cold + two legs).
    binary=binpath();p=tmp_path/'third-sample-unit.sqlite'
    base=dict(profile='V02',instance='V02-unit-three-samples',material='uniform-400')
    logs=[]
    def call(create,ops):
        r=invoke(binary,ASSETS,p,dict(base,create=create,ops=ops))
        tag=len(logs);(tmp_path/f"batch-{tag}.json").write_bytes(r.stdout);(tmp_path/f"batch-{tag}.stderr").write_bytes(r.stderr)
        assert r.returncode==0,r.stderr.decode();q=json.loads(r.stdout)
        for x in q['ops']:
            neg=x['key'] in ('unit-finish-too-early','unit-serve-at-brake','unit-fault-serve-at-brake','unit-finish-at-brake')
            assert x['success']!=neg,(x['op'],x.get('rejected'))
            if neg:assert x['before']==x['after']
        logs.append(q);return q
    goals=[dict(id=20,goal=875,deadline=220,value=3),dict(id=21,goal=790,deadline=270,value=5)]
    call(True,[cmd('boot'),cmd('clock','c4',tick=4),cmd('clock','c5',tick=5),cmd('sense','initial-sample'),
        cmd('propose','probe'),cmd('follow-deadline','dwell'),cmd('propose','brake'),cmd('clock','peak-lag',tick=81),cmd('sense','peak'),
        cmd('propose','return'),cmd('follow-deadline','return-wait'),cmd('propose','return-brake'),cmd('clock','rest-lag',tick=157),cmd('sense','rest'),
        cmd('teach-commitments','teach',goals=goals,quota=800),cmd('stop')])
    first=call(False,[cmd('clock','offline1',tick=163),cmd('clock','offline2',tick=164),cmd('boot'),cmd('sense','fresh'),
                        cmd('finish-service','unit-finish-too-early',tick=290),cmd('propose','leg1'),cmd('follow-deadline','dwell1'),
                        cmd('serve-next','unit-serve-at-brake'),cmd('fault-serve-next','unit-fault-serve-at-brake'),cmd('finish-service','unit-finish-at-brake',tick=290),
                        cmd('propose','true-brake'),cmd('clock-lag','lag1'),cmd('sense','receipt1'),cmd('finish-service','one',tick=290),cmd('stop')])
    assert next(x for x in first['ops'] if x['key']=='one')['more']
    last=call(False,[cmd('boot'),cmd('serve-next','leg2'),cmd('finish-service','two',tick=290),cmd('stop')])
    assert not next(x for x in last['ops'] if x['key']=='two')['more']
    a=read_db(p,base['instance'],400,2);x=audit_composite(a);w=audit_wires(logs,x)
    B=bytes.fromhex(x['final_B'])
    assert B[45]==3 and len(x['credits'])==2 and w['R']==6
    assert get(B,76)<get(B,82)<get(B,88)

def test_exact_half_closed_neighbours(tmp_path):
    # Pure algebra, not any real or scheduled world. Joint support at precisely
    # 801.5 mm has both conservative closed cells 801 and 802.
    s=bytearray(initial2());put(s,60,803);put(s,62,90);put(s,64,1)
    put(s,66,1200);put(s,68,90);put(s,70,1)
    op=next(x for x in options(s,[(F(1601,2),F(3,10))],0,1,0,1) if x[:2]==(1,1))
    assert op[4:]==(801,802)
    snippet=r"""
#include "commitment_individual.hpp"
#include <cassert>
int main(){
    using namespace commitment;
    assert(lowerBucket({1603,2})==801 && upperBucket({1603,2})==802);
    assert(lowerBucket({8014,10})==801 && upperBucket({8014,10})==801);
    assert(lowerBucket({8016,10})==802 && upperBucket({8016,10})==802);
    auto s=initial();set(s,60,803);set(s,62,90);set(s,64,1);set(s,66,1200);set(s,68,90);set(s,70,1);
    for(auto o:options(s,{{8005,3,10}},0,1,0,1)) if(o.dir==1&&o.d==1){assert(o.lo==801&&o.hi==802);return 0;}
    return 2;
}
"""
    b=tmp_path/"half-test"
    result=subprocess.run(["g++","-std=c++17","-O2","-Wall","-Wextra","-Werror","-I"+str(ROOT/"native/world"),"-x","c++","-","-o",str(b)],input=snippet.encode(),capture_output=True,timeout=15)
    assert result.returncode==0,result.stderr.decode()
    assert subprocess.run([str(b)],timeout=2).returncode==0

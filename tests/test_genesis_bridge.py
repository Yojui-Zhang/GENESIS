from pathlib import Path
import sqlite3
import struct
import subprocess

import pytest
from scripts.study_genesis_bridge import (call,clone,config,decode,intent,pa,snapshot)


@pytest.fixture(scope='module')
def bins(tmp_path_factory):
    d=tmp_path_factory.mktemp('I2')/'bin'
    subprocess.run(['bash','scripts/build_first_mind_bridge.sh',str(d)],check=True,
                   cwd=Path(__file__).resolve().parents[1])
    return d/'world',d/'actor'


def test_actor_forbids_wrong_shape_early_sample_or_foreign_fds(bins):
    _,a=bins
    correct=struct.pack('>iiii',0,1,1000,0)+bytes([0,0,255,255])
    assert subprocess.run([str(a)],input=correct,capture_output=True,check=True).stdout[:4]==struct.pack('>i',-2000)
    for frame in (correct[:-1],correct+b'X',struct.pack('>iiii',0,1,-2,0)+correct[16:],
                  struct.pack('>iiii',2,3,1000,0)+bytes((0,0,255,255))):
        assert subprocess.run([str(a)],input=frame,capture_output=True).returncode!=0
    with open(__file__,'rb') as f:
        assert subprocess.run([str(a)],input=correct,pass_fds=(f.fileno(),),capture_output=True).returncode!=0


def test_official_ports_with_separate_nonconfirmation_geometry(bins,tmp_path):
    w,a=bins;c=config(0,2.2);log=tmp_path/'log';db=tmp_path/'p.sqlite'
    acquired=call(w,a,db,{'phase':'acquire','config':c},log)
    assert len(acquired['rows'])==5
    assert [decode(x)[0][2] for x in acquired['actor_calls']]==[2200,1950]
    original=snapshot(db);tip=acquired['observed_head']['event_sha256']
    ending=tmp_path/'b.sqlite';clone(db,ending)
    res=call(w,a,ending,intent(c,tip,(0,255)),log)
    assert pa(res)==('OK',None) and res['pid']!=acquired['pid']
    obs,old,notice,cap,status,force=decode(res['actor_calls'][0])
    assert obs==(4,5,-1,0) and notice==(0,255) and status==(1,0) and force==2000
    assert snapshot(db)==original
    end=snapshot(ending)
    assert end[0][:-1]==original[0] and end[1][:-1]==original[1]


def test_mismatched_payload_and_private_binding_fail_without_new_effect(bins,tmp_path):
    w,a=bins;c=config(.2,2.05);d=tmp_path/'world';log=tmp_path/'log'
    pre=call(w,a,d,{'phase':'acquire','config':c},log);tip=pre['observed_head']['event_sha256']
    req=intent(c,tip,(0,255))
    out=call(w,a,d,req,log);base=snapshot(d)
    assert pa(out)==('OK',None)
    other=call(w,a,d,{**req,'first':2},log)
    assert pa(other)==('REJECT','DUPLICATE_CONFLICT') and not other['actor_calls'] and snapshot(d)==base
    with sqlite3.connect(d) as corrupt:corrupt.execute('UPDATE i2_private SET owner=? WHERE revision=7',(b'Wrong',))
    before=snapshot(d)
    msg=call(w,a,d,{'phase':'audit','config':c},log,expect=3)
    assert 'invalid bound private checkpoint' in msg and snapshot(d)==before


def test_failure_after_both_tentative_writes_is_not_a_committed_action(bins,tmp_path):
    w,a=bins;c=config(-.2,1.82);d=tmp_path/'world';log=tmp_path/'log'
    pre=call(w,a,d,{'phase':'acquire','config':c},log)
    req=intent(c,pre['observed_head']['event_sha256'],(2,2));before=snapshot(d)
    bad=call(w,a,d,{**req,'fault':True},log)
    assert pa(bad)==('REJECT','I2_FAULT_AFTER_BOTH_INSERTS') and len(bad['actor_calls'])==1
    assert bad['fault_witness']==dict(tentative_world=7,tentative_private=7,committed_world=6,committed_private=6)
    assert snapshot(d)==before
    fixed=call(w,a,d,req,log)
    assert pa(fixed)==('OK',None) and fixed['pid']!=bad['pid'] and len(snapshot(d)[0])==7

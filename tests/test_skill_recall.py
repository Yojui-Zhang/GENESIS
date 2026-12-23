from pathlib import Path
import os
import resource
import struct
import subprocess
import sys
import pytest
from scripts.study_skill_recall import source, contact, order, schedules, specs
from math import exp

def test_sealed_expert_forecasts_determine_routing_not_refitted_current_label():
    z=os.environ.get('I1_RECALL_BIN')
    if not z:pytest.skip('set I1_RECALL_BIN')
    cap=bytearray(352);struct.pack_into('>dddddd',cap,256,1000.,1080.,1040.,.5,0.,0.)
    struct.pack_into('>h',cap,304,1001);cap[312]=1;cap[313]=1
    args=lambda mm:bytes((0,1))+struct.pack('>h',20)+cap+struct.pack('>iiii',2,3,mm,0)
    a=subprocess.run([str(Path(z)/'actor')],input=args(1000),capture_output=True,check=True).stdout
    b=subprocess.run([str(Path(z)/'actor')],input=args(-1),capture_output=True,check=True).stdout
    assert len(a)==len(b)==352 and a[:224]==b[:224]==cap[:224]
    assert abs(struct.unpack_from('>d',a,280)[0]-(.08+.84/(1+exp(-6))))<1e-12
    assert struct.unpack_from('>d',b,280)[0]==.5

def test_source_is_three_real_prior_fits_and_window_design():
    src=source();assert len(src)==3 and len({tuple(x['rls']) for x in src.values()})==3
    assert len(list(schedules()))==13
    o=order(1143)
    ab=contact(o,'AB',3,None,-.5);ret=contact(o,'ABA',3,10,-.5)
    assert ab[:10]==ret[:10] and ab[10]!=ret[10]
    ss=specs(src[5101]);assert len(ss)==11 and ss[0]['w']==ss[6]['w'] and ss[0]['w']!=ss[10]['w']

def test_disjoint_matched_worlds_and_route_no_leak(tmp_path):
    z=os.environ.get('I1_RECALL_BIN')
    if not z:pytest.skip('set I1_RECALL_BIN')
    def lim():resource.setrlimit(resource.RLIMIT_FSIZE,(1048576,1048576))
    cmd="""from scripts.study_skill_recall import *
w={'nl':[.9,.06,-.23,.01],'rls':[.8,.04,-.31,.02],'law':[-.5,-.07,0.,0.]}
r=run(Path(sys.argv[1]),Path(sys.argv[2]),{1709:w},[1709],[('A',None,None,None),('AB',3,None,-.5),('ABA',3,10,-.5)],False)
assert len(r['episodes'])==3 and len(r['unannounced_return_twins'])==1 and r['unique_PIDs']==36
print('OK')"""
    p=subprocess.run([sys.executable,'-B','-S','-c',cmd,str(tmp_path/'r'),z],capture_output=True,preexec_fn=lim)
    assert p.returncode==0,p.stderr
    assert p.stdout==b'OK\n'

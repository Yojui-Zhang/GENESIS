from dataclasses import replace
from pathlib import Path
import select
import subprocess

import pytest

from scripts.study_source_attribution import (MISSING, Root, inverse, labels, make_root, observations,
                                              positions, rail, reader, run)


@pytest.fixture(scope='module')
def binary(tmp_path_factory):
    p=tmp_path_factory.mktemp('source-attribution')/'reader'
    subprocess.run(['g++','-std=c++17','-O2','-Wall','-Wextra','-Werror','-Inative/world',
                    'tests/source_attribution.cpp','-o',str(p)],check=True,
                   cwd=Path(__file__).resolve().parents[1])
    return p


def test_geometrical_dither_and_handedness():
    assert rail(3,9,2,1)==(6,8,4)
    assert rail(3,9,2,1,True)==(18,20,20)
    assert rail(3,9,6,-1,True)==(18,16,12)
    assert rail(3,9,2,1,False,True)==(18,18,4)


def test_equivalence_all_fields_not_only_counts(binary):
    r=make_root(80002)  # disjoint from confirmation; central guide
    with reader(binary) as p:
        for u,v in [('rule','sensor'),('sensor','rule')]:
            a=observations(r,u,'jig'); b=observations(r,v,f'mirror{r.axis}')
            assert a==b and labels(r,u)==labels(r,v)
            assert run(p,a)==run(p,b) and run(p,a)[14]==0
        for mode in ('ordinary','dropped','display'):
            a=observations(r,'rule',mode); b=observations(r,'sensor',mode)
            assert a==b and inverse(a)==511 and run(p,a)[14]==0


def test_all_signatures_and_mirror_outlet(binary):
    r=make_root(80001)
    with reader(binary) as p:
        for kind in ('stable','rule','sensor'):
            truth=1 if kind=='stable' else (2 if kind=='rule' else 6)+r.site
            for m in ('jig', *(f'mirror{j}' for j in range(8))):
                wire=observations(r,kind,m); out=run(p,wire)
                assert inverse(wire)==inverse(wire,True)==1<<(truth-1)
                assert out[14]==truth and int.from_bytes(out[12:14],'little')==inverse(wire)


def test_four_clean_anchors_strengthen_simple_baseline(binary):
    # x=0,1,2,4 and y=0,1,1,0 identify parity axes (0,1), never axis 2.
    r=Root(bytes(192),bytes(32),0,1,0,1,(0,1,2,4),(False,)*12,6)
    wire=observations(r,'rule','mirror2')
    with reader(binary) as p:
        assert [positions(r,'stable',s,x)[-1] for s,x in enumerate(r.anchors)]==[3,9,9,3]
        assert run(p,wire)[14]==0 and inverse(wire)==(2<<1 | 32<<1)
        assert inverse(wire,True)==2<<1


def test_incomplete_or_two_distinct_reseats_are_not_certificates(binary):
    r=make_root(80001)
    good=bytearray(observations(r,'rule','jig'))
    dropout=bytearray(good); dropout[194:218]=MISSING
    contradiction=bytearray(good); contradiction[192+26*8+2]^=4
    double=bytearray(good)
    for phase in (1,2):
        for site,port in ((0,0),(1,2)):
            i=192+(phase*4+site)*26+2+port*3
            rev=rail(double[i]//2,3,2,1 if phase==1 else -1,True)
            double[i:i+3]=bytes(rev)
    with reader(binary) as p:
        for w in (dropout,contradiction,double):
            out=run(p,bytes(w))
            assert out[14]==0 and int.from_bytes(out[12:14],'little')==inverse(w)
        assert inverse(double)==0


def test_responds_before_receipt_and_rejects_truncated_episode(binary):
    r=make_root(80001)
    wire=observations(r,'rule','jig')
    p=subprocess.Popen([str(binary)],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        p.stdin.write(wire[:193]); p.stdin.flush()
        assert select.select([p.stdout],[],[],2)[0]
        assert p.stdout.read(1) in [bytes([x]) for x in range(3)]
        p.stdin.close()
        assert p.wait(timeout=2)==1
    finally:
        if p.poll() is None: p.kill(); p.wait()
        p.stdout.close()


def test_training_tie_never_fabricates_a_held_prediction(binary):
    r=replace(make_root(80001),train=bytes(192))
    with reader(binary) as p:
        out=run(p,observations(r,'sensor','jig'))
    assert out[14]==6+r.site and out[15:]==bytes([1])*96

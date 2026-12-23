from dataclasses import replace
from pathlib import Path
import select
import subprocess

import pytest

from scripts.study_source_attribution import make_root
from scripts.study_withdrawal import ARMS, Tape, fit_old, reader, replay, run, tape


@pytest.fixture(scope='module')
def binary(tmp_path_factory):
    p=tmp_path_factory.mktemp('withdrawal')/'reader'
    subprocess.run(['g++','-std=c++17','-O2','-Wall','-Wextra','-Werror','-Inative/world',
                    'tests/withdrawal.cpp','-o',str(p)],check=True,
                   cwd=Path(__file__).resolve().parents[1])
    return p


def hand(signs):
    training=bytes(z for w in range(96) for z in (w,w&1))
    paid=tuple((1,int(signs[i//4]>0) if i%4==0 else 1) for i in range(12))
    return Tape(training,paid,bytes([1])*32,tuple(range(12)))


def test_equal_aggregate_opposite_response_to_withdrawing_first(binary):
    a=hand((1,-1,-1)); b=hand((-1,1,-1))
    with reader(binary,'exact') as p:
        x=run(p,a); y=run(p,b)
        assert x==replay(a,fit_old(a.train),'exact') and y==replay(b,fit_old(b.train),'exact')
    assert x[1][0]==y[1][0]==(1,)*32
    assert x[1][1][::4]==(-1,)*8 and y[1][1][::4]==(1,)*8
    assert x[1][1][1::4]==x[1][0][1::4]


@pytest.mark.parametrize('a',ARMS)
def test_all_barriers_match_legal_tape(binary,a):
    r=make_root(83001); t=tape(r,83001,'sensor')
    assert t==tape(r,83001,'rule')
    assert {i%4 for i in t.order[:4]}==set(range(4))
    assert sorted(t.order)==list(range(12))
    with reader(binary,a) as p:
        v=run(p,t)
    assert v==replay(t,fit_old(t.train),a)
    assert v[2]==(1,2,0)+(1,)*11


def test_true_zero_receipt_can_be_revoked_once(binary):
    t=replace(hand((1,1,1)),train=bytes(192))
    with reader(binary,'exact') as p: result=run(p,t)
    assert not any(result[0]) and all(not any(row) for row in result[1].values())
    assert result[2]==(1,2,0)+(1,)*11


def test_reset_drops_valid_votes_not_receipt_authority(binary):
    t=hand((1,-1,-1))
    with reader(binary,'reset') as p: _,b,notices=run(p,t)
    assert b[1]==(1,)*32 and notices==(1,2,0)+(1,)*11


def test_noop_notices_do_not_change_later_outputs(binary):
    t=hand((1,-1,-1)); original=t.order
    # Two choices of nonexistent ID and order for redundant notices: identical
    # legal later predictions; the arrival-status codes, not old evidence, differ.
    def collect(duplicate,foreign):
        p=subprocess.Popen([str(binary),'exact'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
        def send(b): p.stdin.write(b); p.stdin.flush()
        try:
            send(t.train)
            for w,y in t.paid:
                send(bytes([w])); assert p.stdout.read(1); send(bytes([y]))
            send(t.held); b0=p.stdout.read(32)
            send(bytes([original[0]])); assert p.stdout.read(1)==bytes([1])
            send(t.held); b1=p.stdout.read(32)
            send(bytes([duplicate,foreign])); statuses=p.stdout.read(2)
            send(bytes(original[1:4])); s4=p.stdout.read(3)
            send(t.held); b4=p.stdout.read(32)
            send(bytes(original[4:])); s12=p.stdout.read(8)
            send(t.held); b12=p.stdout.read(32)
            p.stdin.close(); assert p.wait(timeout=2)==0
            return statuses,(b0,b1,s4,b4,s12,b12)
        finally:
            if p.poll() is None: p.kill(); p.wait()
            p.stdout.close()
    a=collect(0,255); b=collect(253,254)
    assert a[0]==bytes([2,0]) and b[0]==bytes([0,0]) and a[1]==b[1]


def test_prediction_precedes_first_observation(binary):
    t=hand((-1,1,1))
    p=subprocess.Popen([str(binary),'exact'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        p.stdin.write(t.train+bytes([t.paid[0][0]])); p.stdin.flush()
        assert select.select([p.stdout],[],[],2)[0] and p.stdout.read(1)==bytes([2])
        p.stdin.close(); assert p.wait(timeout=2)==1
    finally:
        if p.poll() is None: p.kill(); p.wait()
        p.stdout.close()

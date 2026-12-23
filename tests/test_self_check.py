from dataclasses import replace
from pathlib import Path
import select
import subprocess

import pytest

from scripts.study_source_attribution import make_root
from scripts.study_self_check import (ARMS,Tape,action,after,compatible,options,policy,posterior,
                                      reader,run,tape,value)


@pytest.fixture(scope='module')
def binary(tmp_path_factory):
    p=tmp_path_factory.mktemp('self-check')/'reader'
    subprocess.run(['g++','-std=c++17','-O2','-Wall','-Wextra','-Werror','-Inative/world',
                    'tests/self_check.cpp','-o',str(p)],check=True,
                   cwd=Path(__file__).resolve().parents[1])
    return p


@pytest.mark.parametrize('a',ARMS)
def test_sealed_choice_and_posterior(binary,a):
    r=make_root(85001);t=tape(r,85001,'rule')
    assert t==tape(r,85001,'sensor')
    with reader(binary,a) as p:o=run(p,a,t)
    h=posterior(t,[i for i in range(12) if i not in t.erased]); sc,ch=options(h,t.stakes)
    s=policy(h,t.stakes,a,sc,ch)
    assert s==o[2] and compatible(h,o[3])
    updated=after(h,s,t.potential[s]!=t.old[s]) if s!=255 and a!='missing' else h
    assert compatible(o[5],updated) and o[6]==action(updated)
    assert max(sc)>=5*value(h,t.stakes) and o[1]==(1,)*4


def test_subsequent_own_guesses_do_not_smuggle_withdrawn_feedback(binary):
    paid=tuple(int(i in (0,4)) for i in range(12))
    a=Tape((0,0,0,0),paid,(0,1,2,3),(1,1,2,4),(0,1,1,0))
    b=replace(a,paid=(0,)+paid[1:])
    with reader(binary,'reflect') as p:
        out=run(p,'reflect',a); alt=run(p,'reflect',b)
    assert out[0][8]!=alt[0][8]  # a real earlier decision can differ; not rewritten
    assert out[1:]==alt[1:]     # same surviving raw, same posterior/site/final


def test_same_source_assertion_is_not_a_new_observation(binary):
    t=tape(make_root(85002),85002,'stable')
    with reader(binary,'repeat') as p:
        a=run(p,'repeat',t,echo=0);b=run(p,'repeat',t,echo=254)
    assert a==b and a[3:5]==a[5:]


def test_new_observation_not_sent_until_raw_choice_arrives(binary):
    t=tape(make_root(85001),85001,'stable')
    p=subprocess.Popen([str(binary),'direct'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    def send(bs):p.stdin.write(bytes(bs));p.stdin.flush()
    try:
        send([18 if b else 6 for b in t.old])
        for y in t.paid:
            assert p.stdout.read(1);send((y,))
        for j in t.erased:
            send((j,));assert p.stdout.read(1)==bytes([1])
        send(t.stakes)
        assert p.stdout.read(15)[-1] in range(4)
        assert not select.select([p.stdout],[],[],.02)[0]
        p.stdin.close();assert p.wait(timeout=2)==1
    finally:
        if p.poll() is None:p.kill();p.wait()
        p.stdout.close()


def test_coupled_posteriors_and_decision_tie():
    h=(4,1,1,1,1)
    p=after(h,0,True)
    assert p[2]/sum(p)<h[2]/sum(h)  # learning about one station changes others
    assert action((2,1,0,0,0))[0]==1 and action((1,2,0,0,0))[0]==1

from dataclasses import replace
from pathlib import Path
import select
import subprocess

import pytest

from scripts.study_wake_clock import ARMS,Trace,audit,run,trace
from scripts.study_withdrawal import reader


@pytest.fixture(scope='module')
def binary(tmp_path_factory):
    p=tmp_path_factory.mktemp('wake-clock')/'reader'
    subprocess.run(['g++','-std=c++17','-O2','-Wall','-Wextra','-Werror','-Inative/world',
                    'tests/wake_clock.cpp','-o',str(p)],check=True,
                   cwd=Path(__file__).resolve().parents[1])
    return p


def test_actual_numeric_windows_and_pair():
    for seed in range(84001,84006):
        a=trace(seed,'ordinary');b=trace(seed,'flood')
        assert a.low!=b.low and (a.physical,a.high,a.due,a.windows)==(b.physical,b.high,b.due,b.windows)
        lo,hi=a.windows[1];assert a.physical[lo:hi+1]==(24,26,26)
        assert a.physical[lo-1]<24 and a.physical[hi+1]<24
        assert sum(v>=24 for v in a.physical)==8


@pytest.mark.parametrize('a',ARMS)
def test_native_clock_matches_prior_only_and_budget(binary,a):
    tr=trace(84001,'flood')
    with reader(binary,a) as p:log=run(p,a,tr)
    hits,delay,pen,c=audit(a,tr,log)
    assert c['unsupported_positive_actions']==0
    assert c['wake']<=16 or a=='always'
    assert c['monitor']==96*(a in ('event','alarm','hybrid'))
    assert sum(hits)<=5 and all(p>0 or h for h,p in zip(hits,pen,strict=True))


def fixture(low,levels):
    return Trace((40,81),tuple(levels),tuple(low),tuple(levels),
                 ((72,73),(84,86),(90,92),(40,41),(81,82)))


def test_noise_depletes_early_budget_and_no_observation_in_sleep(binary):
    low=[31 if t%2==0 and t<32 else 16 for t in range(96)]
    phys=[8]*96;phys[72:74]=[28,28]
    tr=fixture(low,phys)
    with reader(binary,'event') as p:
        log=run(p,'event',tr)
        assert sum(w for w,_ in log[:32])==16 and not any(w for w,_ in log[32:])
        no_late=replace(tr,high=(8,)*96,physical=(8,)*96)
        assert log==run(p,'event',no_late) # actual late event is unverifiable from its paid history
    with reader(binary,'alarm') as p:a=run(p,'alarm',tr)
    assert a[40][0] and a[81][0] and a[40][1]&2 and a[81][1]&4


def test_missing_is_not_no_event_or_inability_to_honor_commitment(binary):
    tr=fixture([16]*96,[8]*96)
    both=replace(tr,high=(255,)*96)
    with reader(binary,'timer8') as p:log=run(p,'timer8',both)
    assert log[40]==(1,10) and log[81]==(1,12)
    assert not any(f&1 for _,f in log)


def test_causal_pipe_requires_wake_before_high_read(binary):
    p=subprocess.Popen([str(binary),'timer8'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
    try:
        p.stdin.write(bytes((40,81,0)));p.stdin.flush()
        assert select.select([p.stdout],[],[],2)[0] and p.stdout.read(1)==bytes([1])
        assert not select.select([p.stdout],[],[],.02)[0]
        p.stdin.write(bytes([28]));p.stdin.flush()
        assert p.stdout.read(1)==bytes([1])
        p.stdin.close();assert p.wait(timeout=2)==1
    finally:
        if p.poll() is None:p.kill();p.wait()
        p.stdout.close()

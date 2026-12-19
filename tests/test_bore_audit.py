from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    import audit_bores
    return audit_bores


def pair():
    solid = np.zeros((24,24,24),dtype=bool)
    solid[7:17,7:17,2:22] = True
    bored = solid.copy()
    bored[11:13,11:13,:] = False
    return solid,bored


def test_regions_partition_and_exact_switch(audit):
    s,b = pair()
    masks = audit.regions(s,b)
    assert np.all(sum(m.astype(int) for m in masks.values())==1)
    assert masks["hole"].sum()==80 and masks["wall"].sum()==160
    assert masks["wall"][10,11,2] and masks["skin"][7,7,2]
    report = audit.measure(s,b,1-2*s,1-2*b)
    assert report["opened_fraction"]==1 and report["spill"]==0
    assert report["fully_blocked"]==sum(report["blocked"])==0
    with pytest.raises(ValueError):
        audit.regions(b,s)


def test_sign_vs_clearance_and_off_target_flips(audit):
    s,b = pair()
    before = np.where(s,-1.,1.)
    after = before.copy()
    after[s & ~b] = -.01
    after[11,11,5] = 0
    after[10,11,4] = 1
    after[0,0,0] = -1
    report = audit.measure(s,b,before,after)
    assert report["response"]["increased"]==80
    assert report["fully_blocked"]==20 and report["opened"]==1
    assert report["spill"]==2 and report["bored"]["wall"]["missing"]==1
    assert report["bored"]["outside"]["extra"]==1


def test_decision_strict_majority_and_missing_seed(audit):
    rows = [dict(arm="delta",seed=seed,height=h,spill=2,opened=1,
                 fully_blocked=2,target_layers=list(range(4)))
            for seed in audit.SEEDS for h in ("tall","flat")]
    assert audit.decide(rows)["priority"]=="local"
    for r in rows:
        r["fully_blocked"]=3
    assert audit.decide(rows)["priority"]=="axis"
    with pytest.raises(ValueError):
        audit.decide(rows[:-1])


def test_tamper_rejected_before_loading(audit,tmp_path):
    (tmp_path/"e2d").mkdir()
    (tmp_path/"e2d"/"scores.json").write_text("{}")
    with pytest.raises(ValueError,match="changed artifact"):
        audit.audit(tmp_path)

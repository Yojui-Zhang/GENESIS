"""R4z runner and native-carrier controls on toy data / a nonconfirmation seed."""
from dataclasses import replace
from pathlib import Path
import subprocess

import numpy as np
import pytest

from scripts import study_receipt_position_anchor as m


def fixture():
    n=m.BATCH*m.STEPS
    rank=np.tile(np.arange(m.BATCH),m.STEPS)
    k=rank%2
    # Different velocities for the two obtained position events: a swap is real.
    v=np.column_stack((rank/73.-.7, .91-rank/81.))
    t=np.asarray(m.BASE)/60.
    pos=2.+v[:,:,None]*t-4*t*t
    old=v[np.arange(n),k]
    one=np.ones_like(v)
    return m.Carrier(one,one,v,old,old,old,rank,pos), v


def frame(data,side,name,seed=724):
    assert seed not in m.SEEDS
    return m.frames(data,side,name,np.random.default_rng(seed))


@pytest.fixture(scope="module")
def full():
    data,v=fixture()
    groups={}
    ids=np.random.default_rng(741)
    for case in m.CASES:
        log=[]
        f=m.frames(data,0,case,ids,log)
        y=(0,0) if case=="clean" else (-1,0) if case=="early_down" else (0,1)
        row=m.one(f,np.zeros_like(v),v,0,y)
        row["evaluator_mislabeled_events_by_side"]=[sum(n for s,n in log if s==j) for j in (0,1)]
        groups["0_"+case]=row
    return groups


def test_both_positions_purchased_at_same_indices_as_A1_B1_not_14_events():
    data,_=fixture()
    f=frame(data,0,"late_common")[12]
    for side in 0,1:
        pair=f.paid[side]
        active=np.flatnonzero(f.key==side)
        assert active[list(pair.indices)].tolist()==[side,side+16]
        assert [(p.index,p.entity,p.event) for p in pair.pos_book]==[
               (p.index,p.entity,p.event) for p in pair.ref_book]
        assert [r.value for r in pair.refs]==f.old_refs[active[list(pair.indices)]].tolist()
        assert [b.source for b in pair.ref_book]==["ordinary-A","ordinary-B"]
        for arm in m.ARMS:
            L=m.ledger(f,side,arm)
            assert L["queries"]==64 and L["calibration_scalars"]==16
            assert (L["ordinary_bought"],L["position_events_bought"])==(
                (16,0) if arm in m.ARMS[:2] else (2,2))
            assert L["position_events_released"]==(2 if arm=="position_visible" else 0)
    # Visible IDs carry no common-world join key even though trajectories are paired.
    g=frame(data,0,"late_common",725)[12]
    assert f.paid[0].pos_book[0].event!=g.paid[0].pos_book[0].event


def test_real_nonconfirmation_native_trajectories_independent_bounded_positions(tmp_path):
    root=Path(__file__).resolve().parents[1]
    subprocess.run(["g++","-std=c++17","-O2","-fPIC","-Inative/world","tests/world_tracks.cpp",
                    "-o",str(tmp_path/"tracks")],cwd=root,check=True,timeout=30)
    seed=7145
    assert seed not in m.SEEDS
    data,offset,truth=m.sample(tmp_path,seed)
    vv=data.position; p=(-3*vv[:,:,0]+4*vv[:,:,3]-vv[:,:,6])/.5
    err=np.abs(p-(truth-offset))
    assert err.shape==(4096,2) and 0.01<float(err.max())<=.16+1e-12
    f=frame(data,0,"early_down")
    assert all(len(x.paid)==2 for x in f)


def test_algebra_hidden_swap_weights_and_control_worlds_preserved(full):
    r=m.compare(full,0)
    assert r["structural_passed"]
    assert all(x<=1e-12 for x in r["structural_errors"].values())
    assert r["hidden_mislabeled_position_events_per_side"]==[64,64]
    assert r["hidden_swap_same_aggregate_actions"]
    for case,w in (("early_down",0),("late_common",0),("shared_drift",8)):
        row=full["0_"+case]["arms"]["position_visible"]
        assert row["stable_wrong"]==w
        assert row["stable_correct"]==8-w
        assert row["reason"][0]=="no_prior" and row["reason"][8]=="supported_zero"
        assert row["first_correct_delay_from_batch9"]==(None if w else 3)
        assert row["stable"]["fees_per_pair"]==.125
        assert row["other_ledger_totals"]["calibration_scalars"]==32*16
        assert row["other_ledger_constant"]
    a=full["0_late_common"]["arms"]
    assert a["old_A8_B8"]["stable_wrong"]==8==a["position_masked"]["stable_wrong"]
    assert a["no_repair"]["all"]["cost"]-a["no_repair"]["all"]["no_calibration_fee_cost"]==pytest.approx(.025)


def test_invalid_positions_are_not_free_and_never_trigger_repair(full):
    expected={"missing":(0,0,"missing"),"late":(2,0,"late"),"wrong_id":(2,2,"mismatch")}
    for case,(seen,ontime,why) in expected.items():
        row=full["0_"+case]["arms"]["position_visible"]
        assert row["stable_deferred"]==8 and row["first_correct_delay_from_batch9"] is None
        assert row["reviewed_reasons"]=={why:32}
        assert np.count_nonzero(row["applied"])==0
        for ledger in row["ledger_per_batch"]:
            assert ledger["position_events_bought"]==2 and ledger["position_events_usable"]==0
            assert ledger["position_events_delivered"]==seen and ledger["position_events_by_tick40"]==ontime
            assert ledger["calibration_scalars"]==16
    f=frame(fixture()[0],0,"wrong_id")[0]
    assert f.paid[0].positions[0].value is not None  # identity defect, not missing data


def test_hidden_misbind_changes_per_event_but_not_q_and_no_cross_world_join():
    data,_=fixture()
    a=frame(data,0,"late_common",729)[12]
    b=frame(data,0,"hidden_swap",730)[12]
    x=[v.value.values for v in a.paid[0].positions]
    y=[v.value.values for v in b.paid[0].positions]
    assert x[0]!=x[1] and y==x[::-1]
    for rec,book in zip(b.paid[0].positions,b.paid[0].pos_book):
        assert (rec.entity,rec.event)==(book.entity,book.event)


def test_suffix_does_not_change_earlier_outcomes_and_mask_never_sees_positions():
    data,_=fixture()
    f=frame(data,0,"late_common")
    # Change only the noisy position payloads after batch 19.
    changed=[]
    for i,src in enumerate(f):
        pairs=[]
        for side,p in enumerate(src.paid):
            packets=tuple(replace(r,value=replace(r.value,
                values=tuple(v+tick for v,tick in zip(r.value.values,m.BASE)))) if i>=18 else r
                          for r in p.positions)
            pairs.append(replace(p,positions=packets))
        changed.append(replace(src,paid=tuple(pairs)))
    for arm in m.ARMS:
        a,b=m.simulate(f,arm),m.simulate(changed,arm)
        np.testing.assert_array_equal(a[0][:19*m.BATCH],b[0][:19*m.BATCH])
        np.testing.assert_array_equal(a[1][:19],b[1][:19])
        if arm!="position_visible":
            np.testing.assert_array_equal(a[0],b[0]); assert a[2]==b[2]
        else:
            assert a[2]!=b[2]


def test_source_or_report_cannot_be_overwritten_and_per_seed_failure_is_retained(tmp_path, full):
    from copy import deepcopy
    tmp_path.joinpath("report.json").write_text("old")
    with pytest.raises(ValueError,match="fresh native"):
        m.run(tmp_path)
    assert tmp_path.joinpath("report.json").read_text()=="old"
    bad=deepcopy(full)
    bad["0_late_common"]["arms"]["position_visible"]["stable_wrong"]=2
    result=m.compare(bad,0)
    assert not result["positive_cases"]["late_common"]["wrong"]
    assert not result["utility_passed"] and result["structural_passed"]

"""Synthetic arithmetic and information-boundary tests; no research seeds or targets."""
from dataclasses import replace

import numpy as np
import pytest

from genesis_lite.sensor_binding import Reading
from genesis_lite.velocity import BASE
from genesis_lite.world.position_anchor import Booking, AnchorReceipt, estimate_anchor


def data(shift=.6, velocity=(1., -1.), instrument="position"):
    bookings = (Booking(47, "left", "event-a", instrument), Booking(9, "left", "event-b", instrument))
    e = np.zeros(64)
    p = []
    for i, (b, v) in enumerate(zip(bookings, velocity)):
        e[b.index] = v
        t = np.asarray(BASE)/60.
        curve = (2.75+i) + v*t + (-5-i)*t*t/2
        reading = Reading(b.source, b.entity, b.event, "position", BASE, "m", .01, tuple(map(float, curve)))
        p.append(AnchorReceipt(b.entity,b.event,b.source,40,reading))
    return e, e+shift, bookings, tuple(p)


def ordinary(bookings, refs, values):
    bookings = tuple(replace(b, source=f"root-{i}") for i,b in enumerate(bookings))
    refs = tuple(replace(r, source=b.source, value=x) for r,b,x in zip(refs,bookings,values))
    return bookings, refs


def payload(receipt, **kw):
    return replace(receipt, value=replace(receipt.value, **kw))


def test_analytic_positive_late_and_early_and_sides_need_no_oracles():
    e, l, b, r = data()
    late = estimate_anchor(e, l, b, r)
    early = estimate_anchor(e-.6, l-.6, b, r)
    assert late.reason == "apply_late" and early.reason == "apply_early"
    np.testing.assert_allclose([late.q,early.q,late.disagreement,early.disagreement],[.3,-.3,.6,.6])
    np.testing.assert_allclose(late.correction, [0,.6]); np.testing.assert_allclose(early.correction,[-.6,0])
    assert late.q-early.q == pytest.approx(.6, abs=1e-13)


def test_linear_upstream_shift_restores_the_ambiguous_statistics():
    e, l, b, r = data(velocity=(1.12,-1.51))
    shifted = tuple(payload(v, values=tuple(float(z+.6*t/60.) for t,z in zip(BASE,v.value.values))) for v in r)
    a=estimate_anchor(e-.6,l-.6,b,r); c=estimate_anchor(e,l,b,shifted)
    assert a.reason == c.reason == "apply_early"
    np.testing.assert_allclose([a.q,*a.correction],[c.q,*c.correction],rtol=0,atol=1e-13)


def test_only_two_paid_event_centers_and_fixed_three_timestamps_affect_q():
    e,l,b,r = data(velocity=(1.,2.))
    a = estimate_anchor(e,l,b,r)
    unbooked = np.ones(64,dtype=bool); unbooked[[s.index for s in b]]=False
    e[unbooked] += 1000.; l[unbooked] += 1000.
    changed = tuple(payload(v, values=tuple(x+(100 if t not in (0,15,30) else 0)
                                        for x,t in zip(v.value.values,BASE))) for v in r)
    c=estimate_anchor(e,l,b,changed)
    assert a.q == c.q and a.reason == c.reason
    delta = tuple(payload(v,values=tuple(float(x+d) for x,d in zip(v.value.values,(-.01,0,0,.01,0,0,-.01)))) for v in r)
    d=estimate_anchor(e,l,b,delta)
    assert a.q-d.q == pytest.approx(.16, abs=1e-13)


def test_matched_anchor_sees_only_the_purchased_ordinary_scalars():
    e,l,b,r=data(velocity=(1.,-1.))
    b,r=ordinary(b,r,[1.6,-.4])
    c=estimate_anchor(e,l,b,r,kind="reference")
    assert c.reason == "apply_early" and c.q == pytest.approx(-.3)
    renamed=tuple(replace(v,entity="anonymous",event=f"e{i}",source=f"code{i}") for i,v in enumerate(b))
    arrivals=tuple(replace(v,entity=w.entity,event=w.event,source=w.source) for v,w in zip(r,renamed))
    assert estimate_anchor(e,l,renamed,arrivals,kind="reference")==c


@pytest.mark.parametrize("d,q,reason", [(.6,.161,"apply_late"),(.6,-.161,"apply_early"),
                                        (.6,.159,"ambiguous"),(.6,-.159,"ambiguous"),
                                        (.21,1,"supported_zero"),(-.21,1,"supported_zero"),(-.23,1,"out_of_scope")])
def test_thresholds_and_reasons(d,q,reason):
    e,l,b,r=data(shift=d,velocity=(0.,0.)); b,r=ordinary(b,r,[d/2-q]*2)
    out = estimate_anchor(e,l,b,r,kind="reference")
    assert out.reason == reason
    if not reason.startswith("apply"): assert out.correction == (0.,0.)


def test_exact_deadband_limits_do_not_apply():
    _,_,b,r=data(); b,r=ordinary(b,r,[0.,0.])
    # Make the booked means ±.16 exactly without computing .16 through a noisy subtraction.
    for q in (.16,-.16):
        e=np.full(64,-.5); l=np.full(64,.5)
        refs=tuple(replace(v,value=-q) for v in r)
        assert estimate_anchor(e,l,b,refs,kind="reference").reason == "ambiguous"
    # Sum of 64 values .22 can round above .22. This sparse input has mean exactly .22.
    for d in (.22,-.22):
        e=np.zeros(64); l=np.zeros(64); l[0]=d*64
        assert estimate_anchor(e,l,b,r,kind="reference").reason == "supported_zero"


@pytest.mark.parametrize("case,reason", [("missing","missing"),("late","late"),("unbought","missing"),
   ("badid","mismatch"),("order","mismatch"),("badversion","mismatch"),("replay","duplicate"),
   ("repeat_booking","duplicate"),("inner_identity","mismatch"),("inner_source","mismatch"),
   ("wrong_clock","invalid"),("wrong_ticks","invalid"),("short","invalid"),("scalar","invalid"),
   ("wrong_bound","invalid"),("nonfinite","invalid"),("one","missing"),("overbudget","invalid")])
def test_invalid_or_unavailable_pair_defers_even_if_clean(case,reason):
    e,l,b,r=data(shift=0); b=list(b); r=list(r)
    if case == "missing": r[1] = None
    elif case == "late": r[1]=replace(r[1], arrived=41, value=None)
    elif case == "unbought": r[1]=replace(r[1],value=None)
    elif case=="badid": r[1]=replace(r[1],entity="other")
    elif case=="order": r.reverse()
    elif case=="badversion": r[1]=replace(r[1],version="legacy")
    elif case=="replay": r[1]=r[0]
    elif case=="repeat_booking": b[1]=replace(b[1],index=b[0].index)
    elif case=="inner_identity": r[1]=payload(r[1],event="unbooked-event")
    elif case=="inner_source": r[1]=payload(r[1],source="unexpected")
    elif case=="wrong_clock": r[1]=payload(r[1],hz=30)
    elif case=="wrong_ticks": r[1]=payload(r[1],ticks=(0,5,10,15,20,25,60))
    elif case=="short": r[1]=payload(r[1],values=r[1].value.values[:-1])
    elif case=="scalar": r[1]=replace(r[1],value=1.)
    elif case=="wrong_bound": r[1]=payload(r[1],bound=.2)
    elif case=="nonfinite": r[1]=payload(r[1],values=(float("nan"),)*7)
    elif case=="one": r=r[:1]
    else: r.append(r[0])
    out=estimate_anchor(e,l,b,r)
    assert out.reason==reason and out.q is None and out.correction == (0.,0.)


def test_invalid_data_does_not_become_old_repair_or_evidence():
    e,l,b,r=data(); assert estimate_anchor(e,l,b,r).reason=="apply_late"
    l[2]=np.nan
    a=estimate_anchor(e,l,b,r)
    assert a.reason=="invalid" and a.disagreement is None and a.q is None and a.correction == (0.,0.)
    a=estimate_anchor(e[:-1],l[:-1],b,r); assert a.reason=="missing"


def test_arrival_and_identity_checked_before_payload():
    class Hidden:
        def __array__(self,*_args): raise AssertionError("looked at a future value")
        def __float__(self): raise AssertionError("looked at a hidden value")
    e,l,b,r=data(); b,r=ordinary(b,r,[0,1])
    for now in (39,41):
        a=estimate_anchor(Hidden(),Hidden(),None,None,kind="reference",now_tick=now)
        assert a.reason=="late" and a.disagreement is None
    r=(replace(r[0],value=Hidden()),replace(r[1],event="other",value=Hidden()))
    assert estimate_anchor(e,l,b,r,kind="reference").reason=="mismatch"
    assert estimate_anchor(e,l,b,(r[0],replace(r[1],arrived=41)),kind="reference").reason=="late"


def test_complete_hidden_value_swap_preserves_aggregate_not_certified_pairing():
    e,l,b,r=data(velocity=(1.5,-1.5))
    swap=(payload(r[0],values=r[1].value.values),payload(r[1],values=r[0].value.values))
    model=estimate_anchor(e,l,b,r); corrupted=estimate_anchor(e,l,b,swap)
    assert model.q==pytest.approx(corrupted.q,abs=1e-13) and model.reason==corrupted.reason


def test_matched_regular_duplicate_source_or_nonfinite_ref_rejected():
    e,l,b,r=data(); b,r=ordinary(b,r,[.2,.6]); b2=(b[0],replace(b[1],source=b[0].source))
    r2=(r[0],replace(r[1],source=b[0].source)); assert estimate_anchor(e,l,b2,r2,kind="reference").reason=="duplicate"
    assert estimate_anchor(e,l,b,(r[0],replace(r[1],value=np.inf)),kind="reference").reason=="invalid"

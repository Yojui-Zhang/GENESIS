"""Synthetic checks of pairing and exclusion only. No E123 endpoints."""
from copy import deepcopy

from research.i1_life_read.deadlines import audit, contrast


def packet(tick):
    channels = [dict(direction=d, status="UNAVAILABLE", stock=None,
                     rays=[(.25).hex()] * 3) for d in "NESW"]
    channels[1].update(status="EMPTY", stock=0, rays=[(.1875).hex()] * 3)
    return dict(tick=tick, pv=[0.0.hex()] * 6, reserve=1, due_in=1, cap=2,
                channels=channels, maintenance="PAID", grant="NO_OWN_COLLECT")


def test_mandatory_actions_excluded():
    p = packet(2)
    assert contrast(p) == {"C": ("N", "N"), "W": ("H", None)}
    assert contrast(dict(p, reserve=0)) is None
    assert contrast(dict(p, reserve=2)) is None
    assert contrast(dict(p, due_in=2)) is None
    p["channels"][0].update(status="AVAILABLE", stock=1)
    assert contrast(p) is None


def test_identical_current_packet_does_not_erase_prior_divergence():
    p = packet(2)
    runs = {arm: {"B": [(dict(packet(1), due_in=2, maintenance="NOT_DUE"), ("H", None), p),
                         (p, action, packet(3))]} for arm, action in contrast(p).items()}
    assert len(audit(runs, "B")) == 1
    changed = deepcopy(runs)
    changed["W"]["B"][0][0]["reserve"] = 2
    assert len(audit(changed, "B")) == 2
    runs["C"]["B"][0] = (runs["C"]["B"][0][0], ("S", "S"), p)
    assert len(audit(runs, "B")) == 2

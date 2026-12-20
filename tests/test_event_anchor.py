from dataclasses import replace

import pytest

from genesis_lite.sensor_binding import EventAnchor, Reading, Receipt, Witness, anchor_status
from genesis_lite.velocity import BASE, EXTRA
from scripts.study_anchor import capture

KEY = ('object', 'event')
P = Reading('a', *KEY, 'position', BASE, 'm', .01, (1.,)*7)
V = Reading('a', *KEY, 'velocity', EXTRA, 'm/s', .005, (2.,)*4)
W = replace(V, source='b')


def test_missing_restore_and_wrong_index():
    anchor = EventAnchor.capture(KEY, P, V, W)
    args = KEY, Receipt.capture(P, V), Witness.capture(W)
    assert anchor_status({}, *args) == 'unknown'
    assert anchor_status({KEY: anchor}, *args) == 'matched'
    assert anchor_status({KEY: replace(anchor, entity='other')}, *args) == 'conflict'


def test_common_fault_depends_on_capture_order():
    index = capture([KEY], [P], [V], [W])
    a, b = [replace(r, values=(3.,)*4) for r in (V, W)]
    args = KEY, Receipt.capture(P, a), Witness.capture(b)
    assert anchor_status(index, *args) == 'conflict'
    assert anchor_status(capture([KEY], [P], [a], [b]), *args) == 'matched'


def test_invalid_schedule_and_duplicate_source():
    with pytest.raises(ValueError):
        capture([KEY]*2, [P]*2, [V]*2, [W]*2)
    with pytest.raises(ValueError):
        EventAnchor.capture(KEY, P, V, replace(W, event='other'))
    with pytest.raises(ValueError):
        EventAnchor.capture(KEY, P, V, V)

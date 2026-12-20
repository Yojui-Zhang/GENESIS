from dataclasses import replace

import pytest

from genesis_lite.sensor_binding import Reading, Receipt, verified_batch
from genesis_lite.velocity import BASE, EXTRA

P = Reading('fixture', 'point', 'event', 'position', BASE, 'm', .01, (1.,)*7)
V = Reading('fixture', 'point', 'event', 'velocity', EXTRA, 'm/s', .005, (2.,)*4)


@pytest.mark.parametrize('change', [
    dict(source=''), dict(entity='other'), dict(event='next'), dict(unit='mm/s'),
    dict(channel='position'), dict(ticks=EXTRA[::-1]), dict(bound=.05),
    dict(values=(3.,)*4), dict(values=(float('nan'),)*4), dict(usage='withdrawn'),
    dict(frame='local'), dict(hz=30), dict(schema='unknown')])
def test_pair_rejects_changed_reading(change):
    r = Receipt.capture(P, V)
    assert r.status(P, replace(V, **change)) == 'reject'


def test_missing_and_untrusted_position():
    r = Receipt.capture(P, V)
    assert r.status(P, None) == 'unknown'
    assert r.status(replace(P, event='other'), None) == 'reject'
    assert r.status(replace(P, values=(0.,)*7), V) == 'reject'
    with pytest.raises(ValueError):
        Receipt.capture(P, replace(V, entity='other'))


def test_batch_filters_before_inference():
    ps = [replace(P, event=str(i)) for i in range(3)]
    vs = [replace(V, event=str(i)) for i in range(3)]
    receipts = [Receipt.capture(p, v) for p, v in zip(ps, vs)]
    flags, ids, z, speed = verified_batch(receipts, ps, [vs[1], None, vs[2]])
    assert flags.tolist() == ['reject', 'unknown', 'paired']
    assert ids.tolist() == [2]
    assert z.shape == (1, 7) and speed.shape == (1, 4)
    with pytest.raises(ValueError):
        verified_batch(receipts, ps, vs[:-1])
    with pytest.raises(ValueError):
        verified_batch(receipts[:1]*3, ps, vs)

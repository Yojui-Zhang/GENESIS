from dataclasses import replace

from genesis_lite.sensor_binding import Reading, Witness, corroborate
from genesis_lite.velocity import EXTRA


A = Reading('a', 'entity', 'event', 'velocity', EXTRA, 'm/s', .005, (1.,)*4)
B = replace(A, source='b', values=(1.01,)*4)
ROOTS = {'a': {'left'}, 'b': {'right'}}


def test_lineage_overrules_equal_values():
    copy = replace(A, source='b')
    ref = Witness.capture(copy)
    assert corroborate(A, copy, ref, {'a': {'x'}, 'b': {'x', 'y'}}) == 'dependent'
    for roots in ({}, {'a': {'x'}, 'b': set()}, {'a': {'x'}, 'b': {' '}}):
        assert corroborate(A, copy, ref, roots) == 'unknown'
    assert corroborate(A, None, None, ROOTS) == 'missing'


def test_error_bounds_and_binding():
    ref = Witness.capture(B)
    assert corroborate(A, B, ref, ROOTS) == 'supported'
    bad = replace(B, values=(1., 1., 1., 1.0101))
    assert corroborate(A, bad, ref, ROOTS) == 'invalid'
    assert corroborate(A, bad, Witness.capture(bad), ROOTS) == 'conflict'
    for other in (replace(B, event='next'), replace(B, entity='different')):
        assert corroborate(A, other, Witness.capture(other), ROOTS) == 'identity'
    assert corroborate(A, replace(B, ticks=EXTRA[::-1]), ref, ROOTS) == 'invalid'

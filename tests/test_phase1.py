import copy
import json
import subprocess
import shutil

import numpy as np
import pytest

from genesis_lite.capacity import SIZES, plan, probe
from genesis_lite.evidence import index_event, validate
from genesis_lite.identify import endpoint, gravity, material
from scripts.study_phase1 import evaluate


def test_sizes():
    for size, target in SIZES.items():
        for kind in ('dense', 'moe'):
            spec = plan(size, kind)
            assert abs(spec.count()/target-1) <= .05
            assert (spec.count(True) < spec.count()) == (kind == 'moe')
    with pytest.raises(ValueError):
        probe('10T', 'dense', execute=True)


def test_identification_without_fixture_constants():
    t = np.array([0, .1, .3, .4])
    z = 1-2*t-4*t*t
    np.testing.assert_allclose(gravity(t, z), [1, -2, -8])
    assert gravity(t[:2], z[:2]) is None
    z[-1] += .2
    with pytest.raises(ValueError):
        gravity(t, z)
    s = np.array([0, 20, 50, 60, 70, 50, 0])*1e6
    x = 2*(1+s/90e9+np.maximum(0, np.maximum.accumulate(s)-40e6)/15e9)
    np.testing.assert_allclose(material(s, x), [90e9, 40e6, 15e9])
    assert len(set(endpoint(s.max(), x[-1]/x[0]-1))) >= 2
    assert material(s, 1+s/90e9) is None


def test_native_evidence(tmp_path):
    if not (shutil.which("g++") and shutil.which("pkg-config")) or subprocess.call(
            ["pkg-config", "--exists", "Qt5Core", "sqlite3", "jsoncpp"]):
        pytest.skip("native WF3a build dependencies unavailable")
    flags = subprocess.check_output(['pkg-config', '--cflags', '--libs', 'Qt5Core', 'sqlite3', 'jsoncpp'],
                                    text=True).split()
    exe = tmp_path/'fixture'
    subprocess.run(['g++', '-std=c++17', '-fPIC', '-Inative/world', '-Inative/runtime',
                    'tests/world_evidence.cpp', *flags, '-o', exe], check=True)
    events = [json.loads(line) for line in subprocess.check_output([exe]).splitlines()]
    generator = 'a'*64
    records = [index_event(e, generator) for e in events]
    validate(events, records, generator)
    assert evaluate(events)['mass'] == 'UNIDENTIFIABLE'
    for key, value in [('usage', 'train'), ('channels', ['unknown']), ('entity', 'point'),
                       ('split', 'test'), ('asset', '0'*64), ('generator', '0'*64)]:
        changed = copy.deepcopy(records)
        changed[1][key] = value
        with pytest.raises(ValueError):
            validate(events, changed, generator)
    with pytest.raises(ValueError, match='duplicate'):
        validate([events[0], *events[:3]], [records[0], *records[:3]], generator)
    for key in ('observations', 'asset', 'future'):
        changed = copy.deepcopy(events)
        if key == 'observations':
            changed[0][key][4][-1] += .01
        else:
            changed[0][key] = events[-1]['asset']
        with pytest.raises(ValueError):
            validate(changed, records, generator)

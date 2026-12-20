"""Offline evidence index for the two synthetic Phase 1 fixtures only."""
import hashlib
import json

import numpy as np


def fingerprint(value):
    data = json.dumps(value, sort_keys=True, allow_nan=False, separators=(',', ':'))
    return hashlib.sha256(data.encode()).hexdigest()


def index_event(event, generator):
    if set(event) != {'asset', 'entity', 'event', 'hz', 'observations'}:
        raise ValueError('unexpected channels')
    name = event['event']
    if name not in ('flight', 'pull-125', 'pull-280', 'pull-317'):
        raise ValueError('unsupported event')
    bar = name != 'flight'
    hz = 120 if name == 'pull-280' else 60
    entity = 'bar' if bar else 'point'
    # Frozen reference geometry only. No target parameters or time series in these digests.
    asset = {'bar': 'f484f0729e26a353d09a38db4f08e9e3c34a6c439627dbd932f0631bc13becfd',
             'point': '56ae857a469aa5a2339a32b6ee0b384589ab8f103f778169c18fe5a06c1cc03a'}
    if fingerprint(event['asset']) != asset[entity]:
        raise ValueError('asset mismatch')
    if event['entity'] != entity or event['hz'] != hz:
        raise ValueError('fixture mismatch')
    ticks = np.arange(2*hz+1) if bar else np.array([0, 15, 30, 60])
    x = np.asarray(event['observations'], dtype=float)
    if (x.shape != (len(ticks), 3 if bar else 2) or not np.isfinite(x).all()
            or not np.array_equal(x[:, 0], ticks)):
        raise ValueError('invalid observations')
    if bar:
        peak = int(name.split('-')[1])*1e6
        applied = peak*np.minimum(ticks, 2*hz-ticks)/hz
        if not np.allclose(x[:, 1], applied, rtol=1e-12, atol=0) or np.any(x[:, 2] <= 0):
            raise ValueError('load mismatch')
    return dict(schema='wl0-v1', event=name, entity=entity, source='synthetic',
                generator=generator, group='wf3a' if bar else 'gravity60',
                split='diagnostic', usage='internal-evaluation', frame='local-x' if bar else 'world-z',
                channels=['tick', 'stress_Pa', 'length_m'] if bar else ['tick', 'position_m'],
                hz=hz, last_tick=int(ticks[-1]), noise='none', privacy='synthetic',
                asset=fingerprint(event['asset']), payload=fingerprint(event))


def validate(events, records, generator):
    if len(events) != 4 or len(records) != len(events):
        raise ValueError('incomplete fixture')
    groups, assets, seen = {}, {}, set()
    for event, record in zip(events, records):
        name = event['event']
        if name in seen:
            raise ValueError('duplicate event')
        seen.add(name)
        for key in ('group', 'asset'):
            group = (key, record[key])
            if groups.setdefault(group, record['split']) != record['split']:
                raise ValueError('split leakage')
        if record != index_event(event, generator):
            raise ValueError('evidence mismatch')
        if assets.setdefault(record['entity'], record['asset']) != record['asset']:
            raise ValueError('asset drift')

"""Offline Gravity60 acquisition receipts. The caller owns the trusted reference."""
from dataclasses import asdict, dataclass

import numpy as np

from genesis_lite.evidence import fingerprint
from genesis_lite.velocity import BASE, EXTRA


@dataclass(frozen=True)
class Reading:
    source: str
    entity: str
    event: str
    channel: str
    ticks: tuple
    unit: str
    bound: float
    values: tuple
    usage: str = 'internal-evaluation'
    frame: str = 'world-z'
    hz: int = 60
    schema: str = 'gravity60-synthetic-v1'


def validate(row, channel):
    ticks, unit, bound = (BASE, 'm', .01) if channel == 'position' else (EXTRA, 'm/s', .005)
    if (not isinstance(row, Reading) or row.channel != channel or row.ticks != ticks
            or row.unit != unit or row.bound != bound or row.hz != 60 or row.frame != 'world-z'
            or row.schema != 'gravity60-synthetic-v1' or row.usage != 'internal-evaluation'
            or not all(isinstance(s, str) and s.strip() for s in (row.source, row.entity, row.event))
            or not isinstance(row.values, tuple) or len(row.values) != len(ticks)
            or not all(type(v) is float and np.isfinite(v) for v in row.values)):
        raise ValueError('invalid Gravity60 measurement')
    return fingerprint(asdict(row))


@dataclass(frozen=True)
class Receipt:
    position: str
    velocity: str

    @classmethod
    def capture(cls, position, velocity):
        p = validate(position, 'position')
        v = validate(velocity, 'velocity')
        if ((position.source, position.entity, position.event) !=
                (velocity.source, velocity.entity, velocity.event)):
            raise ValueError('unpaired acquisition')
        return cls(p, v)

    def status(self, position, velocity):
        try:
            if validate(position, 'position') != self.position:
                return 'reject'
            if velocity is None:
                return 'unknown'
            if validate(velocity, 'velocity') == self.velocity:
                return 'paired'
        except (TypeError, ValueError):
            pass
        return 'reject'


def verified_batch(receipts, positions, velocities):
    """Return only receipt-matched rows for inference and indices for diagnostics."""
    if not len(receipts) or len(set(receipts)) != len(receipts):
        raise ValueError('empty or duplicate acquisition')
    flags = np.array([r.status(p, v) for r, p, v in zip(receipts, positions, velocities, strict=True)])
    selected = np.flatnonzero(flags == 'paired')
    p = np.asarray([positions[i].values for i in selected], float).reshape(-1, len(BASE))
    v = np.asarray([velocities[i].values for i in selected], float).reshape(-1, len(EXTRA))
    return flags, selected, p, v

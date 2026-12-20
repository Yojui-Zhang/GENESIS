"""Evaluate the registered inverse problems; separate observations from scoring."""
import json
from pathlib import Path
import sys

import numpy as np

from genesis_lite.evidence import index_event, validate
from genesis_lite.identify import endpoint, gravity, material
from genesis_lite.io import atomic_bytes, digest


def evaluate(events):
    obs = {e['event']: np.array(e['observations'], dtype=float) for e in events}
    time, z = obs['flight'].T
    t = time[:3]/60
    fitted = gravity(t, z[:3])
    step = t[1]-t[0]
    g = (z[2]-2*z[1]+z[0])/step**2
    v = (z[1]-z[0])/step-g*step/2
    flight_prediction = fitted @ [1, 1, .5]
    # No drag or external force. Vary positive mass and check the observation map.
    masses = np.array([1., 10., 100.])
    tracks = fitted[0]+fitted[1]*t + .5*(masses*fitted[2]/masses)[:, None]*t**2
    if not np.allclose(tracks, z[:3], atol=1e-10, rtol=0):
        raise ValueError('mass counterexample failed')
    _, s, x = obs['pull-317'].T
    candidates = endpoint(s.max(), x[-1]/x[0]-1)
    params = material(s, x)
    _, onset, hardening = params
    predicted = x[0]*(1+max(0, 280e6-onset)/hardening)
    # Only the evaluator sees the held-out outcomes and fixture constants.
    errors = np.abs(np.r_[params, fitted[1:], v, g]/[200e9, 250e6, 20e9, 1.25, -9.81, 1.25, -9.81]-1)
    miss = np.abs([predicted-obs['pull-280'][-1, 2], flight_prediction-z[-1]])
    if (not np.all(errors <= .01) or not np.all(miss <= 1e-6)
            or gravity(t[:2], z[:2]) is not None
            or material(*obs['pull-125'][:, 1:].T) is not None
            or len(set(candidates)) < 2
            or any(abs((s.max()-y)/h-(x[-1]/x[0]-1)) > 1e-10 for y, h in candidates)):
        raise ValueError("inverse gate failed")
    return dict(flight_v_g=fitted[1:].tolist(), difference_v_g=[v, g], mass='UNIDENTIFIABLE',
                mass_examples_kg=masses.tolist(),
                material_E_Y_H_Pa=params.tolist(), endpoint_Y_H_examples=candidates,
                elastic_Y_H='UNIDENTIFIABLE', two_points_g='UNIDENTIFIABLE',
                max_relative_error=float(errors.max()), predicted_length_m=predicted,
                length_position_errors_m=miss.tolist())


def main(folder):
    generator = digest(folder/'fixture')
    raw = folder/'events.jsonl'
    if raw.stat().st_size > 128*1024:
        raise ValueError('evidence budget')
    events = [json.loads(line) for line in raw.read_text().splitlines()]
    records = [index_event(e, generator) for e in events]
    validate(events, records, generator)
    report = dict(evidence=records, input_sha256=digest(raw), result=evaluate(events),
                  sources={f: digest(Path(f)) for f in ('tests/world_evidence.cpp',
                           'native/world/axial.hpp', 'native/world/history.hpp',
                           'genesis_lite/identify.py', 'genesis_lite/evidence.py',
                           'genesis_lite/capacity.py', 'scripts/study_phase1.py')},
                  capacity_sha256=digest(folder/'capacity.jsonl'), numpy=np.__version__)
    target = folder/'report.json'
    if target.exists():
        raise FileExistsError(target)
    atomic_bytes(target, json.dumps(report, indent=2, allow_nan=False).encode())
    print(json.dumps(report['result']))


if __name__ == '__main__':
    main(Path(sys.argv[1]))

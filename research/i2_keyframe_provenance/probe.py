"""KP-I2-01: actual tick-zero Timeline loader, no DB, IPC or physics step."""
from __future__ import annotations

from copy import deepcopy
import hashlib
import importlib.util
import json
from pathlib import Path
import platform
import sys

REPO = Path(__file__).resolve().parents[2]
SOURCE = REPO / 'genesis_lite/world/timeline.py'
EXPECTED_SOURCE = '1cabe68dadb17eedee853d799315a372155359558b307e008e66a2ac302d2608'
assert hashlib.sha256(SOURCE.read_bytes()).hexdigest() == EXPECTED_SOURCE
assert len(sys.argv) == 4 and sys.flags.isolated and sys.flags.no_site and sys.flags.dont_write_bytecode
sys.path.insert(0, str(REPO))
# -S avoids ambient .pth execution; only these pre-existing package directories.
for arg in sys.argv[2:]:
    p = Path(arg).resolve()
    assert p.is_dir()
    sys.path.append(str(p))
from genesis_lite.world import timeline as original
from genesis_lite.world.autonomy import AgentState
from genesis_lite.world.contracts import Definition, Object, Part, World
from genesis_lite.config import Settings
import numpy
import pydantic

assert Path(original.__file__).resolve() == SOURCE.resolve()
FORBIDDEN = ('sqlite3', '_sqlite3', 'torch', 'mujoco', 'genesis_lite.runtime',
             'genesis_lite.world.mujoco_backend', 'genesis_lite.world.articulated', 'genesis_lite.world.journal')


def no_forbidden():
    assert not any(name in sys.modules for name in FORBIDDEN)


def load_candidate(path):
    spec = importlib.util.spec_from_file_location('genesis_lite.world._kp_i2_candidate', path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def encoded(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')


def sha(data):
    return hashlib.sha256(encoded(data)).hexdigest()


def core(row):
    return {k: row[k] for k in ('head', 'tick', 'world')}


def causal(data):
    return {k: v for k, v in data.items() if k != 'keyframes'}


def event_content(row):
    return {k: row[k] for k in ('parent', 'tick', 'patch', 'cause')}


def final_row(data):
    selected = [r for r in data['keyframes'] if r['head'] == data['head'] and r['tick'] == 0]
    assert len(selected) == 1
    return selected[0]


def state(w):
    return (w['objects'][0]['agent']['memory'], w['lights'][0]['intensity'])


class NoBackend:
    calls = 0

    def step(self, *args, **kw):
        self.calls += 1
        raise AssertionError('forbidden physics step')


def fixture_timeline():
    w = World(definitions={'body': Definition(parts=[Part(id='shell')])},
              objects=[Object(id='A', kind='body', agent=AgentState(memory=['prior']))])
    backend = NoBackend()
    return original.Timeline(w, backend, Settings()), backend


def edit(t, memory, light=None):
    w = t.world.model_copy(deep=True)
    w.objects[0].agent.memory = [memory]
    if light is not None:
        w.lights[0].intensity = light
    t.edit(w)


def fixture():
    left, lb = fixture_timeline()
    right, rb = fixture_timeline()
    assert left.root == right.root
    edit(left, 'left-first', 2.)
    edit(left, 'left-final')
    edit(right, 'right-final', 3.)
    assert lb.calls == rb.calls == left.tick == right.tick == 0
    # Explicitly detach the original exporter so I2 alias behavior is irrelevant.
    l, r = deepcopy(left.dump()), deepcopy(right.dump())
    assert l['head'] != r['head'] and l['root'] == r['root'] == sha(l['initial']) == sha(r['initial'])
    assert l['initial'] == r['initial'] and len(l['events']) == 2 and len(r['events']) == 1
    assert l['events'][0]['parent'] == l['root'] and l['events'][1]['parent'] == l['events'][0]['id']
    assert r['events'][0]['parent'] == r['root']
    for d in (l, r):
        assert d['tick'] == 0
        assert all(e['tick'] == 0 and e['id'] == sha(event_content(e)) for e in d['events'])
        assert all(k['tick'] == 0 and k['hash'] == sha(core(k)) for k in d['keyframes'])
    lw, rw = deepcopy(final_row(l)['world']), deepcopy(final_row(r)['world'])
    assert state(lw) == (['left-final'], 2.) and state(rw) == (['right-final'], 3.)
    assert lw != rw
    n_l, n_r = deepcopy(l), deepcopy(r)
    n_l['keyframes'], n_r['keyframes'] = [], []
    stale = deepcopy(l)
    final_row(stale)['world'] = deepcopy(rw)
    assert final_row(stale)['hash'] != sha(core(final_row(stale)))
    recalc = deepcopy(stale)
    final_row(recalc)['hash'] = sha(core(final_row(recalc)))
    assert final_row(recalc)['hash'] != final_row(l)['hash']
    assert final_row(recalc)['head'] == final_row(l)['head'] and final_row(recalc)['tick'] == 0
    assert final_row(recalc)['hash'] == sha(core(final_row(recalc)))
    # ALL causal bytes, not only IDs, are unchanged.
    assert encoded(causal(l)) == encoded(causal(n_l)) == encoded(causal(stale)) == encoded(causal(recalc))
    assert encoded(causal(r)) == encoded(causal(n_r))
    cases = {'P0-L': l, 'P0-R': r, 'P1-L': n_l, 'P1-R': n_r, 'N0': stale, 'N1': recalc}
    worlds = {'left': lw, 'right': rw}
    summary = {'root': l['root'], 'left_head': l['head'], 'right_head': r['head'],
               'left_events': len(l['events']), 'right_events': len(r['events']),
               'left_causal_sha': sha(causal(l)), 'right_causal_sha': sha(causal(r)),
               'left_world_sha': sha(lw), 'right_world_sha': sha(rw),
               'left_cache_sha': final_row(l)['hash'], 'right_cache_sha': final_row(r)['hash'],
               'N0_cache_sha': final_row(stale)['hash'], 'N0_recomputed': sha(core(final_row(stale))),
               'N1_cache_sha': final_row(recalc)['hash'], 'fixture_physics_calls': lb.calls+rb.calls}
    print(json.dumps({'fixture': summary}, sort_keys=True, separators=(',', ':')), flush=True)
    return cases, worlds


def try_load(module, candidate, name, source, worlds):
    no_forbidden()
    data = deepcopy(source)
    before = encoded(data)
    backend = NoBackend()
    expected_error = 'keyframe hash mismatch' if name == 'N0' else (
        'tick-zero keyframe diverges from events' if candidate and name == 'N1' else None)
    try:
        timeline = module.Timeline.load(data, backend, Settings())
    except ValueError as exc:
        result = {'case': name, 'arm': 'candidate' if candidate else 'original', 'accepted': False,
                  'error': str(exc), 'physics_calls': backend.calls, 'input_unchanged': encoded(data) == before,
                  'input_causal_sha': sha(causal(data))}
        print(json.dumps(result, sort_keys=True, separators=(',', ':')), flush=True)
        assert expected_error is not None and str(exc) == expected_error
        assert backend.calls == 0 and encoded(data) == before
        return result
    expected = 'right' if name in ('P0-R', 'P1-R', 'N1') else 'left'
    actual = timeline.world.model_dump(mode='json')
    records = [event.data() for event in timeline.events.values()]
    exact_events = encoded(records) == encoded(data['events'])
    result = {'case': name, 'arm': 'candidate' if candidate else 'original', 'accepted': True,
              'root': timeline.root, 'head': timeline.head, 'tick': timeline.tick,
              'world_sha': sha(actual), 'memory': state(actual)[0], 'light': state(actual)[1],
              'events_exact': exact_events, 'event_count': len(records), 'physics_calls': backend.calls,
              'input_unchanged': encoded(data) == before, 'input_causal_sha': sha(causal(data))}
    print(json.dumps(result, sort_keys=True, separators=(',', ':')), flush=True)
    assert expected_error is None, (name, expected_error)
    assert timeline.root == data['root'] and timeline.head == data['head'] and timeline.tick == 0
    assert actual == worlds[expected] and exact_events and backend.calls == 0 and encoded(data) == before
    assert all(r['id'] == sha(event_content(r)) for r in records)
    no_forbidden()
    return result


def main():
    no_forbidden()
    path = Path(sys.argv[1]).resolve()
    candidate = load_candidate(path)
    no_forbidden()
    cases, worlds = fixture()
    frozen = {k: encoded(v) for k, v in cases.items()}
    old = [try_load(original, False, k, v, worlds) for k, v in cases.items()]
    new = [try_load(candidate, True, k, v, worlds) for k, v in cases.items()]
    assert {k: encoded(v) for k, v in cases.items()} == frozen
    for i in range(5):  # Four common positives and ordinary hash rejection.
        assert {k: v for k, v in old[i].items() if k != 'arm'} == {k: v for k, v in new[i].items() if k != 'arm'}
    assert old[-1]['accepted'] and not new[-1]['accepted']
    no_forbidden()
    print(json.dumps({'summary': {'protocol': 'KP-I2-01', 'python': platform.python_version(),
                       'numpy': numpy.__version__, 'pydantic': pydantic.__version__,
                       'source_sha256': EXPECTED_SOURCE, 'candidate_sha256': hashlib.sha256(path.read_bytes()).hexdigest(),
                       'families': len(cases), 'load_attempts': len(old)+len(new),
                       'physics_calls': sum(r['physics_calls'] for r in old+new),
                       'all_expected': True}}, sort_keys=True, separators=(',', ':')), flush=True)


if __name__ == '__main__':
    main()

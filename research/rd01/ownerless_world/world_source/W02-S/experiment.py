"""W02-S UNRUN exact source-derived ownerless world cut; no actor or runner."""
from collections import Counter
from hashlib import sha256
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from typing import NamedTuple
import json
import sys
import time

N_SHA = '8ecdcee0ef5be8e450d37634bce1ed77cbd3a0306e1e2a433aa68d306054705d'
N_PATH = Path(__file__).resolve().parent.parent / 'W02-N' / 'experiment.py'
with N_PATH.open('rb') as f:
    raw = f.read(65537)
assert len(raw) <= 65536 and sha256(raw).hexdigest() == N_SHA
spec = spec_from_file_location('_genesis_rd02_w02s_frozen_w02n', N_PATH)
assert spec is not None and spec.loader is not None and spec.name not in sys.modules
N = module_from_spec(spec)
sys.modules[spec.name] = N
spec.loader.exec_module(N)
D = N.D
assert N.N_BYTES == D.LOG_BYTES == 0
now = time.perf_counter_ns
PREFIX_SHA = 'f8fa7c02da16d2fc982021c8b4fe877e86283ef8a43014c1920c663b47e775f7'
PREFIX_SIZE, PREFIX_ROWS, SOURCE_TICK, NEXT_TICK = 1963, 5, 6, 7
SOURCE_ROOT = ('W02-N', 'id', 'E12')
MARKERS = ('A', 'C')
_STARTED = False


class Cut(NamedTuple):
    world: object
    ledger: N.Ledger
    physical: dict


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def unique_pairs(pairs):
    result = {}
    for k, v in pairs:
        assert k not in result, 'duplicate prefix key'
        result[k] = v
    return result


def nonfinite(value):
    raise N.Rejected('NONFINITE_PREFIX')


def historical_row(row, kind, **fields):
    assert type(row) is dict
    wanted = dict(kind=kind, root=SOURCE_ROOT, tick=SOURCE_TICK, **fields)
    assert canonical(row) == canonical(wanted), 'prefix row mismatch: '+kind


def ledger_record(record):
    assert type(record) is list and len(record) == 7
    r, b, p, s, reg, locked, pending = record
    assert all(type(v) is list for v in (r, b, reg, locked, pending))
    assert all(type(x) is list and len(x) == 4 and type(x[2]) is list for x in reg)
    assert all(type(x) is list and len(x) == 3 for x in pending)
    l = N.ledger_ok(N.Ledger(tuple(r), tuple(b), p, s,
                            tuple((i, born, tuple(parents), death) for i, born, parents, death in reg),
                            tuple(locked), tuple(tuple(row) for row in pending)))
    assert canonical(l) == canonical(record)
    return l


def status(l):
    N.ledger_ok(l)
    assert not N.active_ids(l)
    return 'NO_LIVE_PENDING' if l.pending else 'WORLD_IDLE'


def _marker(i):
    # N.create_box, with ONLY terminal conversion and final motion_start derived
    # from the frozen law. Never construct a live object/agent or B, even transiently.
    return D.Object(id=i, kind='box', position=tuple(v/64 for v in N.POS[i]),
                    velocity=D.ZERO, angular_velocity=D.ZERO, mass=1, restitution=0,
                    drive_acceleration=64, dynamic=False, agent=None, motion=[],
                    motion_start=(SOURCE_TICK-1)*D.DT)


def restore_cut(prefix_bytes):
    assert type(prefix_bytes) is bytes and len(prefix_bytes) == PREFIX_SIZE
    assert sha256(prefix_bytes).hexdigest() == PREFIX_SHA and prefix_bytes.endswith(b'\n')
    lines = prefix_bytes[:-1].decode('ascii').split('\n')
    assert len(lines) == PREFIX_ROWS and all(lines)
    rows = []
    for line in lines:
        row = json.loads(line, object_pairs_hook=unique_pairs, parse_constant=nonfinite)
        assert type(row) is dict and canonical(row) == line
        rows.append(row)
    se, wc, cm, ra, rc = rows

    # Original observed events and their ledgers. Validate without replaying
    # t1–6, settling any historical event, or creating a historical owner.
    raw_events = se['events']
    assert type(raw_events) is list and len(raw_events) == 5
    la = ledger_record(raw_events[0][-1])
    lc = ledger_record(raw_events[2][-1])
    l = ledger_record(wc['ledger'])
    assert la == N.Ledger((0,0,1), (0,0,2), 1, 13,
                         (('A',0,(),6), ('B',0,(),4), ('C',2,N.PARENTS,None)),
                         (2,1,0), (('A','P',7), ('B','P',6)))
    assert lc == N.Ledger((0,0,0), (0,0,0), 1, 14,
                         (('A',0,(),6), ('B',0,(),4), ('C',2,N.PARENTS,6)),
                         (2,1,2), (('A','P',7), ('B','P',6), ('C','P',7)))
    assert l == N.Ledger((0,0,0), (0,0,0), 2, 14, lc.registry,
                        (2,0,2), (('A','P',7), ('C','P',7)))
    reports = {'A':('EXPIRED',0,0,0), 'C':('EXPIRED',0,0,0)}
    historical_row(se, 'settlement', events=(
        ('upkeep','A',1,la), ('expiry','A',2,la),
        ('upkeep','C',1,lc), ('expiry','C',2,lc), ('release','B','P',1,l)),
        reports=reports, pair_gate=None)

    # Same frozen N.world_for non-object fields and source-derived N.create_box
    # defaults. The t6 commit supplies all six binary64 position/velocity
    # values per object; the rest of the declared model follows from the
    # unchanged constructor, H track (last motion_start 5/32), terminal
    # conversion and ReferencePhysics. No prior solver or checkpoint replay.
    w = D.World(definitions={'box':D.Definition(parts=[D.Part(id='body', primitive='box', half=D.HALF)])},
                objects=[_marker(i) for i in MARKERS], dt=D.DT,
                environment=D.Environment(gravity=D.ZERO, ground_enabled=False))
    w = D.World.model_validate(w.model_dump())
    template = w.model_dump()
    projected = wc['physical']
    assert type(projected) is dict and tuple(projected) == MARKERS
    for o in w.objects:
        hexes = projected[o.id]['hex']
        assert type(hexes) is list and len(hexes) == 6 and all(type(h) is str for h in hexes)
        floats = tuple(float.fromhex(h) for h in hexes)
        assert tuple(v.hex() for v in floats) == tuple(hexes)
        o.position, o.velocity = floats[:3], floats[3:]
    w = D.World.model_validate(w.model_dump())
    derived = w.model_dump()
    assert canonical({k:v for k,v in derived.items() if k != 'objects'}) == canonical({k:v for k,v in template.items() if k != 'objects'})
    for original, rebuilt in zip(template['objects'], derived['objects'], strict=True):
        assert canonical({k:v for k,v in rebuilt.items() if k not in ('position','velocity')}) == canonical({k:v for k,v in original.items() if k not in ('position','velocity')})
        assert rebuilt['dynamic'] is False and rebuilt['agent'] is None and not rebuilt['motion']
        assert rebuilt['motion_start'] == 5/32
    geometry = D.ReferenceGeometry()
    cut = N.geometry_cut(w, geometry)
    N.check_roster(cut, l)
    assert tuple(cut) == MARKERS and status(l) == 'NO_LIVE_PENDING'
    historical_row(wc, 'world_commit', physical=cut, ledger=l,
                   topology=(('marker_convert','A'), ('marker_convert','C'), ('marker_remove','B')))

    # Exact terminal packets are compared as archived record values only.
    # Neither Own nor a new callback/receipt/ACK is created. B's earlier
    # terminal custody is external historical E12 attestation, not in this slice.
    terminal = tuple((i, SOURCE_TICK, 0, False, cut[i]['pose'], cut[i]['vel'],
                      None, 'H', 'EXPIRED', 0, 0, 0, None) for i in MARKERS)
    historical_row(cm, 'commit', fresh=terminal, active_next=(),
                   mounted_current=(), new_mount_pending=False)
    for i, ack, invocation in zip(MARKERS, (ra, rc), (13,14), strict=True):
        ns = ack['hook_ns']
        assert type(ns) is int and 0 <= ns <= 25_000_000_000
        historical_row(ack, 'receive', route=i, invocation=invocation, hook_ns=ns, exact_packet=True)
    return Cut(w, l, cut)


def run_world_only(prefix_bytes, *, label):
    global _STARTED
    assert not _STARTED, 'one invocation only'
    _STARTED = True
    assert type(label) is str and 1 <= len(label) <= 16
    assert all(v in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_-' for v in label)
    assert N.N_BYTES == D.LOG_BYTES == 0
    root = ('W02-S', 'id_t6', label)
    # Reconstructed appearances are separate from actual appearances.
    # Explicit zero owner counters, no empty H, fake gate/ACK or brain.
    c = Counter({k:0 for k in ('init','callback','proposal','bind','fresh','receive','restore',
                              'actor_commit','terminal_receive','upkeep','request','grant','birth',
                              'expiry','marker_convert','marker_remove','birth_add')})
    tm = Counter()
    wall = now()
    phase = 'source'
    try:
        start = now()
        source = restore_cut(prefix_bytes)
        w, l, cut = source
        g = D.ReferenceGeometry()
        assert N.geometry_cut(w,g) == cut
        N.check_roster(cut,l)
        assert N.object_ids(l) == MARKERS and not N.active_ids(l)
        assert all(not o.dynamic and o.agent is None and not o.motion for o in w.objects)
        before_status = status(l)
        due = tuple(row for row in l.pending if row[-1] == NEXT_TICK)
        assert before_status == 'NO_LIVE_PENDING' and due == l.pending
        tm['reconstruct_ns'] += now()-start
        c['restored_physical'] += len(cut)
        c['restored_ledger'] += 1
        c['restored_hex'] += sum(len(row['hex']) for row in cut.values())
        N.emit('source_cut_restored', root=root, tick=SOURCE_TICK, source_root=SOURCE_ROOT,
               prefix_sha=PREFIX_SHA, physical=cut, ledger=l, status=before_status,
               due_now=due, source_reconstruction=True, new_observation=False)

        phase = 'solver'
        source_dump = w.model_dump_json()
        target = w.model_copy(deep=True)
        assert target is not w and target.model_dump_json() == source_dump
        assert all(a is not b for a,b in zip(w.objects,target.objects,strict=True))
        c['precommit'] += 1
        c['physical_appearance'] += len(cut)
        c['physical_hex'] += sum(len(row['hex']) for row in cut.values())
        c['ledger_appearance'] += 1
        N.emit('world_only_precommit', root=root, tick=NEXT_TICK, physical=cut, ledger=l,
               due_now=due, active=(), status=before_status)
        physics = D.ReferencePhysics(g)
        c['solver_call'] += 1
        N.emit('solver_start', root=root, tick=NEXT_TICK, time=(NEXT_TICK-1)*D.DT,
               world_only=True, call=c['solver_call'])
        start = now()
        returned = physics.step(target,(NEXT_TICK-1)*D.DT)
        tm['solver_ns'] += now()-start
        c['solver'] += 1
        try:
            after = N.geometry_cut(returned,g)
            N.check_roster(after,l)
            assert source_dump == w.model_dump_json() == target.model_dump_json()
            assert returned.model_dump_json() == source_dump and after == cut
        except Exception:
            N.emit('invalid_solver_return', root=root, tick=NEXT_TICK, raw=D.raw_hex(returned), next='UNKNOWN')
            raise
        c['object_step'] += len(after)
        c['inert_step'] += len(after)
        c['physical_appearance'] += len(after)
        c['physical_hex'] += sum(len(row['hex']) for row in after.values())
        N.emit('solver_return', root=root, tick=NEXT_TICK, physical=after,
               solver_ns=tm['solver_ns'], world_only=True)

        phase = 'settlement'
        start = now()
        # N allows an empty actual active set. No Gate or substitutes for owners.
        staged, events, reports = N.settle('id', l, (), cut, after, NEXT_TICK)
        for e in events:
            c[e[0]] += 1
            c['ledger_appearance'] += 1
        N.emit('world_only_settlement', root=root, tick=NEXT_TICK, events=events, reports=reports)
        assert not reports and tuple(e[:4] for e in events) == tuple(('release',i,'P',1) for i in MARKERS)
        # Each observed event preserves all non-release fields and accounts for
        # its due marker once, in original order. These are law checks, not a
        # replay, forced release, alternate arm, or extra settlement.
        previous = l
        for i,e in zip(MARKERS,events,strict=True):
            k = N.IDS.index(i)
            observed = N.ledger_ok(e[-1])
            pending = tuple(sorted((*tuple(x for x in previous.pending if x != (i,'P',NEXT_TICK)),
                                    (i,'P',NEXT_TICK+1))))
            assert observed == previous._replace(stock=previous.stock+1,
                                                locked=N.cell_update(previous.locked,k,previous.locked[k]-1),
                                                pending=pending)
            previous = observed
        assert previous == staged
        candidate, changes = N.topology(returned,l,staged)
        nextcut = N.geometry_cut(candidate,g)
        N.check_roster(nextcut,staged)
        assert not changes and candidate.model_dump_json() == source_dump and nextcut == after
        assert source_dump == w.model_dump_json() == target.model_dump_json() == returned.model_dump_json()
        assert staged.spent == l.spent and staged.reserve == l.reserve and staged.body == l.body
        assert staged.registry == l.registry and N.object_ids(staged) == MARKERS and not N.active_ids(staged)
        after_status = status(staged)
        assert after_status == 'NO_LIVE_PENDING' and all(row[-1] == NEXT_TICK+1 for row in staged.pending)
        tm['settlement_ns'] += now()-start

        phase = 'commit'
        c['world_commit'] += 1
        c['physical_appearance'] += len(nextcut)
        c['physical_hex'] += sum(len(row['hex']) for row in nextcut.values())
        c['ledger_appearance'] += 1
        N.emit('world_only_commit', root=root, tick=NEXT_TICK, physical=nextcut,
               ledger=staged, topology=changes, status=after_status, active=(),
               pending=staged.pending)
        assert c['solver_call'] == c['solver'] == c['world_commit'] == 1
        assert c['object_step'] == c['inert_step'] == c['release'] == 2
        assert c['physical_appearance'] == 6 and c['physical_hex'] == 36 and c['ledger_appearance'] == 4
        assert c['restored_physical'] == 2 and c['restored_hex'] == 12 and c['restored_ledger'] == 1
        tm['wall_ns'] = now()-wall
        result = dict(source_cut=cut, source_ledger=l, source_status=before_status,
                      physical=nextcut, ledger=staged, status=after_status, events=events,
                      counts=c, times=tm, completed=True, cut=NEXT_TICK, next='HORIZON')
        # No duplicate ledger/physical appearances in the close row.
        phase = 'close'
        N.emit('close', root=root, cut=NEXT_TICK, status=after_status, counts=c, cost=tm,
               completed=True, world_bytes_before_close=N.N_BYTES, next='HORIZON')
        result['world_trace_bytes'] = N.N_BYTES
        return result
    except Exception as error:
        # If the trace cap itself prevents a final row, the valid prefix and
        # nonzero exit remain custody; no retry or cap expansion.
        try:
            N.emit('incomplete', root=root, tick=NEXT_TICK, phase=phase,
                   error_type=type(error).__name__, actual_world_commits=c['world_commit'],
                   solver_calls=c['solver_call'], next='UNKNOWN')
        except Exception:
            pass
        raise

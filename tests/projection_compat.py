"""Offline custody check, never invokes a world solver on preserved evidence."""
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import struct
import subprocess
import sys


def check(source, binary):
    manifest = json.loads(Path('docs/I1_PRIVATE_OBSERVATION_CUSTODY.json').read_text())
    directory = source / manifest['custody_local_directory']
    entries = {i['relative']: i for i in manifest['items']}

    def verified(name):
        path = directory / 'run' / name
        item = entries['run/' + name]
        assert path.resolve().parent == (directory / 'run').resolve()
        assert path.stat().st_size == item['bytes'] <= 1 << 20
        assert sha256(path.read_bytes()).hexdigest() == item['sha256']
        return path

    samples = {}
    for world in 'ABCD':
        uri = verified(world+'.db').resolve().as_uri() + '?mode=ro&immutable=1'
        db = sqlite3.connect(uri, uri=True)
        try:
            for revision, state, digest in db.execute('SELECT id,state,digest FROM contact_events'):
                tick, _, _, grant, x = struct.unpack_from('>iii?d', state)
                samples[world, revision, digest.decode()] = tick, grant, x
        finally:
            db.close()
    assert len(samples) == 24
    expected = [(rev, digest, tick, int(grant), x)
                for (_, rev, digest), (tick, grant, x) in samples.items()]
    source_rows = ''.join(' '.join(map(str, row)) + '\n' for row in expected)
    output = subprocess.check_output([binary, 'projection'], input=source_rows, text=True, timeout=5)
    assert [(int(i), d, int(t), int(g), float(x))
            for i, d, t, g, x in map(str.split, output.splitlines())] == expected
    lines, frames = [], []
    for phase in ('AB', 'C', 'D1', 'D2'):
        events = json.loads(verified(phase+'.json').read_text())
        for index, event in enumerate(events):
            if event['kind'] != 'dispatch':
                continue
            ticket = event['source']
            tick, grant, x = samples[event['session'][0], ticket['source'], ticket['source_digest']]
            ack = events[index+1]
            assert grant and tick == event['acquired'] == event['ready']-1
            assert ack['kind'] == 'probe_delivery' and ack['probe_pid'] == event['probe_pid']
            assert event['frame_hex'] == ack['input_hex'] == ack['output_hex']
            frames.append(event['frame_hex'])
            lines.append(f"{tick} {x!r} {event['dispatch']}\n")
    assert len(frames) == 5
    got = subprocess.check_output([binary, 'frames'], input=''.join(lines), text=True, timeout=5)
    assert got.splitlines() == frames
    print('24 rows, 5 frames match')


def check_ack(path):
    events = json.loads(path.read_text())
    pairs = [(e['input_hex'], e['output_hex']) for e in events if e['kind'] == 'probe_delivery']
    assert len(pairs) == 2 and pairs[0][0] == pairs[0][1]
    assert pairs[1][0] != pairs[1][1] == '58' * 10
    assert [e['status'] for e in events if e['kind'] == 'dispatch'] == ['SENDING', 'SENDING', 'UNKNOWN']
    assert sum(e.get('status') == 'DELIVER' for e in events) == 1
    print('one ACK and one corrupt reply confirmed')


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    if len(sys.argv) == 2:
        check_ack(Path(sys.argv[1]))
    else:
        check(Path(sys.argv[1]), sys.argv[2])

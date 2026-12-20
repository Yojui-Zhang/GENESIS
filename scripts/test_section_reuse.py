"""Offline parity check. Optional argument is a trusted, locally built pre-change binary."""
import hashlib
import json
import os
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

ROOT = Path('workspace/ed/section-model')
BIN = Path('build/ed/runtime/genesis-sections')
SHA = Path('configs/studio_sections.sha256').read_text().split()[0]
SIZE = 24**3*4


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def normalized(report):
    if isinstance(report, dict):
        return {k: normalized(v) for k, v in report.items()
                if k not in ('elapsed_ms', 'peak_kib', 'threads', 'execution')}
    if isinstance(report, list):
        return list(map(normalized, report))
    return report


def run(previous=None):
    root = Path('workspace/reuse')
    root.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(dir=root, prefix='sections-'))
    print(out, flush=True)
    variants = {'off': (BIN, 2, 0), 'on': (BIN, 2, 65536)}
    if previous:
        variants['old'] = (previous, 2, 0)
    trials = []
    for case in ['17', '29', '43', 'limit', 'reject']:
        request = dict(format='section-request-v1', seed=int(case) if case.isdigit() else 17,
                       height='flat', profile='scaled', axes=[2.9, 1.2], center=[1, 0],
                       original_first=True, detail='adaptive',
                       pin=dict(radius=3 if case == 'reject' else 1.15, gap=.06, growth=.35, guide=True),
                       wall=dict(minimum=.75, allowance=1, guide=True))
        if case == 'limit':
            request['max_tests'] = 1
        source = out/(case+'.json')
        source.write_text(json.dumps(request))
        reference = None
        for i in range(3):
            order = list(variants.items())
            order = order[i:]+order[:i]
            if not i:
                order += [('one', (BIN, 1, SIZE)), ('low', (BIN, 2, SIZE-1))]
            for name, (exe, threads, limit) in order:
                target = out/f'{case}-{i}-{name}'
                env = dict(os.environ, GENESIS_ORT_THREADS=str(threads), GENESIS_SHARED_BYTES=str(limit))
                code = subprocess.run([exe, ROOT, SHA, source, target], env=env,
                                      stdout=subprocess.PIPE, timeout=30).returncode
                report = json.loads((target/'report.json').read_bytes())
                status = report['status']
                assert code == {'PASS': 0, 'FAIL': 2, 'UNVERIFIED': 3}[status]
                assert not report['world_commit'] and report['threads'] == threads
                assert status == {'limit': 'UNVERIFIED', 'reject': 'FAIL'}.get(case, 'PASS')
                files = {str(p.relative_to(target)): digest(p) for p in target.rglob('*')
                         if p.is_file() and p != target/'report.json'}
                current = normalized(report), files
                if reference is None:
                    reference = current
                assert reference == current, target
                usage = report.get('execution')
                if name != 'old':
                    repeat = int('original_attempt' in report)
                    reuse = repeat if limit >= SIZE else 0
                    assert usage['prior_runs'] == 1+repeat-reuse and usage['prior_reuses'] == reuse
                    assert usage['retained_bytes'] == (SIZE if limit >= SIZE else 0)
                    assert usage['shared_limit_bytes'] == limit
                trials.append(dict(case=case, variant=name, status=status, execution=usage,
                                   ms=report['elapsed_ms'], peak_kib=report['peak_kib']))
    assert any(t['execution']['prior_reuses'] for t in trials if t['variant'] == 'on')
    for key, bad in [('GENESIS_ORT_THREADS', '0'), ('GENESIS_ORT_THREADS', '129'),
                     ('GENESIS_SHARED_BYTES', '-1'), ('GENESIS_SHARED_BYTES', '1x')]:
        target = out/'invalid'
        proc = subprocess.run([BIN, ROOT, SHA, source, target], env=dict(os.environ, **{key: bad}),
                              capture_output=True, timeout=30)
        assert proc.returncode == 1 and key.encode() in proc.stderr and not target.exists()
    data = dict(binaries={k: digest(v[0]) for k, v in variants.items()}, manifest=SHA, trials=trials)
    (out/'index.json').write_text(json.dumps(data, indent=2))
    for name in variants:
        rows = [t for t in trials if t['variant'] == name]
        print(name, len(rows), statistics.median(t['ms'] for t in rows), max(t['peak_kib'] for t in rows))


if __name__ == '__main__':
    if not __debug__:
        raise RuntimeError('assertions required')
    run(Path(sys.argv[1]) if len(sys.argv) > 1 else None)

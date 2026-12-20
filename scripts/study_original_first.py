"""Phase 3 round 6. Verify the native policy without handing it reference decisions."""
from collections import Counter
import json
import math
from pathlib import Path
from statistics import mean
import sys

from check_gauge_resolution import REFIT, frozen
from check_sections import BIN, bundle, run
from genesis_lite.io import digest
from study_refit import SOURCE, RADII, measure
from study_sections import write
from verify_review import bound

GAUGE = '2aec3a9ee311c126a072aaf0f5b51dbe65c80522780c925a6a5f0c359405ab29'


def budget(report):
    maximum = report['request'].get('max_tests', 80000000)
    remaining = maximum
    attempts = [report['original_attempt'], report] if 'original_attempt' in report else [report]
    for attempt in attempts:
        for audit in (attempt.get('coarse_check', {}).get('static'), attempt.get('static'),
                      attempt.get('pin_check')):
            if audit:
                if audit['max_tests'] != remaining or not 0 <= audit['triangle_tests'] <= remaining:
                    raise ValueError('budget reset or overspent')
                remaining -= audit['triangle_tests']
    if maximum-remaining != report['total_triangle_tests']:
        raise ValueError('incorrect work receipt')
    return maximum-remaining


def evaluate(folder, req, reference):
    r = run(folder, req)
    tests = budget(r)
    first = r.get('original_attempt', r)
    retry = first is not r
    pin = req['pin']
    radius = pin['radius']+pin['gap']
    if (first['field_sha256'] != reference['field'] or first['effective_axes'] != req['axes']
            or first['support']['max_shift'] > 1 or r['peak_kib'] > 256*1024):
        raise ValueError('original changed or memory exceeded')
    if retry and (first['status'] != 'FAIL' or not first['confirmed_conflict'] or
                  first['pin_check']['penetrating_pairs'] != 1 or
                  first['channel_radius']-radius*r['grid_pitch'] > 1e-10):
        raise ValueError('unauthorized retry')
    expected = [min(3, a+.35, max(a, radius/math.cos(math.pi/48)+.1)) if retry else a
                for a in req['axes']]
    if any(abs(x-y)>1e-12 for x,y in zip(r['effective_axes'], expected, strict=True)):
        raise ValueError('growth mismatch')
    if r['status']=='PASS':
        n = r['gauge_sides']
        if (n not in (48, 96) or abs(r['gauge_radius']-radius/math.cos(math.pi/n))>1e-12 or
                r['channel_radius']-r['grid_pitch']*r['gauge_radius'] <= 1e-10 or
                r['pin_check']['verified_pairs']!=1 or
                any(r[k]['status']!='PASS' for k in ('static','pin_check'))):
            raise ValueError('unverified acceptance')
    return measure(folder, req, reference, r, not retry) | dict(
        retry=retry, sides=r['gauge_sides'], tests=tests,
        faces=r.get('channel_faces',0)+r.get('original_attempt',{}).get('channel_faces',0))


def study(out):
    root = Path('workspace/ed/e4b')
    data = json.loads(bound(root/'scores.json', SOURCE).read_bytes())
    controls = {r['id']:r for r in frozen('refit-*/run/scores.json', REFIT)}
    keep = set(next(json.loads(p.read_bytes())['preserved']
                    for p in Path('workspace/phase3').glob('gauge-*/report.json') if digest(p)==GAUGE))
    binary = digest(BIN)
    if len(controls)!=216 or len(keep)!=30 or bundle()!=data['manifest']:
        raise ValueError('baseline mismatch')
    out.mkdir()
    rows = []
    errors = []
    for item in data['rows']:
        original = item['support']
        src = root/item['id']/'support/candidate/report.json'
        req = json.loads(bound(src, original['report']).read_bytes())['request']
        for d in RADII:
            key = f"{item['id']}-{d}"
            pin = dict(radius=d/100, gap=.06, growth=.35, guide=True)
            row = evaluate(out/key, req | dict(pin=pin, original_first=True), original)
            fixed = d==70 or key in keep
            expected = original if fixed else controls[key]['guided']
            if (row['retry']==fixed or row['status']!=expected['status'] or
                    row.get('mesh')!=expected.get('mesh') or row['sides']!=(96 if key in keep else 48)):
                errors.append(key)
            rows.append(row | dict(id=key, radius=d, seed=req['seed']))
        if len(rows)%24==0:
            print(len(rows), flush=True)
            if sum(p.stat().st_size for p in out.rglob('*') if p.is_file())>1000*2**20:
                raise RuntimeError('disk budget')
    if digest(BIN)!=binary or {r['id'] for r in rows}!=set(controls):
        raise ValueError('incomplete run')
    changed = [r for r in rows if r['radius'] in (115,130)]
    before = mean(controls[r['id']]['selected']['original'] for r in changed)
    after = mean(r['original'] for r in changed) if all('original' in r for r in changed) else None
    summary = dict(counts=Counter(r['status'] for r in rows), errors=errors, before=before, after=after,
                   advance=not errors and after is not None and after<=before*.9)
    print(summary)
    write(out/'scores.json',summary | dict(protocol='efe2379',binary=binary,manifest=bundle(),
                                           source=SOURCE,refit=REFIT,gauge=GAUGE,rows=rows))


if __name__=='__main__':
    study(Path(sys.argv[1]))

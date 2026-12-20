#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
bash scripts/test_review.sh
out=$(timeout 300 xvfb-run -a -s '-screen 0 1600x1100x24' env LIBGL_ALWAYS_SOFTWARE=1 VTK_SMP_MAX_THREADS=2 \
    bash scripts/studio.sh --phase3 --capture)
echo "$out"
timeout 300 bash scripts/test_world.sh "$out/history.db" 29-flat-0
python3 -E - "$out" <<'PY'
import hashlib, json, sys
from pathlib import Path

out = Path(sys.argv[1])
def read(path):
    return json.loads(path.read_bytes())
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

link = read(out/'link.json')
pair = Path(link['review'])
fixture = Path('workspace/ed/e4b/29-flat-0/support/candidate')
assert link['case'] == '29-flat-0' and link['world_commit'] is False
assert link['world_pin'] == .70 and link['diagnostic_pin'] == 1.15
assert sha(fixture/'mesh.obj') == link['mesh_sha256'] == sha(pair/'1/mesh.obj')
assert sha(pair/'0/mesh.obj') != link['mesh_sha256']
assert read(fixture/'report.json')['request']['pin']['radius'] == .70
comparison = read(pair/'comparison.json')
assert comparison['binary'] == sha(Path('build/ed/runtime/genesis-sections'))
for i in (0, 1):
    d = pair/str(i)
    r = read(d/'report.json')
    assert sha(d/'report.json') == comparison['reports'][i]
    assert r['status'] == 'PASS' and r['world_commit'] is False
    assert r['request']['pin']['radius'] == 1.15 and r['mesh_sha256'] == sha(d/'mesh.obj')
    assert r['request'].get('original_first', False) == bool(i)
assert r['gauge_sides'] == 96 and 'original_attempt' not in r
rows = read(out/'comparison.json')
assert len(rows) == 6 and {(r['policy'],r['error_um']) for r in rows} == {
    (policy, error) for policy in ('固定選載','隨機選載','主動選載') for error in (10,50)}
screens = ['phase3','axial','loads','loads-50','redesign','history.db','history.db.compare',
           'history.db.sweep','history.db.gauge']
assert all((out/(name+'.png')).stat().st_size > 10000 for name in screens)
files = [p for root in (out,pair) for p in root.rglob('*') if p.is_file()]
assert sum(p.stat().st_size for p in files) < 512*1024**2
index = dict(link, files={str(p):sha(p) for p in sorted(files)},
             replay=f'bash scripts/studio.sh --world 29-flat-0 {out}')
with (out/'index.json').open('x') as f:
    json.dump(index,f,indent=2)
print('Phase 3 PASS',out/'index.json',index['replay'],sep='\n')
PY

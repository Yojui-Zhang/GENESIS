"""B08 paired controls on known surfaces. C and E use source labels for diagnosis only."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
import hashlib
import json
from pathlib import Path
import statistics

import numpy as np
import torch
from torch import nn

from compare_sheet_models import compare
from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.directed import DirectedEdges
from genesis_lite.gre.layers.face_links import incidences, read_topology, trace_links
from genesis_lite.gre.wear import CATEGORIES, records
from genesis_lite.io import atomic_bytes
from probe_sheets import CACHE, EXE, probe, scores


def diagnostic(payload, folder, ref, center, scale, *, invert):
    edges = DirectedEdges.read(payload)
    labels = trace_links((ref.vertices-center)/scale, ref.faces, edges)
    face, hit = incidences(edges)
    starts = np.r_[0, np.flatnonzero(np.diff(face))+1]
    ix = starts[np.diff(np.r_[starts, len(face)]) == 2]
    a, b = hit[ix], hit[ix+1]
    edge = np.repeat(np.arange(len(edges.edges)), np.diff(edges.offsets))
    n = edges.normal.astype(float)
    axis = edges.edges[edge[a], 3]
    opposed = n[a, axis]*n[b, axis] < 0
    eligible = (edge[a] == edge[b]) & ((n[a]*n[b]).sum(1) < -.9) & opposed
    bands, regions = [], {}
    for i in ix[eligible]:
        first, second = (f'h{h}' for h in hit[i:i+2])
        for name in (first, second):
            regions[name] = dict(part_id='garment', layer=None, material_ref=None)
        connect = bool(labels[i] == 1) != invert
        bands.append(dict(first=first, second=second, faces=[int(face[i])], confidence=1.,
                          relation='must_connect' if connect else 'must_separate'))
    doc = dict(format='genesis.rim.v1', payload_sha256=digest(payload), mode='R',
               source='predicted' if invert else 'reference', meters_per_unit=scale,
               regions=regions, bands=bands)
    path = folder/'rims.json'
    atomic_bytes(path, json.dumps(doc, separators=(',', ':'), allow_nan=False).encode())
    return ['--rim-spec', path, '--rim-sha' if invert else '--trusted-rim-sha', digest(path)]


def learned(payload, folder, ref, center, scale, *, model, sha):
    return ['--rim-model', model, '--rim-model-sha', sha, '--rim-features']


def parity(root, cases, checkpoint, sha):
    if digest(checkpoint) != sha:
        raise ValueError('checkpoint mismatch')
    model = nn.Sequential(nn.Linear(28, 32), nn.ReLU(), nn.Linear(32, 1))
    model.load_state_dict(torch.load(checkpoint, weights_only=True, map_location='cpu')['state'])
    x, y = [], []
    for r in cases:
        if 'rejected' not in r:
            log = json.loads((root/r['id']/'output/report.json').read_text())
            for site in log['rim_sites']:
                x.append(site['features'])
                y.append(site['bias'])
    if not x:
        raise ValueError('no native predictions')
    with torch.no_grad():
        error = (model(torch.tensor(x)).flatten().double()-torch.tensor(y, dtype=torch.double)).abs()
    return dict(count=len(x), max_error=error.max().item())


def rim_counts(root, cases):
    """Post-inference only. Ground truth comes from C even when C was rejected."""
    counts = dict(true_positive=0, false_positive=0, false_negative=0, true_negative=0)
    for case in cases:
        if 'rejected' in case:
            continue
        folder = root/case['id']
        doc = json.loads((root.parent/'C'/case['id']/'rims.json').read_text())
        if doc['payload_sha256'] != case['payload'] or doc['source'] != 'reference':
            raise ValueError('mismatched diagnostic reference')
        top = read_topology(folder/'scan/crossings.bin', folder/'output/predicted.gxl',
                            payload_sha=case['payload'], links_sha=case['predicted'])
        for band in doc['bands']:
            face, = band['faces']
            i = np.searchsorted(top.face, face)
            if top.face[i] != face or top.face[i+1] != face:
                raise ValueError('missing rim site')
            predicted = top.mate[i] != -1
            correct = predicted == (band['relation'] == 'must_connect')
            counts[('true_' if correct else 'false_')+('positive' if predicted else 'negative')] += 1
    return counts


def cohort(confirm):
    _, rows = records(CACHE, 'val')
    categories, subset = (CATEGORIES[:3], slice(36, 42)) if confirm else (CATEGORIES, slice(4))
    chosen = [r for cat in categories for r in [x for x in rows if x['category'] == cat][subset]]
    sha = hashlib.sha256(json.dumps([(r['id'], r['source']) for r in chosen],
                                    separators=(',', ':')).encode()).hexdigest()
    if len(chosen) != (18 if confirm else 20) or (confirm and sha !=
            'ba31b0ac3c9b5e57823e986b7876879a7f87e622fedd8192929daf9dc6cc2357'):
        raise ValueError('changed validation cohort')
    return chosen, sha


def checked(path, kind, seed):
    report = json.loads(path.with_name('report.json').read_text())
    if report['format'] != kind or report['seed'] != seed or digest(path) != report['native']:
        raise ValueError('model mismatch')
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument('out', type=Path)
    p.add_argument('gle2', type=Path)
    p.add_argument('gle3', type=Path)
    p.add_argument('rims', type=Path)
    p.add_argument('--confirm', action='store_true')
    p.add_argument('--seed', type=int, choices=(17, 29, 43), required=True)
    args = p.parse_args()
    rows, sha = cohort(args.confirm)
    models = [checked(path, kind, args.seed) for path, kind in
              zip((args.gle2, args.gle3, args.rims), ('GLE2', 'GLE3', 'GRM1'), strict=True)]
    if len({m['manifest'] for m in models}) != 1:
        p.error('different training data')
    args.out.mkdir(parents=True)
    binary = digest(EXE)
    results = {}
    conditions = dict(A=None, B=None, C=partial(diagnostic, invert=False),
                      D=partial(learned, model=args.rims, sha=models[2]['native']),
                      E=partial(diagnostic, invert=True))
    with ProcessPoolExecutor(4) as pool:
        for name, condition in conditions.items():
            dest = args.out/name
            dest.mkdir()
            model = args.gle3 if name == 'B' else args.gle2
            model_sha = models[int(name == 'B')]['native']
            run = partial(probe, out=dest, side=64, links=False, boundary=False, model=model,
                          sha=model_sha, fan=True, rims=True, rescan=False, rim_condition=condition)
            cases = list(pool.map(run, rows))
            if digest(EXE) != binary or digest(model) != model_sha:
                raise ValueError('binary or model changed')
            ok = [r for r in cases if 'rejected' not in r]
            report = dict(format='directed-sheet-val-v2', trial=name, seed=args.seed, offset=36 if args.confirm else 0,
                          cohort=sha, side=64, links=False, boundary=False, binary=binary, model=model_sha,
                          fan_guard=True, rim_tips=True, rescan=False, **scores(cases), cases=cases,
                          source_clear=scores([r for r in cases if not r['reference']['intersection_pairs']]),
                          ms=statistics.median(r['ms'] for r in ok) if ok else None,
                          peak_kib=max((r['peak_kib'] for r in ok), default=None),
                          added=sum(r.get('rim_added', 0) for r in ok), denied=sum(r.get('rim_denied', 0) for r in ok))
            if name == 'D':
                report['rim_model'] = models[2]['native']
                report['parity'] = parity(dest, cases, args.rims.with_suffix('.pt'), models[2]['checkpoint'])
            if name == 'A':
                baseline = report
            report['paired'] = compare(baseline, report)
            atomic_bytes(dest/'scores.json', json.dumps(report, indent=2, allow_nan=False).encode())
            results[name] = {k: v for k, v in report.items() if k != 'cases'}
            print(args.seed, name, report['clean'], report['rejected'], report['added'], report['denied'],
                  report['paired']['losses'], report.get('parity'), flush=True)
    for name, result in results.items():
        folder = args.out/name
        result['rim_counts'] = rim_counts(folder, json.loads((folder/'scores.json').read_text())['cases'])
    atomic_bytes(args.out/'comparison.json', json.dumps(results, indent=2, allow_nan=False).encode())


if __name__ == '__main__':
    main()

"""Train a local two-hit return probability on the training split only."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np
import torch
from torch import nn

from genesis_lite.gre.data import digest
from genesis_lite.gre.layers.face_links import read_topology
from genesis_lite.gre.wear import records
from genesis_lite.io import atomic_bytes, save_checkpoint
from prepare_links import CACHE, EXE


def sample(row, *, root, base, sha):
    folder = root/row['id']
    payload = folder/'scan/crossings.bin'
    if digest(payload) != row['payload']:
        raise ValueError('input digest mismatch')
    # Only GXD1 and the frozen base model are passed to the executable.
    with TemporaryDirectory() as tmp:
        output = Path(tmp)/'out'
        cmd = [EXE, 'decode', payload, output, '--directed', '--sheet', '--no-preview',
               '--fan-guard', '--rim-tips', '--link-model', base, '--link-sha', sha, '--rim-features']
        run = subprocess.run(cmd, text=True, capture_output=True, timeout=120)
        if run.returncode:
            if run.returncode != 1 or not run.stderr.strip():
                raise RuntimeError(run)
            return [], run.stderr.strip()
        sites = json.loads((output/'report.json').read_text())['rim_sites']
    top = read_topology(payload, folder/'links.bin', payload_sha=row['payload'], links_sha=row['links'])
    examples = []
    for site in sites:
        i = np.searchsorted(top.face, site['face'])
        if top.hit[i:i+2].tolist() != site['hits']:
            raise ValueError('unexpected rim incidence')
        examples.append(site['features']+[int(top.mate[i] != -1)])
    return examples, None


def train(data, folder, config, seed):
    folder.mkdir()
    torch.manual_seed(seed)
    model = nn.Sequential(nn.Linear(28, 32), nn.ReLU(), nn.Linear(32, 1)).to(data.device)
    opt = torch.optim.AdamW(model.parameters(), lr=.01)
    for _ in range(config['epochs']):
        logits = model(data[:, :-1]).flatten()
        loss = nn.functional.binary_cross_entropy_with_logits(logits, data[:, -1])
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()
    with torch.no_grad():
        loss = nn.functional.binary_cross_entropy_with_logits(model(data[:, :-1]).flatten(), data[:, -1])
    if not torch.isfinite(loss):
        raise ValueError('nonfinite training loss')
    info = dict(config, seed=seed, train_bce=loss.item())
    save_checkpoint(dict(config=info, state=model.cpu().state_dict()), folder/'rims.pt')
    raw = b'GRM1'+b''.join(p.detach().numpy().astype('<f4').tobytes() for p in model.parameters())
    atomic_bytes(folder/'rims.bin', raw)
    info.update(native=digest(folder/'rims.bin'), checkpoint=digest(folder/'rims.pt'))
    atomic_bytes(folder/'report.json', json.dumps(info, indent=2, allow_nan=False).encode())
    print(seed, info['train_bce'], info['native'])


def main():
    p = argparse.ArgumentParser()
    p.add_argument('root', type=Path)
    p.add_argument('base', type=Path, help='Frozen GLE2 model for the geometry pass')
    p.add_argument('out', type=Path)
    p.add_argument('--device', choices=('cpu', 'cuda'), default='cuda' if torch.cuda.is_available() else 'cpu')
    p.add_argument('--seeds', type=int, nargs='+', default=[17, 29, 43])
    a = p.parse_args()
    manifest = a.root/'manifest.json'
    binary, sha, version = digest(EXE), digest(a.base), digest(manifest)
    src = json.loads(manifest.read_text())
    meta = json.loads(a.base.with_name('report.json').read_text())
    if (src['format'] != 'sheet-links-v1' or src['split'] != 'train' or meta['format'] != 'GLE2'
            or meta['native'] != sha or meta['manifest'] != version or len(set(a.seeds)) != len(a.seeds)):
        p.error('invalid base or split')
    rows = src['cases']
    known = {r['id']: r['source'] for r in records(CACHE, 'train')[1]}
    if (len({r['id'] for r in rows}) != len(rows)
            or any(r['id'] not in known or known[r['id']] != r['source'] for r in rows)):
        p.error('invalid training set')
    a.out.mkdir(parents=True)
    data, rejected = [], {}
    clean = [r for r in rows if 'rejected' not in r]
    with ThreadPoolExecutor(4) as pool:
        samples = pool.map(partial(sample, root=a.root, base=a.base, sha=sha), clean)
        for row, (batch, error) in zip(clean, samples, strict=True):
            if error:
                rejected[row['id']] = error
            data.extend(batch)
    if (not data or digest(EXE) != binary or digest(manifest) != version or digest(a.base) != sha):
        p.error('empty data or changed input')
    print(len(data), 'training examples,', len(rejected), 'decode rejections')
    config = dict(format='GRM1', epochs=200, binary=binary, base=sha, manifest=version,
                  assets=len(clean), rejected=rejected, examples=len(data), positives=sum(x[-1] for x in data),
                  device=a.device, dtype='float32', torch=str(torch.__version__))
    torch.use_deterministic_algorithms(True)
    samples = torch.tensor(data, device=a.device, dtype=torch.float32)
    for seed in a.seeds:
        train(samples, a.out/str(seed), config, seed)


if __name__ == '__main__':
    main()

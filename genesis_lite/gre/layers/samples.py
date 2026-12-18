"""Read-only split and checksum validation for aligned cell samples."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator
import json
import re

import numpy as np
import torch

from ..data import digest
from .grid import FORMAT, HI, RES, active_cells, dense_targets, patches


@dataclass(frozen=True)
class Scan:
    folder: Path
    record: dict

    @property
    def name(self) -> str:
        return self.folder.name

    @property
    def split(self) -> str:
        return self.record['source']['split']

    @property
    def family(self) -> str:
        return self.record['source']['family']

    def checked(self, name: str) -> Path:
        path = (self.folder/name).resolve()
        if path.parent != self.folder or digest(path) != self.record['hashes'][name]:
            raise ValueError(f'bad path or digest: {path}')
        return path

    def coarse(self) -> np.ndarray:
        return np.load(self.checked('coarse.npy'), allow_pickle=False)

    def fine(self) -> np.ndarray:
        if self.split == 'test':
            raise ValueError('Test labels unavailable')
        a = np.load(self.checked('fine.npy'), allow_pickle=False).astype('f4')
        if a.shape != (HI,)*3 or not np.isfinite(a).all():
            raise ValueError('Bad label tensor')
        return a

    def surface(self) -> tuple[np.ndarray, np.ndarray]:
        with np.load(self.checked('mesh.npz'), allow_pickle=False) as z:
            return z['v'], z['f']


def scans(root: Path, split: str) -> list[Scan]:
    if split not in ('train', 'val', 'test'):
        raise ValueError(split)
    meta = json.loads((root/'manifest.json').read_text())
    if meta['format'] != FORMAT:
        raise ValueError('wrong dataset version')
    seen: set[str] = set()
    families: dict[str, str] = {}
    result = []
    for row in meta['records']:
        if 'rejected' in row:
            continue
        info = row['source']
        path = (root / info['id']).resolve()
        if (not re.fullmatch('[A-Za-z0-9_]+', info['id']) or path.parent != root.resolve()
                or info['license'] != 'CC-BY-4.0'):
            raise ValueError('invalid source')
        if families.setdefault(info['family'], info['split']) != info['split']:
            raise ValueError('family leakage')
        for key in (info['id'], info['mesh_sha256'], row['hashes']['coarse.npy']):
            if key in seen:
                raise ValueError('duplicate geometry')
            seen.add(key)
        if info['split'] == split:
            result.append(Scan(path, row))
    if not result:
        raise ValueError(f'empty split: {split}')
    return result


def learning_set(root: Path, split: str) -> Iterator[Scan]:
    if split not in ('train', 'val'):
        raise ValueError('Training and validation only')
    yield from scans(root, split)


def legacy_labels(root: Path, split: str, device: str) -> torch.Tensor:
    labels = []
    for sample in learning_set(root, split):
        y = sample.fine()[::2, ::2, ::2].copy()
        y[::3, ::3, ::3] = sample.coarse()
        labels.append(y)
    return torch.from_numpy(np.stack(labels)[:, None]).to(device)


def cell_samples(root: Path, split: str, device: str) -> tuple[torch.Tensor, torch.Tensor]:
    data = []
    truth = []
    for scan in learning_set(root, split):
        coarse = scan.coarse()
        cells = active_cells(coarse)
        target = dense_targets(scan.fine(), cells)
        data.append(patches(coarse, cells).reshape(len(cells), -1))
        truth.append(target.reshape(len(cells), -1))
    return (torch.from_numpy(np.concatenate(data)).to(device),
            torch.from_numpy(np.concatenate(truth)).to(device))

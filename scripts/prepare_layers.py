"""Convert the locked scan set. Test geometry is never read by the training loader."""
from __future__ import annotations
import argparse
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path
import json
import re
from tempfile import TemporaryDirectory

import igl
import numpy as np

from prepare_gso import read_scan
from fetch_layers import ROOT, LOCK
from genesis_lite.gre.data import digest
from genesis_lite.gre.field import validate_field
from genesis_lite.gre.layers.grid import RES, FACTOR, HI, FORMAT, active_cells
from genesis_lite.io import atomic_bytes

DEFAULT = Path('workspace/p2/data')


def sample_field(vertices: np.ndarray, faces: np.ndarray, n: int) -> np.ndarray:
    axis = np.linspace(-1., 1., n)
    points = np.stack(np.meshgrid(axis, axis, axis, indexing='ij'), -1).reshape(-1, 3)
    distance = igl.signed_distance(points, vertices, faces,
                    igl.SignedDistanceType.SIGNED_DISTANCE_TYPE_FAST_WINDING_NUMBER)[0]
    return validate_field(distance.reshape((n,)*3), solid=True)


def convert_asset(row: dict, out: Path) -> dict:
    name = row["id"]
    dest = out/name
    if dest.exists():
        saved = json.loads((dest/'record.json').read_text())
        if saved["source"] != row or any(digest(dest/k) != v for k,v in saved.get("hashes",{}).items()):
            raise ValueError(f"cached asset changed: {name}")
        return saved
    result = dict(source=row)
    with TemporaryDirectory(dir=out) as temp:
        work = Path(temp)
        scan = read_scan(row, ROOT)
        if scan is None:
            result["rejected"] = "open or inconsistent scan"
        else:
            v,f,center,scale = scan
            if not np.isfinite(v).all() or not 0 < scale < np.inf:
                raise ValueError(f"invalid geometry: {name}")
            np.savez(work/'mesh.npz', v=v, f=f)
            result.update(center=center.tolist(), scale=scale, faces=len(f))
            try:
                coarse = sample_field(v,f,RES)
                result["active"] = len(active_cells(coarse))
            except ValueError as exc:
                result["rejected"] = f"coarse field: {exc}"
            else:
                np.save(work/'coarse.npy',coarse)
                # All learning labels are separate from the closed evaluation split.
                if row["split"] != "test":
                    fine = sample_field(v,f,HI)
                    if not np.allclose(coarse, fine[::FACTOR,::FACTOR,::FACTOR], atol=1e-5):
                        raise ValueError(f"coarse anchors disagree: {name}")
                    np.save(work/'fine.npy',fine.astype(np.float16))
            result["hashes"] = {p.name:digest(p) for p in sorted(work.iterdir())}
        (work/'record.json').write_text(json.dumps(result, indent=2))
        work.rename(dest)
    return result


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--out', type=Path, default=DEFAULT)
    parser.add_argument('--workers', type=int, default=3, choices=range(1, 9))
    args = parser.parse_args()
    rows = json.loads(LOCK.read_text())
    if rows != json.loads((ROOT/'sources.json').read_text()):
        raise ValueError("source manifest mismatch")
    if any(not re.fullmatch('[A-Za-z0-9_]+',r['id']) for r in rows):
        raise ValueError("invalid asset name")
    args.out.mkdir(parents=True, exist_ok=True)
    results = []
    with ProcessPoolExecutor(args.workers) as pool:
        for item in pool.map(partial(convert_asset,out=args.out), rows):
            print(item['source']['id'],item.get('rejected',item.get('active')),flush=True)
            results.append(item)
    valid = [r for r in results if 'rejected' not in r]
    if len({r["hashes"]["coarse.npy"] for r in valid}) != len(valid):
        raise ValueError("duplicate normalized field")
    manifest = dict(format=FORMAT,source=digest(LOCK),records=results)
    atomic_bytes(args.out/'manifest.json',json.dumps(manifest,indent=2).encode())
    print({s:sum(r['source']['split']==s for r in valid) for s in ('train','val','test')})


if __name__=='__main__':
    main()

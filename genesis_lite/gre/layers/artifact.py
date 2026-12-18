"""GCL1/GCL2 file decoder for training-side validation. Rendering stays in genesis-cells."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import struct
import numpy as np

from .grid import RES, FACTOR, WIDTH, active_cells


@dataclass(frozen=True)
class SparseField:
    coarse: np.ndarray
    cells: np.ndarray
    blocks: np.ndarray

    def nodes(self) -> np.ndarray:
        xyz = np.indices((WIDTH,)*3,dtype=np.int32).reshape(3,-1)
        return (self.cells[:,:,None]*FACTOR + xyz).transpose(1,0,2)

    def check_shared(self) -> float:
        # Check faces, edges and corners, even if some incident blocks are inactive.
        side = (len(self.coarse)-1)*FACTOR+1
        edges = np.indices((WIDTH,)*3,dtype=np.int32).reshape(3,-1)
        edges = edges[:,((edges==0)|(edges==FACTOR)).any(0)]
        coords = self.cells[:,:,None]*FACTOR+edges
        index = np.ravel_multi_index(tuple(coords.transpose(1,0,2)),(side,)*3)
        flat = self.blocks[(slice(None),*edges)].ravel()
        order = np.argsort(index,axis=None)
        same = np.diff(index.ravel()[order])==0
        return float(np.abs(np.diff(flat[order])[same]).max(initial=0))

    def crossings(self) -> tuple[int,int]:
        # Unique fine-axis rays through the block; no repeated shared sub-edges.
        total = multi = 0
        for axis in range(3):
            # Assign each line segment to its lower coarse corner.
            lines = np.moveaxis(self.blocks, 1+axis, 1)[:,:,:FACTOR,:FACTOR] < 0
            changes = (lines[:,1:] != lines[:,:-1]).sum(axis=1)
            total += int(changes.sum())
            multi += int((changes>1).sum())
        return total,multi


def load_cells(path: Path) -> SparseField:
    with path.open('rb') as stream:
        header = stream.read(16)
        if len(header) != 16:
            raise ValueError('incomplete GCL1')
        magic, res, factor, count = struct.unpack('<4sIII',header)
        if (not 8<=res<=96 or magic!=(b'GCL1' if res==RES else b'GCL2') or
                factor!=FACTOR or not 0<count<=min(100000,(res-1)**3)):
            raise ValueError('invalid GCL1 header')
        layout = np.dtype([('id','<u4'),('block','<f4',(WIDTH,)*3)])
        if path.stat().st_size != 16+res**3*4+layout.itemsize*count:
            raise ValueError('GCL1 length mismatch')
        coarse = np.fromfile(stream,'<f4',res**3).reshape((res,)*3)
        data = np.fromfile(stream,layout,count)
    cells = active_cells(coarse,res,allow_hidden=True).astype('i4')
    if not np.array_equal(np.ravel_multi_index(tuple(cells.T),(res-1,)*3),data['id']):
        raise ValueError('noncanonical active cell indices')
    blocks = data['block'].copy()
    if not np.isfinite(blocks).all():
        raise ValueError('nonfinite prediction')
    windows = np.lib.stride_tricks.sliding_window_view(coarse,(2,)*3)
    if not np.array_equal(blocks[:,::FACTOR,::FACTOR,::FACTOR],windows[tuple(cells.T)]):
        raise ValueError('anchor mismatch')
    return SparseField(coarse,cells,blocks)

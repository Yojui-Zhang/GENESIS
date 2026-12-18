"""Exercises GXR1 as measured crossings, separately from any learned reconstruction."""
from __future__ import annotations

import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory

import igl
import numpy as np
import trimesh

BIN = Path('build/runtime/bin/genesis-crossings')


def run(source: Path, dest: Path, mode: str, *args: str, failure: str = '') -> dict:
    process = subprocess.run([BIN, mode, source, dest, '--no-preview', *args],
                             capture_output=True, text=True)
    if failure:
        assert process.returncode == 1 and failure in process.stderr, process.stderr
        assert not dest.exists() and not list(dest.parent.glob(dest.name+'.stage-*'))
        return {}
    assert process.returncode == 0, process.stderr
    return json.loads((dest/'report.json').read_text())


def replay(root: Path, name: str, mesh: trimesh.Trimesh, side: int, euler: list[int],
           probes: list[list[float]], interior: list[bool]) -> dict:
    folder = root/name
    source = folder.with_suffix('.f32')
    np.asarray(mesh.triangles, dtype='<f4').tofile(source)
    result = run(source, folder, 'encode', '--side', str(side))
    assert result['euler'] == euler, result
    replayed = root/(name+'-replayed')
    duplicate = run(folder/'crossings.bin', replayed, 'decode')
    assert duplicate['euler'] == euler
    assert (replayed/'mesh.obj').read_bytes() == (folder/'mesh.obj').read_bytes()
    pred = trimesh.load(folder/'mesh.obj', process=False)
    assert pred.is_volume and (pred.area_faces>=5e-13).all()
    winding = igl.winding_number(np.asarray(pred.vertices),np.asarray(pred.faces),np.array(probes,dtype=float))
    assert np.array_equal(winding>.5, interior), winding
    print(name, 'euler', euler, 'events', result['events'], 'max per edge',result['max_events_per_edge'],
          'max patches',result['max_patches_per_cell'], 'replay identical', flush=True)
    return result


def main() -> None:
    with TemporaryDirectory() as temp:
        root = Path(temp)
        # 24^3 corner sampling misses *both* sheets, including the void between them.
        plates = [trimesh.creation.box([1.2,1.2,.006]).apply_translation([0,0,z])
                  for z in (-.012,.012)]
        pair = trimesh.util.concatenate(plates)
        assert np.min(np.abs(np.linspace(-1,1,24)))>.015
        result = replay(root,'pair',pair,24,[2,2],[[0,0,z] for z in [-.03,-.012,0,.012,.03]],
                        [False,True,False,True,False])
        assert result['max_events_per_edge']==4 and result['max_patches_per_cell']==4
        assert result['multi_crossing_edges']==196 and result['events']==784
        torus = trimesh.creation.torus(major_radius=.47,minor_radius=.108)
        replay(root,'hole',torus,32,[0],[[0,0,0],[.47,0,0],[0,.47,0]],[False,True,True])
        shell = trimesh.creation.icosphere(subdivisions=3,radius=.7)
        cavity = trimesh.creation.icosphere(subdivisions=3,radius=.585)
        cavity.invert()
        replay(root,'hollow',trimesh.util.concatenate([shell,cavity]),32,[2,2],
               [[0,0,0],[.64,0,0],[.72,0,0]],[False,True,False])
        src,dst = root/'pair.f32',root/'fail'
        run(src,dst,'scan','--max-events','3',failure='event budget')
        run(src,dst,'encode','--max-faces','5',failure='face budget')
        raw = (root/'pair/crossings.bin').read_bytes()
        off = 12
        while struct.unpack_from('<I',raw,off)[0] == 0:
            off += 4
        for data,expected in [
            (raw[:-1],'length'),(b'XXXX'+raw[4:],'header'),
            (raw[:off]+struct.pack('<I',3)+raw[off+4:],'ray count'),
            (raw[:off+4]+struct.pack('<d',float('nan'))+raw[off+12:],'ray event'),
            (raw[:off+24]+raw[off+4:off+24]+raw[off+44:],'ray event')]:
            (root/'broken').write_bytes(data)
            run(root/'broken',dst,'decode',failure=expected)
        np.array([[-.8,-.8,0],[.8,-.8,0],[0,.8,0]],dtype='f4').tofile(root/'open')
        run(root/'open',dst,'encode',failure='odd ray parity')
        print('GXR1 budget, malformed input and open surface checks passed')


if __name__ == '__main__':
    main()

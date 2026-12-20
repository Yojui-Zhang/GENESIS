"""WF0. Preserve counterexamples to legacy behavior, not requirements for future solvers."""
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
import onnxruntime as ort

from genesis_lite.cinema import MotionMetrics, identity_hash, state_hash
from genesis_lite.config import Settings
from genesis_lite.gre.model import text_features
from genesis_lite.world.articulated import ArticulatedPhysics
from genesis_lite.world.contracts import Object, World
from genesis_lite.world.mujoco_backend import MujocoPhysics
from genesis_lite.world.registry import builtin
from genesis_lite.world.timeline import Timeline


def audit():
    subprocess.run(['sha256sum','--quiet','-c',*[f'configs/{name}.sha256' for name in
                    ('studio_e0','studio_sections','studio_review','world_reference')]],check=True)
    w = World(definitions=builtin(), objects=[Object(id='a',kind='sphere',position=(0,0,2)),
                                              Object(id='b',kind='sphere',position=(.8,.8,2))])
    w.environment.gravity = (0,0,0)
    w.environment.ground_enabled = False
    for solver, energy in [(ArticulatedPhysics(),1), (MujocoPhysics(),0)]:
        result = solver.step(w,w.dt)
        assert np.isclose(sum(np.dot(o.velocity,o.velocity)/2 for o in result.objects), energy)
        t = Timeline(w,solver,Settings())
        x = t.seek(10)
        x.environment.gravity = (0,0,-9.81)
        t.edit(x,'gravity')
        x = t.seek(5)
        x.camera.eye = (7,-4,2)
        assert state_hash(t.world) == state_hash(x)
        t.edit(x,'view')
        assert t.seek(11).environment.gravity[2] == 0
        assert t.checkout(next(iter(t.branches)),11).environment.gravity[2] == -9.81
        print(solver.backend_id,'camera fork, separated spheres J',energy)
    x = w.model_copy(deep=True)
    x.objects[0].material.color = (.1,.1,.1)
    assert identity_hash(x) != identity_hash(w)
    x.objects.pop()
    try:
        MotionMetrics(w).update(x)
    except ValueError as err:
        assert 'identities' in str(err)
    else:
        raise AssertionError('unexpected lifetime support')
    root = Path('workspace/ed/e4b')
    for row in json.loads((root/'scores.json').read_bytes())['rows']:
        folder = root/row['id']/'support/candidate'
        def read(path,sha):
            data = (folder/path).read_bytes()
            assert hashlib.sha256(data).hexdigest() == sha
            return np.array([line.split()[1:] for line in data.splitlines() if line.startswith(b'v ')],float)
        report = json.loads(read_report(folder,row))
        a,b = read('mesh.obj',report['mesh_sha256']),read('gauge/mesh.obj',report['gauge_sha256'])
        assert report['status']=='PASS' and np.all(np.minimum(a.max(0),b.max(0))>np.maximum(a.min(0),b.min(0)))
    opt = ort.SessionOptions()
    opt.intra_op_num_threads = 1
    net = ort.InferenceSession('workspace/production-wtjButX4/deploy/timeline.onnx',opt,providers=['CPUExecutionProvider'])
    for action in ['rise','slide','stay']:
        tracks = []
        for shot in ['orbit','push','wide']:
            text = text_features([action+' '+shot],128,'cpu').numpy()
            v = np.array([net.run(['motion'],dict(text=text,phase=np.array([[i/32]],np.float32)))[0][0]
                          for i in range(33)])
            tracks.append(v-v[0])
        d = np.asarray(tracks)
        drift = np.linalg.norm(d[:,None]-d[None,:],axis=-1).max()
        print(action,drift)
        assert drift > .03


def read_report(folder,row):
    raw = (folder/'report.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest()==row['support']['report']
    return raw


if __name__=='__main__':
    audit()

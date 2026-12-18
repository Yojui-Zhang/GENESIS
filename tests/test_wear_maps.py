import hashlib
from pathlib import Path
import struct
import subprocess
import zlib

import numpy as np
import pytest
import torch
import trimesh

from genesis_lite.gre.wear import LABELS, WearField, augment, loss, read_plane

BIN = Path("build/runtime/bin/genesis-wear-samples")


def test_read_plane(tmp_path):
    file = tmp_path/"cell.udf"
    values = np.arange(512, dtype=np.uint8)
    raw = zlib.compress(values)
    file.write_bytes(raw)
    h = hashlib.sha256(raw).hexdigest()
    assert np.array_equal(read_plane(file, h, (8, 8, 8)).ravel(), values)
    with pytest.raises(ValueError):
        read_plane(file, h, (4, 4, 4))
    with pytest.raises(ValueError):
        read_plane(file, "0"*64, (8, 8, 8))


def test_wear_field_semantics_and_backprop():
    torch.manual_seed(17)
    x = torch.rand(2, 3, 64, 64)
    net = WearField(64, 8)
    raw = torch.randint(0, 256, (2, 32, 64, 64), dtype=torch.uint8)
    tags = torch.zeros(2, len(LABELS))
    tags[:, 0] = 1
    xx, yy = augment(x, raw)
    z, t = net(xx)
    assert z.shape == raw.shape and t.shape == tags.shape
    err = loss(z, t, yy, tags)[0]
    err.backward()
    assert float(net.side_net[-1].weight.grad.norm()) > 0
    assert float(net.head[-1].weight.grad.norm()) > 0
    assert float(net.tags[-1].weight.grad.norm()) > 0


@pytest.mark.skipif(not BIN.exists(), reason="build the native data sampler")
def test_views_match_and_distances_including_empty_regions():
    from igl import point_mesh_squared_distance
    m = trimesh.creation.icosphere(subdivisions=2, radius=.19)
    m.apply_translation([.26, -.12, 1.12])
    n = 64
    raw = (struct.pack("<ii", len(m.vertices), len(m.faces)) + m.vertices.astype("<f8").tobytes()
           + m.faces.astype("<i4").tobytes())
    def run(flag):
        return subprocess.run([BIN, str(n), flag], input=raw, check=True, capture_output=True).stdout
    vis, target = run("--views-only"), run("--target")
    assert len(vis) == 3*n*n and target.startswith(vis)
    mask = np.frombuffer(vis, dtype=np.uint8).reshape(3, n, n) > 0
    assert np.array_equal(mask[0], mask[2, :, ::-1])
    assert np.argwhere(mask[0])[:, 1].mean() > n//2 > np.argwhere(mask[1])[:, 1].mean()
    d = np.frombuffer(target[len(vis):], dtype=np.uint8).reshape(n//2, n, n)
    k, j, i = np.indices(d.shape)
    q = np.stack([(i-31.5)*.03, (k-15.5)*.03, .86-(j-31.5)*.03], -1)
    d2 = point_mesh_squared_distance(q.reshape(-1, 3), m.vertices, m.faces)[0]
    expected = np.sqrt(d2).reshape(d.shape).clip(max=.03*2.5)
    np.testing.assert_allclose(d.astype(float)*.03*2.5/255, expected, atol=.03*2.5/510+1.e-7)

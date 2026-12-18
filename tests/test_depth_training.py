import json

import numpy as np
import pytest
import torch

from genesis_lite.gre.data import digest
from scripts.train_depth import loss, model, samples


def test_depth_loss_and_native_shape():
    target = torch.tensor([-1., -.25, .25, 1.])
    assert loss(target, target) < loss(-target, target)
    assert torch.allclose(loss(target, target), loss(-target, -target))
    assert model()(torch.zeros(8192, 10)).shape == (8192, 1)


def test_depth_sample_integrity(tmp_path):
    def row(split, value):
        path = tmp_path / (split+'.npy')
        np.save(path, np.full((5, 11), value, dtype='f4'))
        return dict(name=path.name, sha256=digest(path), split=split)

    rows = [row('train', 0), row('val', 1)]
    manifest = tmp_path / 'manifest.json'
    manifest.write_text(json.dumps(dict(format='depth-samples-v1', samples=rows)))
    train, val = samples(tmp_path, 'cpu')
    assert torch.all(train==0) and torch.all(val==1)
    rows[1] = row('val', 0)
    with pytest.raises(ValueError, match='violation'):
        samples(tmp_path, 'cpu')
    manifest.write_text(json.dumps(dict(format='depth-samples-v1', samples=rows)))
    with pytest.raises(ValueError, match='violation'):
        samples(tmp_path, 'cpu')

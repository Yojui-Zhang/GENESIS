from dataclasses import replace

import numpy as np
import pytest

from scripts.study_surface_identity import Anchor, aliasing


def test_surface_address_and_false_sharing():
    points = np.array([[.1, .1, 0.], [.7, .7, 0.], [.1, -.1, 0.]])
    result = aliasing(points, 32)
    assert result["occupied"] == 2 and result["wide"] == 1
    triangles = np.stack([points, points[::-1]])
    key = Anchor("m", "whole", 0, (.5, .25, .25))
    np.testing.assert_allclose(key.resolve("m", "whole", triangles), [.25, .2, 0])
    for bad in (replace(key, mesh="x"), replace(key, part="other"), replace(key, face=-1),
                replace(key, face=2), replace(key, bary=(float("nan"), 0., 1.)),
                replace(key, bary=(1., 1., -1.)), replace(key, bary=(.5, .5, .5))):
        with pytest.raises(ValueError):
            bad.resolve("m", "whole", triangles)

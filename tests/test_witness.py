import numpy as np
import pytest

from genesis_lite.velocity import EXTRA, compatible
from scripts.study_witness import END, TIMES, classify, offsets, run, score


def test_withdrawal_and_unobserved_future():
    position = offsets(TIMES)[None]
    speed = offsets(np.asarray(EXTRA+(30,))/60, True)[None]
    masks = classify(position, speed)
    previous = np.zeros((1, 2), bool)
    early = score(masks['t28'], previous)
    end = score(masks['t30'], previous)
    assert early['groups']['late']['unique'] == 2
    assert not early['eligible']
    assert end['groups']['late']['empty'] == 2
    assert end['groups']['future']['unique'] == 2
    assert end['eligible']
    later = offsets(np.array([1.]))
    np.testing.assert_allclose(abs(later[5:7]-later[23:]), 2*(29/60)**2)


def test_mask_drift_rejected():
    mask = np.zeros((1, 25, 25), bool)
    mask[0, 23, 2] = True
    with pytest.raises(AssertionError):
        score(mask, np.zeros((1, 2), bool))


@pytest.mark.parametrize('lag,ticks', [(1, END), (None, END), (0, (3, 8, 17, 31))])
def test_invalid_observation_schedule(lag, ticks):
    with pytest.raises(ValueError):
        compatible(np.zeros((1, 7)), np.zeros((1, 4)), .01, .005, lag=lag, ticks=ticks)


def test_reject_unpinned_replay(tmp_path):
    work = tmp_path/'out'
    work.mkdir()
    (work/'tracks').touch()
    (tmp_path/'report.json').write_text('{}')
    with pytest.raises(ValueError, match='unexpected projection report'):
        run(work, tmp_path)

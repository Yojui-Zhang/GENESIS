import pytest
import torch

from genesis_lite.world.recall import EpisodicReadout, RecurrentReadout
from scripts.check_recall_parity import OrderedRecall
from scripts.study_recall import episodes, evaluate, nearest


@pytest.mark.parametrize("cls", [EpisodicReadout, RecurrentReadout])
def test_private_rows_and_gradients(cls):
    model = cls()
    history, cue, _ = episodes(torch.Generator().manual_seed(7), 3, "ordinary")
    history.requires_grad_()
    before = model(history, cue)
    before[0].backward()
    assert history.grad[0].abs().sum() > 0
    assert history.grad[1:].count_nonzero() == 0
    changed = history.detach().clone()
    changed[1:] *= -1
    assert model(changed, cue)[0] == before[0]
    torch.testing.assert_close(model(history[:1], cue[:1]), before[:1])


def test_unobservable_pair():
    def sample(group):
        return episodes(torch.Generator().manual_seed(611), 16, group)
    h, q, y = sample("ordinary")
    other, cue, opposite = sample("hidden")
    assert torch.equal(h, other) and torch.equal(q, cue) and torch.equal(y, 1-opposite)
    assert torch.equal(nearest(h, q), nearest(other, cue))
    assert evaluate(torch.full_like(y, .5), y)["accepted"] == 0
    model = EpisodicReadout()
    torch.testing.assert_close(OrderedRecall(model)(h, q), model(h, q))


def test_support_and_preference_are_separate():
    from scripts.study_recall_support import assess, distance
    h = torch.zeros(2, 4, 17)
    h[:, :, -1] = 1
    q = torch.zeros(2, 16)
    q[1].fill_(3)
    p = EpisodicReadout()(h, q).sigmoid()
    assert torch.equal(p[:1], p[1:])
    supported = distance(h, q, torch.ones(16)) <= .1
    assert assess(p, torch.ones(2), supported) == dict(n=2, accepted=1, correct=1, wrong=0, rejected=1)

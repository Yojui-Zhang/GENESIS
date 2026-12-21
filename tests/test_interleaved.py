import torch

from genesis_lite.world.recall import EpisodicReadout
from scripts.study_interleaved import fixture, interventions, measure, predict, verdict


def test_latest_matching_event_and_query_pair():
    known, novel, y, ids, query, target = fixture("ordinary", 128)
    assert torch.equal(known[:, :4], novel[:, :4])
    assert not torch.equal(known[:, 4], novel[:, 4])
    assert set(target.tolist()) == {0, 1, 2, 3}
    for events, key, slot, values in zip(ids.tolist(), query.tolist(), target.tolist(), y.tolist()):
        assert slot == max(i for i, item in enumerate(events) if item == key)
        assert sum(v for i, v in zip(events, values) if i == 0) == 0
    changed, tail = interventions(y, target)
    assert torch.equal(changed != y, torch.arange(4) == target[:, None])
    assert torch.equal(tail[:, :3], y[:, :3])
    assert torch.equal(tail[:, -1], -y[:, -1])


def test_recency_is_conditional_on_match():
    h = torch.zeros(2, 4, 17)
    h[:, :, -1] = torch.tensor([-1., 1., 1., -1.])
    h[:, :, 0] = torch.tensor([1., 4., 1.1, 7.])
    q = torch.zeros(2, 16)
    q[:, 0] = torch.tensor([1., -8.])
    result = predict(EpisodicReadout(), .05, h, q)
    assert result["last"].tolist() == [-1., -1.]
    assert result["minimum"].tolist() == [-1., 0.]
    assert result["recent"].tolist() == [1., 0.]


def test_selectivity_needs_both_interventions():
    answer = torch.ones(400)
    masks = {"unrelated": torch.ones(400, dtype=torch.bool)}
    rejected = torch.zeros_like(answer)
    blind = measure((answer, rejected, answer, -answer), answer, masks)
    assert blind["unrelated"]["relevant_pair"] == blind["unrelated"]["irrelevant_pair"] == 0
    perfect = measure((answer, rejected, -answer, answer), answer, masks)
    baseline = measure((rejected, rejected, rejected, rejected), answer, masks)
    counts = {"seed": {"learned": perfect, "last": baseline}}
    gains = {"minimum": [.1, .05, .15], "recent": [0., 0., 0.]}
    result = verdict(counts, gains)
    assert result["selective"] and not result["eligible"]
    gains["recent"] = [.1, .05, .15]
    assert verdict(counts, gains)["eligible"]
    perfect["novel"]["accepted"] = 1
    assert not verdict(counts, gains)["eligible"]

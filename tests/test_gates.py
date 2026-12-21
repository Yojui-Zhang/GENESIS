import pytest
import torch

from genesis_lite.world.recall import EpisodicReadout
from scripts.study_gates import CORRELATIONS, decompose, matched, score, verdict
from scripts.study_interleaved import SEEDS, fixture, paired_queries, predict


def test_shared_masks_match_old_arms_and_decompose_per_row():
    cues, _, outcomes, _, _, target = fixture("ordinary", 96)
    h = torch.cat((cues[:, :4], outcomes[:, :, None]), 2)
    q = cues[:, 4]
    net = EpisodicReadout()
    ref = predict(net, 8., h, q)
    result = matched(net, 8., h, q)
    gates, _, signs = result
    assert torch.equal(gates["D"]*signs["R"], ref["recent"])
    assert torch.equal(gates["DC"]*signs["N"], ref["learned"])
    truth = outcomes[torch.arange(len(h)), target]
    counts, hits = score(result, target, truth, {"unrelated": target != 3})
    for gate in gates:
        assert counts["unrelated"]["R_"+gate]["answered"] == counts["unrelated"]["N_"+gate]["answered"]
    delta = decompose(hits)
    assert torch.equal(delta["selection_dc"]+delta["gate"], delta["combined"])


def test_paired_identity_changes_only_query():
    x, others, *_ = paired_queries("shift", 64, SEEDS["shift"], CORRELATIONS)
    old, novel, *_ = fixture("shift", 64)
    assert torch.equal(old, x) and torch.equal(others[0.], novel)
    assert torch.equal(others[1.], x)
    for rho, other in others.items():
        assert torch.equal(x[:, :4], other[:, :4])
        if rho != 1.:
            assert not torch.equal(x[:, 4], other[:, 4])
    with pytest.raises(ValueError):
        paired_queries("ordinary", 10, 12, (1.01,))


def test_alias_is_control_but_near_identity_blocks_promotion():
    row = {"known": {"all": {"N_DC": dict(n=400, correct=400, wrong=0)}},
           "novel": {"1.0": dict(DC=400), "0.99": dict(DC=0)}}
    gain = {"selection_dc": [.03, .01, .05]}
    assert verdict({"seed": row}, gain)["eligible"]
    row["novel"]["0.99"]["DC"] = 1
    assert not verdict({"seed": row}, gain)["eligible"]

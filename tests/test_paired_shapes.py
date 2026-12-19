"""E2d: geometric pairing, leakage, and equal-cost promotion rules."""
from pathlib import Path

import numpy as np
import pytest


@pytest.fixture
def pairs(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    import prepare_pairs
    return prepare_pairs


def test_fixed_footprints_and_interventions(pairs):
    shapes = list(pairs.footprints())
    assert len({k for _,k in shapes}) == 15
    for mask, key in shapes:
        assert pairs.fingerprint(np.rot90(mask)[::-1]) == key
        fields = [pairs.make_field(mask, v)<0 for v in pairs.VARIANTS]
        for tall,flat in (fields[:2],fields[2:]):
            assert np.array_equal(tall.any(2),flat.any(2))
            assert tall.any((0,1)).sum()==20 and flat.any((0,1)).sum()==4
        for solid,hole in zip(fields[:2],fields[2:]):
            assert np.all(~hole | solid)
            assert solid[12,12,12] and not hole[12,12,:].any()


def test_pair_guards(pairs):
    rows = [dict(base=f"base-{i:02}",footprint=str(i),split=split,variant=v,
                 prompts=pairs.prompts(split,v),hit=True,sha256=f"{i}-{v}")
            for i,split in enumerate(pairs.SPLITS) for v in pairs.VARIANTS]
    pairs.check_groups(rows)
    for change in (dict(hit=False),dict(prompts=["wrong"]),dict(sha256=rows[1]["sha256"]),
                   dict(footprint=rows[-1]["footprint"])):
        with pytest.raises(ValueError):
            pairs.check_groups([{**rows[0],**change},*rows[1:]])
    with pytest.raises(ValueError):
        pairs.check_groups(rows[1:])


def test_compare_rejects_regression_and_changed_budget(pairs):
    from study_pairs import compare
    a = dict(seed=17,steps=144,parameters=25361,init="init",order="order",hit=1,
             rows=[dict(prompt=p,status="static_pass",hit=p=="a") for p in "abc"])
    b = dict(a,hit=2,rows=[dict(prompt=p,status="static_pass",hit=p!="a") for p in "abc"])
    assert compare(a,b)["lost"]==["a"] and not compare(a,b)["improved"]
    with pytest.raises(ValueError):
        compare(a,dict(b,order="different"))
    b["rows"][0].update(hit=True)
    b["hit"]=3
    assert compare(a,b)["improved"]


def test_explicit_condition_is_unit_and_template_invariant(pairs):
    from study_pairs import attribute_features
    import torch
    for split in ("train","val"):
        for i in range(len(pairs.TEMPLATES[split])):
            x = attribute_features([pairs.prompts(split,v)[i] for v in pairs.VARIANTS],128,"cpu")
            assert x.shape==(4,128)
            assert torch.equal(x @ x.T,torch.tensor([[1.,0,0,-1],[0,1,-1,0],
                                                      [0,-1,1,0],[-1,0,0,1]]))
            if split=="train" and i==0:
                reference = x
            assert torch.equal(x,reference)
    for c in ("unknown",pairs.prompts("test","flat-bored")[0]):
        with pytest.raises(ValueError):
            attribute_features([c],128,"cpu")

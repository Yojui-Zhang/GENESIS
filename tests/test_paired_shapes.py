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


def test_differences_are_paired_and_train_only(pairs):
    from types import SimpleNamespace
    from study_pairs import difference_masks, difference_loss
    import torch

    rows = [SimpleNamespace(id=f"base-00-{v}-0",split="train") for v in pairs.VARIANTS]
    mask,_ = next(pairs.footprints())
    fields = torch.tensor(np.stack([pairs.make_field(mask,v) for v in pairs.VARIANTS]))
    delta = difference_masks(rows,fields)
    assert torch.equal(delta[:2],delta[2:])
    assert delta[0].sum()==5*delta[1].sum()
    pred = torch.zeros_like(fields,requires_grad=True)
    loss = difference_loss(pred,fields,delta)
    assert loss.item()==pytest.approx(.05)
    loss.backward()
    assert (pred.grad[~delta]==0).all()
    assert (pred.grad[:2][delta[:2]]>0).all()
    assert (pred.grad[2:][delta[2:]]<0).all()
    assert torch.allclose(pred.grad.abs().flatten(1).sum(1),torch.full((4,),.25))
    with pytest.raises(ValueError):
        difference_masks(rows,torch.zeros_like(fields))
    rows[0].split="val"
    with pytest.raises(ValueError):
        difference_masks(rows,fields)


def test_bore_success_requires_clearance_and_no_regression(pairs):
    from copy import deepcopy
    from study_pairs import compare_bores
    old = dict(seed=17,init="a",order="b",steps=144,parameters=25361,hit=1,
               rows=[dict(variant=v,prompt=v,status="static_pass",height=True,
                          topology=v.endswith("solid"),hit=v.endswith("solid"))
                     for v in ("flat-solid","flat-bored")],seen={"rows":[]})
    new = deepcopy(old)
    new["rows"][1].update(topology=True,hit=True,clear=False)
    new["hit"]=2
    assert not compare_bores(old,new)["improved"]
    new["rows"][1]["clear"]=True
    assert compare_bores(old,new)["improved"]
    new["rows"][0]["height"]=False
    assert not compare_bores(old,new)["improved"]
    new["rows"][0]["height"]=True
    new["seen"]["rows"].append(dict(status="unknown"))
    assert not compare_bores(old,new)["improved"]


def test_center_requires_all_four_columns_strictly_positive(pairs,tmp_path):
    from study_pairs import bore_checks
    run = {"rows":[],"seen":{"rows":[]}}
    for variant in pairs.VARIANTS:
        field = np.ones((24,24,24),dtype="<f4")
        if variant=="flat-bored":
            field[11,12,23]=0
        for group,prefix in ((run,""),(run["seen"],"seen-")):
            field.tofile(tmp_path/f"{prefix}{variant}-0.f32")
            group["rows"].append(dict(variant=variant,template=0,status="static_pass",hit=True))
    bore_checks(tmp_path,run)
    for group in (run,run["seen"]):
        assert group["hit"]==3
        assert group["rows"][2]["clear"]
        assert not group["rows"][3]["clear"]


def test_fourier_table_is_fixed_width_and_scale_matched(pairs):
    from study_pairs import GeometryConfig, SpatialPrior, fourier_coords
    import torch
    cfg = GeometryConfig(channels=8,conditioning="spatial_anchor")
    model = SpatialPrior(cfg)
    x = model.coords
    y = fourier_coords(x)
    dims = (-3,-2,-1)
    assert y.shape==x.shape and not y.requires_grad and not torch.allclose(x,y)
    assert y.mean(dims).abs().max()<1e-6
    torch.testing.assert_close(y.square().mean(dims),x.square().mean(dims))
    torch.testing.assert_close(y[:,0].transpose(1,2),y[:,1])
    model.register_buffer("coords",y,persistent=True)
    with pytest.raises(RuntimeError,match="coords"):
        SpatialPrior(cfg).load_state_dict(model.state_dict())


def test_frequency_gate_protects_both_baselines(pairs):
    from copy import deepcopy
    from study_pairs import compare_coordinates
    base = dict(seed=17,init="a",order="b",steps=144,parameters=25361,hit=0,
                field_iou=.6,rows=[dict(variant="flat-bored",prompt="a",status="static_pass",
                                        height=True,topology=False,hit=False)],seen={"rows":[]})
    candidate = deepcopy(base)
    candidate["rows"][0].update(topology=True,clear=True,hit=True)
    candidate["hit"]=1
    assert compare_coordinates(base,base,candidate)["improved"]
    stronger = dict(base,field_iou=.61)
    assert not compare_coordinates(stronger,base,candidate)["improved"]
    assert not compare_coordinates(base,stronger,candidate)["improved"]


def test_axis_loss_targets_worst_slice_only_for_bores(pairs):
    from study_pairs import difference_loss
    import torch
    pred = torch.tensor([[0.,-.1,.05,-1.],[0.,.1,-.05,1.]],requires_grad=True)
    target = torch.tensor([[1.]*4,[-1.]*4])
    mask = torch.tensor([[True,True,True,False]]*2)
    def loss(axial):
        return difference_loss(pred[:,None,None,None],target[:,None,None,None],
                               mask[:,None,None,None],axial=axial)
    original = loss(False)
    original.backward()
    old = pred.grad.clone()
    pred.grad = None
    axis = loss(True)
    axis.backward()
    assert axis.item()==pytest.approx((.2/3)*.75+.15*.25)
    torch.testing.assert_close(pred.grad[1],old[1])
    assert pred.grad[0,1]<old[0,1]<pred.grad[0,0]<0
    assert not pred.grad[:,3].any()


def test_axis_loss_averages_each_slice_and_splits_ties(pairs):
    from study_pairs import difference_loss
    import torch
    x = torch.zeros((1,1,2,1,3),requires_grad=True)
    mask = torch.tensor([[True,True,False],[False,True,False]]).reshape_as(x)
    loss = difference_loss(x,torch.ones_like(x),mask,axial=True)
    loss.backward()
    assert loss.item()==pytest.approx(.05)
    torch.testing.assert_close(x.grad[mask],torch.tensor([-5/12,-7/24,-7/24]))


def test_axis_gate_protects_wall_spill_and_global_shape(pairs):
    from study_pairs import compare_axis
    from copy import deepcopy
    base = dict(seed=17,init="a",order="b",steps=144,parameters=25361,hit=0,
                field_iou=.6,rows=[dict(variant="tall-bored",prompt="a",status="static_pass",
                                        height=True,topology=False,hit=False)],seen={"rows":[]},
                regions={h:dict(spill=1,wall_missing=0) for h in ("tall","flat")})
    candidate = deepcopy(base)
    candidate["rows"][0].update(topology=True,clear=True,hit=True)
    candidate["hit"]=1
    assert compare_axis(base,candidate)["improved"]
    for h in ("tall","flat"):
        for key in ("spill","wall_missing"):
            worse = deepcopy(candidate)
            worse["regions"][h][key]+=1
            assert not compare_axis(base,worse)["improved"]
    assert not compare_axis(base,dict(candidate,field_iou=.59))["improved"]

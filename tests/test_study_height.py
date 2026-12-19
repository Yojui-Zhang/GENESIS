from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest


@pytest.fixture
def height(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1]/"scripts"))
    import study_height
    return study_height


def slab(thickness):
    return np.broadcast_to(np.abs(np.arange(24)-11.5)-thickness/2,(24,24,24)).astype(np.float32)


def test_height_uses_single_train_factor(height):
    class Train:
        rows = [SimpleNamespace(id=f"base-{i}-flat-solid-0",split="train") for i in range(9)]
        def __getitem__(self,i):
            return None,slab(4)
    fields = {s:{"flat-solid":slab(t)} for s,t in zip(height.SEEDS,(5,6,8))}
    assert height.calibrate(Train(),fields)["scale"]==pytest.approx(.6)
    Train.rows[0].split="val"
    with pytest.raises(ValueError,match="split"):
        height.calibrate(Train(),fields)


def test_height_keeps_middle_and_identity(height):
    field = slab(6)
    assert height.span(field)==6
    result = height.resample(field,.6)
    assert height.span(result)==pytest.approx(4)
    assert result[:,:,11:13].tobytes()==field[:,:,11:13].tobytes()
    assert height.resample(field,1).tobytes()==field.tobytes()
    for invalid in (0,-1,1.1,np.nan):
        with pytest.raises(ValueError):
            height.resample(field,invalid)
    for bad in (slab(0),slab(25),slab(np.nan)):
        with pytest.raises(ValueError):
            height.span(bad)


def test_protection_even_with_better_height(height):
    row=dict(variant="flat-bored",prompt="flat",status="static_pass",
             topology=True,height=False,clear=True,hit=False)
    base=dict(seed=17,init="i",order="o",steps=144,parameters=25361,hit=0,
              field_iou=.5,rows=[row],seen={"rows":[]},
              regions={h:dict(wall_missing=0,spill=2) for h in height.HEIGHTS},
              shifted={h:dict(hit=True,status="static_pass",outside=0) for h in height.HEIGHTS})
    new=deepcopy(base)
    new["rows"][0].update(hit=True,height=True)
    new["hit"]=1
    assert height.compare_height(base,new,{})["protected"]
    assert not height.compare_height(base,new,{"flat-bored":{"xy":1}})["protected"]
    for group,key,value in (("shifted","hit",False),("shifted","outside",1),
                            ("regions","wall_missing",1),("regions","spill",3)):
        bad=deepcopy(new)
        bad[group]["flat"][key]=value
        assert not height.compare_height(base,bad,{})["protected"]
    new["seen"]["rows"].append({"status":"unknown"})
    assert not height.compare_height(base,new,{})["protected"]

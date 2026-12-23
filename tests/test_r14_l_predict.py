"""Engineering-only, no Q cases or gold, no load of model weights."""
import json
import re
from pathlib import Path
import pytest
from scripts import r14_l_predict as w
from scripts.r14_l_binding import bindings,messages

def test_span_roles_and_exact_source():
    t="All lengths are grid pitches. Pin diameter 1.314, total depth 1.146; gap 0.056."
    ann,problems=bindings(t)
    assert not problems and {a["field"]:a["milli"] for a in ann}=={"radius":657,"half_depth":573,"gap":56}
    for a in ann:
        for name,k in (("span","lex"),("cue_span","cue"),("unit_span","unit")):
            l,r=a[name];assert t[l:r]==a[k]

def test_no_fabrication_or_unknown_axis():
    t="Half-axis 1.11. The pin diameter is 0.7777 grid pitches."
    hint,issues=bindings(t)
    assert not hint and issues
    assert messages(t,"base")[0]==messages(t,"candidate")[0]

def test_reverse_explicit_axes():
    t="All distances in grid pitches; center Y=-0.875 and X=0.33."
    ann,errors=bindings(t)
    assert {a["field"]:a["milli"] for a in ann}=={"center.y":-875,"center.x":330}

def test_zh_sign_and_conflict():
    ann,err=bindings("以格為單位：孔中心 X=−0.09、Y=0.78；壁厚 0.4，壁厚 0.5。")
    assert {a["field"]:a["milli"] for a in ann}=={"center.x":-90,"center.y":780}
    assert "conflicting_field_values" in err

@pytest.mark.parametrize("text",["radius 0.3 cm", "no dimensions stated", "unknown role 6 grids", "wall 0.0012 grid"])
def test_fallback(text):
    a,issue=bindings(text);assert not a and issue
    assert messages(text,'base')[0]==messages(text,'candidate')[0]

def base_plan():
    return {"action":"create","plan":{"center":[-999,0],"axes":[1200,3000],"radius":800,"gap":260,"offset":240,"wall":699,"half_depth":875}}

@pytest.mark.parametrize("key,data",[("gap",261),("center",[True,0]),("axes",[1001,2333.0]),("radius",3001),("wall",0),("half_depth",124)])
def test_range_types_no_clipping(key,data):
    x=base_plan();x["plan"][key]=data
    with pytest.raises(ValueError):w.validate(x)

def test_grammar_accepts_all_shapes_not_missing_fields():
    for x in (base_plan(),{'action':'clarify','plan':None},{'action':'unsupported','plan':None}):
        assert w.validate(x)==x and re.fullmatch(w.PATTERN,json.dumps(x,separators=(',',':')))
    p=base_plan();del p["plan"]["gap"]
    assert not re.fullmatch(w.PATTERN,json.dumps(p,separators=(',',':')))
    with pytest.raises(ValueError):w.validate(p)

def test_strict_input_duplicate_or_extra(tmp_path):
    p=tmp_path/'data'; v={"id":"x","lang":"en","text":"synthetic"}
    p.write_bytes(w.encoded(v));rows,h=w.read_rows(p,None);assert w.read_rows(p,h)[0]==rows
    for blob in (b'{"id":"x","id":"y","lang":"en","text":"synthetic"}\n',w.encoded(v|{"group":"x"}),w.encoded(v)*2):
        p.write_bytes(blob)
        with pytest.raises(ValueError):w.read_rows(p,None)
    p.write_bytes(w.encoded(v))
    with pytest.raises(ValueError):w.read_rows(p,"0"*64)

def test_seal_timeout_never_a_clarify(tmp_path):
    rows=[{"id":i,"lang":"en","text":"synthetic"} for i in 'abc'];j=tmp_path/'journal';j.mkdir()
    for i in range(2):w.new_file(j/f'{i:02}.start',w.encoded({'id':rows[i]['id']}))
    pr={'action':'unsupported','plan':None}
    w.new_file(j/'00.done',w.encoded({'id':'a','arm':'base','status':'valid','prediction':{'id':'a',**pr},'raw':json.dumps(pr)}))
    assert w.seal(rows,'base',tmp_path,'timeout')=={'valid':1,'invalid':0,'timeout':1,'resource_error':0,'not_attempted':1}
    out=[json.loads(l) for l in (tmp_path/'predictions.jsonl').read_text().splitlines()]
    assert out[1]=={'id':'b','action':None,'plan':None} and out[2]['action'] is None
    with pytest.raises(FileExistsError):w.seal(rows,'base',tmp_path,'timeout')

def test_no_unsealed_missing_or_retyped_output(tmp_path):
    row={"id":"x","lang":"en","text":"synthetic"};j=tmp_path/'journal';j.mkdir()
    with pytest.raises(ValueError):w.seal([row],'base',tmp_path,'complete')
    w.new_file(j/'00.start',w.encoded({'id':'x'}))
    w.new_file(j/'00.done',w.encoded({'id':'x','arm':'base','status':'valid','raw':'{"action":"clarify","plan":null}','prediction':{'id':'x','action':'unsupported','plan':None}}))
    with pytest.raises(ValueError):w.seal([row],'base',tmp_path,'complete')

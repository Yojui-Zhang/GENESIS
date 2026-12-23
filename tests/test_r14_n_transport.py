"""Public engineering controls only; none are blind cases or evidence of G1/G2 quality."""
import copy
import json
import math
from pathlib import Path
import shutil
import subprocess
import sys
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"scripts"))
import r14_n_run as n


@pytest.fixture(scope="module", autouse=True)
def converter(tmp_path_factory):
    old = n.CONVERTER
    if not old.is_file():
        if not shutil.which("c++") or not Path("/usr/include/jsoncpp/json/json.h").is_file():
            pytest.skip("R14 N needs C++17 and existing jsoncpp development headers")
        n.CONVERTER = tmp_path_factory.mktemp("r14n")/"r14-n-plan"
        subprocess.run(["c++","-std=c++17","-O2",ROOT/"native/runtime/r14_n_plan.cpp","-ljsoncpp","-o",n.CONVERTER],
                       check=True)
    yield
    n.CONVERTER = old


P = dict(center=[700,-150], axes=[2750,1200], radius=810,gap=60,offset=30,wall=750,half_depth=1000)
def create(p=None, ident="public-case"):
    return dict(id=ident,action="create",plan=copy.deepcopy(P) if p is None else p)
def out(x, seed=17):
    return n.transport(x if isinstance(x,bytes) else n.encoded(x),seed)[0][-1]


def test_example():
    req = out(create())["request"]
    assert req == dict(format="section-request-v1",profile="scaled",height="flat",detail="adaptive",seed=17,
        original_first=True,center=[.7,-.15],axes=[2.75,1.2],pin=dict(guide=True,radius=.81,gap=.09,growth=0.),
        wall=dict(guide=True,allowance=1.,measure_first=True,minimum=.75,half_depth=1.))


def test_whole_distances_have_direct_request_byte_types():
    req=out(create())["request"]
    assert type(req["wall"]["half_depth"]) is type(req["wall"]["allowance"]) is float
    assert type(req["pin"]["growth"]) is float
    assert b'"growth":0.0' in n.encoded(req) and b'"allowance":1.0' in n.encoded(req)


def test_axes_sign_diameter_and_milli():
    # Protocol receives exact radii. The author of a 2.622-grid diameter supplies 1311 milligrid.
    p = dict(P, center=[-999,1],axes=[1000,2999],radius=2622//2, wall=101,half_depth=125)
    req = out(create(p),43)["request"]
    assert req["center"] == [-.999,.001] and req["axes"] == [1,2.999] and req["seed"]==43
    assert req["pin"]["radius"] == 1.311 and req["pin"]["growth"]==.35
    assert req["wall"]["half_depth"] == .125 and req["wall"]["minimum"] == .101


def test_growth_exact_under_cap():
    p = dict(P,radius=1257, gap=23, offset=41, axes=[1200,2100])
    pin = out(create(p))["request"]["pin"]
    assert pin["gap"] == .064 and pin["growth"] == pytest.approx(1.321/math.cos(math.pi/48)-1.2,abs=1e-15)


@pytest.mark.parametrize("key,value",[
    ("center",[1001,0]),("center",[-1001,0]),("axes",[1000,3001]),("axes",[1000]),
    ("radius",True),("radius",810.0),("radius",0),("radius",3001),("gap",-1),
    ("offset",441),("wall",99),("half_depth",124),("half_depth",1501),("radius",None),
    ("radius","810"),("wall",2**99)])
def test_invalid_numeric(key,value):
    assert out(create(dict(P, **{key:value})))["status"] == "NO_CALL"


@pytest.mark.parametrize("change",["extra_position","unknown_key","missing_value","missing_top","null_create",
    "bad_action","noncreate_with_plan","extra_path","missing_id","bool_id"])
def test_invalid_structure(change):
    row = create()
    if change == "extra_position": row["plan"]["center"].append(7)
    elif change == "unknown_key": row["plan"]["force"]=5
    elif change == "missing_value": del row["plan"]["wall"]
    elif change == "missing_top": del row["action"]
    elif change == "null_create": row["plan"]=None
    elif change == "bad_action": row["action"]="repair"
    elif change == "noncreate_with_plan": row["action"]="clarify"
    elif change == "extra_path": row["path"]="../../not-an-output"
    elif change == "missing_id": del row["id"]
    else: row["id"]=True
    assert out(row)["status"] == "NO_CALL"


@pytest.mark.parametrize("action",["clarify","unsupported"])
def test_noncreate(action):
    val=out(dict(id="case",action=action,plan=None))
    assert val["status"]=="NO_CALL" and val["reason"]==action and val["request"] is None


@pytest.mark.parametrize("mut",[
    lambda x:x.replace(b'"wall":750',b'"wall":750,"wall":750'),
    lambda x:x.replace(b'"radius":810',b'"radius":NaN'),lambda x:x + b" {}",
    lambda x:x.replace(b'"wall":750',b'"wall":750,'),lambda x:b"/* ignored? */"+x])
def test_bad_json(mut):
    assert out(mut(n.encoded(create()).strip()))["status"]=="NO_CALL"


def test_duplicate_ids_all_no_call():
    raw=n.encoded(create())+n.encoded(dict(id="public-case",action="clarify",plan=None))
    assert [r[-1]["reason"] for r in n.transport(raw,29)] == ["duplicate_id","duplicate_id"]


def test_allowlisted_seed():
    with pytest.raises(n.EvidenceError,match="unsupported_seed"): out(create(),999)
    sp=subprocess.run([n.CONVERTER,"18"],input=n.encoded(create()),capture_output=True)
    assert sp.returncode==2 and not sp.stdout


def test_complete_batch_accounting():
    raw=n.encoded(create(ident="a"))+b"\xff\n"+n.encoded(dict(id="b",action="clarify",plan=None))
    rows=n.transport(raw,43)
    assert [(x[2],x[3]["status"]) for x in rows] == [("a","REQUEST"),(None,"NO_CALL"),("b","NO_CALL")]


@pytest.mark.parametrize("field,lexeme,allowed",[("gap","-0",True),("gap","-0.0",False),
    ("center","[-0,0]",True),("center","[-0.0,0]",False)])
def test_signed_zero_lexemes(field,lexeme,allowed):
    doc=n.encoded(create())
    old=b'"gap":60' if field=="gap" else b'"center":[700,-150]'
    doc=doc.replace(old,('"'+field+'":'+lexeme).encode())
    z=out(doc)
    assert (z["status"]=="REQUEST")==allowed
    if allowed:
        if field=="gap": assert z["request"]["pin"]["gap"]==.03
        else: assert z["request"]["center"]==[0.,0.]

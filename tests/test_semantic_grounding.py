"""Independent scorer and isolation controls. No registered prompts, old held-out files or real model."""
import copy
import json
import pytest
from scripts import study_semantic_grounding as s
from genesis_lite.world.contracts import World,Object
from genesis_lite.world.registry import builtin
from genesis_lite.planning import compile_plan


def engineering_world():
    return World(definitions=builtin(),objects=[Object(id=n,kind="box",position=(x,0.,.5),dynamic=False) for n,x in (("quill",-4.),("moss",4.))])


def ph(kind="box",anchor="quill",rel="above"):
    return {"mode":"append","groups":[{"kind":kind,"count":1,"relation":rel,"anchor":anchor,
            "material":"smooth clay","scale":[1.,1.,1.],"color":[1.,0.,0.],"dynamic":False}]}


def one(expect=None,actual=None,status="valid",family="W",cell=0,raw=None):
    r={"id":"engineering","prompt":"Engineering-only fixture, not a study prompt.","world":engineering_world().model_dump(mode="json")}
    k=dict(id="engineering",expected=expect or ph(),family=family,cell=cell,language="en")
    act=actual if actual is not None else ph()
    out=dict(id="engineering",status=status,plan=act if status=="valid" else None,raw=json.dumps(act) if raw is None else raw,
             json_valid=status=="valid",schema_valid=status=="valid",compile_valid=status=="valid",
             prompt_tokens=None,generated_tokens=None,ended_eos=None,hit_token_cap=None)
    return s.score_row(r,k,out)


def test_true_compile_and_independent_geometric_witness():
    report,plan=one()
    assert report["core"] and report["full_exact"] and report["requested_geometry"]["requested_geometry"]
    assert report["requested_geometry"]["existing_world_exact"] and report["requested_geometry"]["new_count"]==1
    assert report["requested_geometry"]["max_abs_m"]<=1e-8


def test_valid_but_wrong_anchor_fails_semantics_and_geometry_not_syntax():
    r,_=one(actual=ph(anchor="moss"))
    assert r["original_neural_valid"] and not r["core"] and not r["full_exact"]
    assert r["original_compare_plan"]["attributes_correct"] and not r["original_compare_plan"]["relations_correct"]
    assert r["requested_geometry"]["existing_world_exact"] and not r["requested_geometry"]["requested_geometry"]


def test_attribute_error_with_correct_anchor_differs_from_original_relation_score():
    notblue=ph();notblue["groups"][0]["color"]=[0,0,1]
    v,_=one(actual=notblue)
    assert v["core"] and not v["full_exact"] and not v["original_compare_plan"]["relations_correct"]


def test_rounding_is_original_three_decimals_no_new_tolerance():
    a=ph();a["groups"][0]["color"][0]=.9999;v,_=one(actual=a);assert v["full_exact"]
    a["groups"][0]["color"][0]=.996;v,_=one(actual=a);assert not v["full_exact"] and v["core"]


@pytest.mark.parametrize("rel",["left","right","above","front","behind"])
def test_compiler_and_independent_gap_all_supported_axes(rel):
    r,_=one(expect=ph(rel=rel),actual=ph(rel=rel));assert r["core"] and r["requested_geometry"]["requested_geometry"]


def test_raw_missing_key_bad_json_nonexistent_anchor_or_excess_objects():
    with pytest.raises(ValueError):one(raw="{")
    missing=ph();del missing["groups"][0]["scale"]
    with pytest.raises(ValueError,match="no Pydantic defaults"):one(raw=json.dumps(missing))
    with pytest.raises(ValueError,match="anchor"):one(actual=ph(anchor="absent"))
    too_many=ph();too_many["groups"][0]["count"]=2049
    with pytest.raises(ValueError,match="budget"):one(actual=too_many)
    with pytest.raises(ValueError,match="disagree"):one(actual=ph(),raw=json.dumps(ph(kind="sphere")))
    r,_=one(raw="broken",status="invalid");assert r["original_neural_valid"] is False and not r["full_exact"]


@pytest.mark.parametrize("fam,second",[("W",ph(anchor="moss")),("K",ph(kind="sphere")),("T",ph(rel="right"))])
def test_never_reward_constant_plan_on_changed_pair(fam,second):
    l=one(expect=ph(),actual=ph(),family=fam);r=one(expect=second,actual=ph(),family=fam,cell=1)
    pair=s.paired_pair([l[0],r[0]],[l[1],r[1]],fam)
    assert not pair["core"]["both_correct_and_right_change"] and not pair["full_exact"]["both_correct_and_right_change"]


def test_two_equivalent_but_wrong_paraphrases_not_success():
    l=one(expect=ph(),actual=ph(anchor="moss"),family="P");r=one(expect=ph(),actual=ph(anchor="moss"),family="P",cell=1)
    p=s.paired_pair([l[0],r[0]],[l[1],r[1]],"P")
    assert p["core"]["observable_change_or_invariance"] and not p["core"]["both_correct_and_right_change"]
    p=s.paired_pair([one(status="invalid")[0],one(status="invalid")[0]],[None,None],"P")
    assert not p["core"]["upper"]


def test_positive_change_and_invariance_require_both_correct():
    for fam,second in (("W",ph(anchor="moss")),("K",ph(kind="sphere")),("T",ph(rel="right")),("P",ph())):
        l=one(expect=ph(),actual=ph(),family=fam);r=one(expect=second,actual=second,family=fam,cell=1)
        p=s.paired_pair([l[0],r[0]],[l[1],r[1]],fam);assert p["core"]["lower"]==p["full_exact"]["lower"]==1


def test_missing_rows_bounds_not_synthetic_wrong_responses():
    v=one()[0];bad,_=one(status="invalid");late,_=one(status="timeout");miss,_=one(status="not_attempted")
    a=s.rates([v,bad,late,miss]);assert a["denominator"]==4 and a["conclusive_valid_or_invalid"]==2
    m=a["estimated_full_plan_successes_not_a_generalization_rate"]["core"];assert (m["lower"],m["upper"])==(.25,.75)
    p=s.paired_pair([v,miss],[s.strict_plan(ph()),None],"P");assert (p["core"]["lower"],p["core"]["upper"])==(0,1)
    p=s.paired_pair([bad,miss],[None,None],"P");assert p["core"]["upper"]==0


def blank(i):
    return dict(id=i,status="not_attempted",plan=None,raw=None,prompt_tokens=None,generated_tokens=None,
                ended_eos=None,hit_token_cap=None,json_valid=None,schema_valid=None,compile_valid=None)


_fixture_lock=None
def holder(tmp):
    global _fixture_lock
    root=tmp/"arms";des=tmp/"inputs";root.mkdir();des.mkdir();(des/"public").mkdir();(des/"judge").mkdir()
    items=[{"id":f"{i:024x}","prompt":"A separate harmless fixture "+str(i),"world":{}} for i in range(16)]
    public=des/"public"/"rows.jsonl";s.put(public,b"".join(map(s.encode,items)));ph=s.hf(public);worker="a"*64
    g=des/"judge"/"gold.json";s.dump(g,{"not":"the registered answer set"})
    cm=des/"commitments.json";s.dump(cm,dict(public_sha256=ph,gold_sha256=s.hf(g)))
    if _fixture_lock is None:_fixture_lock=s.local_sources()
    s.dump(root/"sources.json",dict(scoring_and_local_source_closure=_fixture_lock,prediction_preflight={"lock_sha256":worker}))
    anchors={"public_sha256":ph,"worker_lock_sha256":worker,"combined_source_sha256":s.hf(root/"sources.json"),"arms":{}}
    for a in s.ARMS:
        f=root/a;f.mkdir()
        s.dump(f/"run.json",dict(arm=a,public_sha256=ph,lock_sha256=worker,ids=[x["id"] for x in items],token_budget=4096,object_budget=2048,max_new_tokens=256))
        rh=s.hf(f/"run.json")
        rr=[dict(blank(i["id"]),index=j,arm=a,run_sha256=rh,input_sha256=s.sha(s.encode(i)),world_sha256=s.sha(s.encode(i["world"])),prompt_sha256=s.sha(i["prompt"].encode())) for j,i in enumerate(items)]
        pred={"arm":a,"public_sha256":ph,"lock_sha256":worker,"rows":rr}
        s.dump(f/"predictions.json",pred);seal={"arm":a,"public_sha256":ph,"lock_sha256":worker,"rows":16,"predictions_sha256":s.hf(f/"predictions.json"),"run_sha256":rh}
        s.dump(f/"seal.json",seal);anchors["arms"][a]={"seal_sha256":s.hf(f/"seal.json"),"predictions_sha256":seal["predictions_sha256"]}
    s.dump(root/"independent-seals.json",anchors)
    return root,des,items,ph,worker,anchors


@pytest.mark.parametrize("bad",["duplicate","missing","swapped","public","outside_hash","row_hash","extra_expected"])
def test_seal_refuses_contamination_or_incomplete_arm(tmp_path,bad):
    root,des,p,ph,w,anchors=holder(tmp_path);base=root/"base";v=s.load(base/"predictions.json")
    if bad=="extra_expected":
        target=des/"public"/"rows.jsonl";p[0]["expected"]="not visible";target.write_bytes(b"".join(map(s.encode,p)))
        with pytest.raises(ValueError,match="public schema"):s.read_public(target)
        return
    if bad=="outside_hash":anchors["arms"]["base"]["predictions_sha256"]="c"*64
    else:
        if bad=="duplicate":v["rows"][5]=v["rows"][0]
        if bad=="missing":v["rows"].pop()
        if bad=="row_hash":v["rows"][0]["world_sha256"]="4"*64
        if bad=="swapped":v["arm"]="adapter"
        if bad=="public":v["public_sha256"]="b"*64
        (base/"predictions.json").write_bytes(s.encode(v));seal=s.load(base/"seal.json");seal["predictions_sha256"]=s.hf(base/"predictions.json")
        (base/"seal.json").write_bytes(s.encode(seal));anchors["arms"]["base"]={"seal_sha256":s.hf(base/"seal.json"),"predictions_sha256":seal["predictions_sha256"]}
    with pytest.raises(ValueError):s.sealed_arm(root,"base",p,ph,w,anchors["arms"]["base"])


def test_never_read_gold_before_verifying_both_seals(tmp_path,monkeypatch):
    root,des,p,ph,w,anchors=holder(tmp_path)
    (root/"adapter"/"predictions.json").write_bytes(b"wrong")
    old=s.hf
    def checked(path):
        assert path.name!="gold.json","judge opened gold early"
        return old(path)
    monkeypatch.setattr(s,"hf",checked)
    with pytest.raises(ValueError,match="external prediction"):s.score(root,des,s.hf(des/"commitments.json"),w)


def test_gold_integrity_checked_only_after_both_seals(tmp_path):
    root,des,p,ph,w,anchors=holder(tmp_path)
    (des/"judge"/"gold.json").write_text("tampered")
    with pytest.raises(ValueError,match="gold SHA mismatch"):s.score(root,des,s.hf(des/"commitments.json"),w)


def test_generator_does_not_get_parent_environment_or_judge_paths(monkeypatch):
    monkeypatch.setenv("G1A_FROZEN_DIR","unexpected-private-path");monkeypatch.setenv("G1A_DESIGN_SHA256","irrelevant")
    env=s.clean_env()
    assert "G1A_FROZEN_DIR" not in env and "G1A_DESIGN_SHA256" not in env and env["HF_HUB_OFFLINE"]=="1" and env["CUDA_VISIBLE_DEVICES"]==""

def test_changed_judge_is_refused_before_opening_gold(tmp_path,monkeypatch):
    root,des,p,ph,w,anchors=holder(tmp_path)
    old=s.hf
    def guarded(path):
        assert path.name!="gold.json","judge opened gold with a different scoring rule"
        return old(path)
    monkeypatch.setattr(s,"hf",guarded);monkeypatch.setattr(s,"local_sources",lambda:{"not":"the pre-generation source"})
    with pytest.raises(ValueError,match="source changed"):s.score(root,des,s.hf(des/"commitments.json"),w)

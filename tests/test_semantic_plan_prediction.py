"""G1a worker engineering only: no registered question, old dataset, or language-model weights."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import torch

from genesis_lite.language import LanguageModel
from genesis_lite.world.contracts import Object, World
from genesis_lite.world.registry import builtin
from scripts import predict_semantic_plans as s


FAKE_LOCK="d"*64


def make_public(p,count=2,extra=None):
    # Independent disposable public fixture. Nothing here supplies a scored answer or a family key.
    w=World(definitions=builtin(),objects=[Object(id="cedar",kind="box",position=(0,0,.5),dynamic=False)])
    rows=[{"id":f"fixture_{i}","prompt":"An engineering-only public phrase "+str(i),
           "world":w.model_dump(mode="json")} for i in range(count)]
    if extra:extra(rows)
    p.write_bytes(b"".join(s.enc(x) for x in rows))
    return s.file_sha(p)


def plan_text(**changes):
    group=dict(kind="sphere",count=1,relation="above",anchor="cedar",color=[.25,.5,.75],
               scale=[.5,.5,.5],material="test ceramic",dynamic=False)
    group.update(changes)
    return json.dumps({"mode":"append","groups":[group]},indent=1)


class TinyGenerator:
    generation_config=SimpleNamespace(eos_token_id=[7,8])
    def __init__(self):self.calls=[]
    def generate(self,**kw):
        self.calls.append(kw)
        return torch.tensor([[3,4,5,21,22,7]],dtype=torch.int64)


class Toy:
    # Real production plan, including validator/compile, with a tiny preordained engineering decoder.
    plan=LanguageModel.plan
    teacher=False
    device="engineering-synthetic"
    parameters=None
    def __init__(self,script):
        self.model=TinyGenerator();self.tokenizer=SimpleNamespace(eos_token_id=7);self.script=iter(script)
        self.seen=[];self.closed=False;self.callbacks=[]
    def structured(self,msgs,schema):
        self.seen.append((msgs,schema))
        callback=lambda i,j:[7]
        self.callbacks.append(callback)
        x=torch.tensor([[3,4,5]])
        self.model.generate(input_ids=x,attention_mask=torch.ones_like(x),do_sample=False,max_new_tokens=256,
                            prefix_allowed_tokens_fn=callback,pad_token_id=7)
        action=next(self.script)
        if isinstance(action,BaseException):raise action
        return action
    def close(self):self.closed=True


def perform(tmp_path,script,*,arm="base",name="output"):
    public=tmp_path/"public.jsonl"
    if not public.is_file():make_public(public,len(script))
    h=s.file_sha(public);toy=Toy(script);out=tmp_path/name
    r=s.run_batch(public,out,arm,h,FAKE_LOCK,count=len(script),make=lambda _arm:toy,
                  check_lock=lambda:{"lock_sha256":FAKE_LOCK})
    doc=s.read_json(out/"predictions.json")
    return r,doc,toy,out


def test_no_gold_real_plan_compiler_and_unaltered_observation(tmp_path):
    original=plan_text();receipt,doc,toy,out=perform(tmp_path,[original,original])
    assert not (tmp_path/"gold").exists() and toy.closed
    assert receipt["predictions_sha256"]==s.file_sha(out/"predictions.json")
    assert [r["id"] for r in doc["rows"]]==["fixture_0","fixture_1"]
    assert len(toy.model.calls)==2 and all(c["prefix_allowed_tokens_fn"] is cb
                                          for c,cb in zip(toy.model.calls,toy.callbacks,strict=True))
    for row,(msg,_),kw in zip(doc["rows"],toy.seen,toy.model.calls,strict=True):
        assert row["status"]=="valid" and row["plan"]["groups"][0]["anchor"]=="cedar"
        assert row["raw"]==original and row["json_valid"] and row["schema_valid"] and row["compile_valid"]
        assert row["prompt_tokens"]==3 and row["generated_tokens"]==3 and row["ended_eos"] and not row["hit_token_cap"]
        assert row["token_stop"]=="eos" and row["do_sample_observed"] is False and row["grammar_callback_observed"]
        assert [v["role"] for v in msg]==["system","user"] and len(msg)==2
        assert msg[1]["content"].startswith("An engineering-only")
        assert "fixture_" not in str(msg) and "expected" not in msg[1]["content"]
        assert kw["max_new_tokens"]==256 and not kw["do_sample"] and torch.equal(kw["input_ids"],torch.tensor([[3,4,5]]))
    assert "generate" not in vars(toy.model) and "structured" not in vars(toy)
    assert {"seal.json","predictions.json","records","run.json","model-ready.json"}<=set(x.name for x in out.iterdir())


@pytest.mark.parametrize("raw,st,j,shape,compiled",[
    ("[","json",False,None,None),
    ('{"mode":"append","groups":[{"kind":"box"}]}',"schema",True,False,None),
    ('{"mode":"append","groups":"wrong"}',"schema",True,False,None),
    (plan_text(anchor="nonexistent"),"compile",True,True,False),
    (plan_text(kind="unregistered_fixture"),"compile",True,False,False),
    (plan_text(count=2049),"compile",True,True,False),
])
def test_original_failures_are_not_resampled_or_default_filled(tmp_path,raw,st,j,shape,compiled):
    _,doc,toy,_=perform(tmp_path,[raw])
    r=doc["rows"][0]
    assert len(toy.model.calls)==1 and r["status"]=="invalid" and r["plan"] is None and r["raw"]==raw
    assert r["error"]["stage"]==st and r["json_valid"] is j and r["schema_valid"] is shape and r["compile_valid"] is compiled


@pytest.mark.parametrize("bad",["gold","family","duplicate","hidden_nested","private_agent","missing","duplicate_key"])
def test_bad_public_rejected_before_model_or_source_load(tmp_path,bad):
    p=tmp_path/"p";h=make_public(p,2)
    rows=[json.loads(x) for x in p.read_text().splitlines()]
    if bad=="gold":rows[0]["expected"]={"concealed":"not allowed"}
    elif bad=="family":rows[1]["family"]="not public"
    elif bad=="duplicate":rows[1]["id"]=rows[0]["id"]
    elif bad=="hidden_nested":rows[1]["world"]["answer_key"]="not valid world"
    elif bad=="private_agent":rows[1]["world"]["objects"][0]["agent"]={"mode":"idle","memory":["fixture marker"]}
    elif bad=="missing":rows.pop()
    blob=b"".join(s.enc(x) for x in rows)
    if bad=="duplicate_key":blob=blob.replace(b'{"id":',b'{"id":"ignored","id":',1)
    p.write_bytes(blob);h=s.file_sha(p)
    def forbidden(*args):pytest.fail("rejected input reached even the model/asset gate")
    with pytest.raises(ValueError):
        s.run_batch(p,tmp_path/"out","base",h,FAKE_LOCK,count=2,make=forbidden,check_lock=forbidden)
    assert not (tmp_path/"out").exists()


@pytest.mark.parametrize("nout,eos,cap,tag",[
 (3,7,False,"eos"),(3,6,False,"other_or_unknown"),(256,7,True,"cap_and_eos"),(256,6,True,"cap_without_eos"),
])
def test_direct_token_lengths_not_reencoded(nout,eos,cap,tag):
    ret=torch.zeros(1,3+nout,dtype=torch.long);ret[0,-1]=eos
    got=s.trace_token_output(ret,{"prompt_tokens":3,"max_new_tokens_observed":256},TinyGenerator(),SimpleNamespace(eos_token_id=7))
    assert got["generated_tokens"]==nout and got["hit_token_cap"] is cap and got["token_stop"]==tag


def test_kill_between_rows_preserves_inflight_outputs_and_pending_denominator(tmp_path):
    p=tmp_path/"p";h=make_public(p,3);out=tmp_path/"arm";toy=Toy([plan_text(),KeyboardInterrupt(),plan_text()])
    with pytest.raises(KeyboardInterrupt):
        s.run_batch(p,out,"adapter",h,FAKE_LOCK,count=3,make=lambda _:toy,check_lock=lambda:{"lock_sha256":FAKE_LOCK})
    assert not (out/"seal.json").exists() and toy.closed and len(toy.model.calls)==2
    data=s.read_public(p,h,3)
    with pytest.raises(ValueError,match="incomplete"):
        s.seal_batch(data,out,"adapter",h,FAKE_LOCK,"complete")
    r=s.seal_batch(data,out,"adapter",h,FAKE_LOCK,"timeout")
    assert r==s.seal_batch(data,out,"adapter",h,FAKE_LOCK,"timeout") and r["rows"]==3
    rr=s.read_json(out/"predictions.json")["rows"]
    assert [x["status"] for x in rr]==["valid","timeout","not_attempted"]
    assert rr[1]["generated_tokens"]==3 and rr[1]["raw"] is None and rr[1]["compile_valid"] is None
    assert rr[2]["generated_tokens"] is None and rr[2]["elapsed_s"] is None


def test_kill_inside_generate_does_not_invent_output_length(tmp_path):
    p=tmp_path/"p";h=make_public(p,1);out=tmp_path/"arm";toy=Toy([plan_text()])
    def interrupt(**kw):raise KeyboardInterrupt()
    toy.model.generate=interrupt
    with pytest.raises(KeyboardInterrupt):
        s.run_batch(p,out,"base",h,FAKE_LOCK,count=1,make=lambda _:toy,check_lock=lambda:{"lock_sha256":FAKE_LOCK})
    s.seal_batch(s.read_public(p,h,1),out,"base",h,FAKE_LOCK,"resource")
    r=s.read_json(out/"predictions.json")["rows"][0]
    assert r["status"]=="interrupted" and r["prompt_tokens"]==3 and r["generated_tokens"] is None and r["plan"] is None


def test_arm_swap_working_record_swap_and_hash_mismatch_do_not_seal(tmp_path):
    _,_,_,a=perform(tmp_path,[plan_text()],arm="base",name="a")
    _,_,_,b=perform(tmp_path,[plan_text()],arm="adapter",name="b")
    p=tmp_path/"public.jsonl";h=s.file_sha(p);d=s.read_public(p,h,1)
    with pytest.raises(ValueError,match="identity"):
        s.seal_batch(d,a,"adapter",h,FAKE_LOCK,"complete")
    with pytest.raises(ValueError,match="identity"):
        s.seal_batch(d,a,"base",h,"e"*64,"complete")
    (a/"records/00.done.json").write_bytes((b/"records/00.done.json").read_bytes())
    with pytest.raises(ValueError,match="arm mismatch"):
        s.seal_batch(d,a,"base",h,FAKE_LOCK,"complete")


def test_stale_inputs_and_existing_destinations_not_consumed(tmp_path):
    p=tmp_path/"public.jsonl";h=make_public(p,1);existing=tmp_path/"exists";existing.mkdir()
    def forbidden(*_):pytest.fail("unexpected model load")
    with pytest.raises(ValueError,match="public input anchor"):
        s.run_batch(p,tmp_path/"x","base","a"*64,FAKE_LOCK,count=1,make=forbidden)
    with pytest.raises(ValueError,match="worker/asset anchor"):
        s.run_batch(p,tmp_path/"x","base",h,FAKE_LOCK,count=1,make=forbidden,check_lock=lambda:{"lock_sha256":"forged"})
    with pytest.raises(FileExistsError):
        s.run_batch(p,existing,"base",h,FAKE_LOCK,count=1,make=forbidden,check_lock=lambda:{"lock_sha256":FAKE_LOCK})


def test_before_first_attempt_no_partial_plan_or_fake_errors(tmp_path):
    p=tmp_path/"p";h=make_public(p,2);out=tmp_path/"out"
    def load_stop(_):raise MemoryError("engineering fixture")
    with pytest.raises(MemoryError):
        s.run_batch(p,out,"base",h,FAKE_LOCK,count=2,make=load_stop,check_lock=lambda:{"lock_sha256":FAKE_LOCK})
    se=s.seal_batch(s.read_public(p,h,2),out,"base",h,FAKE_LOCK,"resource")
    assert se["rows"]==2 and not s.read_json(out/"worker-error.json")["model_ready"]
    assert [r["status"] for r in s.read_json(out/"predictions.json")["rows"]]==["not_attempted"]*2


def test_receipt_distinguishes_raw_schema_type_from_pydantic_coercion(tmp_path):
    # The fake bypasses the real decoding grammar deliberately. Do not silently
    # upgrade the raw string into a JSON boolean when reporting the schema.
    r0=plan_text(dynamic="false");_,doc,toy,_=perform(tmp_path,[r0])
    r=doc["rows"][0]
    assert r["json_valid"] and r["schema_valid"] is False and r["raw"]==r0
    assert r["status"]=="valid" and r["compile_valid"] and r["plan"]["groups"][0]["dynamic"] is False

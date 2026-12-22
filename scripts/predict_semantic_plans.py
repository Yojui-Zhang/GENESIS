"""G1a prediction side only. No answers, families, scorer, old examples or network.
One local CPU model/process, one original LanguageModel.plan call per attempted row.
"""
import argparse
import hashlib
import json
import os
import re
import struct
import sys
import time
from importlib import metadata
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
BASE=ROOT/"models/qwen3-0.6b"
ADAPTER=ROOT/"workspace/semantic-s33Pfqma/adapter"
REV="c1899de289a04d12100db370d81485cdf75e47ca"
PROTO="591a8cbee79819a67d972ab36d9216ad3d7ae47fe6f0ee4143cb8b9a31e759e8"
BASE_SHA="f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b"
ADAPTER_SHA="8ec7e3449496544a1be73eb76468c2d1672850d9b5cccfe9dba8c41d9f196dbe"
ADAPTER_CFG="7b2bca73f7144f02d3b38353838e20f8cce397febd332adee937f81e4f7a7360"
TEMPLATE="a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8"
SOURCES=("docs/G1A_PROTOCOL.md","scripts/predict_semantic_plans.py","genesis_lite/__init__.py",
         *("genesis_lite/"+p+".py" for p in ("config","language","planning","memory","training",
             "materials","schema","io","world/__init__","world/autonomy","world/contracts","world/geometry",
             "world/registry","world/mesh","world/sdf")))
BFILES=("config.json","generation_config.json","merges.txt","model.safetensors","snapshot.json",
        "tokenizer.json","tokenizer_config.json","vocab.json")
AFILES=("adapter_config.json","adapter_model.safetensors")
VERS=("torch","transformers","accelerate","peft","lm-format-enforcer","safetensors","numpy","pydantic","psutil")
ARMS=("base","adapter")
ROW_FIELDS=("raw","plan","error","prompt_tokens","generated_tokens","ended_eos","hit_token_cap",
            "token_stop","prompt_token_sha256","json_valid","schema_valid","compile_valid","elapsed_s")


def need(ok,msg):
    if not ok:raise ValueError(msg)


def enc(x):
    return (json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n").encode()


def sha(b):return hashlib.sha256(b).hexdigest()


def file_sha(p):
    with Path(p).open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()


def read_json(p):
    return json.loads(Path(p).read_bytes())


def atomic_new(p,obj):
    """Publish one immutable record; an interrupted private .partial is not a completed record."""
    p=Path(p);tmp=p.with_name(p.name+f".{os.getpid()}.partial")
    with tmp.open("xb") as f:
        f.write(enc(obj));f.flush();os.fsync(f.fileno())
    try:os.link(tmp,p)
    finally:tmp.unlink()


def once_or_same(p,obj):
    if p.exists():need(p.is_file() and not p.is_symlink() and p.read_bytes()==enc(obj),"conflicting existing seal")
    else:atomic_new(p,obj)


def preflight():
    """No torch/transformers import, tokenizer instantiation or model/answer load."""
    assets={}
    for label,folder,names in (("base",BASE,BFILES),("adapter",ADAPTER,AFILES)):
        for name in names:
            p=folder/name
            need(p.is_file() and not p.is_symlink(),"missing pinned local asset")
            assets[label+"/"+name]={"bytes":p.stat().st_size,"sha256":file_sha(p)}
    need(assets["base/model.safetensors"]=={"bytes":1503300328,"sha256":BASE_SHA} and
         assets["adapter/adapter_model.safetensors"]=={"bytes":9204512,"sha256":ADAPTER_SHA} and
         assets["adapter/adapter_config.json"]["sha256"]==ADAPTER_CFG,"wrong pretrained or supervised asset")
    snap=read_json(BASE/"snapshot.json")
    need(snap.get("sha")==REV and snap.get("id")=="Qwen/Qwen3-0.6B","wrong base snapshot")
    template=read_json(BASE/"tokenizer_config.json")["chat_template"]
    need(type(template)is str and sha(template.encode())==TEMPLATE,"wrong base tokenizer chat template")
    prod={n:file_sha(ROOT/n) for n in sorted(SOURCES)}
    need(prod["docs/G1A_PROTOCOL.md"]==PROTO,"protocol changed")
    body={"schema":"g1a.worker-lock.v1","assets":assets,"versions":{v:metadata.version(v) for v in VERS},
          "production_sources":prod,"base_revision":REV,"template_sha256":TEMPLATE,
          "python":sys.version.split()[0]}
    return {**body,"lock_sha256":sha(enc(body))}


def no_duplicate_keys(pairs):
    data={}
    for k,v in pairs:
        need(k not in data,"duplicate JSON key")
        data[k]=v
    return data


def read_public(path,anchor,count):
    from genesis_lite.world.contracts import World
    p=Path(path)
    need(p.is_file() and not p.is_symlink() and p.stat().st_size<=8*1024**2,"bad public input")
    blob=p.read_bytes();need(sha(blob)==anchor,"public input anchor mismatch")
    lines=blob.splitlines();need(len(lines)==count and count>0,"wrong public row count")
    result=[];used=set()
    for line in lines:
        v=json.loads(line,object_pairs_hook=no_duplicate_keys)
        need(type(v)is dict and set(v)=={"id","prompt","world"},"only id, prompt and public world are allowed")
        key=v["id"];prompt=v["prompt"]
        need(type(key)is str and re.fullmatch(r"[A-Za-z0-9_-]{1,64}",key) is not None and
             key not in used and type(prompt)is str and bool(prompt.strip()) and len(prompt)<=20000 and
             type(v["world"])is dict,"invalid/duplicate public row")
        world=World.model_validate(v["world"])
        need(all(o.agent is None for o in world.objects),"agent-private state is not public input")
        used.add(key);result.append((key,prompt,world,sha(enc(v)),sha(enc(v["world"]))))
    return result


def set_offline():
    for k in ("OMP_NUM_THREADS","MKL_NUM_THREADS","OPENBLAS_NUM_THREADS","NUMEXPR_NUM_THREADS",
              "BLIS_NUM_THREADS","VECLIB_MAXIMUM_THREADS"):os.environ[k]="1"
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_DATASETS_OFFLINE="1",
                      HF_HUB_DISABLE_TELEMETRY="1",TOKENIZERS_PARALLELISM="false",CUDA_VISIBLE_DEVICES="")
    aff=sorted(os.sched_getaffinity(0))[:2];need(aff,"empty CPU affinity")
    os.sched_setaffinity(0,aff)


def local_planner(arm):
    import torch
    from genesis_lite.config import Settings
    from genesis_lite.schema import MemoryConfig
    from genesis_lite.language import LanguageModel
    torch.set_num_threads(1);torch.set_num_interop_threads(1)
    st=Settings(memory=MemoryConfig(device="cpu",precision="fp32",cpu_fallback=False,max_ram_mib=6144),
                object_budget=2048,token_budget=4096,output_tokens=256)
    lm=LanguageModel(BASE,st,ADAPTER if arm=="adapter" else None,teacher=False,allow_offload=False,training=False,quant4=False)
    need(lm.device.type=="cpu" and not lm.teacher and not lm.model.training and not lm.quant4,
         "not the preregistered inference device or mode")
    ps={p.dtype for p in lm.model.parameters() if p.is_floating_point()}
    need(ps=={torch.float32} and all(p.device.type=="cpu" for p in lm.model.parameters()),"non-FP32/CPU weights")
    return lm


def blankrow(i,item):
    key,prompt,_,input_sha,wsha=item
    return {"index":i,"id":key,"input_sha256":input_sha,"world_sha256":wsha,
            "prompt_sha256":sha(prompt.encode()),**{k:None for k in ROW_FIELDS}}


def trace_token_input(args,kw):
    x=kw.get("input_ids")
    if x is None and args:x=args[0]
    need(x is not None and len(x.shape)==2 and x.shape[0]==1,"unobserved input tensor")
    ids=x[0].detach().cpu().tolist()
    raw=struct.pack("<"+"q"*len(ids),*ids)
    return {"prompt_tokens":len(ids),"prompt_token_sha256":sha(raw),
            "max_new_tokens_observed":int(kw["max_new_tokens"]),"do_sample_observed":bool(kw["do_sample"]),
            "grammar_callback_observed":callable(kw.get("prefix_allowed_tokens_fn"))}


def trace_token_output(generated,enter,model,tokenizer):
    seq=generated if hasattr(generated,"shape") else generated.sequences
    n=int(seq.shape[1])-enter["prompt_tokens"]
    need(n>=0 and int(seq.shape[0])==1,"unobserved output tensor")
    eos=getattr(getattr(model,"generation_config",None),"eos_token_id",None)
    if eos is None:eos=getattr(tokenizer,"eos_token_id",None)
    eos_set=({int(eos)} if isinstance(eos,int) else set(eos)) if eos is not None else set()
    ended=(int(seq[0,-1].item()) in eos_set) if n>0 and eos_set else None
    cap=n==enter["max_new_tokens_observed"]
    stop=("cap_and_eos" if ended else "cap_without_eos" if ended is False else "cap_eos_unknown") if cap else (
         "eos" if ended else "other_or_unknown")
    return {"generated_tokens":n,"ended_eos":ended,"hit_token_cap":cap,"token_stop":stop}


class PassiveTrace:
    """Forward identical args/result objects; never inspect a gold plan or install a logits/stop processor."""
    def __init__(self,lm,log):
        self.lm=lm;self.log=log;self.enter={};self.row={};self.saved=[]

    def __enter__(self):
        model=self.lm.model;old_g=model.generate;old_s=self.lm.structured
        def gen(*a,**kw):
            try:self.enter=trace_token_input(a,kw)
            except Exception:self.enter={"input_observation_unknown":True}
            self.log("enter",self.enter);self.row.update(self.enter)
            out=old_g(*a,**kw)       # exactly one invocation, unchanged positional/keyword values
            try:got=trace_token_output(out,self.enter,model,self.lm.tokenizer)
            except Exception:got={"output_observation_unknown":True}
            self.log("tokens",got);self.row.update(got)
            return out
        def structured(*a,**kw):
            raw=old_s(*a,**kw)       # original decoded, stripped string: no repair or retry
            self.log("decoded",{"raw":raw});self.row["raw"]=raw
            return raw
        for obj,k,val in ((model,"generate",gen),(self.lm,"structured",structured)):
            self.saved.append((obj,k,k in vars(obj),vars(obj).get(k)))
            setattr(obj,k,val)
        return self

    def __exit__(self,*_):
        for obj,k,was,old in reversed(self.saved):
            if was:setattr(obj,k,old)
            else:delattr(obj,k)


def classify_raw(raw,world):
    """Post-generation raw types/registry enum + original full-key/Pydantic constraints; not a scorer."""
    from genesis_lite.planning import Plan, Group
    if raw is None:return None,None
    def non_json_number(_):raise ValueError("non-JSON numeric literal")
    try:v=json.loads(raw,parse_constant=non_json_number)
    except (ValueError,TypeError):return False,None
    if not (isinstance(v,dict) and set(Plan.model_fields)==set(v) and isinstance(v.get("groups"),list)
            and all(isinstance(g,dict) and set(Group.model_fields)==set(g) for g in v["groups"])):
        return True,False
    for g in v["groups"]:
        if (type(g["kind"])is not str or g["kind"] not in world.definitions or type(g["count"])is not int or
            type(g["dynamic"])is not bool or type(g["material"])is not str or type(g["relation"])is not str or
            (g["anchor"] is not None and type(g["anchor"])is not str) or
            any(type(g[k])is not list or len(g[k])!=3 or any(type(x) not in (int,float) for x in g[k])
                for k in ("scale","color"))):return True,False
    try:Plan.model_validate(v)
    except (ValueError,TypeError):return True,False
    return True,True


def in_compiler(exc):
    tb=exc.__traceback__
    while tb:
        c=tb.tb_frame.f_code
        if c.co_name=="compile_plan" and Path(c.co_filename).resolve()==(ROOT/"genesis_lite/planning.py").resolve():
            return True
        tb=tb.tb_next
    return False


def predict(lm,item,index,folder,arm,run_sha):
    _,prompt,world,_,_=item
    pref=folder/"records"/f"{index:02d}"
    base={**blankrow(index,item),"arm":arm,"run_sha256":run_sha}
    binding={"id":base["id"],"arm":arm,"run_sha256":run_sha}
    atomic_new(pref.with_suffix(".start.json"),{**binding,"input_sha256":base["input_sha256"]})
    def log(name,data):atomic_new(pref.with_suffix("."+name+".json"),{**binding,**data})
    initial=sha(enc(world.model_dump(mode="json")));ts=time.monotonic()
    trace=PassiveTrace(lm,log)
    try:
        with trace:plan=lm.plan(prompt,world,2048)
        base.update(status="valid",plan=plan.model_dump(mode="json"),compile_valid=True)
    except (MemoryError,OSError) as e:
        # OS or journal I/O isn't a semantic answer. Let the supervisor preserve the in-flight row.
        raise
    except Exception as e:
        # torch.OutOfMemoryError can be RuntimeError rather than MemoryError.
        if "OutOfMemory" in type(e).__name__:raise
        failed_compile=in_compiler(e)
        base.update(status="invalid",error={"type":type(e).__name__,"stage":"compile" if failed_compile else "original_plan"},
                    compile_valid=False if failed_compile else None)
    base.update(trace.row);base["elapsed_s"]=time.monotonic()-ts
    base["json_valid"],base["schema_valid"]=classify_raw(base["raw"],world)
    if base["status"]=="invalid" and base["error"]["stage"]!="compile":
        if base["json_valid"] is False:base["error"]["stage"]="json"
        elif base["schema_valid"] is False:base["error"]["stage"]="schema"
        elif base["raw"] is None:base["error"]["stage"]="generate_or_input"
    need(initial==sha(enc(world.model_dump(mode="json"))),"public world changed")
    atomic_new(pref.with_suffix(".done.json"),base)
    return base


def seal_batch(data,folder,arm,public_hash,lock_hash,reason):
    folder=Path(folder);run=read_json(folder/"run.json")
    need(run["arm"]==arm and run["public_sha256"]==public_hash and run["lock_sha256"]==lock_hash
         and run["ids"]==[x[0] for x in data],"run identity mismatch")
    run_sha=file_sha(folder/"run.json");records=folder/"records";rows=[];gap=False;has_progress=False
    allowed={"start","enter","tokens","decoded","done"}
    for f in records.iterdir():
        if f.name.endswith(".partial"):continue
        m=re.fullmatch(r"(\d{2})\.([a-z]+)\.json",f.name)
        need(m and 0<=int(m[1])<len(data) and m[2] in allowed and f.is_file() and not f.is_symlink(),
             "unknown progress record")
    for i,item in enumerate(data):
        pref=records/f"{i:02d}";base={**blankrow(i,item),"arm":arm,"run_sha256":run_sha}
        binding={"id":base["id"],"arm":arm,"run_sha256":run_sha}
        get=lambda k:pref.with_suffix("."+k+".json")
        started=get("start").exists()
        if started:
            need(not gap and read_json(get("start"))=={**binding,"input_sha256":base["input_sha256"]},
                 "nonsequential or mixed start record")
        for part in ("enter","tokens","decoded","done"):
            need(not get(part).exists() or started,"orphan progress record")
        traces={}
        for part in ("enter","tokens","decoded"):
            if get(part).exists():
                event=read_json(get(part))
                need(all(event.get(k)==v for k,v in binding.items()),"mixed arm or input trace")
                traces.update({k:v for k,v in event.items() if k not in binding})
        if get("done").exists():
            record=read_json(get("done"))
            need(record["index"]==i and record["id"]==base["id"] and record["input_sha256"]==base["input_sha256"]
                 and record["world_sha256"]==base["world_sha256"] and record["prompt_sha256"]==base["prompt_sha256"]
                 and record["status"] in ("valid","invalid") and all(k in record for k in ROW_FIELDS)
                 and (record["plan"] is not None)==(record["status"]=="valid"),"mixed or incomplete done record")
            need(record["arm"]==arm and record["run_sha256"]==run_sha and
                 all(record.get(k)==v for k,v in traces.items()),"trace/row or arm mismatch")
            if record["status"]=="valid":
                from genesis_lite.planning import Plan
                need(record["compile_valid"] is True and isinstance(record["raw"],str) and
                     Plan.model_validate(json.loads(record["raw"])).model_dump(mode="json")==record["plan"],
                     "valid Plan differs from unaltered original decoded fields")
            rows.append(record);continue
        gap=True
        if started:
            has_progress=True
            base.update(traces)
            base["json_valid"],base["schema_valid"]=classify_raw(base.get("raw"),item[2])
        base.update(status=("timeout" if reason=="timeout" else "interrupted") if started else "not_attempted",
                    error={"stage":reason} if started else {"stage":"never_started"})
        rows.append(base)
    need(reason!="complete" or not gap,"incomplete run cannot be sealed as complete")
    status="complete" if not gap else reason
    if has_progress:need(reason in ("timeout","resource","interrupted"),"in-flight row requires external stop")
    payload={"schema":"g1a.predictions.v1","arm":arm,"public_sha256":public_hash,"lock_sha256":lock_hash,
             "reason":status,"rows":rows}
    pp=folder/"predictions.json";once_or_same(pp,payload)
    receipt={"schema":"g1a.prediction-seal.v1","arm":arm,"public_sha256":public_hash,"lock_sha256":lock_hash,
             "predictions_sha256":file_sha(pp),"run_sha256":file_sha(folder/"run.json"),"rows":len(rows),"reason":status}
    once_or_same(folder/"seal.json",receipt)
    return receipt


def run_batch(path,folder,arm,public_hash,lock_hash,*,count=16,make=local_planner,check_lock=preflight):
    begin=time.monotonic()
    need(arm in ARMS,"unknown study arm")
    data=read_public(path,public_hash,count)
    lock=check_lock();need(lock["lock_sha256"]==lock_hash,"wrong independent worker/asset anchor")
    folder=Path(folder);folder.mkdir(mode=0o700);(folder/"records").mkdir(mode=0o700)
    run={"schema":"g1a.run.v1","arm":arm,"public_sha256":public_hash,"lock_sha256":lock_hash,
         "protocol_sha256":PROTO,"ids":[x[0] for x in data],"token_budget":4096,"max_new_tokens":256,
         "object_budget":2048,"math_threads":1,"cpu_limit":2,"row_termination":"external supervisor covers 825s",
         "schema_definition":"raw dynamic world-kind enum, JSON types, all keys and original Plan validation; separate from actual compile",
         "count_definition":"new tokens include returned EOS if present; EOS is last returned ID in configured set, hit_cap is equality to 256, not proof of truncation"}
    atomic_new(folder/"run.json",run);run_sha=file_sha(folder/"run.json")
    lm=None
    try:
        lm=make(arm)
        atomic_new(folder/"model-ready.json",{"arm":arm,"load_and_preflight_s":time.monotonic()-begin,
                   "parameters":getattr(lm,"parameters",None),"device":str(getattr(lm,"device","unknown"))})
        for i,item in enumerate(data):
            if time.monotonic()-begin>=825:
                return seal_batch(data,folder,arm,public_hash,lock_hash,"timeout")
            predict(lm,item,i,folder,arm,run_sha)
        return seal_batch(data,folder,arm,public_hash,lock_hash,"complete")
    except Exception as e:
        atomic_new(folder/"worker-error.json",{"type":type(e).__name__,"model_ready":lm is not None})
        raise
    finally:
        if lm is not None:lm.close()


def main():
    if sys.argv[1:]==["--preflight"]:
        print(enc(preflight()).decode().strip());return
    ap=argparse.ArgumentParser(description=__doc__);subs=ap.add_subparsers(dest="cmd",required=True)
    for name in ("run","seal"):
        p=subs.add_parser(name);p.add_argument("public",type=Path);p.add_argument("folder",type=Path)
        p.add_argument("--arm",choices=ARMS,required=True);p.add_argument("--public-sha256",required=True)
        p.add_argument("--lock-sha256",required=True)
        if name=="seal":p.add_argument("--reason",required=True,choices=("timeout","resource","interrupted"))
    a=ap.parse_args();os.umask(0o077);set_offline()
    if a.cmd=="run":r=run_batch(a.public,a.folder,a.arm,a.public_sha256,a.lock_sha256)
    else:r=seal_batch(read_public(a.public,a.public_sha256,16),a.folder,a.arm,a.public_sha256,a.lock_sha256,a.reason)
    print(enc(r).decode().strip())


if __name__=="__main__":main()

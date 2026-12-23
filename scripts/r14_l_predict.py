"""R14 L blind-facing prediction worker. Read only id/lang/text; no evaluator, gold or N receipt."""
import argparse, hashlib, json, math, multiprocessing as mp, os, re, resource, sys, time
from pathlib import Path
import importlib.metadata as md
try: from scripts.r14_l_binding import messages
except ModuleNotFoundError: from r14_l_binding import messages
TOOL_ROOT=Path(__file__).resolve().parent
SOURCES=("r14_l_binding.py","r14_l_predict.py")
PIN={"model.safetensors":"f47f71177f32bcd101b7573ec9171e6a57f4f4d31148d38e382306f42996874b",
     "config.json":"660db3b73d788119c04535e48cf9be5f55bc3100841a718637ae695b442f27dd",
     "generation_config.json":"2325da0f15bb848e018c5ae071b7943332e9f871d6b60e2ed22ca97d4cb993d2",
     "merges.txt":"8831e4f1a044471340f7c0a83d7bd71306a5b867e95fd870f74d0c5308a904d5",
     "snapshot.json":"df461bb047b75fbbeeab4e5d27ca21f98cca8f052e081f11053f82df86f21583",
     "tokenizer.json":"aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4",
     "tokenizer_config.json":"d5d09f07b48c3086c508b30d1c9114bd1189145b74e982a265350c923acd8101",
     "vocab.json":"ca10d7e9fb3ed18575dd1e277a2579c16d108e32f27439684afa0e10b1440910"}
# Exact JSON shape while not supplying answers, narrower target ranges or chosen action.
I=r"-?(0|[1-9][0-9]{0,3})"
PATTERN=(r'\{"action":"(clarify|unsupported)","plan":null\}|\{"action":"create","plan":\{"center":\['
         +I+","+I+r'\],"axes":\['+I+","+I+r'\],"radius":'+I+r',"gap":'+I+r',"offset":'+I+r',"wall":'+I+r',"half_depth":'+I+r'\}\}')
def encoded(o):
    return (json.dumps(o,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()
def digest(b):return hashlib.sha256(b).hexdigest()
def fhash(p):
    with open(p,"rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()
def need(ok,msg):
    if not ok: raise ValueError(msg)
def new_file(path,data):
    """Atomic, no-clobber single-writer publication into a freshly mkdired output directory."""
    path=Path(path);temp=path.with_name("."+path.name+".partial")
    with temp.open("xb") as f:f.write(data);f.flush();os.fsync(f.fileno())
    try:os.link(temp,path)
    finally:temp.unlink()
def pairs(items):
    d={}
    for k,v in items:
        need(k not in d,"duplicate key");d[k]=v
    return d
def strict(s):
    return json.loads(s,object_pairs_hook=pairs,parse_constant=lambda x: (_ for _ in ()).throw(ValueError("non-finite")))
def read_rows(path,anchor):
    p=Path(path);need(p.is_file() and not p.is_symlink() and p.stat().st_size<=1_048_576,"invalid public input")
    blob=p.read_bytes();h=digest(blob);need(not anchor or h==anchor,"public hash mismatch")
    rows=[];ids=set()
    for line in blob.decode('utf-8').splitlines():
        v=strict(line);need(isinstance(v,dict) and set(v)=={"id","lang","text"},"only id/lang/text expected")
        need(type(v["id"]) is str and re.fullmatch(r"[A-Za-z0-9_-]{1,64}",v["id"]) and v["id"] not in ids,"invalid/duplicate id")
        need(v["lang"] in ("en","zh-Hant") and type(v["text"]) is str and bool(v["text"].strip()) and len(v["text"])<=20000,"bad public text or language")
        rows.append(v);ids.add(v["id"])
    need(0<len(rows)<=48 and (len(rows)<48 or anchor==h),"unanchored confirmation or invalid count")
    return rows,h
def validate(v):
    need(type(v) is dict and set(v)=={"action","plan"},"wrong shape")
    a,p=v["action"],v["plan"]
    if a in ("clarify","unsupported"):
        need(p is None,"noncreate requires null plan");return v
    need(a=="create" and type(p)is dict and set(p)=={"center","axes","radius","gap","offset","wall","half_depth"},"bad create")
    def scalar(x,lo,hi):return type(x) is int and lo<=x<=hi
    def arr(xs,lo,hi):return type(xs) is list and len(xs)==2 and all(scalar(x,lo,hi) for x in xs)
    need(arr(p['center'],-1000,1000) and arr(p['axes'],1000,3000) and scalar(p['radius'],100,3000) and
         scalar(p['gap'],0,500) and scalar(p['offset'],0,500) and p['gap']+p['offset']<=500 and
         scalar(p['wall'],100,2000) and scalar(p['half_depth'],125,1500),"value out of domain or not integer")
    return v
def check_model(path):
    p=Path(path)
    for f,h in PIN.items():
        q=p/f
        need(q.is_file() and not q.is_symlink() and fhash(q)==h,"local model/tokenizer mismatch: "+f)
    snap=strict((p/'snapshot.json').read_bytes())
    need(snap["id"]=="Qwen/Qwen3-0.6B" and snap["sha"]=="c1899de289a04d12100db370d81485cdf75e47ca","snapshot id/revision mismatch")
    return dict(PIN)
def offline():
    os.environ.update(HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_DATASETS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",
                      TOKENIZERS_PARALLELISM="false",HF_HUB_DISABLE_PROGRESS_BARS="1",USE_TF="0",CUDA_VISIBLE_DEVICES="0",
                      MKL_NUM_THREADS="2",OPENBLAS_NUM_THREADS="2",OMP_NUM_THREADS="2")
    aff=sorted(os.sched_getaffinity(0));os.sched_setaffinity(0,aff[:2])
def decode_batch(rows,arm,model,out):
    current=None
    try:
        offline(); assets=check_model(model)
        import torch
        from transformers import AutoTokenizer,AutoModelForCausalLM
        from lmformatenforcer import RegexParser
        from lmformatenforcer.integrations.transformers import build_transformers_prefix_allowed_tokens_fn
        torch.set_num_threads(2);torch.set_num_interop_threads(1);torch.backends.cuda.matmul.allow_tf32=False
        need(torch.cuda.is_available() and torch.cuda.get_device_name(0)=="NVIDIA GeForce GTX 1080 Ti","preregistered device absent")
        tok=AutoTokenizer.from_pretrained(model,local_files_only=True,trust_remote_code=False)
        need(digest(tok.chat_template.encode())=="a55ee1b1660128b7098723e0abcd92caa0788061051c62d51cbe87d9cf1974d8","template drift")
        net=AutoModelForCausalLM.from_pretrained(model,dtype=torch.float32,local_files_only=True,trust_remote_code=False,use_safetensors=True,attn_implementation="eager").to("cuda:0").eval()
        need(all(p.device.type=="cuda" and p.dtype==torch.float32 for p in net.parameters()),"model device/dtype")
        ports={"model_sha256":assets,"packages":{k:md.version(k) for k in ("torch","transformers","lm-format-enforcer","accelerate","safetensors","psutil")},"device":torch.cuda.get_device_name(),"parameters":sum(p.numel() for p in net.parameters()),"torch_cuda":torch.version.cuda}
        new_file(out/"runtime.json",encoded(ports))
        for i,row in enumerate(rows):
            current=i
            new_file(out/"journal"/f"{i:02}.start",encoded({"id":row["id"]}))
            t=time.monotonic();raw=None;prompt_n=None;gen_n=None;hints=[];issues=[];ph=None;stop=None;valid=None;v={"action":None,"plan":None};error=None
            try:
                msgs,hints,issues=messages(row["text"],arm)
                content=tok.apply_chat_template(msgs,tokenize=False,add_generation_prompt=True,enable_thinking=False)
                ids=tok(content,return_tensors="pt",truncation=False,add_special_tokens=False);prompt_n=int(ids.input_ids.shape[1]);ph=digest(content.encode())
                need(prompt_n<=2048,"input_over_budget")
                g=build_transformers_prefix_allowed_tokens_fn(tok,RegexParser(PATTERN))
                with torch.inference_mode():
                    seq=net.generate(**ids.to("cuda"),max_new_tokens=256,do_sample=False,num_beams=1,prefix_allowed_tokens_fn=g,
                                     pad_token_id=tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id)
                tail=seq[0,prompt_n:].cpu().tolist();gen_n=len(tail);raw=tok.decode(tail,skip_special_tokens=True).strip()
                eos=net.generation_config.eos_token_id;eos=[eos] if type(eos)is int else (eos or [])
                stop="eos" if tail and tail[-1] in eos else ("cap" if gen_n==256 else "other")
                v=validate(strict(raw));valid=True
            except (ValueError,TypeError,json.JSONDecodeError) as e:
                valid=False;error=str(e)[:160]
            status="valid" if valid else "invalid"
            rec={"id":row["id"],"arm":arm,"status":status,"error":error,"prediction":{"id":row["id"],**v},
                 "raw":raw,"prompt_sha256":ph,"input_tokens":prompt_n,"output_tokens":gen_n,"stop":stop,"elapsed_s":time.monotonic()-t,
                 "max_vram_allocated_bytes":torch.cuda.max_memory_allocated(),"max_vram_reserved_bytes":torch.cuda.max_memory_reserved(),
                 "bindings":hints,"binding_issues":issues,"lang":row["lang"]}
            new_file(out/"journal"/f"{i:02}.done",encoded(rec));current=None
    except BaseException as e:
        new_file(out/"worker_error.json",encoded({"class":type(e).__name__,"detail":str(e)[:350],"active_row":current}))
        raise

def seal(rows,arm,out,reason):
    logs=[];preds=[]
    for i,row in enumerate(rows):
        start=out/"journal"/f"{i:02}.start"; done=out/"journal"/f"{i:02}.done"
        if done.exists():
            d=strict(done.read_bytes());need(start.exists() and strict(start.read_bytes())["id"]==row["id"] and d["id"]==row["id"] and d["arm"]==arm,"mixed row")
            pr=d.pop("prediction");need(pr["id"]==row["id"],"mixed prediction")
            if d["status"]=="valid":
                actual=validate(strict(d["raw"]));need(pr=={"id":row["id"],**actual},"raw/parsed mismatch")
            else:need(d["status"]=="invalid" and pr=={"id":row["id"],"action":None,"plan":None},"invalid sentinel")
        else:
            need(reason!="complete","missing done")
            s=("timeout" if reason=="timeout" else "resource_error") if start.exists() else "not_attempted"
            d={"id":row["id"],"arm":arm,"status":s,"error":reason,"lang":row["lang"],"input_tokens":None,"output_tokens":None,
               "raw":None,"elapsed_s":None,"stop":None,"bindings":None,"binding_issues":None};pr={"id":row["id"],"action":None,"plan":None}
        logs.append(d);preds.append(pr)
    for name,items in (("predictions.jsonl",preds),("rows.jsonl",logs)):new_file(out/name,b"".join(map(encoded,items)))
    return {s:sum(r["status"]==s for r in logs) for s in ("valid","invalid","timeout","resource_error","not_attempted")}
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for k in ("input","out","model-dir"):parser.add_argument("--"+k,type=Path,required=True)
    parser.add_argument("--arm",choices=("base","candidate"),required=True)
    parser.add_argument("--input-sha256");a=parser.parse_args();os.umask(0o077)
    start=time.monotonic(); rows,h=read_rows(a.input,a.input_sha256)
    out=a.out.absolute();out.mkdir(mode=0o700);(out/"journal").mkdir(mode=0o700)
    secs=5400 if len(rows)==48 else 900
    lock={"schema":"r14.1.L.1","input_sha256":h,"arm":a.arm,"ids":[x["id"] for x in rows],"resource_seconds":secs,
          "hostname_saved":False,"host_ram_cap_bytes":12*2**30,"max_input_tokens":2048,"max_new_tokens":256,"greedy":True,
          "prereg_sha256":fhash(TOOL_ROOT.parent/"docs/R14/L/PROTOCOL.md"),"worker":{s:fhash(TOOL_ROOT/s) for s in SOURCES},"expected_model":PIN}
    new_file(out/"manifest.json",encoded(lock))
    import psutil
    p=mp.get_context("spawn").Process(target=decode_batch,args=(rows,a.arm,str(a.model_dir.resolve()),out));p.start()
    peak=0;reason="complete"
    try:
        proc=psutil.Process(p.pid)
        while p.is_alive():
            try:rss=proc.memory_info().rss+sum(q.memory_info().rss for q in proc.children(recursive=True))
            except psutil.NoSuchProcess:rss=0
            peak=max(peak,rss)
            if rss>12*2**30 or time.monotonic()-start>=secs:
                reason="resource" if rss>12*2**30 else "timeout";p.terminate();break
            p.join(.15)
        p.join(2)
    finally:
        if p.is_alive():p.kill();p.join()
    if p.exitcode!=0 and reason=="complete":reason="worker_error"
    counts=seal(rows,a.arm,out,reason)
    files={f:fhash(out/f) for f in ("manifest.json","predictions.jsonl","rows.jsonl","runtime.json","worker_error.json") if (out/f).exists()}
    report={"arm":a.arm,"input_sha256":h,"reason":reason,"counts":counts,"elapsed_s":time.monotonic()-start,
            "peak_worker_tree_rss_sampled_bytes":peak,"supervisor_peak_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,"files":files}
    new_file(out/"seal.json",encoded(report));print(encoded(report).decode(),end="")
    return 0 if reason=="complete" else 2

if __name__=="__main__":sys.exit(main())

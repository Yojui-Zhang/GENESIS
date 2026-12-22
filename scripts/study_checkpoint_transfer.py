"""WP-D/R5e: three isolated stages for one trusted, synthetic, CPU training handoff.

Only a previously approved outside SHA of a complete private object authorizes its
contents. Do not execute code received inside a bundle before checking its 21
source files against the independently approved local copy. Nothing discovers a
peer or sends files. Never use this research runner with external checkpoints.
"""
import argparse
import hashlib
from importlib import metadata
import json
import math
import os
from pathlib import Path
import random
import re
import resource
import shutil
import stat
import subprocess
import sys
import time

from genesis_lite import checkpoint_generation as gen
from genesis_lite.io import digest, publish

PROTOCOL = "7866c51d549ebb0b0ce81d59ff55dd786d6603b4910ee3bf08c9d985a045f2eb"
ROOT = Path(__file__).resolve().parents[1]
SEED, UNIT, CAP, ROLE_CAP = 1070317, 65536, 128 << 20, 32 << 20
ROLES = ("last.pt", "best.pt")
LAST = {"config","epoch","steps","net","best","average","opt","lr","rng","cpu_rng","gpu_rng"}
BEST = {"format","epoch","state","width","config","score"}
NAMES = ("bar stool","step stool","folding chair","entryway bench","small bookshelf")
IDS = tuple("njc-household-%05d" % (86520+i) for i in range(5))
FIELD_PATHS = tuple("data/"+i+"/field.npy" for i in IDS)
SOURCES = tuple(sorted(["docs/R5E_PROTOCOL.md","configs/household_prompts.json","scripts/train_forms.py",
    "scripts/study_checkpoint_transfer.py"] +
    ["genesis_lite/"+p+".py" for p in ("__init__","io","schema","checkpoint_shards","checkpoint_generation",
        "gre/__init__","gre/data","gre/field","gre/model","gre/layers/__init__","gre/layers/forms",
        "gre/layers/global_forms","gre/layers/region_modulation","gre/layers/structure_flow","gre/layers/subsets",
        "world/__init__","world/mesh")]))
STAGES = {"a":("uninterrupted","direct"), "b":("direct","restored")}
ARM_FILES = ("last.pt","best.pt","forward.npy","arm.json")
BASE_INPUT = {"source/"+s for s in SOURCES} | set(FIELD_PATHS) | {
    "data/manifest.json","direct/last.pt","direct/best.pt","packed/generation.json",
    "packed/last.pt/manifest.json","packed/best.pt/manifest.json"}
HEX = re.compile(r"[0-9a-f]{64}\Z")
PART = re.compile(r"packed/(?:best|last)\.pt/part-[0-9]{5}\.bin\Z")


def need(ok, why):
    if not ok: raise ValueError(why)


def canonical(o):
    return (json.dumps(o,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode("ascii")


def regular(p, cap=ROLE_CAP):
    s = p.lstat()
    if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1 or not 0 <= s.st_size <= cap:
        raise ValueError("not a private bounded ordinary file")
    return s.st_size


def bounded(p, cap):
    regular(p,cap)
    with p.open("rb") as f: data=f.read(cap+1)
    need(len(data)<=cap,"object grew")
    return data


def unique(items):
    d={}
    for k,v in items:
        need(k not in d,"repeated JSON field")
        d[k]=v
    return d


def read_json(p):
    def no_nan(x): raise ValueError("nonfinite JSON")
    return json.loads(bounded(p,128<<10),object_pairs_hook=unique,parse_constant=no_nan)


def code_hashes(root):
    result={}
    for name in SOURCES:
        f=root/name
        regular(f,1<<20)
        need(f.resolve(strict=True)==root.resolve(strict=True)/name,"linked source path")
        result[name]=digest(f)
    need(len(result)==21 and result["docs/R5E_PROTOCOL.md"]==PROTOCOL,"wrong source or protocol")
    return result


def entries(root,kind):
    """Snapshot only permitted paths in our exclusive, stopped, private input."""
    need(kind=="input" or kind in STAGES,"unknown object type")
    if root.is_symlink() or not root.is_dir(): raise ValueError("not an owned directory")
    fixed = BASE_INPUT if kind=="input" else {"meta.json"} | {
        arm+"/"+f for arm in STAGES[kind] for f in ARM_FILES}
    dirs = {str(q) for f in fixed for q in Path(f).parents if str(q)!="."}
    rows={}; visited=set(); total=0
    def walk(folder, prefix):
        nonlocal total
        with os.scandir(folder) as it:
            for e in it:
                n=prefix+e.name
                if n=="receipt.json":
                    regular(Path(e.path),128<<10); continue
                if e.is_dir(follow_symlinks=False):
                    need(n in dirs,"unlisted directory"); visited.add(n); walk(e.path,n+"/"); continue
                need(n in fixed or kind=="input" and PART.fullmatch(n),"unlisted or linked object")
                p=Path(e.path); length = regular(p)
                total+=length
                need(len(rows)<2048 and total<=CAP,"object count or byte cap")
                rows[n]={"size":length,"sha256":digest(p)}
    walk(root,"")
    need(visited==dirs,"missing directory")
    expected=input_members(rows) if kind=="input" else fixed
    need(set(rows)==set(expected),"incorrect object members")
    return rows


def input_members(rows):
    want=set(BASE_INPUT)
    for role in ROLES:
        src=rows.get("direct/"+role,{})
        size=src.get("size")
        need(type(size) is int and 0<size<=ROLE_CAP,"invalid direct role size")
        want.update("packed/"+role+"/part-%05d.bin"%i for i in range((size+UNIT-1)//UNIT))
    return want


def seal(root,kind):
    rows=entries(root,kind)
    raw=canonical({"format":"genesis-r5e-"+kind+"-v1","files":rows})
    need(len(raw)<=128<<10,"receipt budget")
    with (root/"receipt.json").open("xb") as f: f.write(raw)
    return hashlib.sha256(raw).hexdigest()


def check_seal(root,kind,expected):
    need(isinstance(expected,str) and HEX.fullmatch(expected),"outside object anchor required")
    need(not root.is_symlink() and root.is_dir(),"untrusted object root")
    raw=bounded(root/"receipt.json",128<<10)
    need(hashlib.sha256(raw).hexdigest()==expected,"untrusted object receipt")
    rows=entries(root,kind)
    need(raw==canonical({"format":"genesis-r5e-"+kind+"-v1","files":rows}),"object content/manifest mismatch")
    return rows


def generation(where):
    # An independent encoder over BOTH checked originals, not a digest supplied by the pack itself.
    need(not where.is_symlink() and where.is_dir(),"untrusted roles")
    rows=[]
    for n in ROLES:
        p=where/n; size=regular(p)
        need(size>0,"empty role")
        rows.append(dict(name=n,size=size,sha256=digest(p)))
    doc=dict(format="genesis-training-generation-v1",members=rows)
    return hashlib.sha256(canonical(doc)).hexdigest(),rows


def samegen(path, h):
    need(isinstance(h,str) and HEX.fullmatch(h) and generation(path)[0]==h,"mixed or untrusted generation")


def check_input(path, h_input, h):
    rows=check_seal(path,"input",h_input)
    need(code_hashes(path/"source")==code_hashes(ROOT),"transferred code is not the independently trusted version")
    samegen(path/"direct",h)
    need(rows["packed/generation.json"]["sha256"]==h,"pack and direct not anchored to one generation")
    # Opening these self-generated simple JSON files is allowed only after the entire input is externally pinned.
    m=read_json(path/"data/manifest.json")
    need(m["format"]=="household-tsdf-v1" and m["side"]==32 and m["axis"]=="x,-z,y" and len(m["records"])==5,
         "data format or size mismatch")
    checks=[]
    for i,s in enumerate(m["records"]):
        a=s["source"]; h0=rows[FIELD_PATHS[i]]["sha256"]
        need(a["id"]==IDS[i] and a["split"]==("train" if i<4 else "val") and a["object"]==NAMES[i]
             and s["hashes"]=={"field.npy":h0},"wrong sample/split or field digest")
        checks.append(h0)
    need(len(set(checks))==5,"duplicate synthetic geometry")
    return rows


def fixture(root,seed):
    """Create five distinct analytical FP32 fields, not copies of previous data or external meshes."""
    import numpy as np
    root.mkdir(mode=0o700)
    u=np.linspace(-1,1,32,dtype=np.float32)
    x,y,z=np.meshgrid(u,u,u,indexing="ij")
    rng=np.random.default_rng(seed)
    records=[]
    for i,(ident,key) in enumerate(zip(IDS,NAMES)):
        dx,dy,dz=rng.uniform(-.04,.04,3).astype(np.float32)
        v=np.sqrt(((x-dx-.03*i)*(.87+.05*i))**2+((y-dy+.03*i)*(1.31-.04*i))**2+
                  ((z-dz)*(.81+.05*i))**2)-(.29+.035*i)
        path=root/ident; path.mkdir()
        np.save(path/"field.npy",v.astype(np.float32),allow_pickle=False)
        note="R5e new synthetic ellipsoid %d/%d, no external geometry"%(seed,i)
        src=dict(id=ident,object=key,split="train" if i<4 else "val",caption=note,
                 origin="GENESIS R5e synthetic",sha256=hashlib.sha256(note.encode()).hexdigest())
        records.append(dict(source=src,hashes={"field.npy":digest(path/"field.npy")}))
    publish(root/"manifest.json",dict(format="household-tsdf-v1",axis="x,-z,y",side=32,records=records))
    return digest(root/"manifest.json")


def child_env():
    ev=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",CUDA_VISIBLE_DEVICES="",
            OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",NUMEXPR_NUM_THREADS="1",
            HF_HUB_OFFLINE="1",USE_TF="0")
    ev.pop("PYTHONPATH",None)
    return ev


def byte_count(root):
    return sum(p.stat().st_size for p in root.rglob("*") if p.is_file() and not p.is_symlink())


class Session:
    def __init__(self,out):
        out.mkdir(mode=0o700)  # EEXIST, including empty directories and symlinks.
        self.root=out; self.start=time.monotonic(); self.deadline=self.start+240
        self.logs=out/"logs"; self.logs.mkdir(); self.n=0
        self.env=child_env()
        for k in ("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","NUMEXPR_NUM_THREADS",
                  "CUDA_VISIBLE_DEVICES"): os.environ[k]=self.env[k]
        allowed=sorted(os.sched_getaffinity(0))
        need(bool(allowed),"no legal CPU")
        os.sched_setaffinity(0,allowed[:2])  # affects only this private process and its fresh children.
        import torch
        torch.set_num_threads(1)
        if torch.get_num_interop_threads()!=1: torch.set_num_interop_threads(1)
        torch.use_deterministic_algorithms(True)
        self.check()

    def check(self):
        wall=time.monotonic()-self.start
        own=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        child=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
        size=byte_count(self.root)
        need(wall<=240 and own+child<=4*1024**2 and size<=CAP,"research resource limit exceeded")
        return dict(wall_s=wall,parent_rss_kib=own,child_rss_kib=child,
                    combined_rss_upper_kib=own+child,artifact_bytes=size,affinity_count=len(os.sched_getaffinity(0)),
                    math_threads=1)

    def call(self,code,module,*args):
        self.check(); self.n+=1
        cmd=[sys.executable,"-B","-m",module,*map(str,args)]
        result=subprocess.run(cmd,cwd=code,env=self.env,timeout=max(.01,self.deadline-time.monotonic()),
                              capture_output=True,text=True)
        with (self.logs/("%02d-%s.log"%(self.n,module.split(".")[-1]))).open("x") as f:
            f.write(result.stdout)
            if result.stderr: f.write("\n[stderr]\n"+result.stderr)
        self.check()
        need(result.returncode==0,"child failed; retain the original private log")
        return result.stdout

    def train(self,inp,out,*options):
        text=self.call(inp/"source","scripts.train_forms",inp/"data",out,"--device","cpu","--width",16,
                       "--batch",2,"--epochs",2,"--seed",SEED,*options)
        rec=[json.loads(x) for x in text.splitlines() if x.startswith("{")]
        need(text.splitlines() and text.splitlines()[0].startswith("train 4 validation 1 parameters "),
             "not the actual 4/1 training entry")
        return [{k:r[k] for k in ("epoch","train","val","metrics")} for r in rec]


def env_info():
    import torch
    config=torch.__config__.show()
    def version(pattern):
        m=re.search(pattern,config,re.I); return m.group(1) if m else None
    return dict(python=sys.version.split()[0],torch=str(torch.__version__),
                numpy=metadata.version("numpy"),scipy=metadata.version("scipy"),skimage=metadata.version("scikit-image"),
                pydantic=metadata.version("pydantic"),device="cpu",cpu_path=torch.backends.cpu.get_cpu_capability(),
                mkl_available=torch.backends.mkl.is_available(),mkl_version=version(r"Math Kernel Library Version ([0-9.]+)"),
                onednn_available=torch.backends.mkldnn.is_available(),onednn_version=version(r"(?:oneDNN|MKL-DNN) v([0-9.]+)"),
                numerical_threads=torch.get_num_threads(),interop_threads=torch.get_num_interop_threads(),
                deterministic_algorithms=torch.are_deterministic_algorithms_enabled())


def diff(a,b):
    """Typed exact equality; report disagreeing scalar elements and max absolute difference."""
    import torch
    def row(n=0,m=None,ok=True,rel=None,z=0,overflow=False):
        return dict(exact=ok and n==0,different=int(n),max_abs=m,comparable=ok,
                    max_rel_nonzero_ref=None if overflow or not ok else rel,
                    zero_ref_nonzero_count=int(z) if ok else None,relative_overflow=overflow)
    if type(a) is not type(b): return row(1,None,False)
    if isinstance(a,torch.Tensor):
        if (a.shape!=b.shape or a.dtype!=b.dtype or a.layout!=b.layout or
                not torch.isfinite(a).all().item() or not torch.isfinite(b).all().item()):
            return row(1,None,False)
        if not a.numel(): return row(0,0.)
        delta=a!=b; n=torch.count_nonzero(delta).item(); nonzero=a!=0
        if not n: return row(0,0.,True,0. if nonzero.any().item() else None)
        mag=(a.double()-b.double()).abs()
        zero_mismatch=torch.count_nonzero(delta & ~nonzero).item()
        rel=(mag[nonzero]/a.double()[nonzero].abs()).max().item() if nonzero.any().item() else None
        max_abs=mag.max().item()
        return row(n,max_abs if math.isfinite(max_abs) else None,True,rel,zero_mismatch,
                   rel is not None and not math.isfinite(rel))
    if isinstance(a,(tuple,list,dict)):
        if isinstance(a,dict):
            # bool and int compare equal as Python keys; retain key types in structural checks.
            if {(type(k),k) for k in a}!={(type(k),k) for k in b}: return row(1,None,False)
            pairs=((a[k],b[k]) for k in a)
        else:
            if len(a)!=len(b): return row(1,None,False)
            pairs=zip(a,b)
        n=0; ok=True; highest=None; rel=None; z=0; overflow=False
        for u,v in pairs:
            x=diff(u,v); n+=x["different"]; ok &= x["comparable"]
            if x["max_abs"] is not None: highest=max(highest or 0.,x["max_abs"])
            if x["max_rel_nonzero_ref"] is not None: rel=max(rel or 0.,x["max_rel_nonzero_ref"])
            z+=x["zero_ref_nonzero_count"] or 0; overflow |= x["relative_overflow"]
        return row(n,highest if ok else None,ok,rel,z,overflow)
    if isinstance(a,(int,float)) and not isinstance(a,bool):
        if not math.isfinite(a) or not math.isfinite(b): return row(1,None,False)
        mag=abs(a-b)
        rel=mag/abs(a) if a!=0 else None
        return row(a!=b,mag if math.isfinite(mag) else None,True,rel,a==0 and b!=0,
                   rel is not None and not math.isfinite(rel))
    if a is None or isinstance(a,(str,bool)): return row(a!=b)
    return row(1,None,False)


def state_pair(folder,epoch,data_sha):
    """Only call after trusted seal checks, or on files produced by our own completed child."""
    import torch
    for role in ROLES: regular(folder/role)
    last,best=[torch.load(folder/n,weights_only=True,map_location="cpu") for n in ROLES]
    cfg=dict(format="metric-field-codec-v1",width=16,epochs=2,seed=SEED,batch=2,data=data_sha,device="cpu")
    need(set(last)==LAST and set(best)==BEST,"unexpected checkpoint format/fields")
    need(diff(last["config"],cfg)["exact"] and diff(best["config"],cfg)["exact"] and
         best["width"]==16 and best["format"]==cfg["format"],"role or trainer config changed")
    need(type(last["epoch"]) is int and last["epoch"]==epoch and type(last["steps"]) is int and
         last["steps"]==2*epoch and type(best["epoch"]) is int and 1<=best["epoch"]<=epoch and
         math.isfinite(last["best"]) and best["score"]==last["best"],"not the expected updating generation")
    need(last["average"] is None and last["gpu_rng"] is None,"out-of-scope EMA or CUDA state")
    need(last["net"] and last["net"].keys()==best["state"].keys() and
         all(a.shape==best["state"][n].shape and a.dtype==best["state"][n].dtype==torch.float32
             for n,a in last["net"].items()),"codec structure or precision mismatch")
    opt=last["opt"]
    need(set(opt)=={"state","param_groups"} and len(opt["param_groups"])==1 and opt["state"] and
         len(opt["state"])==len(last["net"]) and
         all({"step","exp_avg","exp_avg_sq"}<=set(v) and v["step"].item()==last["steps"] for v in opt["state"].values())
         and last["lr"]["last_epoch"]==epoch,"AdamW or scheduler cursor mismatch")
    tmp=random.Random(0); tmp.setstate(last["rng"])
    cpu=torch.Generator(device="cpu"); cpu.set_state(last["cpu_rng"])
    need(diff(last,last)["exact"] and diff(best,best)["exact"],"nonfinite or unexpected numeric state")
    return last,best


def capture(folder, inp, data_sha, rec, expected_epochs):
    import numpy as np
    import torch
    from genesis_lite.gre.layers.forms import load_codec
    last,best=state_pair(folder,2,data_sha)
    need([v["epoch"] for v in rec]==expected_epochs and diff(rec,rec)["exact"],"resume ran wrong number of epochs")
    model=load_codec(folder/"best.pt").eval()
    params=dict(model.named_parameters())
    need(params and all(k in best["state"] and diff(x.detach(),best["state"][k])["exact"] for k,x in params.items()) and
         diff(model.state_dict(),best["state"])["exact"],"actual loader did not preserve all parameters/buffers")
    leaf=inp/FIELD_PATHS[-1]
    raw=np.load(leaf,allow_pickle=False)
    need(raw.shape==(32,)*3 and raw.dtype==np.float32 and np.isfinite(raw).all(),"wrong fixed validation input")
    with torch.inference_mode():
        output=model(torch.from_numpy(raw).reshape(1,1,32,32,32)).detach().cpu().contiguous().numpy()
    need(output.shape==(1,1,32,32,32) and output.dtype==np.float32 and np.isfinite(output).all(),"invalid local forward")
    with (folder/"forward.npy").open("xb") as f: np.save(f,output,allow_pickle=False)
    note=dict(epochs_observed=expected_epochs,steps=last["steps"],last_epoch=2,best_epoch=best["epoch"],
              best_score=best["score"],epoch2=rec[-1],finite=True,role_config=last["config"],
              loader_parameters_exact=True,parameter_tensors=len(params),parameter_count=sum(x.numel() for x in params.values()),
              local_forward_input_sha256=digest(leaf),output_shape=list(output.shape),output_dtype=str(output.dtype))
    publish(folder/"arm.json",note)
    return note


def values(folder,data_sha):
    """Read authenticated, already-frozen final state; never recompute B's native forward on A."""
    import torch
    import numpy as np
    last,best=state_pair(folder,2,data_sha)
    note=read_json(folder/"arm.json")
    need(note["steps"]==last["steps"] and note["last_epoch"]==last["epoch"] and note["best_epoch"]==best["epoch"]
         and note["best_score"]==best["score"] and note["loader_parameters_exact"] is True and
         note["parameter_tensors"]>0 and diff(note["role_config"],last["config"])["exact"] and
         note["epoch2"]["epoch"]==2 and note["finite"] is True,"inconsistent native arm receipt")
    raw=np.load(folder/"forward.npy",allow_pickle=False)
    need(raw.shape==(1,1,32,32,32) and raw.dtype==np.float32 and np.isfinite(raw).all(),"invalid saved native output")
    return {"config":last["config"],"epoch":last["epoch"],"steps":last["steps"],"last_net_state":last["net"],
            "selection_best_value":last["best"],"adamw_groups":last["opt"]["param_groups"],
            "adamw_state":last["opt"]["state"],"lr_scheduler":last["lr"],"python_rng":last["rng"],
            "torch_cpu_rng":last["cpu_rng"],"inactive_ema":last["average"],"inactive_gpu_rng":last["gpu_rng"],
            "best_epoch":best["epoch"],"best_score":best["score"],"best_format":best["format"],
            "best_config":best["config"],"best_width":best["width"],"best_state_and_proven_loader_parameters":best["state"],
            "native_loader_parameter_count":note["parameter_count"],"native_loader_parameter_tensors":note["parameter_tensors"],
            "native_forward_input":note["local_forward_input_sha256"],"native_forward_output":torch.from_numpy(raw),
            "epoch2_train":note["epoch2"]["train"],"epoch2_val":note["epoch2"]["val"],
            "epoch2_metrics":note["epoch2"]["metrics"]}


def compare_arms(first,second):
    fields={k:diff(v,second[k]) for k,v in first.items()}
    return {"exact":all(x["exact"] for x in fields.values()),"fields":fields}


def copy_roles(src,dst):
    dst.mkdir(mode=0o700)
    for nm in ROLES:
        regular(src/nm); shutil.copyfile(src/nm,dst/nm)


def copy_code(dst):
    dst.mkdir(mode=0o700)
    before=code_hashes(ROOT)
    for rel in SOURCES:
        p=dst/rel; p.parent.mkdir(parents=True,exist_ok=True); shutil.copyfile(ROOT/rel,p)
    need(before==code_hashes(dst)==code_hashes(ROOT),"source changed while copying")
    return before


def input_data(rows):
    return {"manifest":rows["data/manifest.json"]["sha256"],"fields":{p:rows[p]["sha256"] for p in FIELD_PATHS}}


def save_meta(s,sealed,kind,rows,h,hi,starts,control):
    meta=dict(schema="r5e.native."+kind+".v1",seed=SEED,protocol_sha256=PROTOCOL,
              input_sha256=hi,generation=h,data=input_data(rows),source_sha256=code_hashes(ROOT),
              initial_roles=starts,local_check=control,start_epoch=1,start_steps=2,end_epoch=2,end_steps=4,
              math_runtime=env_info(),resources_before_seal=s.check())
    publish(sealed/"meta.json",meta)
    out=seal(sealed,kind); check_seal(sealed,kind,out)
    return out


def source_prep(out):
    out=Path(out).absolute()
    s=Session(out)
    inp,aseal,original=out/"input",out/"sealed-a",out/"stopped-original"
    inp.mkdir(mode=0o700); aseal.mkdir(mode=0o700)
    shas=copy_code(inp/"source")
    data_sha=fixture(inp/"data",SEED)
    ref,adir=aseal/"uninterrupted",aseal/"direct"
    # The entire uninterrupted control and all its outcomes are strictly OUTSIDE the input tree.
    rec_full=s.train(inp,ref)
    need([r["epoch"] for r in rec_full]==[1,2],"uninterrupted reference incomplete")
    rec_stop=s.train(inp,original,"--stop-after",1)
    need([r["epoch"] for r in rec_stop]==[1],"stopped writer did not exit at epoch 1")
    state_pair(original,1,data_sha)
    h,roles=generation(original)
    copy_roles(original,inp/"direct"); samegen(inp/"direct",h)
    out_h=s.call(inp/"source","genesis_lite.checkpoint_generation","pack",original,inp/"packed",
                 "--expected-generation",h,"--shard-bytes",UNIT,"--max-bytes",ROLE_CAP).strip()
    need(h==out_h,"pack returned wrong external identity")
    head=seal(inp,"input")
    rows=check_input(inp,head,h)
    pub=dict(schema="r5e.input-handoff.v1",input_sha256=head,generation=h,files=len(rows)+1,
             bytes=byte_count(inp),sources=shas)
    # This is the ONLY external A handoff receipt, and identifies only the stopped generation.
    publish(out/"handoff-input.json",pub)
    copy_roles(original,adir); samegen(adir,h)
    actual=s.train(inp,adir,"--resume")
    capture(ref,inp,data_sha,rec_full,[1,2]); capture(adir,inp,data_sha,actual,[2])
    ctrl=compare_arms(values(ref,data_sha),values(adir,data_sha))
    ctrl["prefix_epoch1_exact"]=diff(rec_stop,rec_full[:1])["exact"]
    ctrl["exact"]=ctrl["exact"] and ctrl["prefix_epoch1_exact"]
    samegen(original,h); check_input(inp,head,h)
    ah=save_meta(s,aseal,"a",rows,h,head,{"stopped":roles,"direct":roles},
                 {"exact":ctrl["exact"],"prefix_epoch1_exact":ctrl["prefix_epoch1_exact"]})
    private=dict(schema="r5e.source-private.v1",input_sha256=head,generation=h,sealed_sha256=ah,
                 source_control=ctrl,resources=s.check())
    publish(out/"private-receipt.json",private); s.check()
    return private


def destination(inp,out,h_input,h):
    inp,out=Path(inp).absolute(),Path(out).absolute()
    if os.path.lexists(out): raise FileExistsError(out)
    need(not out.resolve().is_relative_to(inp.resolve()),"new destination must be outside the trusted input")
    # Reject the wrong full object, code, data, or generation BEFORE even creating an output or loading a tensor.
    rows=check_input(inp,h_input,h)
    s=Session(out); bseal=out/"sealed-b"; bseal.mkdir(mode=0o700)
    direct,restored=bseal/"direct",bseal/"restored"
    copy_roles(inp/"direct",direct); samegen(direct,h)
    val=s.call(inp/"source","genesis_lite.checkpoint_generation","restore",inp/"packed",restored,
               "--expected-generation",h,"--max-bytes",ROLE_CAP).strip()
    samegen(restored,h); need(val==h,"restored generation not trusted")
    starts={name:generation(p)[1] for name,p in (("direct",direct),("restored",restored))}
    data_sha=rows["data/manifest.json"]["sha256"]
    # Validate BOTH complete, identical role pairs before either training child may update anything.
    for p in (direct,restored): state_pair(p,1,data_sha)
    for name,p in (("direct",direct),("restored",restored)):
        rec=s.train(inp,p,"--resume"); capture(p,inp,data_sha,rec,[2])
    ctl=compare_arms(values(direct,data_sha),values(restored,data_sha))
    check_input(inp,h_input,h)
    bh=save_meta(s,bseal,"b",rows,h,h_input,starts,{"exact":ctl["exact"]})
    local=dict(schema="r5e.destination-private.v1",input_sha256=h_input,generation=h,sealed_sha256=bh,
               destination_control=ctl,resources=s.check())
    publish(out/"private-receipt.json",local); s.check()
    return local


def verify(a,b,out,h_a,h_b):
    a,b,out=map(lambda p:Path(p).absolute(),(a,b,out))
    if os.path.lexists(out): raise FileExistsError(out)
    need(not any(out.resolve().is_relative_to(p.resolve()) for p in (a,b)),"refuse writing within sealed results")
    arows=check_seal(a,"a",h_a); brows=check_seal(b,"b",h_b)
    am,bm=read_json(a/"meta.json"),read_json(b/"meta.json")
    common=("seed","protocol_sha256","input_sha256","generation","data","source_sha256",
            "start_epoch","start_steps","end_epoch","end_steps")
    need(all(am[k]==bm[k] for k in common) and am["seed"]==SEED and am["protocol_sha256"]==PROTOCOL
         and am["source_sha256"]==code_hashes(ROOT) and (am["start_epoch"],am["start_steps"],am["end_epoch"],am["end_steps"])
         ==(1,2,2,4),"different inputs, programs, or generation; no numerical conclusion")
    role_rows=am["initial_roles"]["stopped"]
    need(am["initial_roles"]=={"stopped":role_rows,"direct":role_rows} and
         bm["initial_roles"]=={"direct":role_rows,"restored":role_rows} and
         hashlib.sha256(canonical({"format":"genesis-training-generation-v1","members":role_rows})).hexdigest()==am["generation"],
         "starting bytes do not match the outside generation")
    s=Session(out)
    dha=am["data"]["manifest"]
    allv={}
    for kind,src in (("a",a),("b",b)):
        for name in STAGES[kind]:
            v=read_json(src/name/"arm.json")
            need(v["epochs_observed"]==([1,2] if name=="uninterrupted" else [2]) and
                 v["local_forward_input_sha256"]==am["data"]["fields"][FIELD_PATHS[-1]],"invalid per-host epoch or forward")
            allv[kind+"_"+name]=values(src/name,dha)
    pairs=(("a_uninterrupted","a_direct"),("b_direct","b_restored"),
           ("a_uninterrupted","b_direct"),("a_uninterrupted","b_restored"))
    cmp={x+"_vs_"+y:compare_arms(allv[x],allv[y]) for x,y in pairs}
    prefix=am["local_check"]["prefix_epoch1_exact"]
    need(type(prefix) is bool and type(am["local_check"]["exact"]) is bool and type(bm["local_check"]["exact"]) is bool,
         "invalid sealed controls")
    cmp["a_uninterrupted_vs_a_direct"]["prefix_epoch1_exact"]=prefix
    cmp["a_uninterrupted_vs_a_direct"]["exact"] &= prefix
    need(am["local_check"]["exact"]==cmp["a_uninterrupted_vs_a_direct"]["exact"] and
         bm["local_check"]["exact"]==cmp["b_direct_vs_b_restored"]["exact"],"local and separate comparator disagree")
    exact=all(v["exact"] for v in cmp.values())
    local=(cmp["a_uninterrupted_vs_a_direct"]["exact"],cmp["b_direct_vs_b_restored"]["exact"])
    verdict=("exact_on_these_two_cpu_environments" if exact else
             "local_controls_exact_but_cross_environment_not_exact" if all(local) else "within_environment_control_not_exact")
    result=dict(schema="r5e.transfer-verifier.v1",seed=SEED,independent_generations=1,source_count=len(SOURCES),
                source_sha256=am["source_sha256"],protocol_sha256=PROTOCOL,sealed_a=h_a,sealed_b=h_b,
                input_sha256=am["input_sha256"],generation=am["generation"],starting_roles=role_rows,
                starting_bytes_exact=True,starting_epoch_steps=[1,2],ending_epoch_steps=[2,4],
                data=am["data"],source_env=am["math_runtime"],destination_env=bm["math_runtime"],
                exact=exact,verdict=verdict,atol=0,rtol=0,relative_reference="left_arm_absolute_value; zero separate",comparisons=cmp,
                a_forward_sha256={n:arows[n+"/forward.npy"]["sha256"] for n in STAGES["a"]},
                b_forward_sha256={n:brows[n+"/forward.npy"]["sha256"] for n in STAGES["b"]},
                resources={"source_before_seal":am["resources_before_seal"],"destination_before_seal":bm["resources_before_seal"],
                           "verifier_before_report":s.check()},
                exclusions=["training quality","minibatch cursor","GPU","EMA","general hardware","distributed training"],
                raw_reserialized_final_checkpoints_not_numeric_criterion=True)
    check_seal(a,"a",h_a); check_seal(b,"b",h_b)
    publish(out/"report.json",result); s.check()
    return result


def formal_environment(side):
    """Do not silently change builds or misreport an unprepared environment as a negative trial."""
    import site
    import torch
    wanted={"numpy":"2.1.3","scipy":"1.16.0","scikit-image":"0.26.0","pydantic":"2.14.4"}
    need(all(metadata.version(k)==v for k,v in wanted.items()),"unverified numerical dependency versions")
    py,build=("3.12.16","2.7.1+cpu") if side=="b" else ("3.12.2","2.7.1+cu126")
    need(sys.version.split()[0]==py and str(torch.__version__)==build,"unverified interpreter or Torch build")
    if side=="b":
        conf=Path(sys.prefix)/"pyvenv.cfg"
        need(sys.prefix!=sys.base_prefix and site.ENABLE_USER_SITE is False and
             re.search(r"^include-system-site-packages\s*=\s*false\s*$",bounded(conf,8192).decode(),re.M|re.I),
             "destination requires a private environment without system or user site packages")


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    q=p.add_subparsers(dest="mode",required=True)
    cmd=q.add_parser("source-prep"); cmd.add_argument("new_a",type=Path)
    cmd=q.add_parser("destination"); cmd.add_argument("sealed_input",type=Path); cmd.add_argument("new_b",type=Path)
    cmd.add_argument("--expected-input",required=True); cmd.add_argument("--expected-generation",required=True)
    cmd=q.add_parser("verify"); cmd.add_argument("sealed_a",type=Path); cmd.add_argument("sealed_b",type=Path)
    cmd.add_argument("new_report",type=Path); cmd.add_argument("--expected-a",required=True); cmd.add_argument("--expected-b",required=True)
    args=p.parse_args(argv)
    if args.mode=="source-prep":
        formal_environment("a")
        r=source_prep(args.new_a)
        print(json.dumps({"stage":"source-prep","handoff":"handoff-input.json","private_seal":"private-receipt.json",
                          "source_control_exact":r["source_control"]["exact"]}))
        return 0 if r["source_control"]["exact"] else 1
    if args.mode=="destination":
        formal_environment("b")
        r=destination(args.sealed_input,args.new_b,args.expected_input,args.expected_generation)
        print(json.dumps({"stage":"destination","seal":"private-receipt.json","local_exact":r["destination_control"]["exact"]}))
        return 0 if r["destination_control"]["exact"] else 1
    formal_environment("a")
    r=verify(args.sealed_a,args.sealed_b,args.new_report,args.expected_a,args.expected_b)
    print(json.dumps({"stage":"verify","exact":r["exact"],"verdict":r["verdict"]}))
    return 0 if r["exact"] else 1


if __name__=="__main__":
    raise SystemExit(main())

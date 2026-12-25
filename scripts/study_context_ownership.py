"""Bounded R5f study of separate packet, replay and retained-payload contracts.

Use python -B -m scripts.study_context_ownership NEWDIR. No external snapshots/weights.
"""
import argparse
import gc
import hashlib
import json
import os
from pathlib import Path
import resource
import shutil
import signal
import sqlite3
import stat
import struct
import subprocess
import sys
import time
from dataclasses import dataclass
from importlib import metadata

ROOT=Path(__file__).resolve().parents[1]
PROTO="e9d54e251084e89375285cdf8336fd78f8de467a703e70f072b8e9aaec5ddb30"
COMMON=("docs/R5F_PROTOCOL.md","scripts/study_context_ownership.py")
PKG=("genesis_lite/__init__.py","genesis_lite/world/__init__.py")
C3SRC=PKG+("genesis_lite/world/recall_binding.py",)
WORLDSRC=PKG+tuple("genesis_lite/"+n+".py" for n in
    ("config","emotion","io","materials","memory","planning","runtime","schema","world/appearance","world/articulated",
     "world/autonomy","world/contracts","world/geometry","world/journal","world/mesh","world/motion","world/physics",
     "world/registry","world/render","world/sdf","world/shading","world/timeline","world/tonemap"))
NATIVE=("tests/world_context_budget.cpp","native/runtime/execution.hpp")
CAP=64<<20
HEX=lambda b:hashlib.sha256(b).hexdigest()

def need(a,msg):
    if not a:raise ValueError(msg)

def encode(x):
    return (json.dumps(x,ensure_ascii=False,sort_keys=True,separators=(",",":"),allow_nan=False)+"\n").encode()

def put(p,data):
    with p.open("xb") as f:f.write(data)

def load_json(p):
    need(p.is_file() and not p.is_symlink() and p.stat().st_size<=16<<20,"invalid private JSON file")
    return json.loads(p.read_bytes())

def digest(p):
    with p.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def source_lock(part,missing=False):
    names={"c3":C3SRC,"world":WORLDSRC,"native":NATIVE}[part]+COMMON
    rows={}
    for n in sorted(set(names)):
        p=ROOT/n
        if missing and not p.exists():return None
        s=p.lstat();need(stat.S_ISREG(s.st_mode) and s.st_nlink==1 and p.resolve()==ROOT/n,"untrusted source file")
        rows[n]=digest(p)
    need(rows["docs/R5F_PROTOCOL.md"]==PROTO,"unverified protocol")
    return rows

def rss():
    kb=int(next(x for x in Path("/proc/self/status").read_text().splitlines() if x.startswith("VmRSS:")).split()[1])
    return {"current_kib":kb,"high_water_kib":resource.getrusage(resource.RUSAGE_SELF).ru_maxrss}

def prep_numeric():
    import torch
    torch.set_num_threads(1)
    if torch.get_num_interop_threads()!=1:torch.set_num_interop_threads(1)
    return torch

def restricted_env():
    env=dict(os.environ,PYTHONDONTWRITEBYTECODE="1",CUDA_VISIBLE_DEVICES="",OMP_NUM_THREADS="1",
       OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1",NUMEXPR_NUM_THREADS="1",BLIS_NUM_THREADS="1",
       VECLIB_MAXIMUM_THREADS="1",GENESIS_ORT_THREADS="1",HF_HUB_OFFLINE="1",USE_TF="0")
    env.pop("PYTHONPATH",None)
    return env

def make_ctx(i):
    from genesis_lite.world.recall_binding import Context
    return Context(i,1,1,i,1,2,3)

def make_row(i,torch):
    offsets=torch.arange(16,dtype=torch.float32)/128
    h=torch.empty(4,17,dtype=torch.float32)
    h[:,:16]=i+torch.arange(4,dtype=torch.float32)[:,None]/8+offsets
    h[:,16]=torch.tensor([1. if (i+t)%2==0 else -1. for t in range(4)])
    c=-i+torch.arange(16,dtype=torch.float32)/32
    return h,c

def c3_worker(n):
    """Genuinely create/hold N distinct rows; compare bits by an independent scalar formula."""
    from genesis_lite.world.recall_binding import capture, verified_batch
    import numpy as np
    torch=prep_numeric(); h0,c0=make_row(137,torch)
    packet,receipt=capture(make_ctx(137),h0,c0)
    warm=verified_batch([packet],[make_ctx(137)],[receipt])
    need(warm[0]==[0],"bad warmup"); del h0,c0,packet,receipt,warm;gc.collect()
    stamps=[rss()];start=time.monotonic()
    packets=[];external=[];receipts=[]
    for i in range(1,n+1):
        p,s=capture(make_ctx(i),*make_row(i,torch));packets.append(p);receipts.append(s)
        external.append(make_ctx(i)) # independent expectation, not incidental packet reference
    stamps.append(rss());cap_t=time.monotonic()-start
    then=time.monotonic();out=verified_batch(packets,external,receipts);stamps.append(rss());batch_t=time.monotonic()-then
    ins={"history_bytes":0,"cue_bytes":0,"payload_bytes":0,"header_bytes":0,"receipt_bytes":0}
    witnessed=hashlib.sha256();payloads=set();owners=set();out_hash=hashlib.sha256()
    if n:
        ix,h,c=out
        need(ix==list(range(n)) and tuple(h.shape)==(n,4,17) and tuple(c.shape)==(n,16)
             and h.dtype==torch.float32 and c.dtype==torch.float32 and h.is_contiguous() and c.is_contiguous(),"batched API")
        need(h.device.type==c.device.type=="cpu","CPU outputs")
        hn=h.numpy();cn=c.numpy()
        for row,(p,e,s) in enumerate(zip(packets,external,receipts,strict=True),1):
            need(p.context==e and p.context is not e,"context producer separation")
            vals=[v for t in range(4) for v in ([row+t/8+j/128 for j in range(16)]+[1. if (row+t)%2==0 else -1.])]
            raw_h=struct.pack("<68f",*vals);raw_c=struct.pack("<16f",*[-row+j/32 for j in range(16)])
            need(p.payload==raw_h+raw_c and hn[row-1].astype("<f4",copy=False).tobytes()==raw_h and
                 cn[row-1].astype("<f4",copy=False).tobytes()==raw_c,"source or verified row differs at FP32 bits")
            header=e.header();need(header==struct.pack("<7Q",row,1,1,row,1,2,3) and len(s)==32,"context wire format")
            ins["history_bytes"]+=len(raw_h);ins["cue_bytes"]+=len(raw_c);ins["payload_bytes"]+=len(p.payload)
            ins["header_bytes"]+=len(header);ins["receipt_bytes"]+=len(s)
            owners.add(e.entity);payloads.add(p.payload)
            witnessed.update(header);witnessed.update(p.payload);witnessed.update(s)
            out_hash.update(raw_h);out_hash.update(raw_c)
        logical_out=sum(v.numel()*v.element_size() for v in (h,c))
        storage_unique={v.untyped_storage().data_ptr():v.untyped_storage().nbytes() for v in (h,c)}
    else:
        need(out is None,"empty input did not return None");logical_out=0;storage_unique={}
    need(len(owners)==len(payloads)==len({id(p.payload) for p in packets})==n,"duplicated packet or payload")
    total=sum(ins[k] for k in ("payload_bytes","header_bytes","receipt_bytes"))
    need(total==424*n and logical_out==336*n,"wire sizes")
    return dict(n=n,verified=n,different_sources=len(owners),different_payload_values=len(payloads),
        actual_captured_distinct_payload_objects=n,input_parts=ins,logical_input_bytes=total,
        output_tensor_logical_bytes=logical_out,observed_unique_output_storage_bytes=sum(storage_unique.values()),
        rss_stages=dict(zip(("warmed","captured_retained","batch_retained"),stamps,strict=True)),
        self_delta_kib={k:{v:a[v]-stamps[0][v] for v in a} for k,a in zip(("capture","output"),stamps[1:])},
        capture_s=cap_t,verify_batch_s=batch_t,warmup_id=137,source_sequence_sha256=witnessed.hexdigest(),
        verified_sequence_sha256=out_hash.hexdigest(),actual_api=True,empty_returned_none=not n,
        cpu=True,torch=str(torch.__version__),numpy=np.__version__)

def c3_controls():
    from dataclasses import replace
    from genesis_lite.world.recall_binding import capture,verified_batch
    torch=prep_numeric();h,c=make_row(211,torch);a=make_ctx(211);b=make_ctx(212)
    p,s=capture(a,h,c);q,z=capture(b,h,c)
    need(p.payload==q.payload and s!=z,"identity not bound")
    context=[a,replace(a,entity=999),replace(a,branch=2),replace(a,generation=3),
             replace(a,revision=a.revision+1),replace(a,acquired=0),replace(a,available=4),replace(a,query_tick=4),a,b]
    packets=[p]*9+[q]; receipts=[s]*8+[z,z]
    got=verified_batch(packets,context,receipts)
    need(got is not None and got[0]==[0,9] and verified_batch([p,q],[b,a],[s,z]) is None,"mixed/total refusal")
    try: verified_batch([p],[a],[])
    except ValueError:pass
    else:raise ValueError("unmatched sequence accepted")
    return {"mixed_indices":got[0],"all_rejected_none":True,"unequal_lengths_refused":True,
            "same_payload_separate_trusted_context":True}

@dataclass(frozen=True)
class Design:
    end:int=40
    split:int=24
    width:int=32
    repeat:int=128
    check:int=8
    def witnesses(self):
        return sorted({n for n in (0,4,8,self.split,self.width,self.width+1,self.end) if n<=self.end})

ENG=Design(7,3,4,5,2)
def text_at(cond,branch,t,d):
    k="p" if t<=d.split else branch
    need(k in ("p","m","v") and cond in ("ascii","utf8"),"unknown case")
    return f"{k}{t:02d}:"+("a" if cond=="ascii" else "茶")*d.repeat

def canonical(x):
    from genesis_lite.world.journal import dumps
    return dumps(x).encode("utf-8")

def world_bytes(rt):return canonical(rt.timeline.world.model_dump(mode="json"))

class Neutral:
    def predict(self,event,prior,settings):return prior.model_copy(deep=True)

def new_rt(folder,d,initialize=False):
    from genesis_lite.config import Settings
    from genesis_lite.runtime import Runtime
    from genesis_lite.world.registry import builtin
    from genesis_lite.world.contracts import World,Object
    from genesis_lite.world.autonomy import AgentState
    defs=builtin();st=Settings(checkpoint_interval=d.check,max_ticks=max(100,d.end))
    need(st.object_budget==2048,"default object budget changed")
    rt=Runtime(folder,st,defs,emotion=Neutral())
    if initialize:
        objects=[Object(id=v,kind="box",position=(4.*i,0.,1.),dynamic=False,
          agent=(AgentState(mode="idle",memory_budget=d.width,memory=(["sentinel-own"] if i==1 else [])) if i<2 else None))
          for i,v in enumerate(("target","other","passive1","passive2"))]
        rt.load_data(World(definitions=defs,objects=objects).model_dump(mode="json"))
        need(not rt.timeline.events and rt.timeline.tick==0,"unexpected setup event")
    return rt

def contents(rt,cond,branch,t,d):
    objects=rt.timeline.world.objects
    need([o.id for o in objects]==["target","other","passive1","passive2"] and len(objects)==4,"object ID or order")
    want=[text_at(cond,branch,k,d) for k in range(max(1,t-d.width+1),t+1)]
    need(objects[0].agent.memory==tuple(want) and objects[1].agent.memory==("sentinel-own",)
        and all(o.agent is None for o in objects[2:]),"wrong personal window, leakage, or future memory")
    pre=[{"codepoints":len(s),"utf8_bytes":len(s.encode("utf-8"))} for s in want]
    return dict(count=len(want),codepoints=sum(v["codepoints"] for v in pre),utf8_bytes=sum(v["utf8_bytes"] for v in pre),
        per_event_units=pre,window_digest=HEX(canonical(want)),other_marker_unchanged=True,passive_without_agent=2)

def frame_encode(payload):return struct.pack("<Q",len(payload))+payload+hashlib.sha256(payload).digest()

def frame_decode(raw,expected):
    need(len(raw)>=40 and HEX(raw)==expected,"external causal frame digest")
    n,=struct.unpack("<Q",raw[:8]);b=raw[8:-32]
    need(n==len(b) and raw[-32:]==hashlib.sha256(b).digest(),"causal frame length/body digest")
    obj=json.loads(b)
    need(obj.get("version")==8 and obj.get("keyframes")==[] and canonical(obj)==b,"non-canonical event body")
    return obj


def sqlite_sizes(db):
    from contextlib import closing
    with closing(sqlite3.connect(db.resolve().as_uri()+"?mode=ro",uri=True)) as con:
        rows={t:dict(zip(("rows","payload_utf8_bytes"),con.execute(
          f"SELECT count(*),coalesce(sum(length(cast(payload as blob))),0) FROM {t}").fetchone()))
          for t in ("metadata","events","keyframes","cursor")}
        patches=[json.loads(v[0])["patch"] for v in con.execute("SELECT payload FROM events ORDER BY seq")]
        rows["event_patch_only_utf8_bytes"]=sum(len(canonical(v)) for v in patches)
    rows["file_sizes"]={s:(Path(str(db)+s).stat().st_size if Path(str(db)+s).exists() else None)
                        for s in ("","-wal","-shm")}
    return rows

def causal(raw):return {**raw,"keyframes":[]}

def baseline_signature(db):
    from genesis_lite.world.journal import read_journal
    raw=read_journal(db)
    # Read-only observation of immutable baseline, not target Runtime.load_data or save.
    need(not raw["events"] and raw["tick"]==0 and raw["root"]==raw["head"],"not baseline")
    return dict(db_sha256=digest(db),root=raw["root"],head=raw["head"],tick=raw["tick"],
                events=len(raw["events"]),initial_world_sha256=HEX(canonical(raw["initial"])),
                content_sha256=HEX(canonical(raw)))

def document_state(t):
    return dict(root=t.root,events=[e.data() for e in t.events.values()],branches=t.branches.copy(),
                branch_ticks=t.branch_ticks.copy(),head=t.head,tick=t.tick)

def verify_replay(rt,cond,d,wit,expected_causal):
    t=rt.timeline
    need(t.root==expected_causal["root"] and t.head==expected_causal["head"] and t.tick==expected_causal["tick"]
         and t.branches==expected_causal["branches"] and t.branch_ticks==expected_causal["branch_ticks"]
         and [e.data() for e in t.events.values()]==expected_causal["events"],"replayed event DAG/cursor")
    main=f"main{d.end}";alt=f"alt{d.end}"; pre=f"prefix{d.split}"
    need(set(t.branches)=={main,alt,pre} and t.branch_ticks=={main:d.end,alt:d.end,pre:d.split},
         "unexpected bookmarks")
    paths=[[e.id for e in t.path(t.branches[k])] for k in (main,alt,pre)]
    need(len(t.events)==2*d.end-d.split and paths[0][:d.split]==paths[1][:d.split]==paths[2] and
         len(paths[0])==len(paths[1])==d.end and set(paths[0][d.split:]).isdisjoint(paths[1][d.split:]),
         "wrong shared prefix or suffix")
    for k in (main,alt):
        p=t.path(t.branches[k])
        need([e.tick for e in p]==list(range(1,d.end+1)) and
             all(e.cause=="agent-event" and list(e.patch["upsert"])==["target"] for e in p),"not original target commits")
    obs={}
    for k,b in ((main,"m"),(alt,"v")):
        seq={}
        for i in d.witnesses():
            t.checkout(k,i)
            actual=world_bytes(rt); oracle=wit[b][str(i)]
            if isinstance(oracle,str):ok=(actual==oracle.encode("utf-8"))
            else:ok=(oracle==dict(sha256=HEX(actual),size=len(actual)))
            need(ok,"full world differs from original live witness")
            seq[str(i)]=contents(rt,cond,b,i,d)
        obs[k]=seq
    t.checkout(alt,d.end)
    return {"full_worlds_exact":True,"event_bodies_exact":True,"head":t.head,"root":t.root,
            "unique_events":len(t.events),"prefix_events":len(paths[2]),"per_branch_events":[len(v) for v in paths[:2]],
            "event_ids_sha256":HEX(canonical(list(t.events))),"private_windows":obs}

def fresh_replay(folder,cond,d,raw,wit,expected_causal):
    rt=new_rt(folder,d);rt.load_data(raw)
    return rt,verify_replay(rt,cond,d,wit,expected_causal)

def study_world(folder,cond,d):
    from genesis_lite.world.journal import read_journal
    folder.mkdir(mode=0o700);rt=new_rt(folder,d,True);ss=[rss()]
    rt.save(folder/"baseline.sqlite");base=baseline_signature(folder/"baseline.sqlite")
    wit={"m":{"0":world_bytes(rt).decode()},"v":{}};live={}
    def mark(b,i):
        if i in d.witnesses():wit[b][str(i)]=world_bytes(rt).decode();contents(rt,cond,b,i,d)
    for i in range(1,d.end+1):
        rt.timeline.step(1);rt.event("target",text_at(cond,"m",i,d));mark("m",i)
        if i==d.split:rt.timeline.bookmark(f"prefix{d.split}")
    rt.timeline.bookmark(f"main{d.end}");t=rt.timeline;t.checkout(f"prefix{d.split}",d.split)
    wit["v"]={k:v for k,v in wit["m"].items() if int(k)<=d.split}
    for i in range(d.split+1,d.end+1):
        t.step(1);rt.event("target",text_at(cond,"v",i,d));mark("v",i)
    t.bookmark(f"alt{d.end}");ss.append(rss());src=t.dump()
    req=causal(src);o=world_bytes(rt);body=canonical(req);frame=frame_encode(body)
    put(folder/"C.frame",frame);put(folder/"O.frame",o);put(folder/"live-witness.json",encode(wit))
    hashes={b:{i:dict(sha256=HEX(v.encode("utf-8")),size=len(v.encode("utf-8"))) for i,v in m.items()} for b,m in wit.items()}
    put(folder/"witness-anchors.json",encode(hashes))
    trusted=dict(c_bytes=len(frame),o_bytes=len(o),c_sha256=HEX(frame),o_sha256=HEX(o),body_sha256=HEX(body))
    put(folder/"trusted.json",encode(trusted))
    # Validate refusal on the real Runtime before any further state transition.
    guard=canonical(rt.timeline.dump())
    for ident,msg in (("target"," \t"),("unlisted","x")):
        try:rt.event(ident,msg)
        except ValueError:pass
        else:raise ValueError("accepted invalid runtime event")
        need(canonical(rt.timeline.dump())==guard,"failed event mutated world/DAG")
    rt.save(folder/"source.sqlite");raw=read_journal(folder/"source.sqlite")
    need(raw["keyframes"] and causal(raw)==req,"SQLite causal representation drift")
    rt1,yes=fresh_replay(folder,cond,d,raw,wit,req)
    rt2,no=fresh_replay(folder,cond,d,causal(raw),wit,req)
    need(yes==no and world_bytes(rt2)==o,"persisted vs regenerated keyframes")
    target=new_rt(folder,d,True);unchanged=canonical(target.timeline.dump())
    broken={**req,"events":req["events"][1:]}
    try:target.load_data(broken)
    except ValueError:pass
    else:raise ValueError("missing required ancestor accepted")
    need(canonical(target.timeline.dump())==unchanged,"rejected input replaced target")
    ss.append(rss())
    lexical=[text_at(cond,"m",i,d) for i in range(1,d.end+1)]+[text_at(cond,"v",i,d) for i in range(d.split+1,d.end+1)]
    sizes=sqlite_sizes(folder/"source.sqlite")
    need(sizes["events"]["rows"]==len(lexical),"journal unique event count")
    return dict(status="pass",condition=cond,objects=4,active=2,active_receivers=1,passive=2,
        unchanged_world_limit=rt.settings.object_budget,backend=raw["backend"],backend_options=raw["backend_options"],
        units={"format":"ASCII prefix (branch character plus two digits plus colon) and repeated scalar",
            "total_event_codepoints":sum(map(len,lexical)),"total_event_utf8_bytes":sum(len(v.encode("utf-8")) for v in lexical),
            "per_unique_event":[[len(v),len(v.encode("utf-8"))] for v in lexical]},
        journal=sizes,frame=trusted,baseline=base,live_persisted_and_keyframeless_equal=True,
        original_keyframes=len(raw["keyframes"]),persisted_keyframes_at_second_load=0,
        missing_required_ancestor_rejected_unchanged=True,blank_and_wrong_entity_rejected_unchanged=True,
        rss_stages=dict(zip(("initial","live","after_reopens"),ss)),witness=yes)

def helper_config():
    base=Path(os.environ.get("GENESIS_R5F_ORT_ROOT",str(ROOT/"workspace/onnxruntime-linux-x64-1.20.1"))).absolute()
    inc=base/"include";lib=base/"lib";cxx=shutil.which("g++")
    ok=bool(cxx and (inc/"onnxruntime_cxx_api.h").is_file() and (lib/"libonnxruntime.so.1.20.1").is_file()
        and (ROOT/NATIVE[0]).is_file() and (ROOT/NATIVE[1]).is_file())
    return ok,cxx,inc,lib

def helper_build(out):
    ok,cxx,inc,lib=helper_config();need(ok,"existing authorized ORT 1.20.1 development build unavailable")
    dest=out/"budget-helper";need(not os.path.lexists(dest),"existing helper")
    cmd=[cxx,"-std=c++17","-O2","-I"+str(inc),str(ROOT/NATIVE[0]),"-L"+str(lib),
    "-Wl,-rpath,"+str(lib),"-lonnxruntime","-lcrypto","-o",str(dest)]
    with (out/"compile.private.log").open("xb") as log:
        z=subprocess.run(cmd,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,timeout=45)
    need(z.returncode==0,"native helper build failed (private compiler receipt)")
    return dest

def native_gate(helper,c,o,cap,info):
    env=restricted_env();env.update(GENESIS_SHARED_BYTES=str(cap),GENESIS_ORT_THREADS="1")
    p=subprocess.run([helper,c,o],cwd=helper.parent,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
         timeout=10,check=False)
    need(p.returncode==0 and len(p.stdout)<65536 and not p.stderr,"native quota process failed")
    v=json.loads(p.stdout);C=info["c_bytes"];O=info["o_bytes"];cok=cap>=C;ook=cap>=C+O
    expected=dict(schema=1,decision="full" if ook else ("c_only" if cok else "reject_c"),cap=cap,threads=1,
        c_bytes=C,o_bytes=O,c_reserved=cok,o_attempted=cok,o_reserved=ook,c_opened=cok,o_opened=ook,
        c_read_bytes=C if cok else 0,o_read_bytes=O if ook else 0,
        c_sha256=info["c_sha256"] if cok else None,c_after_sha256=info["c_sha256"] if cok else None,
        o_sha256=info["o_sha256"] if ook else None,retained_before=0,retained_after_c=C if cok else 0,
        retained_after_o=(C if cok else 0)+(O if ook else 0),retained_after_o_scope=C if cok else 0,
        retained_after_c_scope=0,c_buffer_bytes=C if cok else 0,o_buffer_bytes=O if ook else 0,
        peak_buffer_payload_bytes=(C if cok else 0)+(O if ook else 0),sizeof_byte=1)
    need(all(k in v and v[k]==val for k,val in expected.items()),"native grant/bytes/scope differs from preregistration")
    return v

def study_gates(folder,cond,d,helper):
    from genesis_lite.world.journal import read_journal
    frame_c=folder/"C.frame";frame_o=folder/"O.frame"
    info=load_json(folder/"trusted.json");C,O=(info[k] for k in ("c_bytes","o_bytes"))
    need(frame_c.stat().st_size==C and frame_o.stat().st_size==O,"frame metadata differs from source")
    root=folder/"baseline.sqlite";base=baseline_signature(root)
    outcomes={}
    for label,cap in (("C-1",C-1),("C",C),("C+O-1",C+O-1),("C+O",C+O)):
        dest=folder/("gate-"+label);dest.mkdir(mode=0o700);db=dest/"world.sqlite"
        shutil.copyfile(root,db); before=baseline_signature(db)
        need(base==before,"private baseline clone differs")
        v=native_gate(helper,frame_c,frame_o,cap,info)
        if v["c_reserved"]:
            # No target-side frame read/world load/save occurs before affirmative native action.
            raw=frame_decode(frame_c.read_bytes(),info["c_sha256"]);need(HEX(canonical(raw))==info["body_sha256"],"outside body commitment")
            # Only source-time hashes/lengths after grant: denied cache is not read via a copy of its contents.
            wit=load_json(folder/"witness-anchors.json")
            rt,chk=fresh_replay(dest,cond,d,raw,wit,raw)
            rebuilt=world_bytes(rt);need(HEX(rebuilt)==info["o_sha256"] and len(rebuilt)==O,"cache regeneration differs")
            rt.save(db); reopen=read_journal(db);need(causal(reopen)==raw,"SQLite published causal bytes drift")
            boot,again=fresh_replay(dest,cond,d,reopen,wit,raw);need(chk==again and world_bytes(boot)==rebuilt,"committed history differs")
            if v["o_reserved"]:
                body_o=frame_o.read_bytes();need(HEX(body_o)==info["o_sha256"] and body_o==rebuilt,"optional cache source drift")
                put(dest/"optional.cache",body_o)
            extra=dict(target_commit=True,full_causal_dag_exact=True,unique_events=len(raw["events"]),
                replayed_world_exact=True,both_branches_and_windows_exact=True,source_witness_method="postgrant SHA256 and length only; literal full-world oracle tested separately in layer 2",
                history_retained_after_commit=sqlite_sizes(db)["events"]["rows"],regenerated_o_sha256=HEX(rebuilt),
                optional_published=(dest/"optional.cache").is_file(),journal_sha256=digest(db))
        else:
            after=baseline_signature(db);need(after==base and not (dest/"optional.cache").exists(),"rejection modified baseline")
            extra=dict(target_commit=False,baseline_before=before,baseline_after=after,unchanged=True,
                       causal_rows=0,optional_published=False,frame_reads_on_target=0)
        need(extra["optional_published"]==v["o_reserved"],"cache publication disagrees with grant")
        outcomes[label]={"native":v,"target":extra}
    return {"status":"pass","condition":cond,"gates":outcomes}


def budget_monitor(args,dest,tag,deadline,env,scope,metrics):
    env={**env}; out=dest/(tag+".private.out"); err=dest/(tag+".private.err")
    def tree(pid):
        todo=[pid]; seen=set();kb=0
        while todo:
            a=todo.pop()
            if a in seen:continue
            seen.add(a)
            try:
                rows=Path(f"/proc/{a}/status").read_text().splitlines()
                v=next((x for x in rows if x.startswith("VmRSS:")),None)
                if v:kb+=int(v.split()[1])
                todo.extend(map(int,Path(f"/proc/{a}/task/{a}/children").read_text().split()))
            except (OSError,ProcessLookupError):pass
        return kb
    def usage():return sum(p.stat().st_size for p in scope.rglob("*") if p.is_file() and not p.is_symlink())
    begin=time.monotonic(); peak=0;disk=0;halt=None
    with out.open("xb") as stdout,err.open("xb") as stderr:
        p=subprocess.Popen(args,cwd=ROOT,env=env,stdout=stdout,stderr=stderr,start_new_session=True)
        try:
            while p.poll() is None:
                peak=max(peak,tree(p.pid)+rss()["current_kib"])
                try:disk=max(disk,usage())
                except FileNotFoundError:pass
                if time.monotonic()>=deadline or peak>4*1024**2 or disk>CAP:
                    halt="registered resource budget reached";os.killpg(p.pid,signal.SIGKILL);break
                time.sleep(.08)
        except BaseException:
            if p.poll() is None:os.killpg(p.pid,signal.SIGKILL)
            p.wait();raise
        rc=p.wait()
    metrics[tag]=dict(seconds=time.monotonic()-begin,tree_rss_sample_peak_kib=peak,artifact_bytes=usage(),
                      exit_code=rc,stop=halt)
    if halt:raise RuntimeError(halt)
    if rc:
        # Only controlled exception type/reason, not paths/tracebacks, in published output.
        raw=err.read_text(errors="replace").splitlines();last=raw[-1] if raw else "no diagnostic"
        reason=last.split(":",1)[0][:80];raise RuntimeError(tag+" returned "+str(rc)+" ("+reason+")")
    need(out.stat().st_size<=12<<20,"unexpected worker output")
    return out

def dependencies(part):
    if part=="c3":
        from genesis_lite.world.recall_binding import capture,verified_batch
        import torch,numpy
        return dict(torch=str(torch.__version__),numpy=numpy.__version__)
    if part=="world":
        from genesis_lite.runtime import Runtime
        from genesis_lite.world.journal import read_journal
        import numpy,pydantic,PIL,psutil
        return {"numpy":numpy.__version__,"pydantic":pydantic.__version__,"pillow":PIL.__version__,
                "psutil":psutil.__version__,"sqlite":sqlite3.sqlite_version}
    ok,_,_,_=helper_config();return {"existing_cpp_ort_1_20_1":ok}

def wrapper(args):
    """Worker modes are internal to one sealed invocation."""
    folder=Path(args.newdir).absolute();mode=args.worker;d=ENG if args.engineering else Design()
    if mode.startswith("dep-"):
        part=mode[4:]
        try:r=dict(available=True,versions=dependencies(part))
        except (ImportError,ModuleNotFoundError,OSError) as e:r=dict(available=False,missing=getattr(e,"name",None) or type(e).__name__)
    elif mode=="c3":r=c3_worker(args.count)
    elif mode=="controls":r=c3_controls()
    elif mode=="world":
        prep_numeric();r=study_world(folder/args.condition,args.condition,d)
    elif mode=="gates":
        prep_numeric();r=study_gates(folder/args.condition,args.condition,d,folder/"budget-helper")
    elif mode=="compile":r={"ran":True,"binary_sha256":digest(helper_build(folder))}
    else:raise ValueError("unknown internal mode")
    print(json.dumps(r,sort_keys=True,allow_nan=False,separators=(",",":")))

def run(folder,engineering=False,replica=False):
    folder=Path(folder).absolute();need(not os.path.lexists(folder),"new private root required")
    os.umask(0o077);folder.mkdir(mode=0o700);wrk=folder/"workers";wrk.mkdir(mode=0o700)
    start=time.monotonic();deadline=start+180;aff=sorted(os.sched_getaffinity(0))[:2]
    need(aff,"no usable CPU");os.sched_setaffinity(0,aff);env=restricted_env()
    conf=ENG if engineering else Design();mode="engineering" if engineering else ("replica" if replica else "formal")
    source={k:source_lock(k,missing=replica) for k in ("c3","world","native")}
    for k,v in source.items():
        if not v:continue
        ex=os.environ.get("GENESIS_R5F_SOURCE_"+k.upper())
        if ex:need(HEX(encode(v))==ex,"externally frozen source mismatch: "+k)
    metrics={}; parts={}; dependencies_by_layer={}
    def worker(tag,kind,options=()):
        args=[sys.executable,"-B","-m","scripts.study_context_ownership",str(folder),"--worker",kind]
        if engineering:args.append("--engineering")
        dest=budget_monitor(args+list(options),wrk,tag,deadline,env,folder,metrics)
        return load_json(dest)
    for k in ("c3","world","native"):
        if not source[k]:
            from importlib.util import find_spec
            candidates={"c3":["numpy","torch"],"world":["numpy","torch","PIL","pydantic","psutil"],"native":[]}[k]
            lack=[m for m in candidates if not find_spec(m)]
            dependencies_by_layer[k]={"available":False,"required_python_modules_not_found":lack,
                "existing_private_ort_cpp_development_files":((helper_config()[2]/"onnxruntime_cxx_api.h").is_file()
                 and (helper_config()[3]/"libonnxruntime.so.1.20.1").is_file()) if k=="native" else None,
                "missing":"unavailable layer; intentionally did not transfer its unused source"}
        else:
            try:dependencies_by_layer[k]=worker("dependency-"+k,"dep-"+k)
            except RuntimeError as e:dependencies_by_layer[k]={"available":False,"missing":str(e)}
        if k=="native" and dependencies_by_layer[k].get("versions",{}).get("existing_cpp_ort_1_20_1") is False:
            dependencies_by_layer[k]["available"]=False
    if dependencies_by_layer["c3"]["available"]:
        trials=[];gate=True
        for n in ((2,5,13) if engineering else (0,1,100,1000,10000)):
            try:trials.append(worker("c3-"+str(n),"c3",("--count",str(n))))
            except (RuntimeError,ValueError) as e:trials.append({"n":n,"error":str(e)});gate=False
        try:controls=worker("c3-engineering-controls","controls")
        except (RuntimeError,ValueError) as e:controls={"error":str(e)};gate=False
        base=next((x for x in trials if x["n"]==0 and "rss_stages" in x),None)
        for v in trials:
            if base and "rss_stages" in v:
                v["delta_vs_fresh_N0_kib"]={s:{k:val-base["rss_stages"][s][k] for k,val in row.items()}
                                           for s,row in v["rss_stages"].items()}
        parts["c3"]={"status":"pass" if gate else "fail","cohorts":trials,"separate_nonconfirm_controls":controls}
    else:parts["c3"]={"status":"not_verified"}
    wr={}
    if dependencies_by_layer["world"]["available"]:
        for cond in ("ascii","utf8"):
            try:wr[cond]=worker("world-"+cond,"world",("--condition",cond))
            except (RuntimeError,ValueError) as e:wr[cond]={"status":"fail","error":str(e)}
        good=all(x.get("status")=="pass" for x in wr.values())
        differences={}
        if good:
            for key in (f"main{conf.end}",f"alt{conf.end}"):
                r=[wr[v]["witness"]["private_windows"][key][str(conf.end)] for v in ("ascii","utf8")]
                delta=r[1]["utf8_bytes"]-r[0]["utf8_bytes"]
                differences[key]=delta
                good &= (r[0]["codepoints"]==r[1]["codepoints"] and delta==2*conf.repeat*conf.width)
        parts["world"]={"status":"pass" if good else "fail","conditions":wr,"full_window_utf8_byte_differences":differences}
    else:parts["world"]={"status":"not_verified"}
    if parts["world"]["status"]=="pass" and dependencies_by_layer["native"]["available"]:
        try:
            binary=worker("native-compile","compile");arms={}
            for cond in ("ascii","utf8"):
                arms[cond]=worker("native-gates-"+cond,"gates",("--condition",cond))
            parts["native"]={"status":"pass","conditions":arms,"helper":binary}
        except (RuntimeError,ValueError) as e:parts["native"]={"status":"fail","error":str(e)}
    else:parts["native"]={"status":"not_verified","reason":"requires both the complete world layer and existing native dependencies"}
    for k,v in source.items():
        if v:need(source_lock(k)==v,"research source changed")
    all_sources={n:h for v in source.values() if v for n,h in v.items()}
    put(folder/"source-lock.json",encode(all_sources))
    versions={"python":sys.version.split()[0],"mathematical_threads":1,"logical_cpus":len(aff),"cuda_used":False}
    peak=max((v["tree_rss_sample_peak_kib"] for v in metrics.values()),default=0)
    own=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss;child=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss
    report=dict(schema="r5f.context-ownership.v1",protocol_sha256=PROTO,mode=mode,sources_by_layer=source,
        source_manifest_sha256=HEX(encode(all_sources)),layer_source_sha256={k:HEX(encode(v)) if v else None for k,v in source.items()},
        versions=versions,preflight=dependencies_by_layer,layers=parts,worker_metrics=metrics,
        resources=dict(elapsed_s=time.monotonic()-start,parent_peak_kib=own,child_peak_kib=child,tree_sample_peak_kib=peak,
                       artifact_bytes_before_report=sum(p.stat().st_size for p in folder.rglob("*") if p.is_file() and not p.is_symlink())))
    data=encode(report);need(report["resources"]["artifact_bytes_before_report"]+len(data)<=CAP,"artifact cap")
    report["within_budget"]=(time.monotonic()<=deadline and max(peak,own,child)<=4194304)
    put(folder/"report.json",encode(report))
    return report

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument("newdir",type=Path)
    ap.add_argument("--replica",action="store_true");ap.add_argument("--engineering",action="store_true",help=argparse.SUPPRESS)
    ap.add_argument("--worker",help=argparse.SUPPRESS);ap.add_argument("--count",type=int,help=argparse.SUPPRESS)
    ap.add_argument("--condition",choices=("ascii","utf8"),help=argparse.SUPPRESS)
    args=ap.parse_args()
    if args.worker:wrapper(args)
    else:
        r=run(args.newdir,args.engineering,args.replica)
        print(json.dumps({"mode":r["mode"],"layers":{k:v["status"] for k,v in r["layers"].items()},
                          "within_budget":r["within_budget"],"report_sha256":digest(args.newdir/"report.json")}))


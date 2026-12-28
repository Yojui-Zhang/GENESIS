"""Waited host-only actual row join and exact original extraction; no solver/actor."""
from base64 import b64decode,b64encode
from copy import deepcopy
from hashlib import sha256
import os,re,stat,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from contract import canon,h,parse,eq,validate_checkpoint,validate_command,view,binding,controller_root,CHUNK,CHANNELS,CMD,ZERO,f64
BOUNDARY=b"BOUNDARY: one CPU; AS 512MiB; FSIZE 512KiB; NPROC 0; no dump; socket denied; source RO\n"

def read(path,cap):
    with os.fdopen(os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK),"rb") as f:
        st=os.fstat(f.fileno());assert stat.S_ISREG(st.st_mode) and st.st_uid==os.getuid() and 0<st.st_size<=cap
        b=f.read(cap+1);assert len(b)==st.st_size
        return b

def save(path,b):
    with os.fdopen(os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW,0o400),"wb") as f:
        assert f.write(b)==len(b);f.flush();os.fsync(f.fileno())
        assert stat.S_IMODE(os.fstat(f.fileno()).st_mode)==0o400
    assert read(path,len(b))==b

def own(row,raw):
    p={**row["own"],"pv":raw["AB".index(row["owner"])]}
    assert h(p)==row["own_sha256"]
    return p

def check_step(w,l,owners,p,r,oa,ob,pre_local):
    t=p["tick"]
    eq([p["kind"],r["kind"],oa["tick"],ob["tick"],r["tick"]],["precommit","return",t,t,t])
    eq([oa["owner"],ob["owner"]],["A","B"])
    assert t==l["tick"]+1 and h(w)==p["source_sha256"]==r["source_sha256"]
    assert h(l)==p["old_ledger_sha256"]==r["old_ledger_sha256"]
    eq(p["own_sha256"],[h(x) for x in owners])
    for name,start,track in p["accepted_tracks"]:
        i="ABCDE".index(name);w["objects"][i]["motion_start"]=start;w["objects"][i]["motion"]=track
    assert h(w)==p["request_sha256"]==r["request_sha256"]
    for o,rv in zip(w["objects"],r["raw"],strict=True):
        o["position"]=[float.fromhex(x) for x in rv[:3]];o["velocity"]=[float.fromhex(x) for x in rv[3:]]
    assert h(w)==r["native_return_sha256"]
    for patch in r["role_patch"]:
        o=w["objects"]["AB".index(patch["owner"])]
        for field,(before,after) in patch["fields"].items():eq(o[field],before);o[field]=after
    assert h(w)==r["committed_world_sha256"]
    # Independently reconstruct every actual material delta and FIFO source.
    old=deepcopy(l)
    post_local=[oa["native_reach"],ob["native_reach"]]
    for e in r["due_events"]:
        i="AB".index(e[0]);token=l["reserve_tokens"][i][0] if l["reserve_tokens"][i] else None
        assert t%4==0
        if e[1]=="PAID":
            paid=e[5];assert token==paid[2] and paid[1]==e[0] and paid[3]==t
            channel=e[6]
            eq(paid[4],"C" if channel is not None else "OFFSITE")
            sid=h(("PAID",t,e[0],token,paid[4],channel,p["source_sha256"],p["request_sha256"],r["native_return_sha256"],
                   p["old_ledger_sha256"],p["own_sha256"][i],h(pre_local[i]),h(post_local[i])))
            eq(paid[0],sid)
            l["reserve_tokens"][i].pop(0);l["paid"].append(paid)
            l["waste" if paid[4]=="C" else "offsite"].append(paid)
        else:
            assert e[1]=="MISSED_TERMINAL" and token is None and e[5] is None
            l["missed"].append([e[0],t]);l["retired"][i]=t
    for e in r["grant_events"]:
        i="AB".index(e[1]);k="ABCDE".index(e[2])
        l["resolved"].append(e[:4]+[t])
        if e[3]=="GRANTED":
            token=l["available"][k].pop(0);g=e[-1]
            eq(g,[e[0],h(("GRANT",e[0],t,r["native_return_sha256"],token)),e[1],e[2],token,t])
            l["reserve_tokens"][i].append(token);l["grants"].append(g)
        else:assert e[-1] is None
    station=[h(r["station_pre"]),h(r["station_post"])]
    for e in r["environment_events"]:
        if e[0]=="PROCESS2":
            assert old["process"] is None and old["pending"] is None and old["k_remaining"]==2
            proc=e[1];entries=sorted(old["waste"],key=lambda v:(v[3],v[0]))[:2]
            eq(proc,[h(("PROCESS2",t,p["source_sha256"],p["request_sha256"],r["native_return_sha256"],p["old_ledger_sha256"],station,entries)),t,entries,old["waste"]])
            l["process"]=proc;l["pending"]=[proc[0],t+1,entries]
            for entry in entries:l["waste"].remove(entry)
            l["k_remaining"]=0;l["k_used"]=2
        else:
            assert e[0]=="RELEASE" and old["pending"] is not None and old["pending"][1]==t
            rel=e[1];tokens=[x[2] for x in old["pending"][2]]
            eq(rel,[h(("RELEASE",t,p["source_sha256"],p["request_sha256"],r["native_return_sha256"],p["old_ledger_sha256"],station,old["pending"][0],tokens)),old["pending"][0],t,tokens])
            l["release"]=rel;l["pending"]=None;l["available"][2].extend(tokens)
    l["waste"].sort(key=lambda v:(v[3],v[0]))
    l["tick"]=t;l["world_sha256"]=h(w)
    assert h(l)==r["ledger_sha256"]
    x=r["locations"]
    eq([l[k] for k in ("reserve_tokens","locked_tokens","available","retired","k_remaining","k_used")],
       [x[k] for k in ("reserve","locked","available","retired","k_remaining","k_used")])
    eq([[v[2] for v in l["waste"]],[v[2] for v in l["offsite"]]], [x["waste"],x["offsite"]])
    eq(x["pending"],None if l["pending"] is None else [l["pending"][0],l["pending"][1],[v[2] for v in l["pending"][2]]])
    new=[own(oa,r["raw"]),own(ob,r["raw"])]
    eq([h(x) for x in new],r["own_sha256"])
    return new

def native_choice_from_own(p):
    # Independent host-only derivation on already-returned actual input.
    # Not a runtime actor invocation or an additional physical decision.
    v=tuple(f64(x) for x in p["pv"][3:])
    assert p["alive"] and p["cap"]==2 and tuple(c["direction"] for c in p["channels"])==CHANNELS
    assert v in (*CMD.values(),ZERO)
    def choice(a,d,r):return dict(action=a,direction=d,reason=r)
    if (p["tick"]+1)%4==0 and p["reserve"]==0:return choice("H",None,"ZERO_AT_NEXT_DUE")
    if p["reserve"]==2:return choice("H",None,"FULL")
    if v==ZERO:
        for c in p["channels"]:
            if c["status"]=="AVAILABLE":return choice("COLLECT_ONE",c["direction"],"LOCAL_AVAILABLE")
    clear=[c for c in p["channels"] if all(x=="NO_RETURN" or 12/64<f64(x)<=1 for x in c["rays"])]
    if not clear:return choice("H",None,"NO_WIDTH_CLEAR")
    c=min(clear,key=lambda x:(float("inf") if x["rays"][1]=="NO_RETURN" else f64(x["rays"][1]),
                             CHANNELS.index(x["direction"])))
    d=c["direction"]
    if v!=ZERO and v!=CMD[d]:return choice("H",None,"BRAKE_DIRECTION_CHANGE")
    return choice(d,d,"FINITE_CLEAR_CENTER" if c["rays"][1]!="NO_RETURN" else "BOUNDED_MISS_CLEAR")

def check_tracks(p):
    # Strict one ordinary motion track per active owner, no hidden state change.
    for i,(name,start,track) in enumerate(p["accepted_tracks"]):
        eq([name,start],["AB"[i],(p["tick"]-1)/32])
        a=p["choices"][i]["action"];velocity=CMD[a] if a in CMD else ZERO
        assert a in (*CMD,"H","COLLECT_ONE") and len(track)==1
        eq(track,[dict(time=0.0,velocity=list(velocity),targets={})])
    assert len(p["accepted_tracks"])==2

def audit_end(rows,parent,command,parent_sha,command_sha):
    assert parent["tick"]==1 and command["schema"]=="E119-A-end-v1"
    assert command["action"]=="END_CONTROL" and command["direction"] is None
    w=deepcopy(parent["world"]);l=deepcopy(parent["ledger"]);owners=deepcopy(parent["own"])
    local=deepcopy(parent["local"])
    assert len(rows)>=7 and (len(rows)-3)%4==0
    eq(rows[0],dict(kind="restore",checkpoint_sha256=parent_sha,guard=parent["guard"],
                    new_init=False,new_native_calls=0,new_actor_calls=0))
    state_keys=("world","ledger","own","raw","rays","local","guard","initial_passive",
                "role_patches","terminal_raw","action_counts","outcome_counts")
    state_sha=h({k:parent[k] for k in state_keys})
    event=dict(kind="control_return",schema="E119-control-return-v1",
               session_id=parent["controller"]["session_id"],owner="A",tick=1,
               parent_checkpoint_sha256=parent_sha,command_sha256=command_sha,source_own_sha256=parent["own_sha"][0],
               old_mode="EXTERNAL",new_mode="NATIVE",before_guard=parent["guard"],after_guard=parent["guard"],
               before_raw=parent["raw"],after_raw=parent["raw"],
               before_state_sha256=state_sha,after_state_sha256=state_sha,
               new_native_calls=0,new_actor_calls=0,new_receipts=0,new_rays=0)
    eq(rows[1],event)
    steps=(len(rows)-3)//4;assert 1<=steps<=4
    for offset in range(2,len(rows)-1,4):
        p,r,oa,ob=rows[offset:offset+4]
        assert all(x is None for x in l["retired"]) and all(o["alive"] for o in owners)
        eq([p["controller_mode"],p["external_command_sha256"],p["end_control_command_sha256"]],
           ["NATIVE",None,command_sha])
        eq(p["choices"],[native_choice_from_own(o) for o in owners])
        check_tracks(p)
        owners=check_step(w,l,owners,p,r,oa,ob,local)
        local=[oa["committed_reach"],ob["committed_reach"]]
    t=l["tick"];assert t==steps+1 and (t==5 or any(x is not None for x in l["retired"]))
    guard=[t,t,1+2*steps,2*t,24*(t+1),sum(x is not None for x in l["retired"]),
           h(w),h(l),[h(o) for o in owners]]
    eq(rows[-1],dict(kind="summary",result="E119_END_COMPLETE_PENDING_AUDIT",tick=t,
        checkpoint_sha256=None,event_sha256=h(event),guard=guard,new_native_calls=steps,
        new_actor_calls=2*steps,active=[x is None for x in l["retired"]]))
    return None,None,None

def audit(rows,freeze,source,parent=None,command=None,parent_sha=None,command_sha=None):
    ac={};oc={}
    if parent is None:
        law,m,oa,ob=rows[:4];assert law["kind"]=="law" and m["kind"]=="mount"
        w=deepcopy(m["world"]);l=deepcopy(m["ledger"]);raw=m["raw"]
        owners=[own(oa,raw),own(ob,raw)]
        eq([h(w),h(l),[h(x) for x in owners]],[m["world_sha256"],m["ledger_sha256"],m["own_sha256"]])
        control=controller_root(freeze,source,h(w),h(l),h(owners[0]))
        initial_passive=raw[2:];offset=4
        anchor=dict(pre_sha256=None,return_sha256=None)
    else:
        assert rows[0]["kind"]=="restore" and rows[1]["kind"]=="external_staged"
        eq(rows[0]["guard"],parent["guard"]);assert rows[0]["checkpoint_sha256"]==parent_sha
        eq(rows[1]["command_sha256"],command_sha)
        w=deepcopy(parent["world"]);l=deepcopy(parent["ledger"]);owners=deepcopy(parent["own"])
        control=deepcopy(parent["controller"]);initial_passive=parent["initial_passive"]
        ac=deepcopy(parent["action_counts"]);oc=deepcopy(parent["outcome_counts"])
        p,r,oa,ob,event=rows[2:7]
        assert parent["tick"]==0 and command["schema"]=="E119-A-command-v1"
        eq([p["controller_mode"],p["external_command_sha256"],p["end_control_command_sha256"]],
           ["EXTERNAL",command_sha,None])
        eq(p["choices"][1],native_choice_from_own(owners[1]))
        check_tracks(p)
        eq(p["choices"][0],dict(action=command["action"],direction=command["direction"],reason="EXTERNAL_A"))
        owners=check_step(w,l,owners,p,r,oa,ob,parent["local"]);raw=r["raw"]
        for choice in p["choices"]:
            reason=choice["reason"];ac[reason]=ac.get(reason,0)+1
        for e in r["grant_events"]:oc[e[3]]=oc.get(e[3],0)+1
        anchor=dict(pre_sha256=h(p),return_sha256=h(r))
        eq(event,dict(kind="external_event",schema="E119-command-event-v1",session_id=control["session_id"],owner="A",tick=l["tick"],
            parent_checkpoint_sha256=parent_sha,command_sha256=command_sha,source_own_sha256=parent["own_sha"][0],
            return_world_sha256=h(w),return_ledger_sha256=h(l),return_own_sha256=[h(x) for x in owners],**anchor))
        control["count"]+=1;control["consumed"].append([command_sha,command["nonce"]]);control["last_event"]=h(event)
        offset=7
    summary=rows[-1]
    expected="E119_INIT_COMPLETE_PENDING_AUDIT" if parent is None else "E119_CHILD_COMPLETE_PENDING_AUDIT"
    assert summary["result"]==expected and summary["tick"]==l["tick"] and summary["new_native_calls"]==int(parent is not None)
    if parent is not None:eq(summary["event_sha256"],control["last_event"])
    if summary["checkpoint_sha256"] is None:
        assert parent is not None and l["tick"]==1 and any(x is not None for x in l["retired"])
        cp_raw=None;cp_sha=None;cp=None
    else:
        assert l["tick"] in (0,1) and all(x is None for x in l["retired"])
        meta=rows[offset];assert meta["kind"]=="checkpoint_meta"
        size,count,cp_sha=meta["bytes"],meta["chunks"],meta["sha256"]
        assert 0<size<=16384 and count==(size+CHUNK-1)//CHUNK<=6
        payload=[]
        for i,ch in enumerate(rows[offset+1:offset+1+count]):
            eq([ch["kind"],ch["index"],ch["chunks"],ch["sha256"]],["checkpoint_chunk",i,count,cp_sha])
            b=b64decode(ch["data"],validate=True);assert len(b)==min(CHUNK,size-i*CHUNK) and b64encode(b).decode("ascii")==ch["data"]
            payload.append(b)
        cp_raw=b"".join(payload);offset+=1+count
        eq(rows[offset],{**meta,"kind":"checkpoint_end"});offset+=1
        assert summary["checkpoint_sha256"]==cp_sha
        cp=validate_checkpoint(cp_raw,cp_sha,freeze,source)
        t=l["tick"];guard=[t,t,t,2*t,24*(t+1),0,h(w),h(l),[h(o) for o in owners]]
        expected=dict(schema="E119-current-v1",freeze=freeze,source_manifest=source,phase="POSTCOMMIT_PREDECISION",
            tick=t,owner_pending="NONE",env_pending=l["pending"] is not None,
            world=w,world_sha=h(w),raw=raw,ledger=l,ledger_sha=h(l),own=owners,own_sha=[h(x) for x in owners],
            rays=[oa["rays"],ob["rays"]],local=[oa["committed_reach"],ob["committed_reach"]],
            initial_passive=initial_passive,guard=guard,role_patches=[],terminal_raw={},action_counts=ac,outcome_counts=oc,
            controller=control,parent_checkpoint_sha256=parent_sha,accepted_command_sha256=command_sha,anchor=anchor)
        eq(cp,expected)
    v=rows[offset];assert offset+2==len(rows)
    public=view(owners[0])
    if cp_sha is None:public["menu"]=[]
    eq([v["kind"],v["view"],v["view_sha256"],v["checkpoint_sha256"]],["public_A_view",public,h(public),cp_sha])
    eq(v["opaque_binding_sha256"],None if cp is None else binding(cp,cp_sha,h(public)))
    return cp_raw,cp_sha,public

def verify_manifest(source):
    stage=Path(__file__).resolve().parent;root=stage.parents[2]
    b=read(stage/"SOURCE_SHA256",16384)
    assert sha256(b).hexdigest()==source
    entries={}
    for line in b.decode("ascii").splitlines():
        digest,name=line.split("  ")
        assert re.fullmatch("[0-9a-f]{64}",digest) and name not in entries and not Path(name).is_absolute() and ".." not in Path(name).parts
        p=root/name
        assert p.is_file() and not p.is_symlink() and sha256(p.read_bytes()).hexdigest()==digest
        entries[name]=digest
    assert len(entries)==127

def transfer(out,freeze,source,role,wait_exit,capture_exit,waited_bytes,args):
    verify_manifest(source)
    assert role in ("init","child","end")
    blob=read(out/"actual.log",81920 if role=="end" else 45056)
    # Wrapper supplies exact waited PIPESTATUS and captured byte count, after
    # its own successful checks. Do not race the bounded lifecycle pipe.
    assert wait_exit==capture_exit=="0" and waited_bytes==str(len(blob))
    lines=blob.splitlines(keepends=True)
    assert lines[0]==BOUNDARY and re.fullmatch(rb"peak_rss_kib=[0-9]+ elapsed_s=[0-9]+\.[0-9]{9}\n",lines[-1])
    assert all(x.endswith(b"\n") and len(x)<=8192 for x in lines)
    rows=[parse(x[:-1]) for x in lines[1:-1]]
    if role=="init":
        assert not args
        raw,want,v=audit(rows,freeze,source)
    else:
        cp_path,cp_sha,cmd_path,cmd_sha=args
        c=validate_checkpoint(read(Path(cp_path),16384),cp_sha,freeze,source)
        cmd=validate_command(c,cp_sha,read(Path(cmd_path),2048),cmd_sha)
        if role=="end":raw,want,v=audit_end(rows,c,cmd,cp_sha,cmd_sha)
        else:raw,want,v=audit(rows,freeze,source,c,cmd,cp_sha,cmd_sha)
    if role=="end":
        assert raw is want is v is None and not (out/"checkpoint.json").exists() and not (out/"A_view.json").exists()
        assert len(blob)<=81920
    else:
        if raw is not None:save(out/"checkpoint.json",raw)
        else:assert len(blob)<=24576
        save(out/"A_view.json",canon(v))
    fd=os.open(out,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)
    print(want or "FINAL_NO_CHECKPOINT",flush=True)

def update_index(root):
    """Trusted host only after completed role, one global exact-original index."""
    assert root.is_dir() and not root.is_symlink()
    names=[]
    for file in root.rglob("*"):
        assert not file.is_symlink()
        if file.is_dir():continue
        assert file.is_file()
        rel=str(file.relative_to(root))
        if rel=="SHA256SUMS":continue
        assert "\n" not in rel and len(rel)<=96
        names.append((rel,file))
    assert len(names)<=90
    b="".join(sha256(file.read_bytes()).hexdigest()+"  "+name+"\n" for name,file in sorted(names)).encode("ascii")
    assert len(b)<=16384
    path=root/"SHA256SUMS"
    if path.exists():
        assert path.is_file() and not path.is_symlink()
        for line in read(path,16384).decode("ascii").splitlines():
            assert (line+"\n").encode("ascii") in b.splitlines(keepends=True)
    allocated=root.stat().st_blocks*512+sum(x.stat().st_blocks*512 for x in root.rglob("*"))
    assert allocated+((len(b)+4095)//4096)*4096<=1048576
    temp=root/"SHA256SUMS.new"
    save(temp,b);os.replace(temp,path)
    fd=os.open(root,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)
    assert read(path,16384)==b
    total=sum(x.stat().st_size for x in root.rglob("*") if x.is_file())
    allocated=root.stat().st_blocks*512+sum(x.stat().st_blocks*512 for x in root.rglob("*"))
    assert total<=1048576 and allocated<=1048576
    print(f"originals={len(names)} logical={total} allocated={allocated}",flush=True)

if __name__=="__main__":
    if len(sys.argv)==3 and sys.argv[1]=="--index":
        update_index(Path(sys.argv[2]))
    else:
        assert len(sys.argv) in (8,12)
        transfer(Path(sys.argv[1]),sys.argv[2],sys.argv[3],sys.argv[4],sys.argv[5],sys.argv[6],sys.argv[7],sys.argv[8:])

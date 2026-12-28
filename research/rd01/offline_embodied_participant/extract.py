"""Waited host data-only custody and actual state-chain audit; no solver/actor."""
from base64 import b64decode,b64encode
from copy import deepcopy
from hashlib import sha256
import os,re,stat,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from contract import canon,h,parse,eq,validate_checkpoint,validate_command,view,binding,controller_root,CHUNK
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
    i="AB".index(row["owner"])
    p={**row["own"],"pv":raw[i]}
    assert h(p)==row["own_sha256"]
    return p

def check_step(w,l,owners,leases,p,r,oa,ob):
    t=p["tick"]
    eq([p["kind"],r["kind"],oa["tick"],ob["tick"],r["tick"]],["precommit","return",t,t,t])
    assert t==l["tick"]+1 and h(w)==p["source_sha256"]==r["source_sha256"]
    assert h(l)==p["old_ledger_sha256"]==r["old_ledger_sha256"]
    eq(p["own_sha256"],[h(x) for x in owners])
    for name,start,track in p["accepted_tracks"]:
        i="ABCDE".index(name)
        if name not in p["new_track_owners"]:
            eq([w["objects"][i]["motion_start"],w["objects"][i]["motion"]],[start,track])
        w["objects"][i]["motion_start"]=start;w["objects"][i]["motion"]=track
    assert h(w)==p["request_sha256"]==r["request_sha256"]
    for o,rv in zip(w["objects"],r["raw"],strict=True):
        o["position"]=[float.fromhex(x) for x in rv[:3]];o["velocity"]=[float.fromhex(x) for x in rv[3:]]
    assert h(w)==r["native_return_sha256"]
    for patch in r["role_patch"]:
        o=w["objects"]["AB".index(patch["owner"])]
        for field,(before,after) in patch["fields"].items():eq(o[field],before);o[field]=after
    assert h(w)==r["committed_world_sha256"]
    for e in r["due_events"]:(l["paid"] if e[1]=="PAID" else l["missed"]).append([e[0],t])
    for e in r["grant_events"]:l["resolved"].append(e[:4]+[t])
    for e in r["release_events"]:l["released"].append([e[0],t])
    l["reserves"],l["stocks"],l["locked"],l["spent"],l["retired"]=r["balances"]
    l["tick"]=t;l["world_sha256"]=h(w)
    assert h(l)==r["ledger_sha256"]
    new=[own(oa,r["raw"]),own(ob,r["raw"])]
    eq([h(x) for x in new],r["own_sha256"])
    expected_retained=[]
    for i,lease in enumerate(leases):
        if lease is not None:
            assert p["choices"][i] is None and "AB"[i] not in p["new_track_owners"]
            eq(lease["source"]["track"],next(x for x in p["accepted_tracks"] if x[0]=="AB"[i]))
            expected_retained.append(dict(owner="AB"[i],lease_id=lease["lease_id"],track_sha256=lease["source"]["track_sha256"],
                source_tick=t-1,world_sha256=p["source_sha256"],ledger_sha256=p["old_ledger_sha256"],own_sha256=p["own_sha256"][i]))
    eq(p["retained"],expected_retained)
    for e in r["rest_events"]:
        if e["kind"]=="REST_ACCEPTED":
            lease=e["lease"];s=lease["source"];i="AB".index(s["owner"])
            assert leases[i] is None and s["accepted_tick"]==t and s["source_tick"]==t-1
            assert lease["lease_id"]==h(s)
            eq([s["source_world_sha256"],s["source_ledger_sha256"],s["source_own_sha256"]],
               [p["source_sha256"],p["old_ledger_sha256"],p["own_sha256"][i]])
            assert s["intent_sha256"]==h(p["rest_intents"][i])
            eq(s["track"],next(x for x in p["accepted_tracks"] if x[0]==s["owner"]))
            assert s["track_sha256"]==h(s["track"])
            eq([s["return_world_sha256"],s["return_ledger_sha256"],s["return_own_sha256"]],
               [r["committed_world_sha256"],r["ledger_sha256"],r["own_sha256"][i]])
            leases[i]=lease
        else:
            i="AB".index(e["owner"])
            assert leases[i] is not None and leases[i]["lease_id"]==e["lease_id"]
            assert e["event_sha256"]==h({k:v for k,v in e.items() if k!="event_sha256"})
            eq([e["world_sha256"],e["ledger_sha256"],e["own_sha256"]],
               [r["committed_world_sha256"],r["ledger_sha256"],r["own_sha256"][i]])
            assert e["due_sha256"]==h(next(d for d in r["due_events"] if d[0]==e["owner"]))
            leases[i]=None
    eq(r["lease_ids"],[x["lease_id"] if x else None for x in leases])
    return new

def audit(rows,freeze,source,parent=None,command=None,parent_sha=None,command_sha=None):
    if parent is None:
        law,m,oa,ob=rows[:4];assert law["kind"]=="law" and m["kind"]=="mount"
        w=deepcopy(m["world"]);l=deepcopy(m["ledger"]);owners=[own(oa,m["raw"]),own(ob,m["raw"])]
        assert h(w)==m["world_sha256"] and h(l)==m["ledger_sha256"]
        leases=[None,None];start=4;steps=4;control=None
        counts=[0,0,0,0,0,0] # select, writes, ack, passive, entries, wakes
    else:
        assert rows[0]["kind"]=="restore" and rows[1]["kind"]=="external_staged"
        eq(rows[0]["guard"],parent["guard"]);assert rows[0]["checkpoint_sha256"]==parent_sha
        assert rows[1]["command_sha256"]==command_sha
        w=deepcopy(parent["world"]);l=deepcopy(parent["ledger"]);owners=deepcopy(parent["own"]);leases=deepcopy(parent["leases"])
        start=2;steps=1;control=deepcopy(parent["controller"])
        g=parent["guard"];counts=[g[2],g[9][1],g[9][2],g[9][3],g[9][4],g[9][5]]
    initial_passive=deepcopy(m["raw"][2:] if parent is None else parent["initial_passive"])
    ac={} if parent is None else deepcopy(parent["action_counts"])
    oc={} if parent is None else deepcopy(parent["outcome_counts"])
    for k in range(steps):
        p,r,oa,ob=rows[start+4*k:start+4*k+4]
        owners=check_step(w,l,owners,leases,p,r,oa,ob)
        if parent is None:assert p["external_command_sha256"] is None and r["external_event"] is None
        else:
            assert p["external_command_sha256"]==command_sha
            eq([p["choices"][1]["action"],p["choices"][1]["direction"]],[command["action"],command["direction"]])
            assert p["rest_intents"][1] is None and ob["delivery"]=="EXTERNAL_RESULT"
            event=r["external_event"]
            eq(event,dict(schema="E114-command-event-v1",session_id=control["session_id"],owner="B",tick=r["tick"],
                parent_checkpoint_sha256=parent_sha,command_sha256=command_sha,source_own_sha256=p["own_sha256"][1],
                return_world_sha256=r["committed_world_sha256"],return_ledger_sha256=r["ledger_sha256"],
                return_own_sha256=r["own_sha256"][1]))
            control["count"]+=1;control["consumed"].append([command_sha,command["nonce"],h(event)]);control["last_event"]=event
        invoked=sum(x is not None for x in p["choices"]);external=int(parent is not None)
        counts[0]+=invoked-external;counts[1]+=invoked;counts[2]+=invoked-external;counts[3]+=len(p["retained"])
        counts[4]+=sum(x["kind"]=="REST_ACCEPTED" for x in r["rest_events"])
        counts[5]+=sum(x["kind"]=="WAKE_PAID" for x in r["rest_events"])
        for choice in p["choices"]:
            if choice is not None:reason=choice["reason"];ac[reason]=ac.get(reason,0)+1
        for e in r["grant_events"]:oc[e[3]]=oc.get(e[3],0)+1
    if parent is None:control=controller_root(freeze,source,h(w),h(l),h(owners[1]))
    offset=start+4*steps
    summary=rows[-1];expected="E114_PRODUCER_COMPLETE_PENDING_AUDIT" if parent is None else "E114_CHILD_COMPLETE_PENDING_AUDIT"
    assert summary["result"]==expected and summary["tick"]==l["tick"] and summary["new_native_calls"]==steps
    g=summary["guard"]
    eq(g[:6],[l["tick"],l["tick"],counts[0],2*l["tick"],24*(l["tick"]+1),sum(x is not None for x in l["retired"])])
    eq(g[6:9],[h(w),h(l),[h(o) for o in owners]])
    eq(g[9],[[None if x is None else [x["lease_id"],h(x["source"])] for x in leases],counts[1],counts[2],counts[3],counts[4],counts[5],counts[3]])
    eq(summary["controller"],control)
    if summary["checkpoint_sha256"] is None:
        assert parent is not None and (l["tick"]==8 or any(x is not None for x in l["retired"]))
        cp_raw=None;cp_sha=None
    else:
        assert l["tick"]<8 and all(x is None for x in l["retired"])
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
        expected=dict(schema="E114-current-v1",freeze=freeze,source_manifest=source,phase="POSTCOMMIT_PREDECISION",
            tick=l["tick"],world=w,world_sha=h(w),raw=r["raw"],ledger=l,ledger_sha=h(l),own=owners,
            own_sha=[h(x) for x in owners],rays=[oa["rays"],ob["rays"]],local=[oa["committed_reach"],ob["committed_reach"]],
            initial_passive=initial_passive,guard=g,role_patches=[],terminal_raw={},action_counts=ac,outcome_counts=oc,leases=leases,
            controller=control,parent_checkpoint_sha256=parent_sha,accepted_command_sha256=command_sha,
            anchor=dict(pre_sha256=h(p),return_sha256=h(r)))
        eq(cp,expected)
    v=rows[offset];assert offset+2==len(rows)
    public=view(owners[1])
    eq([v["kind"],v["view"],v["view_sha256"],v["checkpoint_sha256"]],
       ["public_B_view",public,h(public),cp_sha])
    eq(v["opaque_binding_sha256"],None if cp_raw is None else binding(cp,cp_sha,h(public)))
    return cp_raw,cp_sha,public,v["opaque_binding_sha256"]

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
    assert len(entries)==126

def transfer(out,freeze,source,role,args):
    verify_manifest(source)
    cap=140000 if role=="producer" else 65000
    blob=read(out/"actual.log",cap)
    notes=read(out/"execution.txt",4096).decode("ascii").splitlines()
    waited=re.fullmatch(r"(\d+) actual wait_exit=0 capture_exit=0 bytes=(\d+)",notes[-2])
    start=re.fullmatch(r"(\d+) extract start",notes[-1])
    assert waited and start and int(waited[2])==len(blob) and int(waited[1])<=int(start[1])
    lines=blob.splitlines(keepends=True)
    assert lines[0]==BOUNDARY and re.fullmatch(rb"peak_rss_kib=[0-9]+ elapsed_s=[0-9]+\.[0-9]{9}\n",lines[-1])
    assert all(x.endswith(b"\n") and len(x)<=8192 for x in lines)
    rows=[parse(x[:-1]) for x in lines[1:-1]]
    if role=="producer":
        assert not args
        raw,want,v,opaque=audit(rows,freeze,source)
    else:
        cp_path,cp_sha,cmd_path,cmd_sha=args
        c=validate_checkpoint(read(Path(cp_path),16384),cp_sha,freeze,source)
        cmd=validate_command(c,cp_sha,read(Path(cmd_path),2048),cmd_sha)
        raw,want,v,opaque=audit(rows,freeze,source,c,cmd,cp_sha,cmd_sha)
    if raw is not None:save(out/"checkpoint.json",raw)
    save(out/"B_view.json",canon(v))
    save(out/"transfer.json",canon(dict(schema="E114-transfer-v1",checkpoint_sha256=want,view_sha256=h(v),
        opaque_binding_sha256=opaque,actual_sha256=sha256(blob).hexdigest(),actual_bytes=len(blob),
        freeze=freeze,source_manifest=source,wait_exit=0,capture_exit=0,source_audit=True,exact_readback=True)))
    fd=os.open(out,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try:os.fsync(fd)
    finally:os.close(fd)
    print(want or "FINAL_NO_CHECKPOINT",flush=True)
if __name__=="__main__":
    assert len(sys.argv) in (5,9)
    transfer(Path(sys.argv[1]),sys.argv[2],sys.argv[3],sys.argv[4],sys.argv[5:])

#!/usr/bin/env python3
"""One bounded two-life release smoke, through the ordinary packaged CLI. No RNG, native build or retry."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import resource
import signal
import struct
import subprocess
import time

VIEW = ("inspect", "observe", "memory", "knowledge", "why")
ORDER = ((3, "B"), (1, "A"))
PINS = ("45f3abfe896037e70b62b9f5574ed4c11c4b1798934f8278c50fb6b784e7f13b",
        "bb682a3a2c02b1d32a167679082c060ae361db52f98c2c2084ee0039ddc85a57",
        "92db1b115d23971fa8c712774a6db7f08d9e3f159b38bebf3aadc7c67c1f85da",
        "230f9d7584aa6c36604bf8d475799308a4abbe43fb0fa7ee8b29e58ac533939f")
NAMES = ("near", "far", "id1", "id2", "left", "right")
DELTA = ((0,-1),(1,0),(0,1),(-1,0))
MiB = 1048576
MAX_LINE = 64*1024
H = 128
PUBLIC_DENY = {"native_goal","target_object","target_station","native_success","native_terminal",
               "goal_id","true_target","oracle","evaluator_state","full_map","physical_layout",
               "world_hash","native_hash","near_id","far_id","minimum_steps","seed"}

def require(value, message):
    if not value:
        raise ValueError(message)

def digest(data):
    return hashlib.sha256(data).hexdigest()

def json_write(path, value):
    with path.open("x", encoding="utf-8") as f:
        json.dump(value, f, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False)
        f.write("\n")

def unique(pairs):
    d = {}
    for k,v in pairs:
        require(k not in d,"duplicate native JSON field "+k)
        d[k] = v
    return d

def public(x):
    if isinstance(x,dict):
        require(not (set(x)&PUBLIC_DENY),"evaluator-only field in CLI "+str(set(x)&PUBLIC_DENY))
        for v in x.values(): public(v)
    elif isinstance(x,list):
        for v in x: public(v)

def run_usage():
    a = resource.getrusage(resource.RUSAGE_SELF)
    b = resource.getrusage(resource.RUSAGE_CHILDREN)
    return {"cpu": a.ru_utime+a.ru_stime+b.ru_utime+b.ru_stime,
            "peak_kib":max(a.ru_maxrss,b.ru_maxrss)}

def cap(key, limit):
    old, hard = resource.getrlimit(key)
    hard = min(limit,hard) if hard != resource.RLIM_INFINITY else limit
    resource.setrlimit(key,(min(old,hard) if old!=resource.RLIM_INFINITY else hard,hard))

class Native:
    """Log exact stdin, stdout, stderr and execution identity; no second attempt on error."""
    def __init__(self, ctx, owner, phase):
        self.ctx, self.owner, self.phase = ctx,owner,phase
        self.dir = ctx.out/("owner%d"%owner)
        self.st = self.dir/"state"
        self.name = self.dir/phase
        self.n = 0
        self.last_view = None
        self.awaiting = None

    def __enter__(self):
        self.i = self.name.with_suffix(".stdin").open("xb")
        self.o = self.name.with_suffix(".stdout").open("xb")
        self.e = self.name.with_suffix(".stderr").open("xb")
        self.t = time.monotonic_ns()
        self.start_cpu = run_usage()["cpu"]
        argv = [str(self.ctx.binary),"--profiles",str(self.ctx.profiles),"--state",str(self.st)]
        self.p = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.e,
                                  bufsize=0, close_fds=True, start_new_session=True)
        self.argv = argv
        self.ctx.pids.append(self.p.pid)
        return self

    def call(self, cmd, expect=True):
        self.n += 1
        require(self.n<=372,"command bound")
        b=(cmd+"\n").encode("ascii")
        self.i.write(b); self.i.flush()
        self.p.stdin.write(b); self.p.stdin.flush()
        raw = self.p.stdout.readline(MAX_LINE+1)
        self.o.write(raw); self.o.flush()
        self.ctx.nbytes += len(b)+len(raw)
        where = f"owner{self.owner}/{self.phase} line {self.n} {cmd.split()[0]}: "
        require(self.ctx.nbytes<=20*MiB and 0<len(raw)<=MAX_LINE and raw.endswith(b"\n"),
                where+"response missing/oversize")
        d=json.loads(raw,object_pairs_hook=unique,
                     parse_constant=lambda v: (_ for _ in ()).throw(ValueError("nonfinite JSON "+v)))
        require(isinstance(d,dict) and d.get("cmd")==cmd.split()[0] and type(d.get("ok")) is bool,
                where+"response envelope")
        if expect is not None:
            require(d["ok"] is expect,where+"unexpected result: "+str(d.get("error","")))
        if not d["ok"]:
            require(isinstance(d.get("error"),str) and bool(d["error"]),where+"empty error")
        public(d)
        if d.get("actions"):
            a=d["actions"][0]; z=self.last_view
            require(self.awaiting is None and z and z["state"]["steps"]==a["step"] and
                    z["cells"][17][2]==a["front_before"] and z["state"]["holding"]==a["hand_before"],
                    where+"receipt not bound to last actual facing-cell/hand observation")
            self.awaiting=a
        if d["ok"] and d["cmd"]=="observe":
            if self.awaiting is not None:
                a=self.awaiting
                require(d["cells"][17][2]==a["front_after"] and d["state"]["holding"]==a["hand_after"] and
                        d["state"]["steps"]==a["step"]+1,where+"receipt not bound to next actual facing-cell/hand")
                self.awaiting=None
            self.last_view=d
        self.ctx.peak = max(self.ctx.peak, (d.get("state") or {}).get("own_bytes",0))
        return d

    def __exit__(self, typ, val, tb):
        try:
            self.p.stdin.close()
            if typ is not None and self.p.poll() is None:
                self.p.kill()
            rc=self.p.wait(timeout=5)
            extra=self.p.stdout.read(MAX_LINE+1)
            if extra:
                self.o.write(extra)
        finally:
            if self.p.poll() is None:
                self.p.kill(); self.p.wait()
            self.p.stdout.close()
            self.i.close(); self.o.close(); self.e.close()
            paths=[self.name.with_suffix("."+s) for s in ("stdin","stdout","stderr")]
            json_write(self.name.with_suffix(".process.json"),{
                "argv":self.argv,"pid":self.p.pid,"exit":self.p.returncode,"calls":self.n,
                "elapsed_s":(time.monotonic_ns()-self.t)/1e9,"cpu_with_driver_s":run_usage()["cpu"]-self.start_cpu,
                "stdio_sha256":{p.suffix:digest(p.read_bytes()) for p in paths}})
        if typ is None:
            require(rc==0 and not extra and not paths[2].stat().st_size and self.awaiting is None,
                    f"{self.phase} abnormal exit, unsolicited stdout or nonempty stderr")

def as_state(r, owner, word):
    s=r["state"]
    require(isinstance(s,dict) and s["owner"]==str(owner) and s["symbol"]==word and
            isinstance(s["world_id"],str) and 0<int(s["world_id"])<2**64, "owner/world/request identity")
    for k in ("steps","remaining","expense","choice","holding","heading","own_bytes"):
        require(type(s[k]) is int,"noninteger state "+k)
    for k in ("ready","finished","paused","pending","decided"):
        require(type(s[k]) is bool,"nonboolean "+k)
    require(0<=s["steps"]<=H and s["remaining"]==H-s["steps"] and
            s["steps"]<=s["expense"]<=6*s["steps"] and 0<s["own_bytes"]<=65536 and
            s["choice"] in (-1,0,1,2) and s["decided"]==(s["choice"]!=-1) and
            s["holding"] in (0,1,2) and 0<=s["heading"]<4 and not s["pending"] and
            isinstance(s["relative"],list) and len(s["relative"])==2,"invalid settled state")
    return s

def same(r,s):
    require(r.get("state")==s and not r.get("actions"),"zero-step operation changed settled state/activity")
    return r

def capsule(data):
    require(len(data)==854 and data[:8]==b"GNLN10\x01\n" and data[57]==4,"profile header")
    words=struct.unpack_from("<2Q",data,9)
    mem=[]
    def xy(row,off): return list(struct.unpack_from("<ii",row,off))
    for j in range(4):
        row=data[58+j*199:58+(j+1)*199]
        w=row[1]; token=struct.unpack_from("<Q",row,16)[0]
        require(row[2]==data[8] and w==j%2 and token==words[w],"profile record identity")
        sc={"objects":[xy(row,80) if row[113] else None, xy(row,88) if row[114] else None],
            "station":xy(row,96) if row[115] else None, "body":xy(row,104), "heading":row[112],"reference":row[116]}
        receipt=None if row[153]==255 else {"action":"pick","cost":row[154],"front_before":row[155],
                    "hand_before":row[156],"front_after":row[157],"hand_after":row[158]}
        mem.append({"index":j,"symbol":"AB"[w],"token":str(token),"point":row[147],"actual":row[148],
                    "matched":bool(row[149]),"confirmed":bool(row[150]),"before":row[151],"after":row[152],
                    "receipt":receipt,"scene":sc})
    kn=[]
    for j,w in enumerate("AB"):
        items=[x for x in mem if x["symbol"]==w]; mask=items[-1]["after"]
        kn.append({"symbol":w,"token":str(words[j]),"mask":mask,"confirmed":sum(x["confirmed"] for x in items),
                   "candidates":[name for h,name in enumerate(NAMES) if mask & (1<<h)]})
    return mem,kn

def observation(q,s,seen):
    """Reconstruct a bound on displayed coverage from paid public observations only."""
    cells=q["cells"]; maps=q["map"]; cover=q["coverage"]; local=q["local"]
    require(len(cells)==25 and all(isinstance(c,list) and len(c)==4 for c in cells)
            and len(local)==5 and all(len(x)==5 for x in local) and
            len(maps)==len(cover)==25 and all(len(x)==25 for x in [*maps,*cover]),"observation dimensions")
    x,y=s["relative"]; dx,dy=DELTA[s["heading"]]; rx,ry=DELTA[(s["heading"]+1)%4]
    visible=set()
    def glyph(wall,st,obj,surf):
        return "?" if wall<0 else "#" if wall else str(obj) if obj else "ab"[st-1] if st else "."
    for i,(wall,st,obj,surf) in enumerate(cells):
        require(wall in (-1,0,1) and st in (0,1,2) and obj in (0,1,2) and not(st and obj) and
                (surf in (0,1,2) if wall==0 else (surf==-1 and st==obj==0)),"invalid public cell")
        f,r=divmod(i,5); f-=2; r-=2
        require(local[2-f][2+r]==("@" if i==12 else glyph(wall,st,obj,surf)),"local glyph/rotation")
        if wall==-1: continue
        p=(x+f*dx+r*rx,y+f*dy+r*ry); visible.add(p); seen[p]=(wall,st,obj,surf)
    for j,line in enumerate(cover):
        for i,v in enumerate(line):
            p=(i-12,j-12)
            expected="@" if p==(x,y) else "V" if p in visible else "M" if p in seen else "?"
            require(v==expected and maps[j][i]==(glyph(*seen[p]) if p in seen else "?"),
                    "coverage, content or glyph not bound to actual current/remembered observations")
    return q

def referents(sc):
    o=sc["objects"]; st=sc["station"]; body=sc["body"]; h=sc["heading"]
    if len(o)!=2 or None in o or st is None:
        return [0]*6
    d=[abs(x-st[0])+abs(y-st[1]) for x,y in o]
    rx,ry=DELTA[(h+1)%4]
    lat=[(x-body[0])*rx+(y-body[1])*ry for x,y in o]
    nearer=0 if d[0]==d[1] else (1 if d[0]<d[1] else 2)
    left=0 if lat[0]==lat[1] else (1 if lat[0]<lat[1] else 2)
    return [nearer,3-nearer if nearer else 0,1,2,left,3-left if left else 0]

def consensus(sc, mask, confirmations):
    ids=referents(sc)
    if not confirmations or not mask or not ids[0]: return 0
    votes={v for i,v in enumerate(ids) if mask&(1<<i)}
    return next(iter(votes)) if len(votes)==1 and 0 not in votes else 0

def views(p,s,seen,profile):
    v={verb:same(p.call(verb),s) for verb in VIEW}
    observation(v["observe"],s,seen)
    mem,kn=capsule(profile)
    require(v["memory"]["records"]==mem and v["knowledge"]["words"]==kn,
            "memory/knowledge differs from actual immutable own evidence")
    w=v["why"]["why"]; k=kn["AB".index(s["symbol"])]
    ids=referents(w["scene"])
    require(w["mask"]==k["mask"] and w["confirmed"]==k["confirmed"] and
            w["candidates"]==[{"name":n,"local_id":ids[i] or None} for i,n in enumerate(NAMES)
                               if k["mask"]&(1<<i)] and w["choice"]==s["choice"] and
            w["basis"]==("decision_observation" if s["decided"] else "current_observation") and
            bool(w["reason"]), "why displayed without matching own evidence")
    if not s["decided"]:
        sc=w["scene"]
        objects=[None,None]; station=None
        for xy,(wall,st,obj,_) in seen.items():
            if obj: objects[obj-1]=list(xy)
            if st and st==sc["reference"]: station=list(xy)
        require(sc["body"]==s["relative"] and sc["heading"]==s["heading"] and
                sc["objects"]==objects and sc["station"]==station,
                "why scene not grounded in actually shown current/previous observations")
    return v

def save(p, name, s, profile):
    same(p.call("save "+name),s)
    b=(p.st/(name+".ggr")).read_bytes()
    require(64<len(b)<=16384 and b[:9]==b"GMGROUND1" and struct.unpack_from("<IQQ",b,9)==
            (1,int(s["owner"]),int(s["world_id"])) and b.count(profile)==1 and
            struct.unpack_from("<ii",b,54)==(s["steps"],s["expense"]),"native save header/evidence/clock")
    return b

def advance(p,cmd,s,owner,word,picks):
    r=p.call(cmd); n=as_state(r,owner,word); acts=r["actions"]
    require(n["world_id"]==s["world_id"] and len(acts)==n["steps"]-s["steps"] and
            len(acts)<=1 and (not n["paused"] or n["finished"]),"one settled original primitive per command")
    if not acts:
        require(n["finished"] and n["choice"]==0 and n["expense"]==s["expense"] and
                n["relative"]==s["relative"] and n["holding"]==s["holding"] and n["heading"]==s["heading"],
                "invalid uncharged decision")
        return n
    a=acts[0]
    require(a["action"] in ("forward","left","right","pick","stop") and a["step"]==s["steps"] and
            1<=a["cost"]<=6 and a["total"]==n["expense"]==s["expense"]+a["cost"] and
            a["hand_before"]==s["holding"] and a["hand_after"]==n["holding"] and
            a["picked"]==(a["action"]=="pick"),"not an accounted public native action")
    if a["picked"]:
        require(n["finished"] and n["choice"] in (1,2) and
                a["picked_id"]==a["front_before"]==a["hand_after"]==n["choice"] and
                a["hand_before"]==a["front_after"]==0,"not an effective front-to-hand transfer")
        picks.append({"step":a["step"],"id":a["picked_id"],"cost":a["cost"]})
    else:
        require(a["picked_id"]==0 and n["holding"]==s["holding"],"spurious transfer")
    return n

def life(ctx, row):
    owner,word,seed,ref,perm=row
    profile=(ctx.profiles/f"owner{owner}.lin").read_bytes()
    base=ctx.out/f"owner{owner}"; base.mkdir()
    st=base/"state"; st.mkdir(mode=0o700)
    seen={}; picks=[]; calls_new=0
    with Native(ctx,owner,"producer") as p:
        for cmd in ("step","run 1"):
            same(p.call(cmd,False),None)   # no individual/request ⇒ no activity.
        birth=p.call(f"new {owner} {word} {seed} {ref} {perm}"); calls_new+=1
        s=as_state(birth,owner,word)
        require(s["paused"] and s["steps"]==s["expense"]==s["holding"]==0 and
                not s["decided"] and not s["finished"],"not a fresh, paused, unpaid world")
        bound=(st/".genesis-identity").read_bytes()
        require(bound==(s["owner"]+" "+s["world_id"]+"\n").encode("ascii"),"independent owner/world identity")
        b0=save(p,"birth0",s,profile); views(p,s,seen,profile)
        b1=save(p,"birth1",s,profile); require(b0==b1,"birth changed on read")
        same(p.call("step",False),s)
        same(p.call("save ../forbidden",False),s)
        same(p.call("goal A",False),s)
        require(not (base/"forbidden.ggr").exists(),"invalid name written")
        rs=as_state(p.call("resume"),owner,word); require(rs==dict(s,paused=False),"resume spent/replayed activity")
        s=rs
        for cmd in ("run 0","run -1","run 257"):
            same(p.call(cmd,False),s)
        while not (s["ready"] or s["finished"]):
            require(s["steps"]<H,"over horizon during scout")
            s=advance(p,"step",s,owner,word,picks)
            require(not s["decided"] and s["holding"]==0 and not picks,"scout chose/manipulated before cut")
            observation(same(p.call("observe"),s),s,seen)
        r=p.call("pause",None); cut=as_state(r,owner,word)
        require((r["ok"] or s["paused"]) and cut==dict(s,paused=True) and not cut["decided"],
                "cut not at original undecided stable state")
        b0=save(p,"cut0",cut,profile); cv=views(p,cut,seen,profile)
        bcut=save(p,"cut",cut,profile); require(bcut==b0,"cut changed on reads")
        want=consensus(cv["why"]["why"]["scene"],cv["why"]["why"]["mask"],cv["why"]["why"]["confirmed"])
        producer_pid=p.p.pid
        p.call("quit")
    require(p.p.returncode==0 and (st/".genesis-identity").read_bytes()==bound,"producer not closed/binding changed")
    # Ordinary damaged copy of the actual native save, never a crafted world, seed or teacher.
    with (st/"damaged.ggr").open("xb") as f: f.write(bcut[:-1])
    with Native(ctx,owner,"successor") as p:
        successor_pid=p.p.pid
        require(successor_pid!=producer_pid,"not an actual process boundary")
        for cmd in ("open ../forbidden","open damaged"):
            d=same(p.call(cmd,False),None)
            if cmd=="open damaged":
                require(bool(d["error"]) and "missing" not in d["error"].lower() and
                        "no such file" not in d["error"].lower(),"corruption not inspected")
        r=p.call("open cut"); s=as_state(r,owner,word)
        require(s==cut,"fresh paused open: identity, body, time, request or expense differ")
        av=views(p,s,seen,profile)
        for verb in ("observe","memory","knowledge","why"):
            require(av[verb]==cv[verb],"restored "+verb+" differs")
        require(save(p,"restored",s,profile)==bcut,"fresh process did not restore same canonical complete pair")
        if not cut["finished"]:
            r=p.call("resume")
            require(r["state"]==dict(cut,paused=False),"resume changed/recharged on reopen")
            s=r["state"]
            first=True
            while not s["finished"]:
                require(s["steps"]<H and (first or s["decided"]),"no valid suffix step")
                s=advance(p,"run 1" if first else "step",s,owner,word,picks)
                first=False
                require(s["decided"] and s["choice"]==want,"actual decision differs from own public evidence")
                observation(same(p.call("observe"),s),s,seen)
        else:
            r=p.call("resume",None); n=as_state(r,owner,word)
            require(n==s or n==dict(s,paused=False),"terminal resume initiated new work")
            s=n
        require(s["finished"] and len(picks)<=1,"no legal terminal/first Pick")
        term=s
        same(p.call("run 1",None),s)
        if not s["paused"]:
            r=p.call("pause")
            require(r["state"]==dict(s,paused=True),"terminal pause mutated")
            s=r["state"]
        done=save(p,"final0",s,profile); views(p,s,seen,profile)
        same(p.call("run 1",None),s)
        require(done==save(p,"final1",s,profile),"terminal repeated run/read changed canonical pair")
        p.call("quit")
    require(calls_new==1 and (st/".genesis-identity").read_bytes()==bound,"multiple births or identity changed")
    require((st/"cut.ggr").read_bytes()==bcut and (st/"damaged.ggr").read_bytes()==bcut[:-1],"control altered originals")
    return {"owner":owner,"symbol":word,"world_id":cut["world_id"],"producer_pid":producer_pid,
            "successor_pid":successor_pid,"cut_ready":cut["ready"],"cut_steps":cut["steps"],
            "cut_expense":cut["expense"],"cut_bytes":len(bcut),"cut_sha256":digest(bcut),
            "identity_sha256":digest(bound),"terminal_steps":term["steps"],"terminal_expense":term["expense"],
            "terminal_choice":term["choice"],"terminal_holding":term["holding"],
            "effective_picks":picks,"native_profile_sha256":digest(profile),
            "outcome":"EFFECTIVE_PICK" if picks else ("REFUSAL" if term["choice"]==0 else "LEGAL_TERMINAL_NO_PICK")}

def read_maps(path):
    original=path.read_bytes(); fields=[r.split("\t") for r in original.decode("ascii").splitlines()]
    require(len(fields)==2 and all(len(r)==5 for r in fields),"requires exactly two 5-column original TSV rows")
    rows=[(int(o),w,int(s),int(r),int(p)) for o,w,s,r,p in fields]
    require(tuple((r[0],r[1]) for r in rows)==ORDER and rows[0][2]!=rows[1][2] and
            all(0<=r[2]<2**64 and r[3] in (1,2) and r[4] in (0,1) for r in rows),
            "not the two preregistered owner/word rows")
    return original,rows

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    for n in ("binary","profiles","maps","out"):
        ap.add_argument("--"+n,required=True,type=Path)
    c=ap.parse_args()
    c.binary=c.binary.resolve(strict=True);c.profiles=c.profiles.resolve(strict=True)
    c.maps=c.maps.resolve(strict=True);c.out=c.out.resolve()
    require(not c.out.exists() and not c.out.is_symlink(),"refuse nonfresh run directory")
    c.out.mkdir(mode=0o700); os.umask(0o077)
    c.nbytes=0; c.pids=[]; c.peak=0
    t=time.monotonic(); before=run_usage()
    def timeout(*args): raise TimeoutError("release smoke 95s wall ceiling")
    signal.signal(signal.SIGALRM,timeout);signal.setitimer(signal.ITIMER_REAL,95)
    os.sched_setaffinity(0,{min(os.sched_getaffinity(0))})
    cap(resource.RLIMIT_AS,512*MiB); cap(resource.RLIMIT_FSIZE,2*MiB)
    cap(resource.RLIMIT_CORE,0); cap(resource.RLIMIT_CPU,12)
    ready=False; results=[]; reason=""; binary_sha=""
    try:
        original,rows=read_maps(c.maps)
        with (c.out/"SMOKE_MAPS.tsv").open("xb") as f:f.write(original)
        require(os.access(c.binary, os.X_OK) and c.binary.read_bytes()[:4]==b"\x7fELF","not the packaged executable")
        binary_sha=digest(c.binary.read_bytes())
        pins=[digest((c.profiles/f"owner{i}.lin").read_bytes()) for i in range(1,5)]
        require(tuple(pins)==PINS,"source profiles differ from immutable custody")
        json_write(c.out/"inputs.json",{"tested_elf_sha256":binary_sha,"binary_bytes":c.binary.stat().st_size,
                   "maps_sha256":digest(original),"profile_sha256":pins,"affinity_cpu":list(os.sched_getaffinity(0)),
                   "max_wall_s":95,"per_process_cpu_s":12,"address_space_max":512*MiB,"horizon":H})
        for row in rows:
            item=life(c,row); results.append(item)
            json_write(c.out/(f"owner{row[0]}")/"outcome.json",item)
        require(len(c.pids)==len(set(c.pids))==4 and results[0]["world_id"]!=results[1]["world_id"],
                "actual process/world distinctness")
        require(digest(c.binary.read_bytes())==binary_sha,"tested executable changed")
        require(run_usage()["cpu"]-before["cpu"]<=65 and run_usage()["peak_kib"]<=512*1024,"smoke cost/peak")
        require(sum(p.stat().st_size for p in c.out.rglob("*") if p.is_file())+16384<=24*MiB,"raw bound")
        ready=True
    except Exception as e:
        reason=f"{type(e).__name__}: {e}"
    finally:
        signal.setitimer(signal.ITIMER_REAL,0)
        status={"engineering":"PASS" if ready else "NOT_PASS","issue":reason or None,
                "tested_binary_sha256":binary_sha,"lives":results,"actual_pids":c.pids,
                "pick_claim":("OBSERVED" if any(x["effective_picks"] for x in results) else "NOT_OBSERVED"),
                "individual_peak_bytes":c.peak,"cpu_s":run_usage()["cpu"]-before["cpu"],
                "elapsed_s":time.monotonic()-t,"peak_rss_kib":run_usage()["peak_kib"]}
        json_write(c.out/"summary.json",status)
        print(json.dumps(status,sort_keys=True))
    return 0 if ready and status["pick_claim"]=="OBSERVED" else (2 if ready else 1)

if __name__=="__main__":
    raise SystemExit(main())

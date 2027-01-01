#!/usr/bin/env python3
"""One staged public CLI smoke. No simulator or private controls; all I/O through normal input."""
import json,os,selectors,subprocess,sys,time,hashlib
from pathlib import Path
RAW_CAP=64*1024**2
UNKNOWN="未命名驗證點"
def ck(v,msg):
    if not v:raise RuntimeError(msg)
def write_new(p,data,binary=False):
    with p.open("xb" if binary else "x") as f:
        f.write(data);f.flush();os.fsync(f.fileno())
def json_new(p,x):write_new(p,json.dumps(x,ensure_ascii=False,sort_keys=True,indent=2)+"\n")
def rawcap(p):ck(sum(f.stat().st_size for f in p.rglob("*") if f.is_file())<=RAW_CAP,"raw cap")
def digest(p):
    x=p.read_bytes();ck(len(x)<=16*1024,"joint save budget");return {"size":len(x),"sha256":hashlib.sha256(x).hexdigest()}
def stat(pid):
    # Linux process runtime excluding child tasks. comm can contain spaces.
    s=Path(f"/proc/{pid}/stat").read_text();a=s[s.rfind(")")+2:].split()
    return {"ticks":int(a[11])+int(a[12]),"utime":int(a[11]),"stime":int(a[12]),"starttime":int(a[19]),"ticks_hz":int(os.sysconf("SC_CLK_TCK")),"state":a[0]}
class Recorder:
    def __init__(self,root,stage):
        self.root=Path(root).resolve();ck(self.root.is_dir(),"raw directory missing")
        self.out=(self.root/f"smoke-{stage}.jsonl").open("x",encoding="utf-8");self.seq=0;self.started=time.monotonic()
    def row(self,t,**d):
        self.seq+=1;self.out.write(json.dumps(dict(type=t,seq=self.seq,wall_mono=time.monotonic(),**d),ensure_ascii=False,sort_keys=True)+"\n");self.out.flush();rawcap(self.root)
class CLI:
    def __init__(self,rec,elf,tag,owner,slot):
        self.rec=rec;self.tag=tag;self.owner=owner;self.slot=slot;self.buf=b"";self.cmd_seq=0;self.done=False
        self.stderr=(rec.root/(tag+".stderr")).open("xb");self.raw=(rec.root/(tag+".stdout")).open("xb");self.input=(rec.root/(tag+".stdin")).open("x",encoding="utf-8")
        self.proc=subprocess.Popen([str(elf),"--workdir",str(slot.resolve())],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.stderr,bufsize=0)
        self.pid=self.proc.pid;self.sel=selectors.DefaultSelector();self.sel.register(self.proc.stdout,selectors.EVENT_READ)
        rec.row("process_start",tag=tag,owner=owner,pid=self.pid,starttime=stat(self.pid)["starttime"],elf_sha256=hashlib.sha256(Path(elf).read_bytes()).hexdigest())
    def line(self,deadline):
        while b"\n" not in self.buf:
            left=deadline-time.monotonic();ck(left>0,"CLI public reply deadline")
            if not self.sel.select(left):raise TimeoutError("CLI no public reply")
            q=os.read(self.proc.stdout.fileno(),65536)
            if not q:
                if self.buf:
                    v=self.buf;self.buf=b"";return v
                return None
            self.raw.write(q);self.raw.flush();self.buf+=q
            ck(len(self.buf)<=4*1024**2,"CLI output bound")
        v,self.buf=self.buf.split(b"\n",1)
        return v
    def command(self,cmd,timeout=12):
        ck(not self.done and "\n" not in cmd and "\r" not in cmd and len(cmd.encode())<=4096,"unsafe command shape")
        self.cmd_seq+=1;self.input.write(cmd+"\n");self.input.flush();self.rec.row("command",tag=self.tag,owner=self.owner,pid=self.pid,ordinal=self.cmd_seq,command=cmd)
        self.proc.stdin.write((cmd+"\n").encode("utf-8"));self.proc.stdin.flush()
        rows=[];human=[];deadline=time.monotonic()+timeout
        while True:
            raw=self.line(deadline)
            if raw is None:
                ck(cmd=="exit","unexpected CLI exit");break
            txt=raw.decode("utf-8",errors="strict").rstrip("\r")
            if txt.startswith("@"):
                d=json.loads(txt[1:]);rows.append(d)
                if d.get("type")=="result":break
            else:human.append(txt)
        self.rec.row("reply",tag=self.tag,owner=self.owner,pid=self.pid,ordinal=self.cmd_seq,command=cmd,events=rows,human=human)
        return rows
    def exit(self):
        if self.done:return
        self.command("exit")
        self.proc.stdin.close()
        # Preserve any final buffered bytes, then validate actual process reaped.
        rem=self.proc.stdout.read() or b"";self.raw.write(rem);self.raw.flush()
        rc=self.proc.wait(timeout=10);self.done=True;self.sel.close();self.proc.stdout.close()
        self.stderr.close();self.raw.close();self.input.close();self.rec.row("process_exit",tag=self.tag,owner=self.owner,pid=self.pid,rc=rc)
        ck(rc==0 and not Path(f"/proc/{self.pid}").exists(),"not actually exited")
    def abort(self):
        if not self.done:
            if self.proc.poll() is None:self.proc.terminate()
            self.proc.wait(timeout=10);self.done=True
            self.sel.close();self.stderr.close();self.raw.close();self.input.close()
def row_type(rows,t):return [r for r in rows if r.get("type")==t]
def one(rows,t):
    k=row_type(rows,t);ck(len(k)==1,"missing or duplicate "+t);return k[0]
def accepted(rows):return bool(one(rows,"result").get("ok"))
def status(c):
    x=one(c.command("status"),"state")
    return x
def path_arg(p):
    x=str(p.resolve());ck(not any(c.isspace() for c in x),"raw path spaces unsupported");return x
def save(c,p):
    r=c.command("save")
    if not accepted(r):return None
    source=c.slot/"individual.gmg";anchor=c.slot/"identity.gid"
    ck(source.is_file() and anchor.is_file(),"CLI save claimed absent state/identity")
    write_new(p,source.read_bytes(),True);z=digest(p)
    identity=p.with_suffix(".gid");write_new(identity,anchor.read_bytes(),True)
    c.rec.row("saved",tag=c.tag,owner=c.owner,pid=c.pid,path=p.name,identity_path=identity.name,identity_sha256=hashlib.sha256(identity.read_bytes()).hexdigest(),**z);return z
def opencut(c,name):
    return accepted(c.command("open "+name))
def snapshot(c):
    r=c.command("status");return one(r,"state"),row_type(r,"place")
def inspect(c):
    st,places=snapshot(c);c.command("skills");c.command("memory");c.command("why");c.command("map");return st,places
def idle(c,root):
    a=root/"idle-before.bin";b=root/"idle-after.bin";pre=save(c,a)
    if not pre:return None
    before=status(c);tm=time.monotonic();p0=stat(c.pid)
    time.sleep(3.2)
    p1=stat(c.pid);elapsed=time.monotonic()-tm
    after=status(c);post=save(c,b)
    ck(pre==post and p0["starttime"]==p1["starttime"] and elapsed>=3.0,"idle state drift")
    c.rec.row("idle",tag=c.tag,owner=c.owner,pid=c.pid,seconds=elapsed,ticks_before=p0,ticks_after=p1,delta_ticks=p1["ticks"]-p0["ticks"],before=before,after=after,save_before=pre,save_after=post)
    return True
def slot_dir(root,name):
    p=root/name;p.mkdir(mode=0o700);return p
def label(i):return f"Owner{i:02d}"
def cohort(f):
    mm=[]
    for line in f.read_text().splitlines():
        i,seed,mode,target=line.split("\t");i=int(i);seed=int(seed);target=int(target)
        ck(i==len(mm)+1 and 1<=seed<=0xffffffff and mode==("auto" if i<=6 else "off") and target==1+(i+1)%2,"frozen input shape")
        mm.append(dict(owner=i,label=label(i),seed=seed,mode=mode,first=target))
    ck(len(mm)==8 and len({x["seed"] for x in mm})==8,"fixed eight new owners")
    return mm
def comparable(s):
    # Only the explicit UI paused flag and process identity can differ on genuine reopen.
    return {k:v for k,v in s.items() if k not in ("pid","paused")}
def c0(rec,elf,name,i,slot):return CLI(rec,elf,name,i,slot)
def A(elf,maps,root):
    rec=Recorder(root,"A");mm=cohort(maps);write_new(root/"MAPS.tsv",maps.read_text());packet=[];roster=[]
    for x in mm:
        i=x["owner"];n=x["label"];slot=slot_dir(root,"live-"+n)
        c=c0(rec,elf,n+"-birth",i,slot)
        try:
            ck(accepted(c.command(f"new {n} {x['mode']} {x['seed']}")),"new failed")
            birth=status(c)
            ck(birth["step"]==birth["d"]==0 and birth["r"]==128 and birth["s"]==64 and birth["mode"]==x["mode"],"not blank owner")
            c.command("explore");c.command(f"guide {x['first']}")
            end,_=inspect(c);file=root/f"guide-{n}.gmg";snap=save(c,file)
            rec.row("guide_cut",owner=i,state=end,saved=bool(snap))
            c.exit()
        except BaseException:
            c.abort();raise
        if not snap:
            # Unsupported stable save is an honest retained outcome, not a fabricated recovery.
            roster.append(dict(owner=i,label=n,eligible=False,saved=False,guide=end))
            rec.row("guide_unavailable",owner=i,reason="PUBLIC_SAVE_REFUSED",state=end);continue
        o=c0(rec,elf,n+"-guide-reopen",i,slot)
        try:
            ck(opencut(o,n),"fresh guide open refused")
            reopened,places=inspect(o)
            ck(comparable(end)==comparable(reopened) and reopened["paused"],"genuine guide reopen drift")
            checkpath=root/f"guide-reopened-{n}.gmg"
            rsave=save(o,checkpath)
            ck(rsave==snap and (file.with_suffix(".gid")).read_bytes()==checkpath.with_suffix(".gid").read_bytes(),"guide original joint bytes changed across PID")
            eligible=bool(reopened["guided"] and not reopened["stranded"] and reopened["taught"]==0 and sorted(p["slot"] for p in places)==[1,2])
            rec.row("guide_reopen",owner=i,saved=True,eligible=eligible,state=reopened,guide_path=file.name,reopen_path=checkpath.name)
            if reopened["stranded"]:
                q=o.command("resume")
                ck(not accepted(q) and comparable(status(o))==comparable(reopened),"stranded resumed or changed")
                rec.row("stranded_control",owner=i,pass_=True,scope="actual_new_product")
            if eligible:
                ck(reopened["guide_object"]==x["first"],"different guided object")
                pair=[{"slot":p["slot"],"x":p["x"],"y":p["y"]} for p in sorted(places,key=lambda p:p["slot"])]
                packet.append(dict(owner=i,label=n,mode=x["mode"],other_object=3-x["first"],sites=pair))
            roster.append(dict(owner=i,label=n,eligible=eligible,saved=True,guide=end,reopened=reopened))
            o.exit()
        except BaseException:
            o.abort();raise
    json_new(root/"ROSTER.json",roster);json_new(root/"OPERATOR_PACKET.json",packet);rec.row("operator_packet_sealed",owners=len(packet),future_task_slot=1,eligible_only_public=True)
def valid_name(x):
    return isinstance(x,str) and 2<=len(x)<=16 and len(x.encode("utf-8"))<=48 and all(0x3400<=ord(c)<=0x9fff for c in x) and x!=UNKNOWN
def operator(f,packet):
    rows=json.loads(f.read_text());ck(isinstance(rows,list) and len(rows)==len(packet),"operator exact batch size")
    used=set();decl={}
    for r,p in zip(rows,packet):
        ck(set(r)=={"owner","names","work"} and r["owner"]==p["owner"] and isinstance(r["names"],list) and len(r["names"])==2,"operator row coverage")
        for j,v in enumerate(r["names"],1):
            ck(set(v)=={"slot","name"} and v["slot"]==j and valid_name(v["name"]) and v["name"] not in used,"operator unique valid names")
            used.add(v["name"])
        w=r["work"];ck(set(w)=={"object","name"} and w["object"]==p["other_object"] and w["name"]==r["names"][0]["name"],"prospective other-item fixed slot1 request")
        decl[r["owner"]]=r
    return decl
def B(elf,op,root):
    rec=Recorder(root,"B");packet=json.loads((root/"OPERATOR_PACKET.json").read_text());roster=json.loads((root/"ROSTER.json").read_text());decl=operator(op,packet)
    write_new(root/"OPERATOR.json",op.read_text());out=[];idle_done=False;tested_negative=False
    for rr in roster:
        i=rr["owner"];name=rr["label"];slot=root/("live-"+name)
        if not rr["eligible"]:
            out.append(dict(owner=i,eligible=False,final_success=False,guide_saved=rr["saved"]));continue
        x=decl[i];c=c0(rec,elf,name+"-names",i,slot)
        try:
            ck(opencut(c,name),"fresh post-guide open refused")
            g=status(c);ck(comparable(g)==comparable(rr["reopened"]) and g["paused"],"named phase wrong prior guide")
            ck(accepted(c.command("resume")),"actual guided life resume refused")
            active=status(c);ck(not active["paused"] and not active["stranded"],"resume not actionable")
            if not idle_done and active["remaining"]>0 and active["r"]>0:
                ck(idle(c,root),"idle stable save unsupported");idle_done=True
            # Only actual declared names, no task object/name until after second save/exit.
            got1=accepted(c.command("teach P1 "+x["names"][0]["name"]))
            got2=accepted(c.command("teach P2 "+x["names"][1]["name"])) if got1 else False
            named,_=inspect(c);p=root/f"named-{name}.gmg";saved=save(c,p)
            rec.row("named_cut",owner=i,first_teach=got1,second_teach=got2,state=named,saved=bool(saved))
            c.exit()
        except BaseException:c.abort();raise
        if not saved or not (got1 and got2 and named["taught"]==2):
            out.append(dict(owner=i,eligible=True,final_success=False,naming_ended=False,guide_saved=rr["saved"]));continue
        o=c0(rec,elf,name+"-named-reopen",i,slot)
        try:
            ck(opencut(o,name),"actual named state open refused")
            state2,_=inspect(o);checkpoint=root/f"named-reopened-{name}.gmg"
            ck(comparable(state2)==comparable(named) and state2["paused"] and save(o,checkpoint)==saved,"private named state changed across PID")
            rec.row("named_reopen",owner=i,state=state2,named_path=p.name,reopen_path=checkpoint.name)
            # Natural formerly active failures remain inspect only.
            can_resume=accepted(o.command("resume"))
            resumed=status(o)
            if can_resume:
                ck(not resumed["paused"],"resume retained paused flag")
                prior=comparable(resumed)
                _=o.command("resume");duplicate=status(o)
                ck(comparable(duplicate)==prior,"duplicate resume moved/charged/reopened window")
                rec.row("duplicate_resume_control",owner=i,pass_=True,state=duplicate)
                if not tested_negative:
                    # Only now reveal a deliberately unknown name; no actual future task.
                    before=status(o);r=o.command(f"work {x['work']['object']} {UNKNOWN}");after=status(o)
                    ck(not accepted(r) and comparable(before)==comparable(after),"unknown name issued work or mutated body")
                    rec.row("unknown_name_control",owner=i,pass_=True,before=before,after=after);tested_negative=True
                rec.row("formal_task_reveal",owner=i,object=x["work"]["object"],name=x["work"]["name"])
                # Exactly the operator declaration, no name or destination rewrite.
                o.command(f"work {x['work']['object']} {x['work']['name']}")
            else:
                ck(comparable(resumed)==comparable(state2),"unavailable resume mutated life")
                rec.row("named_unavailable",owner=i,state=resumed)
            final,_=inspect(o);finpath=root/f"final-{name}.gmg";fin=save(o,finpath)
            if final["work_success"]:
                before=status(o);r=o.command(f"work {x['work']['object']} {x['work']['name']}");after=status(o)
                ck(not accepted(r) and comparable(before)==comparable(after),"repeated completed work")
                rec.row("repeat_completed_control",owner=i,pass_=True)
            rec.row("final",owner=i,state=final,saved=bool(fin))
            out.append(dict(owner=i,eligible=True,final_success=bool(final["work_success"]),naming_ended=True,named=named,final=final,final_saved=bool(fin)))
            o.exit()
        except BaseException:o.abort();raise
        if fin:
            last=c0(rec,elf,name+"-final-reopen",i,slot)
            try:
                ck(opencut(last,name),"terminal result fresh inspection refused")
                reopened,_=inspect(last);fp=root/f"final-reopened-{name}.gmg"
                ck(comparable(reopened)==comparable(final) and reopened["paused"] and save(last,fp)==fin,"final result changed across reopen")
                if reopened["stranded"] or reopened["job_issued"]:
                    before=status(last);deny=last.command("resume");after=status(last)
                    ck(not accepted(deny) and comparable(before)==comparable(after),"ended or stranded final state resumed")
                rec.row("final_reopen",owner=i,state=reopened,path=fp.name)
                last.exit()
            except BaseException:last.abort();raise
    # Exactly one each wrong-label and isolated corrupt-file normal CLI restriction.
    controls=[r for r in roster if r["saved"]]
    if controls:
        row=controls[0];i=row["owner"];n=row["label"]
        orig=root/f"guide-{n}.gmg";anchor=orig.with_suffix(".gid")
        for kind in ("wrong","corrupt"):
            slot=slot_dir(root,"negative-"+kind)
            data=orig.read_bytes()
            if kind=="corrupt":data=data[:-1]+bytes([data[-1]^1])
            write_new(slot/"individual.gmg",data,True);os.chmod(slot/"individual.gmg",0o600)
            write_new(slot/"identity.gid",anchor.read_bytes(),True);os.chmod(slot/"identity.gid",0o600)
            c=c0(rec,elf,"negative-"+kind,i,slot)
            try:
                ok=opencut(c,"WrongOwner" if kind=="wrong" else n)
                ck(not ok and (slot/"individual.gmg").read_bytes()==data and (slot/"identity.gid").read_bytes()==anchor.read_bytes(),"wrong/corrupt open accepted or mutated")
                rec.row("identity_control",owner=i,kind=kind,pass_=True)
                c.exit()
            except BaseException:c.abort();raise
    json_new(root/"FINAL_ROSTER.json",out);rec.row("smoke_complete",owners=8,idle_tested=idle_done,unknown_tested=tested_negative,wrong_corrupt_tested=bool(controls))
def main():
    ck(len(sys.argv)==5,"SMOKE.py A|B ELF MAPS.tsv|OPERATOR.json RAW")
    phase=sys.argv[1];elf=Path(sys.argv[2]).resolve();inp=Path(sys.argv[3]).resolve();root=Path(sys.argv[4]).resolve()
    ck(phase in ("A","B") and elf.is_file() and inp.is_file() and root.is_dir(),"smoke input")
    (A if phase=="A" else B)(elf,inp,root)
if __name__=="__main__":main()

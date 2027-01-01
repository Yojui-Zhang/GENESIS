#!/usr/bin/env python3
"""Single-batch normal-CLI acceptance driver. No simulator, hidden map, reroll or policy.
ACCEPT.py prefix|suffix ABS_ELF EXISTING_RAW_DIR FOUR_ROWS_MAPS_TSV
prefix writes operator.public.txt; independent raw reply supplied as operator.reply.tsv.
Every file written by this driver is exclusive except append-only command/receipt streams.
"""
import hashlib, json, os, re, subprocess, sys
from pathlib import Path
from time import monotonic
from unicodedata import category

def ck(ok,msg):
    if not ok: raise ValueError(msg)

def put(path,b):
    if isinstance(b,str): b=b.encode("utf8")
    with path.open("xb") as f: f.write(b);f.flush();os.fsync(f.fileno())

def obj(path,value): put(path,json.dumps(value,ensure_ascii=False,sort_keys=True)+"\n")

def sha(b): return hashlib.sha256(b).hexdigest()

def token_name(s):
    return bool(s) and len(s.encode("utf8"))<=48 and not any(c.isspace() or category(c)[0]=="C" or c in "/\\" for c in s)

NAMES=("無","晨光","暮雨","晴川","青山")
FACE="未命名的遠方"
SCREENS=("inspect","observe","skills","places","memory","why")
NUMS=("step","action","cost","total","pick","drop","move","fx","fy")
def receipts(reply):
    out=[]
    for ln in reply["body"]:
        if not ln.startswith("TRACE "):continue
        d={k:int(v) for k,v in (x.split("=",1) for x in ln.split()[1:])}
        ck(set(NUMS)<=d.keys(),"missing public native TRACE fields");out.append(d)
    return out

class Terminal:
    def __init__(self,binary,home,savebase,stage,i):
        self.dir=savebase;self.home=home;self.stage=stage;self.i=i
        self.base=savebase / (str(i)+"-"+stage);self.count=0
        self.si=(str(self.base)+".stdin");self.so=(str(self.base)+".stdout")
        self.err=open(str(self.base)+".stderr","xb")
        self.fin=open(self.si,"xb");self.fout=open(self.so,"xb")
        self.json=open(str(self.base)+".frames.jsonl","x",encoding="utf8")
        self.p=subprocess.Popen([str(binary),"--workdir",str(home)],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=self.err,bufsize=0,close_fds=True)
        self.start=monotonic();self.pid=self.p.pid

    def cmd(self,line,tag):
        cmd=line.split()[0];b=(line+"\n").encode();self.count+=1
        self.fin.write(b);self.fin.flush();self.p.stdin.write(b);self.p.stdin.flush()
        body=[];amount=0
        while True:
            row=self.p.stdout.readline(32769)
            self.fout.write(row);self.fout.flush()
            ck(row and row.endswith(b"\n") and len(row)<=32768,"unterminated/oversize stdout at "+tag)
            amount+=len(row);ck(amount<1<<20,"command output budget")
            word=row.decode("utf8").rstrip("\r\n")
            if word=="END "+cmd: break
            body.append(word)
        reports=[s.split(" ",2) for s in body if s.startswith("STATUS ")]
        ck(len(reports)==1 and len(reports[0])>=2 and reports[0][1] in ("OK","REFUSED"),"invalid ordinary CLI status at "+tag)
        result=dict(n=self.count,life=self.i,process=self.stage,pid=self.pid,tag=tag,cmd=line,body=body,status=reports[0][1],code=reports[0][2] if len(reports[0])>2 else "")
        self.json.write(json.dumps(result,ensure_ascii=False)+"\n");self.json.flush()
        return result

    def snap(self,key):
        reply=self.cmd("save","save:"+key)
        if reply["status"]!="OK":return False
        path=self.home/"individual.gmg";data=path.read_bytes()
        ck(0<len(data)<=16384,"joint save cap")
        put(self.dir/(str(self.i)+"-"+key+".gmg"),data)
        return True

    def quit(self):
        self.cmd("quit","exit");self.p.stdin.close()
        # Native process has received a real quit; collect its remaining public bytes and reap.
        trailer=self.p.stdout.read(32769);self.fout.write(trailer);self.fout.flush()
        ck(len(trailer)<=32768,"stdout trailer")
        rc=self.p.wait(timeout=8);self.p.stdout.close()
        for f in (self.fin,self.fout,self.err,self.json):f.close()
        obj(Path(str(self.base)+".process.json"),dict(life=self.i,process=self.stage,pid=self.pid,rc=rc,cmds=self.count,
            wall_seconds=monotonic()-self.start,stdin_sha256=sha(Path(self.si).read_bytes()),stdout_sha256=sha(Path(self.so).read_bytes())))
        ck(rc==0 and Path(str(self.base)+".stderr").stat().st_size==0,"process did not exit cleanly: "+str(self.base))

def main():
    if len(sys.argv)!=5 or sys.argv[1] not in ("prefix","suffix"):raise SystemExit(__doc__)
    os.umask(0o077)
    phase=sys.argv[1];binary,raw,maps=[Path(i).resolve(strict=True) for i in sys.argv[2:]]
    assert_bin=sha(binary.read_bytes());rows=[tuple(map(int,line.split())) for line in maps.read_text("ascii").splitlines()]
    ck([i for i,_,_ in rows]==[1,2,3,4] and all(0<s<2**32 for _,s,_ in rows) and len(set(s for _,s,_ in rows))==4 and sorted(k for _,_,k in rows)==[1,1,2,2],"frozen four-life world/order schedule")
    cli=raw/"cli"; homes=raw/"formal-homes"
    def terminal(i,name,home=None):return Terminal(binary,homes/str(i) if home is None else home,cli,name,i)
    if phase=="prefix":
        cli.mkdir(mode=0o700);homes.mkdir(mode=0o700)
        obj(cli/"batch-origin.json",dict(binary_sha256=assert_bin,maps_sha256=sha(maps.read_bytes())))
        order={};public=[]
        # Same normal single-user lifecycle per owner. The display is reopened before an operator sees it.
        for i,seed,first in rows:
            home=homes/str(i);home.mkdir(mode=0o700);p=terminal(i,"birth")
            ck(p.cmd(f"new {NAMES[i]} {seed}","birth")["status"]=="OK","newborn creation failed")
            p.cmd("inspect","blank_inspect");p.cmd("skills","blank_skills")
            p.cmd("deliver 2 "+FACE,"blank_denial");p.cmd("run","blank_unauthorized")
            p.cmd("resume","explore_authorization");p.cmd("explore","explore")
            g=p.cmd("guide","guide_once");ev=receipts(g);got=list(dict.fromkeys(x["pick"] for x in ev if x["pick"]));dropped=[x["drop"] for x in ev if x["drop"]]
            token=got[0] if len(got)==1 and got[0] in dropped else 0
            p.cmd("skills","formed_skills");p.cmd("guide","already_guided");p.cmd("pause","guided_pause")
            saved=p.snap("guided");p.quit()
            order[str(i)]=dict(guide_token=token,listed=False)
            if not saved:continue
            p=terminal(i,"listing")
            ck(p.cmd("open "+NAMES[i],"reopen_guided")["status"]=="OK","valid guided save did not reopen")
            p.cmd("skills","opened_skills")
            # Only public legitimately teachable places are copied to the independent operator.
            reply=p.cmd("places","public_places")
            candidates=[x for x in reply["body"] if re.match(r"^PLACE P[12](?:\s|$)",x)]
            p.cmd("memory","prememory");p.cmd("pause","listing_pause")
            check=p.snap("listing");p.quit()
            ck(check,"unchanged reopened guided state not savable")
            if token and len(candidates)==2 and {x.split()[1] for x in candidates}=={"P1","P2"}:
                order[str(i)]["listed"]=True
                public.append("life="+str(i)+"\n"+"\n".join(candidates)+"\n")
        obj(cli/"eligible.json",order);put(raw/"operator.public.txt","".join(public))
        return
    ck((cli/"batch-origin.json").is_file(),"missing prefix")
    origin=json.loads((cli/"batch-origin.json").read_text());ck(origin==dict(binary_sha256=assert_bin,maps_sha256=sha(maps.read_bytes())),"prefix/suffix binary or draw changed")
    plan=json.loads((cli/"eligible.json").read_text())
    put(cli/"suffix.started","one formal suffix\n")
    reply=(raw/"operator.reply.tsv").read_bytes();commands={}
    for line in reply.decode("utf8").splitlines():
        v=line.split("\t");ck(len(v)==5 and v[0] in plan and plan[v[0]]["listed"] and v[0] not in commands,"unexpected operator reply")
        a,b=v[1],v[3];x,y=v[2],v[4]
        ck({a,b}=={"P1","P2"} and x!=y and all(token_name(t) and any("\u3400"<=z<="\u9fff" for z in t) for t in (x,y)),"invalid operator strings/order")
        commands[v[0]]=[(a,x),(b,y)]
    ck(set(commands)=={k for k,v in plan.items() if v["listed"]},"operator reply does not exactly cover honest eligible lives")
    obj(cli/"operator-bind.json",dict(sha256=sha(reply),public_sha256=sha((raw/"operator.public.txt").read_bytes())))
    for i,_,first in rows:
        lk=str(i)
        if lk not in commands:continue
        guide=plan[lk]["guide_token"];item=3-guide;teach=commands[lk];labels=dict(teach)
        p=terminal(i,"teaching");p.cmd("open "+NAMES[i],"reopen_for_teach")
        p.cmd("skills","untouched_skill");p.cmd("places","teach_options");p.cmd("memory","empty_memory")
        p.cmd("deliver "+str(item)+" "+FACE,"unknown_name")
        ck(p.snap("pre_label_control"),"unchanged named source not savable")
        p.cmd("teach P1 照片/書房","inert_name_rejected")
        ck(p.snap("post_label_control"),"inert label changed save eligibility")
        ck({x.name for x in (homes/lk).iterdir()}=={"individual.gmg","identity.gid"},"text interpreted as a path")
        # Use normal opaque names only. A differently labelled place cannot overwrite the first association.
        p.cmd("teach "+teach[0][0]+" "+teach[0][1],"teach_first")
        ck(p.snap("one_name"),"first stable teaching not savable")
        p.cmd("teach "+teach[1][0]+" "+teach[0][1],"name_conflict")
        ck(p.snap("after_conflict"),"rejected conflict disturbed checkpoint")
        p.cmd("teach "+teach[1][0]+" "+teach[1][1],"teach_second")
        p.cmd("memory","taught_memory");p.cmd("skills","retained_skill")
        p.cmd("run","named_but_no_active_work");p.cmd("pause","named_pause")
        saved=p.snap("taught");p.quit()
        if not saved:continue
        for j,site in enumerate((first,3-first),1):
            p=terminal(i,"work"+str(j))
            ck(p.cmd("open "+NAMES[i],"reopen_work"+str(j))["status"]=="OK","bad true continuation")
            # Save immediately, before requesting anything: independent bytes bind this launch to the latest post-work world.
            ck(p.snap("start"+str(j)),"reopened stable checkpoint not savable")
            for key in SCREENS:p.cmd(key,"read:"+key)
            p.cmd("run","before_authorization")
            ck(p.snap("passive"+str(j)),"read-only/no authority made checkpoint unsavable")
            p.cmd("resume","work_authorization")
            q=p.cmd("deliver "+str(item)+" "+labels["P"+str(site)],"authorize_work")
            r=p.cmd("run","perform_work")
            p.cmd("why","actual_reasons");p.cmd("inspect","actual_outcome")
            # A neutral repeat can only be requested if the CLI itself positively reports completion;
            # actual success will be independently checked against raw world, not this branch condition.
            done=any(x.startswith("RESULT DONE") for x in q["body"]+r["body"])
            p.cmd("pause","after_work");saved=p.snap("end"+str(j))
            if saved and done:
                p.cmd("resume","repeat_resume");p.cmd("deliver "+str(item)+" "+labels["P"+str(site)],"repeat_same_work")
                p.cmd("run","repeat_no_fee");p.cmd("pause","repeat_pause");ck(p.snap("repeat"+str(j)),"fulfilled duplicate made stable world unsavable")
            p.quit()
            if not saved or not done:break
    # Separate *read-only* negative-control startup contexts contain prior measured files, never an alternate work path.
    births=[i for i,_,_ in rows if (homes/str(i)/"individual.gmg").is_file() and (homes/str(i)/"identity.gid").is_file()]
    if len(births)>=2:
        a,b=births[:2]
        for label,data in (("foreign",(homes/str(b)/"individual.gmg").read_bytes()),
                           ("truncated",(homes/str(a)/"individual.gmg").read_bytes()[:-1])):
            home=raw/("reject-"+label);home.mkdir(mode=0o700)
            put(home/"identity.gid",(homes/str(a)/"identity.gid").read_bytes());put(home/"individual.gmg",data)
            p=terminal(a,label,home);p.cmd("open "+NAMES[a],"invalid_open");p.cmd("open 照片/書房","label_not_path");p.quit()
    obj(cli/"suffix.finished",dict(binary_sha256=assert_bin,clinical_lives=4))

if __name__=="__main__": main()


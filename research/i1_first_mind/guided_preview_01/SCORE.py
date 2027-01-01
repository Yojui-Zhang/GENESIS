#!/usr/bin/env python3
"""Offline read-only scorer for the normal CLI. No execution/import of the candidate or simulator.
SCORE.py EXISTING_RAW_DIR DRAW_TSV. Gates use native saved layout + all paid primitives,
never a CLI success status alone. Scientific failure prints its four rows and returns nonzero.
"""
import hashlib,json,re,struct,sys
from pathlib import Path
from collections import Counter

T=0
def ck(x,text):
    global T
    T+=1
    if not x: raise ValueError(text)
def sha(x): return hashlib.sha256(x).hexdigest()
def fnv(x):
    h=14695981039346656037
    for v in x:h=((h^v)*1099511628211)&((1<<64)-1)
    return h
def checksum(b):ck(len(b)>=8 and int.from_bytes(b[-8:],"little")==fnv(b[:-8]),"canonical receipt checksum")
class R:
    def __init__(self,b):self.b=b;self.k=0
    def take(self,n):
        ck(0<=n<=len(self.b)-self.k,"binary decoder bounds")
        x=self.b[self.k:self.k+n];self.k+=n;return x
    def fmt(self,f):s=struct.Struct("<"+f);return s.unpack(self.take(s.size))
    def n(self,f="B"):return self.fmt(f)[0]
    def name(self):return self.take(self.n()).decode("utf8")
    def finish(self):ck(self.k==len(self.b),"trailing binary bytes")

def terrain(b,owner,world):
    r=R(b);ck(r.fmt("IQQ")==(1,world,owner),"world scope")
    charge,nonmoves,*lawdata=r.fmt("14i");entries=tuple(lawdata[:6]);laws=tuple(lawdata[6:])
    n,X,Y,orient,kind,_,_=r.fmt("7i")
    ck(n in (7,9,11) and kind==2 and all(1<=v<=6 for v in laws),"Carry terrain type")
    layout=tuple(r.fmt("4B") for _ in range(n*n));x,y,d,hand,step=r.fmt("5i")
    win,terminal,stopped=r.fmt("3B");items=tuple(r.take(n*n));r.finish()
    ck(not win and not stopped and bool(terminal)==(step==128) and step==nonmoves+sum(entries) and
       charge==nonmoves+sum(x*y for x,y in zip(entries,laws)),"world clock and tariff accounting")
    state=(x,y,d,hand,step,charge,items);birth=(X,Y,orient,0,0,0,tuple(k[2] for k in layout))
    ck(0<=x<n and 0<=y<n and d in range(4) and len(set(items))<=3 and set(items)<=set(range(3)) and
       all(items.count(j)+(hand==j)==1 and birth[-1].count(j)==1 for j in (1,2)),"native token conservation")
    return dict(n=n,X=X,Y=Y,layout=layout,laws=laws,birth=birth,final=state,counters=(nonmoves,entries)),state

def image(b):
    ck(0<len(b)<=16384,"saved file cap");checksum(b);r=R(b[:-8])
    ck(r.take(8)==b"GMGUIDE1" and r.n()==1,"GMGUIDE1 format");owner,world=r.fmt("QQ")
    name=r.name();first,paused,active,activecode,activefrom=r.fmt("5B");activecost=r.n("I")
    prev,pcode,result,oldstart,oldend=r.fmt("5B");oldcost,endcost=r.fmt("II")
    steps,cost=r.n(),r.n("I");labels=[r.name(),r.name()];present=r.n()
    ck(present in (0,1),"candidate flag");pair=[tuple(int(k)-12 for k in r.fmt("BB")) for _ in range(2)] if present else []
    parts=tuple(r.take(r.n("I")) for _ in range(5));r.finish()
    worldstate,actor,hands,skill,places=parts;info,state=terrain(worldstate,owner,world)
    b0=R(actor);ck(b0.take(4)==b"GCA1" and b0.fmt("IQQ")==(1,owner,world),"actor binds life")
    ref=b0.n();rx,ry=b0.fmt("ii");origin=b0.n();ox,oy=b0.fmt("ii");halt=b0.n();charge,step=b0.fmt("ii")
    di,initial,hand=b0.fmt("3B");b0.take(8);ownmap=b0.take(4*625);b0.finish()
    ck((rx+info["X"],ry+info["Y"],di,hand,step,charge)==state[:6] and (step,charge)==(steps,cost) and
       initial==info["birth"][2] and bool(halt)==(steps==128) and bool(origin)==bool(hand),"body pose/hand/clock binding")
    for k in (hands,skill,places):
        checksum(k);ck(len(k)>21 and struct.unpack_from("<QQ",k,5)==(owner,world),"private component is owner-local")
    ck(skill[:5]==b"GS16\x01" and places[:5]==b"PL17\x01","private schema")
    ns=skill[22];base=26+4*ns;sealed=skill[21];actualskill=skill[base];used=skill[base+3];graph=skill[base+4]
    ck(len(skill)==41+4*ns+9*used and 0<ns<=128 and sealed==1 and actualskill==first and first in (1,2),"GS16 first-skill evidence")
    ck(not graph or graph==used>=2,"GS16 causal steps")
    acts=[(skill[26+4*j]&15,skill[26+4*j]>>4) for j in range(ns)]
    p=R(places[21:-8]);count=p.n();w={}
    ck(count<=2 and len(set(s for s in labels if s))==count,"bounded exact name count")
    for j in range(count):
        sym=p.n("I");a,bb,idx,receipt,valid=p.fmt("5B");point=(a-12,bb-12)
        ck(1<=sym<=2 and labels[sym-1] and idx in (0,1) and receipt==j+1 and valid==1 and
           idx not in w and len(pair)==2 and pair[idx]==point,"learned name provenance and location")
        w[idx]=dict(point=point,label=labels[sym-1],code=sym)
    p.finish()
    return dict(owner=owner,world=world,name=name,first=first,paused=paused,active=active,activecode=activecode,
                activefrom=activefrom,activecost=activecost,previous=(prev,pcode,result,oldstart,oldend,oldcost,endcost),
                parts=parts,graph=graph,actions=acts,pair=pair,map=w,state=state,info=info,ownmap=ownmap,ref=ref)

D=((0,-1),(1,0),(0,1),(-1,0))
def transition(meta,state,trace,origin):
    x,y,d,hand,step,charge,inv=state;inv=list(inv);n=meta["n"];dx,dy=D[d];X,Y=x+dx,y+dy
    ck(step==trace["step"] and step<128,"each paid step one global lifetime")
    fx,fy=X-meta["X"],Y-meta["Y"];ck((fx,fy)==(trace["fx"],trace["fy"]),"actual front in owner frame")
    k=Y*n+X if 0<=X<n and 0<=Y<n else -1
    free=k>=0 and not meta["layout"][k][0];code=trace["action"];pi=dr=mv=0;fee=1
    ck(code in (0,1,2,3,4),"no synthetic primitive or reset")
    if code==0 and free:
        mv=1;x=X;y=Y;surface=meta["layout"][k][3]-1
        ck(0<=surface<=2,"terrain tariff index");fee=meta["laws"][3*bool(hand)+surface]
    if code==1:d=(d+3)%4
    if code==2:d=(d+1)%4
    if code==3 and free and not hand and inv[k]:
        pi=hand=inv[k];inv[k]=0;ck(origin is None,"double pickup");origin=k
    if code==4 and free and hand and not inv[k]:
        ck(k!=origin and not meta["layout"][k][1],"illegal native drop")
        dr=inv[k]=hand;hand=0;origin=None
    ck((trace["move"],trace["pick"],trace["drop"],trace["cost"],trace["total"])==
       (mv,pi,dr,fee,charge+fee),"real primitive effect and terrain cost")
    return (x,y,d,hand,step+1,charge+fee,tuple(inv)),origin

def rawframes(cli,life,phase):
    stem=str(life)+"-"+phase;base=cli/(stem+".process.json")
    if not base.is_file():return []
    meta=json.loads(base.read_text());stdin=(cli/(stem+".stdin")).read_bytes();stdout=(cli/(stem+".stdout")).read_bytes()
    ck(meta["life"]==life and meta["process"]==phase and meta["rc"]==0 and meta["pid"]>0 and
       (cli/(stem+".stderr")).read_bytes()==b"" and meta["stdin_sha256"]==sha(stdin) and
       meta["stdout_sha256"]==sha(stdout),"original stdin/stdout/OS process closure "+stem)
    rows=[json.loads(x) for x in (cli/(stem+".frames.jsonl")).read_text().splitlines()]
    ck(len(rows)==meta["cmds"] and [r["cmd"] for r in rows]==stdin.decode("utf8").splitlines(),"ordinary command transcript")
    raw=stdout.decode("utf8").splitlines();offset=0
    for j,r in enumerate(rows):
        end="END "+r["cmd"].split()[0];lines=r["body"]+[end]
        ck(r["life"]==life and r["process"]==phase and r["pid"]==meta["pid"] and r["n"]==j+1 and
           raw[offset:offset+len(lines)]==lines,"frame equals raw stdout");offset+=len(lines)
        status=[p.split(" ",2) for p in r["body"] if p.startswith("STATUS ")]
        ck(len(status)==1 and status[0][1:]==([r["status"],r["code"]] if r["code"] else [r["status"]]),"actual STATUS")
        trace=[]
        for ln in r["body"]:
            if ln.startswith("TRACE "):
                data=[v.split("=") for v in ln.split()[1:]];vals={k:int(v) for k,v in data}
                ck(len(vals)==len(data) and set("step action cost total pick drop move fx fy".split())<=set(vals),"complete raw native receipt")
                trace.append(vals)
        r["trace"]=trace
    ck(not any(x.startswith(("TRACE ","RESULT ","STATUS ","END ")) for x in raw[offset:]),"no hidden trailing work")
    return rows
def complete(frame): return any(x=="RESULT DONE" for x in frame["body"])
def dest_index(meta,point):
    x=meta["X"]+point[0];y=meta["Y"]+point[1]
    ck(0<=x<meta["n"] and 0<=y<meta["n"],"bound place is in world")
    return y*meta["n"]+x
def ident(x):return x["owner"],x["world"],x["name"]
def footprint(x):return x["info"]["n"],x["info"]["layout"],x["info"]["birth"],x["info"]["laws"]
def main():
    raw=Path(sys.argv[1]).resolve();maps=Path(sys.argv[2]);cli=raw/"cli";plan=json.loads((cli/"eligible.json").read_text())
    maps_rows=[tuple(map(int,s.split())) for s in maps.read_text().splitlines()]
    ck([a for a,_,_ in maps_rows]==[1,2,3,4] and sorted(z for _,_,z in maps_rows)==[1,1,2,2],"prospective schedule")
    operator=[r.split("\t") for r in (raw/"operator.reply.tsv").read_text().splitlines()]
    names={int(v[0]):{int(v[1][1]):v[2],int(v[3][1]):v[4]} for v in operator}
    expected={(int(v[0]),z):(v[[1,3][z]],v[[2,4][z]]) for v in operator for z in (0,1)}
    panels=[];ids=set();pids=set();summary=[];negative=Counter();learned=firsts=seconds=false=0;all_rows=0
    stages=("birth","listing","teaching","work1","work2")
    for life,seed,first in maps_rows:
        fr={p:rawframes(cli,life,p) for p in stages}
        ck(fr["birth"] and fr["birth"][0]["cmd"].startswith("new ") and int(fr["birth"][0]["cmd"].split()[-1])==seed,"exact one prospective newborn")
        def rated(tag,p):return next((v for v in fr[p] if v["tag"]==tag),None)
        for p,rec in fr.items():
            if rec:
                pid=rec[0]["pid"];ck(pid not in pids,"fresh actual OS PID per lifecycle opening");pids.add(pid)
        public=rated("public_places","listing")
        if plan[str(life)]["listed"]:
            entries=[x for x in public["body"] if re.match(r"^PLACE P[12] x=-?[0-9]+ y=-?[0-9]+$",x)]
            ck(len(entries)==2,"operator got exactly two lawful place lines")
            panels.append("life="+str(life)+"\n"+"\n".join(entries)+"\n")
        paths={p.name[len(str(life))+1:-4]:p for p in cli.glob(str(life)+"-*.gmg")}
        ims={k:image(p.read_bytes()) for k,p in paths.items()}
        recs=[r for p in stages for r in fr[p]];all_rows+=len(recs)
        for r in recs:
            for line in (z for z in r["body"] if z.startswith("STATE ")):
                stats={k:int(v) for k,v in (v.split("=") for v in line.split()[1:])}
                ck(0<stats["private_bytes"]<=65536 and 0<stats["integration_bytes"]<=2048,"observed native ownership/integration capacity within budgets")
            if r["tag"] not in ("explore","guide_once","perform_work"):
                ck(not r["trace"],"non-action/duplicate/unauthorized command moved")
            if r["tag"] in ("blank_denial","already_guided","unknown_name","name_conflict","inert_name_rejected"):
                ck(r["status"]=="REFUSED",r["tag"]+" explicitly refused");negative[r["tag"]]+=1
            if r["tag"] in ("blank_unauthorized","named_but_no_active_work","before_authorization"):
                negative["without_authority"]+=1
        for r in recs:
            if r["tag"] in ("blank_denial","unknown_name","name_conflict","inert_name_rejected"):
                ck(r["code"]=={"blank_denial":"NO_SKILL","unknown_name":"UNKNOWN_NAME","name_conflict":"NAME_CONFLICT","inert_name_rejected":"INVALID_NAME"}[r["tag"]],"denied for the specific tested cause")
            if r["tag"] in ("blank_unauthorized","named_but_no_active_work","before_authorization"):
                ck(r["code"]=="NO_ACTIVE_WORK","absence of authorization actually observed")
            if r["tag"].startswith("save:"):
                ck((r["tag"][5:] in ims)==(r["status"]=="OK"),"preserve original checkpoint or explicit rejection")
        blank=rated("blank_inspect","birth");st=[l for l in blank["body"] if l.startswith("STATE ")];sk=[l for l in rated("blank_skills","birth")["body"] if l.startswith("SKILL ")]
        ck(len(st)==len(sk)==1,"blank owner directly inspected");st={k:int(v) for k,v in (v.split("=") for v in st[0].split()[1:])};sk={k:int(v) for k,v in (v.split("=") for v in sk[0].split()[1:])}
        ck((st["pid"],st["step"],st["total"],st["hand"],st["remaining"],st["active_object"],st["last_result"])==(blank["pid"],0,0,0,128,0,0) and not any(sk.values()),"direct fresh zero experience/skills/clock/activity")
        ck((st["owner"],st["world"]) not in ids,"independent native birth IDs");ids.add((st["owner"],st["world"]))
        ck(len({u for pair in ids for u in pair})==2*len(ids),"no owner/world identity shared")
        if not ims:
            tt=[t for r in recs for t in r["trace"]];total=0
            for skip,t in enumerate(tt):
                total+=t["cost"];ck(t["step"]==skip and 1<=t["cost"]<=6 and t["total"]==total and skip<128,"unsavable first life has actual unreset native receipts within cap")
            # A failed/held first life is never regenerated or removed from denominator.
            ck(not any(complete(r) for r in recs) and not any(fr[p] for p in stages[1:]),"unsaved failed life stops, no false success")
            summary.append(dict(life=life,learned=0,first=0,serial=0,receipts=sum(len(r["trace"]) for r in recs),reason="GUIDED_SAVE_UNAVAILABLE"));continue
        g=ims["guided"];meta=g["info"];state=meta["birth"];origin=None;first_skill=g["parts"][3]
        ck((st["owner"],st["world"])==ident(g)[:2],"native birth identity equals persisted life")
        ck(g["first"]==plan[str(life)]["guide_token"] or not g["graph"],"guide token was actual pickup and drop")
        history=[];before={};after={};checked=[]
        for p in stages:
            for r in fr[p]:
                before[p,r["tag"]]=state
                for tr in r["trace"]:
                    state,origin=transition(meta,state,tr,origin);history.append((tr["action"],tr["cost"]))
                after[p,r["tag"]]=state
                for line in (z for z in r["body"] if z.startswith("STATE ")):
                    pub={k:int(v) for k,v in (v.split("=") for v in line.split()[1:])}
                    ck((pub["pid"],pub["owner"],pub["world"],pub["x"]+meta["X"],pub["y"]+meta["Y"],pub["dir"],pub["hand"],pub["step"],pub["total"],pub["remaining"])==(r["pid"],g["owner"],g["world"],*state[:6],128-state[4]),"direct CLI state matches OS PID and physical replay")
                if r["tag"].startswith("save:") and r["status"]=="OK":
                    key=r["tag"][5:];v=ims[key];checked.append(key)
                    ck(ident(v)==ident(g) and footprint(v)==footprint(g) and v["state"]==state,"real saved world equals replayed continuity, "+key)
                    ck(v["parts"][2:4]==g["parts"][2:4],"same learned hand and skill bytes, no retraining")
        ck(set(checked)==set(ims) and history[:len(g["actions"])]==g["actions"] and len(g["actions"])==g["state"][4],"GS16 exact original own prefix receipts")
        ck(bool(rated("explore","birth")["trace"]),"successful guide followed genuine paid exploration")
        ck(not g["map"] and not ims["listing"]["map"],"before teaching private memory actually blank")
        if "taught" in ims:
            teach=ims["taught"];ck(teach["graph"]>0 and len(teach["map"])==2 and
                 all(teach["map"][z-1]["label"]==val for z,val in names[life].items()),"genuine retained skill plus independent exact labels")
            for rank,tag in enumerate(("teach_first","teach_second")):
                site,label=expected[life,rank];rr=rated(tag,"teaching")
                ck(rr["cmd"]=="teach "+site+" "+label and rr["status"]=="OK","operator selected actual commands and order")
            ck(ims["one_name"]["map"]==ims["after_conflict"]["map"] and
               paths["one_name"].read_bytes()==paths["after_conflict"].read_bytes(),"conflict preserves entire saved world and name")
            ck(paths["pre_label_control"].read_bytes()==paths["post_label_control"].read_bytes(),"inert Chinese label never effected state")
            for idx,nm in teach["map"].items():
                point=nm["point"];z=dest_index(meta,point);old=teach["state"];grid=meta["layout"][z];ox,oy=point
                j=4*((oy+12)*25+ox+12);ck(not grid[0] and not grid[1] and old[-1][z]==0 and teach["ownmap"][j:j+3]==b"\x01\x00\x00","teaching points truly empty + owner-observed")
            learned+=1
        done=[];item=3-g["first"];last_work_state=None
        for j,target in enumerate((first,3-first),1):
            phase="work"+str(j)
            if not fr[phase]:break
            scut=ims["start"+str(j)];pcut=ims["passive"+str(j)]
            prevcut=ims["taught"] if j==1 else ims.get("repeat1",ims["end1"])
            ck(scut["parts"]==prevcut["parts"] and scut["map"]==prevcut["map"] and
               scut["previous"]==prevcut["previous"] and scut["active"]==prevcut["active"],"first bytes of fresh process are prior actual current world/body/knowledge/work")
            if j==2:
                ck(last_work_state==scut["state"] and done==[True],"second physically starts from actual first endpoint")
                ck(paths["end1"].read_bytes()==paths["repeat1"].read_bytes()==paths["start2"].read_bytes(),"second starts byte-for-byte from the real first-work image, last achievement retained")
            ck(paths["start"+str(j)].read_bytes()==paths["passive"+str(j)].read_bytes(),"all passive queries and unassigned run are free/immutable")
            negative["passive"]+=1
            start=before[phase,"authorize_work"];end=after[phase,"perform_work"];point=scut["map"][target-1]["point"];z=dest_index(meta,point)
            ctl=rated("authorize_work",phase);rr=rated("perform_work",phase)
            ck(ctl["cmd"]=="deliver "+str(item)+" "+names[life][target],"only allowed object + operator exact name")
            traces=ctl["trace"]+rr["trace"];other=3-item
            delivered=bool(start[-1][z]!=item and end[-1][z]==item and end[3]==0 and end[4]>start[4] and end[5]>start[5] and
                any(t["pick"]==item for t in traces) and any(t["drop"]==item and (t["fx"],t["fy"])==point for t in traces)
                and all(not t["pick"]==other and not t["drop"]==other for t in traces))
            claimed=complete(ctl) or complete(rr);false+=int(claimed and not delivered)
            done.append(claimed and delivered)
            if done[-1]:
                v=ims["end"+str(j)];pv=v["previous"]
                ck(v["state"]==end and pv[:3]==(item,v["map"][target-1]["code"],1) and
                   pv[3:]==(start[4],end[4],start[5],end[5]),"actual success also carries exact prior/current degree and cost")
                ck("repeat"+str(j) in ims and ims["repeat"+str(j)]["parts"]==v["parts"] and complete(rated("repeat_no_fee",phase)) and not rated("repeat_no_fee",phase)["trace"],"already-satisfied duplicate made no paid movement")
                ck(paths["end"+str(j)].read_bytes()==paths["repeat"+str(j)].read_bytes(),"already satisfied repeat left entire latest real achievement and current file unchanged")
                negative["already_done"]+=1
            last_work_state=end
        first_ok=bool(done and done[0]);second_ok=(done==[True,True]);firsts+=first_ok;seconds+=second_ok
        summary.append(dict(life=life,learned=int("taught" in ims),first=int(first_ok),serial=int(second_ok),first_guided_object=g["first"],named_item=item,receipt_count=len(history),last_native_step=state[4],total_cost=state[5],held=state[3],retained_skill_sha256=sha(first_skill)))
    ck("".join(panels)==(raw/"operator.public.txt").read_text(),"operator public prompt contained only actual place coordinates, no seed/answer")
    invalid=[]
    for phase in ("foreign","truncated"):
        matches=[]
        for i,_,_ in maps_rows:matches+=rawframes(cli,i,phase)
        if matches:
            i=matches[0]["life"];pid=matches[0]["pid"];ck(pid not in pids,"negative separate process");pids.add(pid)
            rr=next(v for v in matches if v["tag"]=="invalid_open")
            ck(rr["status"]=="REFUSED" and not any(r["trace"] for r in matches),"wrong identity or truncated image not usable")
            ck(next(v for v in matches if v["tag"]=="label_not_path")["status"]=="REFUSED","Chinese name data not used as pathname")
            idir=raw/("reject-"+phase);binding=(idir/"identity.gid").read_bytes();b=(idir/"individual.gmg").read_bytes()
            ck(binding==(raw/"formal-homes"/str(i)/"identity.gid").read_bytes() and {x.name for x in idir.iterdir()}=={"identity.gid","individual.gmg"},"negative control only reads submitted originals")
            if phase=="foreign":
                other=image(b);ck((other["owner"],other["world"])!=struct.unpack_from("<QQ",binding,7) and any(
                    f.is_file() and f.read_bytes()==b for f in (raw/"formal-homes").glob("*/individual.gmg")),"actual different owner's intact file")
            else:ck(b==(raw/"formal-homes"/str(i)/"individual.gmg").read_bytes()[:-1],"one-byte truncated actual image")
            invalid.append(phase)
    negs=set("blank_denial already_guided unknown_name name_conflict inert_name_rejected without_authority passive already_done".split())
    controls=negs<=set(negative) and len(invalid)==2
    ok=learned>=3 and firsts>=3 and seconds>=2 and false==0 and controls and len(summary)==4
    print(json.dumps(dict(qualified=ok,first_learning_and_names=learned,first_true=firsts,serial_true=seconds,false_certifications=false,
                          frames=all_rows,distinct_PIDs=len(pids),assertions=T,controls=dict(negative),corrupt_and_foreign=invalid,
                          lives=summary,scope="4 individual finite serial guided lives; actual worlds, no human FM-R2"),ensure_ascii=False,indent=2))
    return 0 if ok else 1
if __name__=="__main__":sys.exit(main())


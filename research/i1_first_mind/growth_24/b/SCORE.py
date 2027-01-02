#!/usr/bin/env python3
"""GNLE22 B frozen raw-only gates. No simulation, no fitting external lives."""
import collections as co
from fractions import Fraction as F
import importlib.util,json,random,struct,sys
from pathlib import Path
sp=importlib.util.spec_from_file_location("a2_raw_math",Path(__file__).resolve().parent.parent/"a2"/"SCORE.py")
a2=importlib.util.module_from_spec(sp);sp.loader.exec_module(a2) # immutable pure raw-only geometry, no entry point
ck=a2.ck;one=a2.one;fnv=a2.fnv
def load(p):return [json.loads(x) for x in p.read_text().splitlines()]
def tab(p):return [x.split("\t") for x in p.read_text().splitlines()]
def key(rs,*fields):
    d={}
    for r in rs:
        k=tuple(r[f] for f in fields);ck(k not in d,"duplicate "+str(k));d[k]=r
    return d
def grouped(rs,*fields):
    d=co.defaultdict(list)
    for r in rs:d[tuple(r[f] for f in fields)].append(r)
    return d
def cs(b):ck(len(b)>=8 and fnv(b[:-8])==int.from_bytes(b[-8:],"little"),"component checksum")
def blobs(b,o,n):
    q=[]
    for _ in range(n):z=struct.unpack_from("<I",b,o)[0];o+=4;ck(z>0 and o+z<=len(b)-8,"nested envelope");q.append(b[o:o+z]);o+=z
    return q,o
def model(raw):
    b=bytes.fromhex(raw) if isinstance(raw,str) else raw
    ck(len(b)==19 and b[0]==1,"immutable predictor schema");p=struct.unpack_from("<9H",b,1)
    ck(all(p[k]==p[k+3]+p[k+6] for k in range(3)) and all(0<=p[j+1]<=p[j+2]<=25*p[j] and p[j]<=128 and p[j+2]>=p[j] for j in (0,3,6)),"owner predictor bucket accounting")
    return p
def mh(p):return (bytes([1])+struct.pack("<9H",*p)).hex()
def prediction(p,L,U,klasse=None):
    k=0 if klasse is None else 3+3*klasse
    if p[k]<2:k=0
    return F(L*(p[k+2]+2)+(U-L)*(p[k+1]+1),p[k+2]+2)
def update(p,L,U,N,c):
    ck(L<=N<=U,"actual forecast bound violation")
    if L==U:return p
    p=list(p)
    for j in (0,3+3*c):p[j]+=1;p[j+1]+=N-L;p[j+2]+=U-L
    return tuple(p)
def frac(a):
    ck(a[1]>0,"undefined reported prediction");return F(*a)
def snapshot(s):
    k=s["known"];ck(len(k)==625 and set(k)<=set("01234"),"own map shape")
    ck(len(s["view"])==25 and 0<=s["dir"]<=3 and 0<=s["hand"]<=2 and 0<=s["step"]<=128 and s["remaining"]==128-s["step"] and 0<=s["r"]<=128 and 0<=s["s"]<=64 and s["d"]>=0 and s["r"]+s["s"]+s["d"]==192,"public native resource/clock")
    vis={};f=a2.D[s["dir"]];rt=a2.D[(s["dir"]+1)%4]
    for i,(wall,station,obj,surface) in enumerate(s["view"]):
        ck(wall in (-1,0,1) and 0<=station<=2 and 0<=obj<=2 and (wall==0 and 0<=surface<=2 or wall!=0 and not station and not obj and surface==-1),"public cell")
        if wall<0:continue
        x=s["x"]+(i//5-2)*f[0]+(i%5-2)*rt[0];y=s["y"]+(i//5-2)*f[1]+(i%5-2)*rt[1];j=a2.idx(x,y)
        ck(j>=0 and j not in vis,"coordinate binding");v="1" if wall else str(2+surface)
        ck(k[j]==v and not a2.ray(k,s["x"],s["y"],x,y)[0],"public known terrain or LOS")
        vis[j]=v
    ck(s["visible"]==[list(a2.xy(j)) for j in sorted(vis)] and s["known_n"]==sum(c!="0" for c in k) and s["walls_n"]==k.count("1") and s["floors_n"]==sum(c>="2" for c in k),"own world-coordinate tally")
    return vis
def summary_state(a,s):
    ck(all(a[k]==s[k] for k in ("r","s","d","step","remaining","hand","terminal")) and a["local"]==[s["x"],s["y"]],"raw cut state mismatch")
def check_receipts(rr,fees,scope,prefix=False):
    ck(rr and rr[0]["type"]=="init" and rr[0]["seq"]==0,"actual starting state")
    prev=rr[0]["post"] if prefix else rr[0]["state"];snapshot(prev);start=prev
    count=co.Counter()
    if prefix:a2.geometry(prev,rr[0]["geometry"],fees)
    for j,r in enumerate(rr[1:],1):
        ck(r["type"]=="receipt" and r["seq"]==j and r["pre"]==prev and r["context"] in scope,"actual receipt chain")
        if prefix:ck(r["pre_seq"]==j-1,"prospective pre binding")
        a,b=r["pre"],r["post"];va=snapshot(a);vb=snapshot(b)
        novel={k:v for k,v in vb.items() if a["known"][k]=="0"}
        ck(all(b["known"][k]==(a["known"][k] if a["known"][k]!="0" else vb.get(k,"0")) for k in range(625)) and r["new"]==[[*a2.xy(k),int(v)] for k,v in sorted(novel.items())] and r["new_n"]==len(novel),"actual first-new union")
        N=r["new_n"];x=r["action"];c=r["context"];ok=r["accepted"];fee=r["fee"];q=r["q"]
        ck((c=="SCOUT" and x<=2 or c=="GUIDE" and x<=4 or c=="MAINTENANCE" and x in (0,1,2,6) or c=="SURVEY" and x<=2 or c=="NAMED" and x<=4) and x>=0 and not a["terminal"],"out-of-scope operation")
        if ok:
            ck(r["code"]=="PAID" and b["step"]==a["step"]+1 and 1<=fee<=6 and b["r"]==a["r"]-fee+q and b["s"]==a["s"]-q and b["d"]==a["d"]+fee,"paid debit")
            if x==6:ck(c=="MAINTENANCE" and fee==1 and q==min(32,a["s"],129-a["r"])>1 and not a["hand"] and (a["x"],a["y"])==(0,0),"not authorized actual draw")
            else:ck(q==0,"unearned supply")
            front=a["view"][17];moved=x==0 and front[0]==0;dx,dy=a2.D[a["dir"]]
            ck(r["moved"]==moved and b["dir"]==(a["dir"]+(1 if x==2 else -1 if x==1 else 0))%4 and (b["x"],b["y"])==(a["x"]+dx*moved,a["y"]+dy*moved),"pose/effect")
            pick=front[2] if x==3 and front[0]==0 and not a["hand"] else 0;drop=a["hand"] if x==4 and front[0]==0 and not front[2] and a["hand"] else 0
            ck(r["pick"]==pick and r["drop"]==drop and b["hand"]==(pick if pick else 0 if drop else a["hand"]),"actual hand effects")
            if moved:
                ck(front[3]==b["view"][12][3],"entry surface")
                if not a["hand"]:
                    k=front[3];ck(k not in fees or fees[k]==fee,"actual unladen law contradiction");fees[k]=fee
            else:ck(fee==1 and N==0 and va==vb,"stationary gain/non-entry fee")
            count["paid"]+=1;count["fee"]+=fee;count[c+"_paid"]+=1;count[c+"_fee"]+=fee;count[c+"_gain"]+=N
        else:
            ck(a==b and r["code"]!="PAID" and not fee and not q and not r["moved"] and not r["pick"] and not r["drop"] and not N and j==len(rr)-1,"paid retry or mutation after denial")
            count[r["code"]]+=1
        if prefix:a2.geometry(b,r["geometry"],fees)
        count["attempts"]+=1;prev=b
    return start,prev,count,fees
def wire(root,row):
    i,a,s=row["id"],row["arm"],row["stage"];b=(root/f"cut{s}-{i}-{a+1}.bin").read_bytes();cs(b)
    x=struct.unpack_from("<6Q",b,8);ck(b[:8]==b"GN22BJT1" and x[:4]==(i,250000+i,s,a+1) and x[5]==19 and sum(x[4:])+64==len(b)==row["bytes"]<=16384 and fnv(b)==row["pin"],"joint state wire")
    y=b[56:56+x[4]];p=b[56+x[4]:-8];cs(y);ck(p.hex()==row["learner"] and y[:5]==b"GSV1\x01","survey wrapper/learner")
    used=bool(y[5]);arm=y[6];vals=struct.unpack_from("<8i",y,7);o=39
    first=None
    if y[o]:first=list(struct.unpack_from("<2i",y,o+1));o+=9
    else:o+=1
    length=y[o];o+=1;reason=y[o:o+length].decode();o+=length
    (inner,),end=blobs(y,o,1);cs(inner);ck(end+8==len(y) and inner[:5]==b"GLP1\x01" and struct.unpack_from("<2Q",inner,5)==(i,250000+i),"old unchanged product inner")
    # Accepted original GLP1 includes decision metadata at bytes49..84.
    o=85;labels=[]
    for _ in range(3):n=inner[o];o+=1;labels.append(inner[o:o+n].decode());o+=n
    (paid,g),end=blobs(inner,o,2);ck(end+8==len(inner) and paid[:4]==b"GPB1" and g[:4]==b"GGD1","actual paid/guide codec")
    q=54+4*g[53]+13;q+=1+4*g[q];(h,sk,pl),end=blobs(g,q,3);ck(end+8==len(g),"old nested guide")
    for t in (paid,g,h,sk,pl):cs(t)
    st=row["state"]
    ck(tuple(g[21:24])==(st["step"],st["d"],st["r"]) and tuple(fnv(q) for q in (paid,h,sk,pl))==tuple(st[f] for f in ("body_pin","hand_pin","skill_pin","place_pin")) and used==st["survey_used"],"actual public state fingerprints")
    if s<3:ck(not used and arm==255 and all(v==0 for v in vals) and not reason and first is None,"premature survey lease")
    else:ck(used and arm==a,"wrong branch survey lease")
    return dict(model=p,hand=h,skill=sk,place=pl,guide=g,paid=paid,pair=g[54:54+4*g[53]],labels=labels,first=first,lease=vals,reason=reason)
def pct(v,q):
    x=(len(v)-1)*q;a=int(x);z=x-a;return v[a]*(1-z)+v[min(a+1,len(v)-1)]*z
def main(root):
    ids=set(range(1,25));maps={int(a):(int(b),int(c)) for a,b,c in tab(root/"public.tsv")}
    ck(set(maps)==ids and len({v[0] for v in maps.values()})==24 and all(v[0]>0 and v[1]==1+(i+1)%2 for i,v in maps.items()),"fixed 24 prospective seeds")
    metadata={p:load(root/f"p{p}.jsonl") for p in (1,2,3)};pid={};meta=co.defaultdict(list)
    for p,rows in metadata.items():
        pid[p]=one(list({x["pid"] for x in rows}),"actual phase PID")
        for n,x in enumerate(rows,1):ck(x["seq"]==n and x["phase"]==p,"phase chronology");meta[p,x["type"]].append(x)
        end=one(meta[p,"aggregate"],"actual phase aggregate")
        ck(list(map(int,(root/f"p{p}.done").read_text().split("\t")))==[pid[p],end["accepted"],end["attempts"],end["charge"]] and end["private_max"]<=65536,"native phase totals/budgets")
        ck(sorted((x["old_phase"],x["old_pid"],x["reaped"]) for x in meta[p,"predecessor"])==[(q,pid[q],True) for q in range(1,p)],"reaped predecessor")
    ck(len(set(pid.values()))==3,"three actual distinct native processes")
    birth=key(meta[1,"birth"],"id");explore=key(meta[1,"explore_end"],"id");guide=key(meta[1,"guide_end"],"id")
    ck(set(birth)==set(explore)==set(guide)=={(i,) for i in ids},"all owners")
    pp=grouped(load(root/"prefix.jsonl"),"owner");pred=grouped(load(root/"predictions.jsonl"),"owner")
    ck(set(pp)==set(pred)==set(birth),"all actual prefix evidence")
    saves=key(sum((meta[p,"save"] for p in (1,2,3)),[]),"stage","id","arm");images={k:wire(root,r) for k,r in saves.items()}
    for p in (2,3):
        for r in meta[p,"reopen"]:
            s=saves[r["stage"],r["id"],r["arm"]];ck(r["pin"]==s["pin"] and r["bytes"]==s["bytes"] and r["learner"]==s["learner"] and all(s["state"][k]==r["state"][k] for k in s["state"] if k!="paused") and r["state"]["paused"],"fresh exact common cut")
    temporal={};prefix_fees={};prefix_end={};stats=[co.Counter() for _ in range(4)]
    for i in sorted(ids):
        rs=pp[i,];ck(all(r["owner"]==i and r["world"]==250000+i for r in rs),"native owner prefix")
        ck(birth[i,]["seed"]==maps[i][0] and birth[i,]["first_object"]==maps[i][1],"prospective first task")
        start,end,c,fees=check_receipts(rs,{},{"SCOUT","GUIDE"},True);summary_state(birth[i,]["state"],start);summary_state(guide[i,]["state"],end)
        ck((start["step"],start["r"],start["s"],start["d"],start["hand"],start["x"],start["y"])==(0,128,64,0,0,0,0) and start["known_n"]==len(start["visible"]),"actual blank")
        stats[1].update(c);prefix_fees[i]=fees;prefix_end[i]=end
        sr=[r for r in rs[1:] if r["context"]=="SCOUT"];summary_state(explore[i,]["state"],sr[-1]["post"] if sr else start)
        if guide[i,]["qualified"]:
            first=maps[i][1];ck(guide[i,]["result"]=="GUIDED" and len([r for r in rs if r.get("pick")==first])==1 and len([r for r in rs if r.get("drop")==first])==1 and not end["hand"],"actual prior guide completion")
        # Exact prospective forecasts are linked by serial before receipt,
        # and each accepted own ambiguous sample updates only its own bucket.
        rows=pred[i,];live=(0,)*9;frozen=None;pending=None;actual=0;phase="SCOUT";errors=[];point_n=0;all_move=0;unknown=0;lo_err=F();hi_err=F()
        for n,r in enumerate(rows,1):
            ck(r["serial"]==n and (r["owner"],r["world"])==(i,250000+i) and r["phase"]==phase,"private predictor event chronology")
            t=r["type"]
            if t=="commit":
                ck(pending is None and r["receipt_seq"]==actual and r["next_receipt_seq"]==actual+1 and actual<len(rs),"prospective commit clock")
                s=rs[actual]["post"];g=rs[actual]["geometry"]["forward"]
                ck(r["geometry"]==g and all(r[k]==s[k] for k in ("step","x","y","dir","hand")) and r["class"]==int(g[4]>0) and model(r["live"])==live and model(r["frozen"])==(live if phase=="SCOUT" else frozen),"pre-action private geometry/state leak")
                if g[0]:
                    L,U=g[1:3];p=live if phase=="SCOUT" else frozen
                    ck(frac(r["b2"])==F(L+U,2) and frac(r["b3"])==prediction(p,L,U) and frac(r["b4"])==prediction(p,L,U,r["class"]) and frac(r["online3"])==prediction(live,L,U) and frac(r["online4"])==prediction(live,L,U,r["class"]),"forecast arithmetic")
                else:ck(all(r[k]==[0,0] for k in ("b2","b3","b4","online3","online4")),"invalid bound predicted")
                pending=r
            elif t=="outcome":
                ck(pending is not None and r["commit"]==pending["serial"] and r["receipt_seq"]==actual+1<len(rs) and rs[actual+1]["context"]==phase,"actual commit/outcome pairing")
                a=rs[actual+1];g=pending["geometry"];N=a["new_n"];moving=a["accepted"] and a["moved"] and a["action"]==0
                ck(r["gain"]==N and all(r[k]==a[k] for k in ("action","accepted","moved")) and r["pre_step"]==a["pre"]["step"] and r["step"]==a["post"]["step"] and model(r["before"])==live and r["ambiguous_sample"]==int(moving and g[0] and g[2]>g[1]),"actual outcome/private history")
                if moving:
                    if phase=="GUIDE":
                        all_move+=1
                        if not g[0]:unknown+=1
                        elif g[2]==g[1]:point_n+=1;ck(N==g[1],"point bound violation")
                        else:
                            errors.append(tuple(abs(frac(pending[x])-N) for x in ("b2","b3","b4")));lo_err+=abs(N-g[1]);hi_err+=abs(N-g[2])
                    ck(g[0],"actual unknown successful Forward cannot silently train");live=update(live,g[1],g[2],N,pending["class"])
                ck(model(r["after"])==live,"new private memory not own actual receipt")
                actual+=1;pending=None
            elif t in ("freeze_exploration","freeze_guide"):
                ck(pending is not None and r["supersedes_unconsumed_commit"]==pending["serial"] and r["receipt_seq"]==actual and model(r["predictor"])==live,"explicit temporal cut freeze")
                pending=None
                if t=="freeze_exploration":ck(phase=="SCOUT","wrong scout freeze");frozen=live;phase="GUIDE"
                else:ck(phase=="GUIDE" and actual==len(rs)-1,"wrong guide freeze");phase="SEALED"
            else:raise ValueError("unknown forecast evidence event")
        ck(phase=="SEALED" and pending is None and actual==len(rs)-1 and model(guide[i,]["learner"])==live and (root/f"learner-{i}.bin").read_bytes().hex()==mh(live),"full old own learner frozen")
        if (1,i,-1) in images:ck(images[1,i,-1]["model"].hex()==mh(live),"prefix save learned state")
        temporal[i]={"n":len(errors),"errs":tuple(sum((x[k] for x in errors),F()) for k in range(3)),"all_moves":all_move,"point":point_n,"unknown":unknown,"lower_error":lo_err,"upper_error":hi_err,"scout_samples":frozen[0],"full_samples":live[0]}
    # B uses only temporally unseen actual guide successful ambiguous Forward.
    qualified_err=[i for i in sorted(ids) if temporal[i]["n"]];n=sum(temporal[i]["n"] for i in qualified_err)
    errs=[sum((temporal[i]["errs"][k] for i in qualified_err),F()) for k in range(3)]
    improving=sum(temporal[i]["errs"][1]<temporal[i]["errs"][0] for i in qualified_err)
    ratio=1-errs[1]/errs[0] if errs[0] else None;boot=[];invalid=0
    if qualified_err and errs[0]:
        rng=random.Random(2207);v=[tuple(float(x) for x in temporal[i]["errs"][:2]) for i in qualified_err]
        for _ in range(10000):
            chosen=[v[rng.randrange(len(v))] for j in v];a=sum(p[0] for p in chosen);b=sum(p[1] for p in chosen)
            if a<=0:invalid+=1
            else:boot.append(1-b/a)
    boot.sort();lower=pct(boot,.025) if len(boot)==10000 and not invalid else None;upper=pct(boot,.975) if lower is not None else None
    B=len(qualified_err)>=12 and n>=60 and ratio is not None and ratio>=F(1,10) and improving*5>=len(qualified_err)*3 and lower is not None and lower>0
    packet=tab(root/"TEACHER_PACKET.tsv");names=tab(root/"NAMES.tsv");ck([r[:2] for r in packet]==[r[:2] for r in names] and len(names)<=48 and len({r[2] for r in names})==len(names),"actual independent teacher batch")
    declarations={(int(i),int(j)):name for i,j,name in names};points={(int(i),int(j)):[int(x),int(y)] for i,j,x,y in packet}
    authorized={i for i,_ in points};ck(authorized=={i for i in ids if guide[i,]["qualified"]} and set(points)=={(i,j) for i in authorized for j in (1,2)},"actual legal teacher population")
    realteach=key(meta[2,"teach"],"id","slot");ck(set(realteach)==set(points),"exact declaration count")
    maint=grouped(load(root/"maintenance.jsonl"),"id","arm");cuts=key(meta[2,"natural_cut"],"id");roster={int(i):int(v) for i,v in tab(root/"ROSTER.tsv")}
    ck(set(roster)==ids and set(cuts)=={(i,) for i in authorized} and set(maint)=={(i,-1) for i in authorized},"natural cut roster")
    ready={i for i in ids if roster[i]};later={int(i):(int(t),name) for i,t,name in tab(root/"LATER.tsv")};ck(set(later)==ready,"future task fixed eligible roster")
    cut_fees={};cut_state={}
    for i in sorted(authorized):
        pair0=images[1,i,-1]["pair"];ck(len(pair0)==4 and [[pair0[k]-12,pair0[k+1]-12] for k in (0,2)]==[points[i,1],points[i,2]],"teacher actual prior own sites")
        a,b,c,fee=check_receipts(maint[i,-1],prefix_fees[i].copy(),{"MAINTENANCE"})
        ck(a==prefix_end[i],"actual name/maintenance same physical cut");stats[2].update(c);cut_fees[i]=fee;cut_state[i]=b
        z=images[1,i,-1];w=images[2,i,-1]
        ck(z["hand"]==w["hand"] and z["skill"]==w["skill"] and z["model"]==w["model"] and w["labels"][1:]==[declarations[i,1],declarations[i,2]],"names altered prior learning or wrong declaration")
        for j in (1,2):ck(realteach[i,j]["point"]==points[i,j] and realteach[i,j]["label"]==declarations[i,j],"actual taught name changed")
        summary_state(cuts[i,]["state"],b);ck(cuts[i,]["eligible"]==bool(roster[i]),"actual natural ready")
        if i in ready:ck(later[i]==(3-maps[i][1],declarations[i,1]) and cuts[i,]["state"]["stage"]=="NAMED_READY" and not cuts[i,]["state"]["job_issued"],"fixed other named task known only evaluator")
    # Gate A underqualified path performs only actual read-only fresh restore.
    reopen=meta[3,"reopen"];skip=bool(meta[3,"survey_skipped"]);A=len(ready)>=12
    ck(skip==(not A),"unexpected continuation after underqualified natural sample")
    if skip:
        ck({r["id"] for r in reopen}==ready and len(reopen)==len(ready) and not meta[3,"survey_end"] and not meta[3,"task_reveal"],"underqualified produced physical branch")
    else:
        ck(co.Counter(r["id"] for r in reopen)=={i:6 for i in ready},"all genuine fresh independent continuations")
    branch=grouped(load(root/"branches.jsonl"),"id","arm");decisions=grouped(load(root/"survey-decisions.jsonl"),"id","arm")
    ends=key(meta[3,"survey_end"],"id","arm");named=key(meta[3,"named_end"],"id","arm");reveals=key(meta[3,"task_reveal"],"id","arm")
    expect={(i,a) for i in ready for a in range(6)} if A else set()
    ck(set(branch)==set(decisions)==set(ends)==set(named)==expect,"all six actual branch records")
    arms=[co.Counter() for _ in range(6)];per={};coexist=[];diff=[];activity_diff=[];gain_diff=[]
    def choose(st,g,p,a,left):
        if a==0 or left==0:return None,None
        candidates=[c for c in g["candidates"] if c[8] and c[9] and c[10] and c[12]>0 and c[4]<=left]
        if not candidates:return None,None
        def value(c):
            L,U=c[11],c[12]
            if a==1:return F(U)
            if a==2:return F(L)
            if a==3:return F(L+U,2)
            return prediction(p,L,U,None if a==4 else int(c[14]>0))
        winner= min(candidates,key=lambda c:c[4]) if a==1 else max(candidates,key=lambda c:value(c)/c[6])
        return winner,value(winner)
    def action_toward(st,goal):
        k=st["known"];i=a2.idx(st["x"],st["y"]);j=a2.idx(*goal);head=st["dir"];q=co.deque([i]);seen={i:None}
        while q and j not in seen:
            v=q.popleft()
            for h in range(4):
                t=a2.near(v,h)
                if t<0 or k[t]<"2" or t in seen:continue
                seen[t]=h if v==i else seen[v];q.append(t)
        ck(j in seen and seen[j] is not None,"survey chosen known route illegal")
        h=seen[j];return 0 if head==h else 1 if (h-head)%4==3 else 2
    for i,a in sorted(expect):
        rr=branch[i,a];dd=decisions[i,a];z=ends[i,a];w=named[i,a]
        st,fin,c,_=check_receipts(rr,cut_fees[i].copy(),{"SURVEY","NAMED"});stats[3].update(c)
        ck(st==cut_state[i],"physical branch not restored original cut")
        # Prospectively committed one-shot choices, exact owner-only geometry
        # and policy ranking, every selected motor linked to one actual receipt.
        p=model(images[2,i,-1]["model"]);fees=cut_fees[i].copy();ss=st;actuals=[r for r in rr[1:] if r["context"]=="SURVEY"];off=0;first=None;paid=0
        for j,d in enumerate(dd,1):
            ck(d["seq"]==j and d["already"]==paid and d["state"]==ss and model(d["learner"])==p,"survey pre-state or learner changed")
            a2.geometry(ss,d["geometry"],fees)
            pick,val=choose(ss,d["geometry"],p,a,6-paid)
            ck(bool(pick)==d["selected"],"survey selection presence differs from frozen policy")
            possible=[q for q in d["geometry"]["candidates"] if q[8] and q[9] and q[10] and q[12]>0 and q[4]<=6-paid] if a and paid<6 else []
            if not pick:
                ck(d["action"]==-1 and off==len(actuals) and j==len(dd),"zero/terminal choice executed")
                break
            ck(d["candidates"]==len(possible) and d["point"]==pick[:2] and tuple(d[k] for k in ("hops","turns","steps","cost_lo","cost_hi","lower","upper"))==tuple(pick[t] for t in (2,3,4,5,6,11,12)) and frac(d["forecast"])==val and d["action"]==action_toward(ss,pick[:2]),"actual survey disobeyed fixed known-only rank")
            if first is None:first=d["point"]
            ck(off<len(actuals),"selected operation lacks real paid receipt")
            r=actuals[off];off+=1
            ck(r["action"]==d["action"] and r["pre"]==ss and not r["q"] and not r["pick"] and not r["drop"],"unadmitted survey receipt")
            if r["accepted"]:
                paid+=1
                if r["moved"] and not r["pre"]["hand"]:fees[r["pre"]["view"][17][3]]=r["fee"]
            ss=r["post"]
        ck(off==len(actuals) and paid<=6 and z["first"]==first and z["paid"]==paid and z["cost"]==ss["d"]-st["d"] and z["gain"]==ss["known_n"]-st["known_n"] and z["gain"]==sum(x["new_n"] for x in actuals) and z["state"]["survey_used"] and not z["state"]["job_issued"] and not z["future_task_visible"],"one actual survey outcome")
        summary_state(z["state"],ss);summary_state(w["state"],fin)
        before=images[2,i,-1];after=images[3,i,a];last=images[4,i,a]
        for t in (after,last):ck(all(t[k]==before[k] for k in ("model","hand","skill","place","pair","labels")),"prior immutable skill/place/learner changed")
        ck(after["guide"][:21]==before["guide"][:21] and after["guide"][32:-8]==before["guide"][32:-8],"survey changed frozen historical guide metadata")
        ck(after["first"]==first and after["lease"]==tuple(st[k] if j%2==0 else ss[k] for j,k in enumerate(("step","step","d","d","r","r","known_n","known_n"))) and after["reason"]==z["reason"],"persisted survey outcome differs")
        later_work=[r for r in rr[1:] if r["context"]=="NAMED"];task=reveals.get((i,a));success=bool(w["actual_complete"])
        if task:
            ck(task["seq"]>z["seq"] and w["seq"]>task["seq"] and (task["object"],task["label"])==later[i],"actual sealed task revealed prematurely or changed")
            for r in later_work:ck(r["context"]=="NAMED","not actual named work")
        else:ck(not later_work and not success and not w["state"]["job_issued"],"unavailable survey granted future task")
        if success:
            ck(task is not None and not fin["hand"] and w["state"]["job_issued"],"false later completion")
            target=task["object"];pk=[r for r in later_work if r["accepted"] and r["pick"]==target];dp=[r for r in later_work if r["accepted"] and r["drop"]==target]
            ck(len(pk)==len(dp)==1,"not actual named hand chain");d=dp[0];x,y=d["post"]["x"],d["post"]["y"];dx,dy=a2.D[d["post"]["dir"]]
            ck([x+dx,y+dy]==points[i,1] and d["post"]["view"][17][2]==target and not d["post"]["hand"],"false named site completion")
            ck(w["state"]["seen"][target-1] and w["state"]["objects"][target-1]==points[i,1],"actual owner remembers target at named site")
        privatebase=f"private-4-{i}-{a+1}"
        for k,v in (("hand","hand"),("skill","skill"),("place","place")):ck((root/(privatebase+"-"+k+".bin")).read_bytes()==last[v],"original private component artifact")
        x={"gain":z["gain"],"cost":z["cost"],"steps":z["paid"],"complete":success,"first":first,"reason":z["reason"],"named_result":w["result"]}
        ar=arms[a];ar.update(gain=x["gain"],cost=x["cost"],steps=x["steps"],complete=int(success),zero_cost=int(x["cost"]==0),zero_gain=int(x["gain"]==0),no_named_grant=int(not w["state"]["job_issued"]),refused=int(z["reason"] in ("RESOURCE","BLOCKED","STALE","ILLEGAL")))
        per[i,a]=x
        if a==4 and p[0]>0 and x["gain"]>0 and success:coexist.append(i)
    if A:
        for i in sorted(ready):
            x,y=per[i,4],per[i,3]
            if x["first"] is not None and y["first"] is not None and x["first"]!=y["first"]:diff.append(i)
            if (x["first"] is None)!=(y["first"] is None):activity_diff.append(i)
            if (x["gain"],x["cost"])!=(y["gain"],y["cost"]):gain_diff.append(i)
    C=A and len(diff)>=4 and len(gain_diff)>=3
    available=[a for a in (1,2,3) if arms[a]["cost"]>0]
    best=max(available,key=lambda a:F(arms[a]["gain"],arms[a]["cost"])) if available else None
    efficiency=[F(ar["gain"],ar["cost"]) if ar["cost"] else None for ar in arms]
    relative=efficiency[4]/efficiency[best]-1 if best is not None and efficiency[4] is not None and efficiency[best] else None
    D=A and best is not None and relative is not None and relative>=F(1,10) and arms[4]["gain"]*100>=arms[best]["gain"]*95 and arms[4]["complete"]>=arms[0]["complete"]-1 and arms[4]["complete"]>=arms[best]["complete"]
    E=A and len(coexist)>=4
    for p in (1,2,3):
        z=one(meta[p,"aggregate"],"one raw total");ck((z["accepted"],z["attempts"],z["charge"])==(stats[p]["paid"],stats[p]["attempts"],stats[p]["fee"]),"paid native aggregate mismatch")
    out={"stage":"GNLE22_B","provisional_until_three_raw_audits":True,
      "A":{"met":A,"ready_owners":len(ready),"verified_fresh_cut_owners":len({r["id"] for r in reopen}),"strategy_skipped":skip},
      "B":{"met":B,"distinct_valid_owners":len(qualified_err),"actual_ambiguous_observations":n,"improving_owners":improving,"midpoint_MAE":float(errs[0]/n) if n else None,"B3_MAE":float(errs[1]/n) if n else None,"B4_MAE":float(errs[2]/n) if n else None,"lower_bound_MAE":float(sum((x["lower_error"] for x in temporal.values()),F())/n) if n else None,"upper_bound_MAE":float(sum((x["upper_error"] for x in temporal.values()),F())/n) if n else None,"relative_B3_reduction":float(ratio) if ratio is not None else None,"bootstrap":{"replicates":10000,"seed":2207,"valid":len(boot),"invalid":invalid,"lower95":lower,"upper95":upper},"actual_point_guide_moves":sum(x["point"] for x in temporal.values()),"actual_unknown_guide_moves":sum(x["unknown"] for x in temporal.values()),"all_actual_guide_moves":sum(x["all_moves"] for x in temporal.values()),"all_valid_guide_move_MAE":{"L":float(sum((x["lower_error"] for x in temporal.values()),F())/sum(x["all_moves"]-x["unknown"] for x in temporal.values())),"U":float(sum((x["upper_error"] for x in temporal.values()),F())/sum(x["all_moves"]-x["unknown"] for x in temporal.values())),**{k:float(v/sum(x["all_moves"]-x["unknown"] for x in temporal.values())) for k,v in zip(("B2M","B3","B4"),errs)}} if sum(x["all_moves"]-x["unknown"] for x in temporal.values()) else None,"point_bound_MAE":0.0 if sum(x["point"] for x in temporal.values()) else None,"owner_errors":[{"owner":i,"n":x["n"],"sum_abs_error":[float(p) for p in x["errs"]],"L_sum_abs_error":float(x["lower_error"]),"U_sum_abs_error":float(x["upper_error"]),"scout_samples":x["scout_samples"],"full_samples":x["full_samples"]} for i,x in temporal.items()]},
      "C":{"assessable":A,"met":C,"first_destination_difference_owners":diff,"activity_vs_no_activity_owners":activity_diff,"actual_gain_or_cost_difference_owners":gain_diff},
      "D":{"assessable":A,"met":D,"best_simple_arm":best,"relative_B3_efficiency":float(relative) if relative is not None else None,"arms":[dict(ar,efficiency=float(efficiency[a]) if efficiency[a] is not None else None) for a,ar in enumerate(arms)] if A else None},
      "E":{"assessable":A,"met":E,"coexisting_formal_B3_owners":coexist},
      "all_gates_pass":A and B and C and D and E,
      "classification":"INSUFFICIENT_NATURAL_CUTS_STOP" if not A else "LIMITED_CANDIDATE_PRIMARY_REVIEW_ONLY" if all((A,B,C,D,E)) else "PREDICTION_RESEARCH_ONLY" if B and not (C and D) else "COEXISTENCE_ONLY_PREFER_SIMPLE_GEOMETRY" if E else "NO_LEARNED_STRATEGY_ADMISSION",
      "phase_pids":pid,"actual_receipts":{p:dict(stats[p]) for p in (1,2,3)},"branch_outcomes":[dict(x,owner=i,arm=a) for (i,a),x in sorted(per.items())]}
    print(json.dumps(out,ensure_ascii=False,sort_keys=True,indent=2))
if __name__=="__main__":
    ck(len(sys.argv)==2,"SCORE.py RAW");main(Path(sys.argv[1]))

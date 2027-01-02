#!/usr/bin/env python3
"""GNLE24 Stage A: one bounded, joint historical parse, two sealed sources only.
No world reconstruction, native action, generator, teacher, score oracle, or
future-task feedback. Decode only actor-owned PCE1 maps from existing joint
images, skipping native world bytes. A refused native operation is not a
new opportunity. State/stock observations are valid under the closed one-body
law of these exact cohorts, not a proposed world with peers or regeneration.
"""
import collections as C
import hashlib
import io
import json
import pathlib
import re
import struct
import sys
import tarfile

PINS={
 "GNLE20":("a0540dbb715b2c3de280182fad87ec5d153c46ec92baf2018eba32fc780d1985",
           "a31d63e5c5cf77540ebe4febd939c69fe3904683c84d00fa60dde2f5170ed587"),
 "GNLE23_B2":("0428b14c9552dacd4e6af66512db24151162c66f1950d3d40c8372f14fc878a1",
              "1074065d519310ecdadd580c562ff5861c36499c4f30595cd39524caadc53b98")}
LIMIT=64<<20
OUT_LIMIT=3<<20
D=((0,-1),(1,0),(0,1),(-1,0));HOME=(0,0)
COORD=tuple((x,y) for y in range(-12,13) for x in range(-12,13));DOMAIN=set(COORD)
checks=C.Counter()
def ck(b,why,ctx=None):
    checks[why]+=1
    if not b:raise ValueError(f"{why}: {ctx!r}")
def sha(b):return hashlib.sha256(b).hexdigest()
def fnv(b):
    h=14695981039346656037
    for v in b:h=((h^v)*1099511628211)&0xffffffffffffffff
    return h
def want(name,which):
    if "/" not in name and name.endswith(".sha256"):return 2<<20
    if re.fullmatch(r"native/p[1-4]\.jsonl",name):return 20<<20
    if which=="GNLE20":
        if re.fullmatch(r"native/joint[0-5]-[0-4]-[0-9]+\.bin",name):return 16384
        if name in {"native/strategies1.tsv","native/strategies2.tsv","native/public.tsv","native/W1.tsv","native/W2.tsv"}:return 16384
    else:
        if re.fullmatch(r"native/cut[0-3]-[0-9]+-[0-3]\.bin",name):return 16384
        if name in {"native/ALIASES.tsv","native/ADMISSION.tsv","native/COMPARABLE.tsv","native/public.tsv","native/TEACHER_PACKET.tsv","native/NAMES.tsv"}:return 65536
    return None
def sealed_read(path,which):
    expected,manifest_pin=PINS[which];ck(path.stat().st_size<=LIMIT,"compressed cap",which)
    data=path.read_bytes();ck(sha(data)==expected,"sealed archive SHA",which)
    chosen={};total=0
    # Exactly one traversal per source. Other raw objects are skipped, never
    # extracted; selected snapshots are held solely to locate PCE1 bytes.
    with tarfile.open(fileobj=io.BytesIO(data),mode="r|gz") as t:
        for m in t:
            name=m.name.removeprefix("./");cap=want(name,which)
            if cap is None:continue
            ck(name not in chosen and m.isfile() and m.size<=cap,"selected member",name)
            f=t.extractfile(m);ck(f is not None,"selected read",name)
            b=f.read();ck(len(b)==m.size,"selected length",name);total+=len(b)
            ck(total<=LIMIT,"selected member aggregate");chosen[name]=b
    manifest_names=[n for n,b in chosen.items() if "/" not in n and n.endswith(".sha256") and sha(b)==manifest_pin]
    ck(len(manifest_names)==1,"exact sealed manifest",which)
    manifest={}
    for line in chosen[manifest_names[0]].decode("ascii").splitlines():
        digest,name=line.split("  ",1);name=name.removeprefix("./")
        ck(len(digest)==64 and name not in manifest,"manifest entry",name);manifest[name]=digest
    selected={n:b for n,b in chosen.items() if n.startswith("native/")}
    provenance={}
    for n,b in selected.items():
        ck(n in manifest and sha(b)==manifest[n],"selected member SHA",n)
        provenance[n]={"sha256":manifest[n],"bytes":len(b)}
    return selected,{"archive_sha256":expected,"manifest_sha256":manifest_pin,"manifest_member":manifest_names[0],
                    "selected_members":provenance,"selected_bytes":sum(len(b) for b in selected.values())}
def lines(data,name):return [json.loads(l) for l in data["native/"+name].splitlines()]
def tsv(data,name):return [tuple(map(int,l.split())) for l in data["native/"+name].decode("ascii").splitlines()]
def check_native(s):
    ck(0<=s["r"]<=128 and 0<=s["s"]<=64 and s["r"]+s["s"]+s["d"]==192 and 0<=s["step"]<=128,
       "physical ledger")
    ck(s.get("cost",s["d"])==s["d"] and s.get("remaining",128-s["step"])==128-s["step"],"native cost/clock")
def vec(s):return tuple(s[n] for n in ("r","s","d","step","x","y","dir","hand","draws","terminal"))
def compact(s,guard):
    return {"step":s["step"],"remaining":128-s["step"],"R":s["r"],"S_recorded_external":s["s"],"D":s["d"],"cumulative_fee":s["d"],
            "pose_absolute":[s["x"],s["y"],s["dir"]],"hand":s["hand"],"draws":s["draws"],"terminal":s["terminal"],"guard":guard}
def guard(z,before=False):
    if "guard" in z:return z["guard"]
    if "state" in z and "guard" in z["state"]:return z["state"]["guard"]
    return z.get("guard_before" if before else "guard_after",0)
def pairlogs(data,n,owner_field):
    rows=[];pids=[];total=[0,0,0];pairs=C.defaultdict(list)
    for p in range(1,n+1):
        r=lines(data,f"p{p}.jsonl");ck(r and r[0]["pid"] not in pids,"unique native phases")
        pid=r[0]["pid"];pids.append(pid);pending=None
        for j,z in enumerate(r,1):
            ck(z["phase"]==p and z["pid"]==pid and z["seq"]==j,"raw order")
            rows.append(z)
            if z["type"]=="commit":ck(pending is None,"one outstanding commit");pending=z
            elif z["type"]=="receipt":
                ck(pending is not None and all(pending[x]==z[x] for x in (owner_field,"arm","action")),"actual receipt identity")
                context=z.get("work",z.get("context"));ck(context==pending.get("work",pending.get("context")),"actual receipt context")
                pairs[z[owner_field],z["arm"],context].append((pending,z));pending=None
                total[0]+=1;total[1]+=int(z["accepted"]);total[2]+=z.get("cost",z.get("fee"))
        ck(pending is None,"no unresolved receipt")
    return rows,pairs,pids,total
def u(b,o,n):ck(0<=o<=len(b)-n,"actor wire bound");return int.from_bytes(b[o:o+n],"little")
def checksum(b):ck(len(b)>=8 and u(b,len(b)-8,8)==fnv(b[:-8]),"actor/joint checksum")
def actor_evidence(raw,which,i,arm,stage,s):
    # The BODY section is skipped by range only (no world/hidden map decode).
    checksum(raw);ck(len(raw)<=16384,"joint size")
    if which=="GNLE20":
        ck(raw[:8]==b"GN20JNT\x01" and [u(raw,8+8*j,8) for j in range(4)]==[i,220000+i,stage,arm+1],"GNLE20 joint identity")
        nb,nl,ne,nw=[u(raw,40+8*j,8) for j in range(4)]
        ck(72+nb+nl+ne+nw+8==len(raw),"GNLE20 joint sizes");e=raw[72+nb+nl:72+nb+nl+ne];world=220000+i
    else:
        ck(raw[:8]==b"GN23B2J1" and [u(raw,8+8*j,8) for j in range(4)]==[i,270000+i,arm+1,stage],"B2 joint identity")
        nb,ng=u(raw,40,8),u(raw,48,8);ck(56+nb+ng+8==len(raw),"B2 joint sizes")
        b=raw[56:56+nb];checksum(b);ck(b[:4]==b"G3B2" and b[4]==1 and u(b,5,8)==i and u(b,13,8)==270000+i,"B2 wrapper identity")
        pos=21;body_n=u(b,pos,4);pos+=4+body_n;ne=u(b,pos,4);e=b[pos+4:pos+4+ne];world=270000+i
    checksum(e);ck(len(e)==348 and e[:4]==b"PCE1" and e[4]==1 and u(e,5,8)==i and u(e,13,8)==world and e[21]==s["step"] and e[22]==s["d"],"actual actor map identity/cut")
    k={q:(e[27+j//2]>>(4*(j%2)))&15 for j,q in enumerate(COORD)}
    ck(all(0<=v<=4 for v in k.values()) and k[HOME]>=2 and 0<=e[23]<=64 and all(x<=6 for x in e[24:27]),"actor owned map fields")
    ck(e[23]==s["s"],"closed own observed stock matches conserved actual stock")
    return {q:v for q,v in k.items() if v},{c+2:int(v) for c,v in enumerate(e[24:27]) if v},int(e[23])
def rel(s,birth):return s["x"]-birth["x"],s["y"]-birth["y"]
def nb(q,h):return q[0]+D[h][0],q[1]+D[h][1]
def route(k,start,goal,optimistic=False):
    def ok(q):return q in DOMAIN and (k.get(q,0)>=2 or (optimistic and q not in k))
    if not ok(start) or not ok(goal):return None
    queue=C.deque([(start,())]);seen={start}
    while queue:
        p,seq=queue.popleft()
        if p==goal:return seq
        for d in range(4):
            z=nb(p,d)
            if z not in seen and ok(z):seen.add(z);queue.append((z,seq+(d,)))
    return None
def cost(k,fee,p,h,path):
    lo=hi=steps=0
    for d in path:
        t=min((h-d)%4,(d-h)%4);p=nb(p,d);h=d;steps+=1+t
        lo+=t+fee.get(k[p],1);hi+=t+fee.get(k[p],6)
    return lo,hi,steps
def proof(s,k,fees,stock,birth,g,authority,exact=True):
    """Original GNLE19 adaptive certificate on exact owner map; possible
    graph is a lower-bound superset only. No action suggested/executed."""
    out={"cut":compact(s,g),"authority":authority,"map_quality":"EXACT_RETAINED_OWN" if exact else "UNKNOWN",
         "known_cells":len(k) if k is not None else None,"known_tariffs":{str(c-2):v for c,v in fees.items()} if fees is not None else None,
         "last_owned_source_stock":stock,"source_route":"UNKNOWN","return_cost":None,"return_steps":None,"q":None,
         "q_without_stock_cap":None,"old_net_lower":None,"correlated_net":None,"pay_and_clock":False,
         "physical_positive_before_authority":False,"old_authority_positive":False,"stock_active_definite":False,
         "stock_active_possible":False,"stock_only_nonpositive_but_full_stock_positive":False}
    if not exact or k is None or stock is None:return out
    start=rel(s,birth);ck(start in k and k[start]>=2,"own current pose")
    if s["hand"]:
        out["source_route"]="HAND_CONSTRAINED_NO_DRAW";return out
    path=route(k,start,HOME)
    if path is None:out["source_route"]="NO_KNOWN_RETURN_ROUTE";return out
    opt=route(k,start,HOME,True);ck(opt is not None and len(opt)<=len(path),"possible graph subset")
    if path==opt:
        lo,hi,t=cost(k,fees,start,s["dir"],path);tl=th=t;status="SAME_CANONICAL_KNOWN_POSSIBLE"
    else:
        d=path[0];v=nb(start,d);t=min((s["dir"]-d)%4,(d-s["dir"])%4)
        possible_left=abs(v[0])+abs(v[1]);poss=route(k,v,HOME,True)
        if poss is not None and len(poss)<=len(opt):possible_left=len(poss)
        lo_all=min(fees.get(c,1) for c in (2,3,4));hi_all=max(fees.get(c,6) for c in (2,3,4))
        lo=t+fees.get(k[v],1)+possible_left*lo_all;hi=t+fees.get(k[v],6)+(len(path)-1)*(2+hi_all)
        tl=t+1+possible_left;th=t+1+3*(len(path)-1);status="ADAPTIVE_CONSERVATIVE_BOUNDS"
    R=s["r"];T=128-s["step"];ql=min(32,stock,129-R+lo);qh=min(32,stock,129-R+hi)
    fl=min(32,129-R+lo);fh=min(32,129-R+hi)
    ck(0<=lo<=hi and 0<=tl<=th and 0<=ql<=qh and min(stock,fl)==ql and min(stock,fh)==qh,"return bound")
    # Native Draw min(32,S,128-(R-C-1)); fee one paid first. Separate
    # old GNLE19 sufficient test and correlated strict mathematical envelope.
    pay=g==0 and not s["terminal"] and R>=hi+1 and T>=th+1
    old=ql-hi-1;cl=qh-hi-1;ch=ql-lo-1
    ck(cl==min(31-hi,stock-1-hi,128-R) and ch==min(31-lo,stock-1-lo,128-R),"correlated stock net")
    physical=pay and ql>1 and old>0
    out.update(source_route=status,known_hops=len(path),possible_hops=len(opt),return_cost=[lo,hi],return_steps=[tl,th],
               q=[ql,qh],q_without_stock_cap=[fl,fh],old_net_lower=old,correlated_net=[cl,ch],
               pay_and_clock=pay,physical_positive_before_authority=physical,
               old_authority_positive=physical and authority=="AVAILABLE_FORMAL_WINDOW",
               stock_active_definite=stock<fl,stock_active_possible=stock<fh,
               stock_only_nonpositive_but_full_stock_positive=pay and stock<fl and qh<=lo+1 and fl>hi+1)
    return out
def view20(k,s,view,birth):
    p=rel(s,birth);h=view["dir"];r=(h+1)%4;cells=view["cells"];ck(h==s["dir"] and len(cells)==100,"public 5x5 shape")
    vals=[-1 if x=="-" else int(x) for x in cells]
    for f in range(-2,3):
        for v in range(-2,3):
            j=4*((f+2)*5+v+2);wall,station,obj,surface=vals[j:j+4]
            if wall<0:continue
            q=(p[0]+f*D[h][0]+v*D[r][0],p[1]+f*D[h][1]+v*D[r][1])
            ck(q in DOMAIN and wall in (0,1) and (wall==1 or 0<=surface<=2),"own sight")
            c=1 if wall else 2+surface
            ck(k.get(q,c)==c,"stable own terrain");k[q]=c
    return vals[4*12+3]+2
def receipt(c,r,s,g,stock):
    pre,post=c["state"],r["state"];ck(vec(pre)==vec(s) and guard(c,True)==g,"actual continuous pre-cut")
    check_native(pre);check_native(post);q=r["q"];fee=r.get("cost",r.get("fee"));paid=r["accepted"]
    ck(post["step"]==pre["step"]+int(paid) and post["r"]==pre["r"]-fee+q and post["s"]==pre["s"]-q and post["d"]==pre["d"]+fee and stock==pre["s"],"actual debit")
    if r["action"]==6 and paid:
        ck(q==min(32,stock,129-pre["r"]) and q>1 and fee==1 and not pre["hand"] and post["draws"]==pre["draws"]+1,"actual Draw transfer")
    else:ck(q==0 and post["draws"]==pre["draws"],"ordinary no resource mint")
    if not paid:ck(fee==q==0 and vec(pre)==vec(post),"denial no paid mutation")
    return post,guard(r),stock-q
def tags(s,records,unmet,access,pr,stock):
    out=[]
    if s["step"]==128:out.append("CLOCK_LIMIT")
    if any(r["code"]=="RESOURCE" for c,r in records):out.append("RESERVE_DENIAL")
    if stock==0:out.append("STOCK_DEPLETED")
    if access:out.append("ACCESS_WINDOW_CONSUMED")
    if pr["source_route"]=="NO_KNOWN_RETURN_ROUTE":out.append("SOURCE_UNREACHABLE")
    if s["hand"]:out.append("HAND_CONSTRAINED")
    if not unmet:out.append("NO_ACTIVE_DEMAND")
    if pr["source_route"]=="UNKNOWN":out.append("INSUFFICIENT_EVIDENCE")
    return out
def findmap(rows,typ,owner,extra=lambda z:()):
    out={}
    for z in rows:
        if z["type"]==typ:
            k=(z[owner],z["arm"],*extra(z));ck(k not in out,"unique source record",(typ,k));out[k]=z
    return out

def gnle20(data):
    rows,pairs,pids,tot=pairlogs(data,4,"owner");birth=findmap(rows,"birth","owner");sv=findmap(rows,"save","owner",lambda z:(z["stage"],));we=findmap(rows,"work_end","owner",lambda z:(z["work"],));me=findmap(rows,"maintenance_end","owner",lambda z:(z["window"],));wg=findmap(rows,"work_grant","owner",lambda z:(z["work"],))
    a1={x[0]:x[1:] for x in tsv(data,"strategies1.tsv")};a2={x[0]:x[1:] for x in tsv(data,"strategies2.tsv")}
    decisions=C.defaultdict(set);restored=C.defaultdict(list)
    for z in rows:
        if z["type"]=="decision":
            decisions[z["owner"],z["window"],z["old_rep"]].add(z["eligible"])
        elif z["type"]=="reopen":
            restored[z["owner"],z["arm"],z["stage"]].append(z)
    ck(all(len(v)==1 for v in decisions.values()),"same actual cut same maintenance eligibility")
    ck(set(a1)==set(a2)==set(range(1,25)),"GNLE20 original owners")
    ck(all(len(a1[i])==len(a2[i])==5 and all(a2[i][j]//2==a1[i][j] for j in range(5)) for i in a1),"GNLE20 actual branch lineage")
    result=[]
    for (i,p,st),final in sv.items():
        if st!=5:continue
        r=p//2;ck(p in a2[i] and r in a1[i],"GNLE20 actual terminal representative")
        b=birth[i,-1]["state"];s=b;g=0;stock=64;k={};fees={};view20(k,b,birth[i,-1]["view"],b)
        ck(b["s"]==stock and b["step"]==0 and b["at_source"],"own source actual birth")
        cuts={};events=[];denials=[];draws=[];stock_windows=[]
        for context,rep in (("W0",-1),("M1",r),("W1",r),("M2",p),("W2",p)):
            cuts["before_"+context]=(dict(s),g,stock,dict(k),dict(fees))
            for c,z in pairs[i,rep,context]:
                view20(k,c["state"],c["view"],b)
                if not z["accepted"]:
                    denials.append((c,z,proof(c["state"],k,fees,stock,b,g,"ACTIVE_TASK_OR_MAINTENANCE_NOT_NEW_WINDOW")))
                if z["action"]==6 and z["accepted"]:
                    draws.append({"context":context,"absolute_step":z["state"]["step"],"q":z["q"],"before_S":stock,
                        "source_cap_without_stock":min(32,129-s["r"]),"stock_capped":stock<min(32,129-s["r"])})
                s,g,stock=receipt(c,z,s,g,stock);surface=view20(k,s,z["view"],b)
                if z["accepted"] and z["moved"] and z["action"]==0 and not s["hand"]:
                    ck(surface in (2,3,4) and fees.get(surface,z["cost"])==z["cost"],"own paid unladen terrain rate")
                    fees[surface]=z["cost"]
                events.append((c,z))
            cuts["after_"+context]=(dict(s),g,stock,dict(k),dict(fees))
            if context=="M1" or context=="M2":
                w=1 if context=="M1" else 2;z=me[i,rep,w]
                ck(vec(z["state"])==vec(s),"actual maintenance terminal")
                wr=z["life"]["window_records"][w-1]
                if wr["reason"]=="SOURCE_DEPLETED" and z["state"]["at_source"] and (wr["local"] or wr["reached"]):
                    p0=proof(s,k,fees,stock,b,g,"ACTUAL_MAINTENANCE_CONTACT_JUST_SETTLED")
                    stock_windows.append({"window":w,"actual_reason":wr["reason"],"proof":p0,
                        "strict_actual_stock_demand":stock<=1 and p0["pay_and_clock"] and p0["stock_only_nonpositive_but_full_stock_positive"]})
            elif context in ("W1","W2"):
                w=1 if context=="W1" else 2;z=we[i,rep,w];ck(vec(z["state"])==vec(s),"actual work terminal")
        ck(vec(final["state"])==vec(s) and final["guard"]==g,"GNLE20 final closure")
        kk,ff,ss=actor_evidence(data[f"native/joint5-{p+1}-{i}.bin"],"GNLE20",i,p,5,s)
        ck(kk==k and ff==fees and ss==stock,"full public history equals final actor evidence")
        w1=we[i,r,1];w2=we[i,p,2]
        unmet=[w for w,z in [(1,w1),(2,w2)] if z["granted"] and not z["success"]]
        # Last actual granted unfinished demand, not the separate ungranted
        # evaluator-nominated job. Before W2-grant previous W1 is retained.
        w=max(unmet,default=0);selected=None;grant=None
        if w:
            pre=cuts["before_M"+str(w)];old_ok=decisions[i,w,-1 if w==1 else r]=={True}
            z,gg,st0,km,fm=pre
            selected=proof(z,km,fm,st0,b,gg,"AVAILABLE_FORMAL_WINDOW" if old_ok and gg==0 else "NO_OLD_LEGAL_WINDOW")
            gpre=cuts["before_W"+str(w)];z,gg,st0,km,fm=gpre;grant=proof(z,km,fm,st0,b,gg,"WINDOW_ALREADY_SELECTED_BEFORE_ACTUAL_WORK")
            ck(vec(wg[i,r if w==1 else p,w]["state"])==vec(z),"actual granted demand cut")
        finalproof=proof(s,k,fees,stock,b,g,"FINAL_NO_NEW_WINDOW")
        lastden=denials[-1] if denials else None
        beforeW2=cuts["before_M2"];prior_draw=beforeW2[0]["draws"]==1
        old_save=sv[i,r,2];old_reopens=restored[i,r,2]
        ck(bool(old_reopens) and vec(old_save["state"])==vec(beforeW2[0]) and
           all(z["wire"]==old_save["wire"] and vec(z["state"])==vec(old_save["state"]) and z["life"]==old_save["life"] for z in old_reopens),
           "actual W1 persistent cut across second decisions")
        # GNLE20 W1 is a scripted ordinary paid work controller, not a
        # learned skill. This can only be descriptive persistence/need.
        new_after_draw=2 in unmet and w1["success"] and prior_draw
        broad=new_after_draw and selected is not None and selected["physical_positive_before_authority"]
        natural_stock=bool(selected and selected["authority"]=="AVAILABLE_FORMAL_WINDOW" and selected["stock_only_nonpositive_but_full_stock_positive"])
        strict_stock=any(x["strict_actual_stock_demand"] for x in stock_windows) or natural_stock
        result.append({"research":"GNLE20","owner":i,"world":220000+i,"branch":p,"first_representative":r,"formal_strategy_aliases":[j for j,x in enumerate(a2[i]) if x==p],
            "final":compact(s,g),"actual_draws":draws,"observed_stock":stock,"source_proof_final":finalproof,
            "window_slots_used":final["life"]["windows"],"actual_submitted_windows":sum(bool(pairs[i,rep,c]) for c,rep in (("M1",r),("M2",p))),
            "actual_work":[{"number":w,"granted":z["granted"],"completed":z["success"],"reason":z["reason"]} for w,z in [(1,w1),(2,w2)]],
            "unfulfilled_authorized_demands":unmet,"current_active_demand":False,"never_declare_death":True,
            "last_actual_unfulfilled_formal_predecision":selected,"last_actual_unfulfilled_pregrant":grant,
            "last_predenial_stable_commit":None if lastden is None else {"context":lastden[0]["work"],"code":lastden[1]["code"],"action":lastden[0]["action"],"proof":lastden[2]},
            "prior_real_W1_complete":w1["success"],"W1_actual_persistent_cut":True,
            "W1_fresh_pid_reopen":any(z["pid"]!=old_save["pid"] for z in old_reopens),
            "learned_private_skill_before_new_demand":False,
            "actual_new_unmet_W2_after_first_draw":new_after_draw,"broad_new_W2_after_first_draw":broad,
            "actual_second_draw_in_M2":any(x["context"]=="M2" for x in draws),"strict_V1":False,"strict_V1_reason":"NO_LEARNED_PRIVATE_SKILL_IN_GNLE20",
            "observed_source_stock_demand_events":stock_windows,"strict_V2_stock_source":strict_stock,
            "stock_capped_actual_draw_followed_by_unmet":bool(unmet and any(x["stock_capped"] for x in draws)),
            "tags":tags(s,events,unmet,final["life"]["windows"]>=2,finalproof,stock)})
    ck({(x["owner"],x["branch"]) for x in result}=={(i,p) for i,a in a2.items() for p in set(a)},"all final actual GNLE20 branches, not policy copies")
    return result,{"native_pids":pids,"unique_raw_attempts":tot[0],"unique_raw_paid":tot[1],"unique_raw_fee":tot[2],"owners":24}

def gnle23(data):
    rows,pairs,pids,tot=pairlogs(data,3,"id");birth=findmap(rows,"birth","id");sv=findmap(rows,"save","id",lambda z:(z["stage"],));ge=findmap(rows,"guide_end","id");gg=findmap(rows,"guide_grant","id");com=findmap(rows,"common_cut","id")
    aliases={x[0]:x[1:] for x in tsv(data,"ALIASES.tsv")}
    ck(set(aliases)==set(range(1,49)) and not data["native/TEACHER_PACKET.tsv"] and not data["native/NAMES.tsv"] and tot[1]>0,"B2 actual full cohort and no teacher")
    ck(not any(z.get("context") in ("LATE","NAMED") or z["type"]=="teach" for z in rows),"B2 no authorized later demand")
    ck(tsv(data,"ADMISSION.tsv")[-1][-1]==0,"B2 A blocked later work")
    result=[]
    for i in range(1,49):
        b=birth[i,-1]["state"];ck(b["s"]==64 and b["step"]==0 and not b["draws"],"own B2 observed birth source")
        d1,d2,diag,prepared,haspair,mismatch=aliases[i]
        branchlist=[0]+([1] if d1 else [])+([2] if diag else []) if prepared else [-1]
        for a in branchlist:
            st=2 if (i,a,2) in sv else 1 if (i,a,1) in sv else 0
            final=sv[i,a,st];s=final["state"];g=guard(final);check_native(s)
            key=(i,a);events=pairs[i,-1,"SCOUT"][:]
            if a!=-1:events+=pairs[i,a,"EARLY"]+pairs[i,a,"GUIDE"]
            prev=b;pg=0;stock=64;draws=[];denials=[]
            for c,z in events:
                if not z["accepted"]:denials.append((c,z))
                if z["action"]==6 and z["accepted"]:draws.append({"context":"EARLY","absolute_step":z["state"]["step"],"q":z["q"],"before_S":stock,"source_cap_without_stock":min(32,129-prev["r"]),"stock_capped":stock<min(32,129-prev["r"])})
                prev,pg,stock=receipt(c,z,prev,pg,stock)
            ck(vec(prev)==vec(s) and pg==g,"B2 actual final closure")
            k,fees,stock_wire=actor_evidence(data[f"native/cut{st}-{i}-{a+1}.bin"],"GNLE23_B2",i,a,st,s);ck(stock_wire==stock,"B2 exact actual own resource")
            finalproof=proof(s,k,fees,stock,b,g,"FINAL_NO_NEW_WINDOW_OR_NO_LATER_GRANT")
            z=ge.get(key);granted=bool(z and z["granted"]);learned=bool(z and z["learned"])
            phys=bool(z and z["physical_complete"])
            unmet=granted and not phys
            # Only the original actual common/pre-Guide stable owned PCE1
            # evidence. Neither learned completion nor target pair authorizes
            # any new task: the actual batch stopped before names.
            common=sv[i,-1,0];cs=common["state"];cm,cf,cstock=actor_evidence(data[f"native/cut0-{i}-0.bin"],"GNLE23_B2",i,-1,0,cs)
            selected=proof(cs,cm,cf,cstock,b,guard(common),"AVAILABLE_FORMAL_WINDOW" if prepared else "NO_OLD_LEGAL_WINDOW")
            grant=None
            if granted:
                pre=sv[i,a,1];ss=pre["state"];km,fm,st0=actor_evidence(data[f"native/cut1-{i}-{a+1}.bin"],"GNLE23_B2",i,a,1,ss)
                ck(vec(gg[key]["state"])==vec(ss),"actual B2 pre-guide grant")
                grant=proof(ss,km,fm,st0,b,guard(pre),"DIAGNOSTIC_NO_MORE_DRAW" if a==2 else "EARLY_WINDOW_FORMALLY_CLOSED")
            refusal=None
            if denials:
                c,r=denials[-1];pre=c["state"]
                # Refusal changes only guard; Evidence::observe on a refused
                # operation does not ingest anything. Exact end actor map is
                # therefore the predenial map if no intervening paid activity,
                # same native step/cost/physical state. Otherwise UNKNOWN.
                same=vec(pre)==vec(s) and vec(r["state"])==vec(s)
                p=proof(pre,k if same else None,fees if same else None,stock if same else None,b,guard(c,True),
                        "ACTIVE_GUIDE_OR_SCOUT_NOT_NEW_WINDOW",same)
                refusal={"context":c["context"],"code":r["code"],"action":c["action"],"same_pre_refusal_owned_map":same,"proof":p}
            # A physical opportunity before an unfinished FIRST Guide is not
            # a second distinct need of an already skilled individual.
            broad_first=bool(unmet and grant and grant["cut"]["draws"]==1 and grant["physical_positive_before_authority"] and a!=2)
            result.append({"research":"GNLE23_B2","owner":i,"world":270000+i,"branch":a,"diagnostic":a==2,
                "formal_strategy_aliases":[] if a in (-1,2) else [j for j,x in enumerate((0,d1,d2)) if x==a],
                "final":compact(s,g),"actual_draws":draws,"observed_stock":stock,"source_proof_final":finalproof,
                "window_motor_submitted":final["life"]["opportunity_used"],"actual_guide_granted":granted,
                "actual_guide_completed":learned,"actual_guide_physical_complete":phys,
                "actual_guide_reason":z["mind"]["guide_reason"] if z else "NO_ACTUAL_GUIDE_GRANT",
                "actual_later_named_grant":False,"unfulfilled_authorized_demands":["FIRST_GUIDE"] if unmet else [],
                "current_active_demand":False,"never_declare_death":True,
                "common_predecision":selected,"actual_pre_guide_grant":grant,"last_predenial_stable_commit":refusal,
                "learned_private_skill_before_new_demand":False,
                "actual_unmet_FIRST_guide_after_first_draw":bool(unmet and grant and grant["cut"]["draws"]==1 and a!=2),
                "broad_first_guide_after_first_draw":broad_first,
                "strict_V1":False,"strict_V1_reason":"NO_ACTUAL_NEW_DEMAND_AFTER_SKILL; B2 POSTSKILL NOT GRANTED",
                "strict_V2_stock_source":False,"stock_capped_actual_draw_followed_by_unmet":bool(unmet and any(x["stock_capped"] for x in draws)),
                "tags":tags(s,events,unmet,bool(final["life"]["opportunity_used"]),finalproof,stock)+
                       (["INSUFFICIENT_EVIDENCE"] if refusal and not refusal["same_pre_refusal_owned_map"] else [])})
    return result,{"native_pids":pids,"unique_raw_attempts":tot[0],"unique_raw_paid":tot[1],"unique_raw_fee":tot[2],"owners":48}
def main(argv):
    if len(argv)!=4:raise SystemExit("ANALYZE.py GNLE20_ARCHIVE B2_ARCHIVE NEW_RESULT_JSON")
    path20,path23,out=map(pathlib.Path,argv[1:]);ck(not out.exists(),"new output only")
    a,p20=sealed_read(path20,"GNLE20");b,p23=sealed_read(path23,"GNLE23_B2")
    r20,c20=gnle20(a);r23,c23=gnle23(b);records=r20+r23
    ref=lambda z:[z["research"],z["owner"],z["branch"]]
    ids=lambda test:[ref(z) for z in records if test(z)]
    groups={
      "actual_final_stock_zero":ids(lambda z:z["observed_stock"]==0),
      "stock_zero_no_unmet_authorized_demand":ids(lambda z:z["observed_stock"]==0 and not z["unfulfilled_authorized_demands"]),
      "stock_one_nonzero_no_useful_positive_draw":ids(lambda z:z["observed_stock"]==1),
      "stock_zero_with_actual_unmet_authorized_demand":ids(lambda z:z["observed_stock"]==0 and bool(z["unfulfilled_authorized_demands"])),
      "actual_source_stock_cap_then_unmet":ids(lambda z:z["stock_capped_actual_draw_followed_by_unmet"]),
      "physical_positive_pre_refusal_active_not_new_window":ids(lambda z:bool(z["last_predenial_stable_commit"] and z["last_predenial_stable_commit"]["proof"]["physical_positive_before_authority"])),
      "GNLE20_actual_new_unmet_W2_after_first_draw":ids(lambda z:z.get("actual_new_unmet_W2_after_first_draw",False)),
      "GNLE20_broad_new_W2_after_first_draw":ids(lambda z:z.get("broad_new_W2_after_first_draw",False)),
      "B2_actual_unmet_FIRST_guide_after_first_draw":ids(lambda z:z.get("actual_unmet_FIRST_guide_after_first_draw",False)),
      "B2_broad_initial_guide_after_first_draw":ids(lambda z:z.get("broad_first_guide_after_first_draw",False)),
      "strict_V1":ids(lambda z:z["strict_V1"]),
      "strict_V2_stock_source":ids(lambda z:z["strict_V2_stock_source"]),
      "unknown_pre_refusal_map":ids(lambda z:bool(z["last_predenial_stable_commit"] and z["last_predenial_stable_commit"]["proof"]["map_quality"]=="UNKNOWN"))}
    owner_groups={k:sorted({(a,i) for a,i,_ in v}) for k,v in groups.items()}
    outdata={"schema":"GNLE24_STAGE_A_1","scope":"Two sealed existing closed single-body cohorts. No native action or hidden-map decode. Actual branch outcomes not independent population.",
             "provenance":{"GNLE20":p20,"GNLE23_B2":p23},"cohorts":{"GNLE20":{**c20,"actual_terminal_branches":len(r20)},"GNLE23_B2":{**c23,"actual_terminal_or_common_unprepared":len(r23)}},
             "tag_counts_by_cohort":{a:dict(C.Counter(t for z in records if z["research"]==a for t in z["tags"])) for a in PINS},
             "groups":groups,"distinct_owners_by_group":owner_groups,
             "V1_admission":len(owner_groups["strict_V1"])>=2,"V2_actual_stock_source_present":bool(owner_groups["strict_V2_stock_source"]),
             "limits":"V1 requires new unmet demand after actual learned persistent skill; old scripted W1 and early FIRST Guide are not that. V2 stock cap is S<min(32,headroom); after one old Draw S>=32. S0 alone or unpayable route/closed authority does not establish stock-only failure. No death inference from terminal/quiet. All source stock evidence assumes isolated single actor and no replenishment; cannot be extrapolated to future peers or resource circulation.",
             "checks":dict(checks),"records":records}
    payload=(json.dumps(outdata,ensure_ascii=False,separators=(",",":"),allow_nan=False)+"\n").encode("utf-8");ck(len(payload)<=OUT_LIMIT,"output bound")
    with out.open("xb") as f:f.write(payload)
    print(json.dumps({"cohorts":outdata["cohorts"],"group_counts":{k:len(v) for k,v in groups.items()},"distinct_owner_counts":{k:len(v) for k,v in owner_groups.items()},
                      "V1":outdata["V1_admission"],"V2_actual_stock_source":outdata["V2_actual_stock_source_present"],"checks":sum(checks.values()),"output_bytes":len(payload),"sha256":sha(payload)},separators=(",",":")))
if __name__=="__main__":main(sys.argv)

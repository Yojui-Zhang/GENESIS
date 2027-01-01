#!/usr/bin/env python3
"""GNLE19 frozen receipt-only scorer: no actor, model, generator or rerun."""
import collections as co
import json
import struct
import sys
from pathlib import Path

def check(ok,why):
    if not ok:
        raise ValueError(why)

def single(rows,why):
    check(len(rows)==1,why)
    return rows[0]

def keyed(rows,*fields):
    d={}
    for row in rows:
        k=tuple(row[f] for f in fields)
        check(k not in d,"duplicate "+row["type"]+str(k));d[k]=row
    return d

def fnv(data):
    h=14695981039346656037
    for b in data:
        h=((h^b)*1099511628211)&0xffffffffffffffff
    return h

def conserved(v):
    return (0<=v["r"]<=128 and 0<=v["s"]<=64 and 0<=v["d"]==v["cost"] and
            v["r"]+v["s"]+v["d"]==192 and 0<=v["step"]<=128 and 0<=v["draws"]<=1)

def pose(v):
    return tuple(v[k] for k in ("x","y","dir","hand"))

def face(row):
    return {k:v for k,v in row["view"].items() if k!="remaining"}

def specific(wet,dry,pick,deny):
    """After genuinely matching paid return, is the same-location later action *specifically* denied by R?"""
    if (not pick["success"] or deny["success"] or deny["status"]!="RESOURCE" or
        not dry or len(wet)<len(dry) or pick["object"]!=deny["object"]):
        return False
    for j,((c,r),(d,s)) in enumerate(zip(wet,dry)):
        if (c["action"]!=d["action"] or pose(c["state"])!=pose(d["state"]) or face(c)!=face(d)
            or not r["accepted"] or c["work"]!=d["work"] or c["work"]!="PROBE"):
            return False
        if j!=len(dry)-1:
            if (not s["accepted"] or any(r[k]!=s[k] for k in ("cost","moved","pick","drop")) or
                pose(r["state"])!=pose(s["state"]) or face(r)!=face(s)):
                return False
        else:
            return (not s["accepted"] and s["code"]=="RESOURCE" and
                    d["state"]["r"]<r["cost"]<=c["state"]["r"] and
                    not d["state"]["terminal"] and d["view"]["remaining"]>=len(wet)-j)
    return False

def verify_wire(folder,rr):
    i,a,st=rr["owner"],rr["arm"],rr["stage"]
    w=(folder/f"joint{st}-{i}-{a+1}.bin").read_bytes()
    check(72<=len(w)==rr["bytes"]<=16384 and w[:8]==b"GN19JNT\x01","joint binary")
    o,v,ss,aa,b,m,e=struct.unpack_from("<7Q",w,8)
    check((o,v,ss,aa)==(i,210000+i,st,a+1) and (b,m,e)==(rr["body_bytes"],rr["life_bytes"],rr["e_bytes"]) and
          b+m+e+72==len(w) and m+e<=2048 and rr["decision_ram"]<=2048,"joint owner/schema/budgets")
    body=w[64:64+b];life=w[64+b:64+b+m];ev=w[64+b+m:-8]
    check(body[:4]==b"GBO8" and body[24]==rr["guard"] and struct.unpack_from("<IQQ",body,4)==(1,i,210000+i) and
          fnv(body[26:-8])==rr["physical_pin"],"canonical native world/owner/guard")
    check(life[:4]==b"GLF9" and ev[:4]==b"PCE1" and struct.unpack_from("<BQQ",life,4)==(1,i,210000+i) and
          struct.unpack_from("<BQQ",ev,4)==(1,i,210000+i),"foreign owner's mind/evidence")
    for z in (w,body,life,ev):check(fnv(z[:-8])==int.from_bytes(z[-8:],"little"),"state checksum")
    check(tuple(rr[f] for f in ("wire","bpin","lpin","epin"))==tuple(fnv(x) for x in (w,body,life,ev)),"wire not bound to visible row")
    check((ev[21],ev[22])==(rr["state"]["step"],rr["state"]["cost"]) and ev[23]<=64 and
          (not rr["state"]["at_source"] or ev[23]==rr["state"]["s"]),"own cost/last-local-contact binding")

def main(folder):
    check(sum(f.stat().st_size for f in folder.iterdir() if f.is_file())<=64*1024**2,"raw cap")
    rows={};by=co.defaultdict(list);pid={}
    for p,limit in enumerate((12,8,16,18),1):
        f=folder/f"p{p}.jsonl"; check(0<f.stat().st_size<=limit*1024**2,"phase cap")
        rows[p]=[json.loads(line) for line in f.read_text().splitlines()]
        pid[p]=single(list({r["pid"] for r in rows[p]}),"phase PID")
        for i,r in enumerate(rows[p],1):
            check(r["phase"]==p and r["seq"]==i,"row order");by[p,r["type"]].append(r)
        done=list(map(int,(folder/f"p{p}.done").read_text().split("\t")));end=single(by[p,"end"],"end")
        check(done==[pid[p],end["actions"],end["charge"]] and end["own_max"]<=65536,"done marker or actor budget")
    check(len(set(pid.values()))==4,"new process per phase")
    for p in (2,3,4):
        check(sorted((r["old_phase"],r["old"],r["reaped"]) for r in by[p,"predecessor"])==[(q,pid[q],1) for q in range(1,p)],"predecessor still active")
    owners=set(range(1,25));B=set(range(5))
    public={int(c[0]):tuple(map(int,c[1:])) for c in (l.split("\t") for l in (folder/"public.tsv").read_text().splitlines())}
    probes={int(c[0]):int(c[1]) for c in (l.split("\t") for l in (folder/"revealed.tsv").read_text().splitlines())}
    check(set(public)==set(probes)==owners and len({v[0] for v in public.values()})==24 and co.Counter(probes.values())=={1:12,2:12},"public data/future targets")
    birth=keyed(by[1,"birth"],"owner");cut=keyed(by[1,"cut"],"owner")
    dec=keyed(by[1,"decision"],"owner","arm");declare=keyed(by[1,"branch_declaration"],"owner","arm")
    seal=single(by[1,"all_sealed"],"cut seal")
    check(set(birth)==set(cut)=={(i,) for i in owners} and set(dec)=={(i,a) for i in owners for a in B} and
          seal["decisions"]==120 and seal["probes_read"]==0 and not seal["external_work"] and
          all(r["seq"]<seal["seq"] and not r["external_work"] and not r["future_target_visible"] for r in dec.values()),"all decision seals")
    keys=set(declare);check(len(keys)==seal["physical_representatives"],"all actual arms")
    expected={(i,0) for i in owners}
    for i in owners:
        if any(dec[i,a]["seek"] for a in B):expected.update({(i,1),(i,2)})
    check(keys==expected,"C0/C1/C2 physical assignments")
    cohorts=list(tuple(map(int,l.split("\t"))) for l in (folder/"cohorts.tsv").read_text().splitlines())
    check(cohorts==[(i,int((i,1) in keys)) for i in sorted(owners)],"cohort manifest")
    for k,r in declare.items():
        i,a=k;check(r["decision_seek"]==(a!=0) and r["draw_allowed"]==(a==1),"declared C2 differs beyond draw mask")
    maint=keyed(by[2,"maintenance_end"]+by[3,"maintenance_end"],"owner","arm")
    end=keyed(by[4,"probe_end"],"owner","arm");grant=keyed(by[4,"probe_grant"],"owner","arm");wake=keyed(by[4,"wake"],"owner","arm")
    reveal=single(by[4,"probe_reveal"],"probe revealed");ws=single(by[3,"all_windows_ended"],"all windows ended")
    check(set(maint)==set(end)==set(wake)==keys and reveal["terminal_branches"]==ws["branches"]==len(keys) and ws["probes_read"]==0,"missing counterfactual or active at reveal")
    check(not any(by[p,x] for p in (1,2,3) for x in ("probe_end","probe_grant","probe_reveal")) and
          all(r["seq"]>reveal["seq"] for r in list(grant.values())+list(end.values())),"premature probe access")
    saves=keyed(sum((by[p,"save"] for p in rows),[]),"stage","owner","arm")
    opens=sum((by[p,"reopen"] for p in rows),[])
    mid=by[2,"mid_cut"];resumed=by[3,"mid_resume"];cur=single(by[2,"process_cut"],"p2 cut")
    check(len(mid)==len(resumed)<=1,"mid restart count")
    mkey=(mid[0]["owner"],mid[0]["arm"]) if mid else None
    check(tuple(map(int,(folder/"cursor.tsv").read_text().split("\t")))==(mkey or (0,0)) and
          (cur["mid_owner"],cur["mid_arm"])==(mkey or (0,0))==(ws["mid_owner"],ws["mid_arm"]),"natural cut cursor")
    check(set(saves)=={(0,i,-1) for i in owners}|{(s,i,a) for s in (1,3,4) for i,a in keys}|({(2,*mkey)} if mkey else set()),"saved originals set")
    for save in saves.values():verify_wire(folder,save)
    fields=("world","wire","bpin","lpin","epin","physical_pin","guard","state","view","scene","life","bytes")
    for op in opens:
        key=(op["stage"],op["owner"],op["arm"]);s=saves[key]
        check(all(op[f]==s[f] for f in fields),"reopen changed physical/memory evidence")
    check({(r["owner"],r["arm"]) for r in opens if r["stage"]==1}==keys and
          {(r["owner"],r["arm"]) for r in opens if r["phase"]==4 and r["stage"]==3 and r["seq"]<reveal["seq"]}==keys,"missing true branch opens")
    actions=co.defaultdict(list);tally=co.Counter()
    for ph in rows:
        cc=by[ph,"commit"];rr=by[ph,"receipt"];check(len(cc)==len(rr),"unpaired commit")
        denies=0
        for c,r in zip(cc,rr):
            i,a,act,work=(c[k] for k in ("owner","arm","action","work"));x,y=c["state"],r["state"]
            check(i in owners and c["seq"]+1==r["seq"] and (i,a,act,work)==tuple(r[k] for k in ("owner","arm","action","work")) and
                  (work=="EXPLORE" and ph==1 and a==-1 and act in (0,1,2) or work=="RETURN" and ph in (2,3) and a in (1,2) and act in (0,1,2) or
                   work=="DRAW" and ph in (2,3) and a==1 and act==6 or work=="PROBE" and ph==4 and (i,a) in keys and act in (0,1,2,3)),"wrong activity/phase/arm")
            check(conserved(x) and conserved(y) and c["view"]["remaining"]==128-x["step"] and r["view"]["remaining"]==128-y["step"],"conservation/horizon")
            if r["accepted"]:
                fee,q=r["cost"],r["q"];check(r["code"]=="PAID" and 0<fee<=6 and y["step"]==1+x["step"] and y["cost"]==x["cost"]+fee,"unpaid operation")
                if act==6:
                    check(x["at_source"] and not x["hand"] and not x["terminal"] and x["r"]>=1 and
                          q==min(32,x["s"],129-x["r"])>1 and fee==1 and pose(x)==pose(y) and y["draws"]==x["draws"]+1,"invalid DRAW")
                else: check(q==0 and y["draws"]==x["draws"],"unsourced change")
                check(y["r"]==x["r"]-fee+q and y["s"]==x["s"]-q,"positive/negative transfers")
            else:
                denies+=int(r["code"]=="RESOURCE" and act!=6)
                expect=1 if r["code"]=="RESOURCE" else 2 if r["code"]=="ILLEGAL" and act==6 and not x["terminal"] else c["guard_before"]
                check(r["code"]!="PAID" and x==y and r["cost"]==r["q"]==0 and c["view"]==r["view"] and
                      c["physical_before"]==r["physical_after"] and r["guard_after"]==expect and
                      (expect!=c["guard_before"] or c["before_pin"]==r["after_pin"]),"refusal physically mutated or was free query")
            actions[i,a,work].append((c,r))
        check(int((folder/f"p{ph}-denials.tsv").read_text())==denies,"missing unaffordable budget evidence")
        fr=by[ph,"fixture_receipt"];n=sum(r["accepted"] for r in rr+fr);fee=sum(r["cost"] for r in rr+fr);e=by[ph,"end"][0]
        check((e["actions"],e["charge"])==(n,fee) and int((folder/f"p{ph}-attempts.tsv").read_text())==len(cc)+len(fr),"native total incl all fixture attempts")
        tally["paid"]+=n;tally["charge"]+=fee;tally["attempts"]+=len(cc)+len(fr)
    check(tally["paid"]<=tally["attempts"]<=16384,"physical action/attempt cap")
    controls=keyed(sum((by[p,"control"] for p in rows),[]),"name")
    cn={"UNKNOWN_SOURCE","NO_OFFSITE_DRAW","PAID_RETURN","UNAFFORDABLE_NO_MOVE","RESTART_NO_NEW_WINDOW","TERMINAL_WAKE_INERT","EXTERNAL_NEVER_MERGED"}
    check(set(controls)=={(x,) for x in cn} and all(v["pass"] for v in controls.values()),"seven boundary controls")
    ua=controls["UNAFFORDABLE_NO_MOVE",];fr=by[4,"fixture_receipt"]
    check({r["name"] for r in fr}==({"NO_OFFSITE_DRAW","UNAFFORDABLE_NO_MOVE"} if "original_native_fixture" in ua else {"NO_OFFSITE_DRAW"}),"out-of-scope fixture")
    for name in {r["name"] for r in fr}:
        tt=[r for r in fr if r["name"]==name];ctrl=controls[name,]
        check(sum(r["accepted"] for r in tt)==ctrl["paid"] and sum(r["cost"] for r in tt)==ctrl["charge"] and
              any(not r["accepted"] and r["code"]==("ILLEGAL" if name=="NO_OFFSITE_DRAW" else "RESOURCE") for r in tt),"missing native control denial")
        for j,r in enumerate(tt,1):
            x,y=r["before"],r["after"];check(r["ordinal"]==j and conserved(x) and conserved(y),"fixture ledger")
            if r["accepted"]:check(y["step"]==x["step"]+1 and y["cost"]-x["cost"]==r["cost"]>0,"fixture not paid")
            else:check(x==y and r["physical_before"]==r["physical_after"] and r["cost"]==r["q"]==0,"fixture refusal mutation")
    for im in by[4,"fixture_image"]:
        z=(folder/im["file"]).read_bytes();check(len(z)==im["size"] and fnv(z)==im["pin"],"changed original fixture")
    removed=single(by[1,"source_ablation"],"unknown origin control")
    check(not removed["coordinate_present"] and not removed["source_known"] and controls["EXTERNAL_NEVER_MERGED",]["before"]==controls["EXTERNAL_NEVER_MERGED",]["after"],"isolated negative controls")
    def chain(group,x,y,pin0=None,pin1=None):
        s=x;p=pin0
        for c,r in group:
            check(c["state"]==s and (p is None or c["before_pin"]==p),"native branch discontinuity")
            s=r["state"];p=r["after_pin"]
        check(s==y and (pin1 is None or p is None or p==pin1),"wrong actual physical endpoint")
    def trace(group):
        return [tuple(c[f] for f in ("action","step","bind","before_pin","physical_before","guard_before"))+
                tuple(r[f] for f in ("accepted","code","cost","q","moved","pick","drop","halted","after_pin","physical_after","guard_after")) for c,r in group]
    zrep=[];agg=[co.Counter() for i in range(5)];cnt=co.Counter();violations=[];firsts=[];stage3_cost=0
    for i in sorted(owners):
        f=cut[i,];b=birth[i,];s=f["state"];m=f["life"];ok=m["eligible"];off=not s["at_source"] and ok
        check(public[i]==(b["seed"],b["ref"],b["swap"]) and b["world"]==210000+i and b["law"]==(i-1)%4 and
              (b["state"]["r"],b["state"]["s"],b["state"]["d"],b["state"]["step"])==(128,64,0,0),"foreign/nonblank birth")
        zero=saves[0,i,-1];pr=actions[i,-1,"EXPLORE"]
        chain(pr,b["state"],s,pin1=zero["bpin"])
        seen={n+1 for n,v in enumerate(b["scene"]["seen"]) if v}
        for c,r in pr:
            check(len(seen)<2,"continued external excursion after both items observed")
            seen.update(int(v) for v in r["view"]["cells"][2::4] if v in "12")
        check(seen=={n+1 for n,v in enumerate(f["scene"]["seen"]) if v} and ok==(len(seen)==2 and s["step"]>0) and
              m["prefix_done"] and not m["used"] and f["external_ended"] and m["prefix_steps"]==s["step"] and
              m["prefix_cost"]==s["cost"] and m["cut_r"]==s["r"]==128-s["cost"] and s["draws"]==0 and m["cut_at_source"]==s["at_source"] and
              zero["state"]==s and zero["life"]==m,"false scouting/changed cut")
        cnt["eligible"]+=int(ok);cnt["offsite"]+=int(off);cnt["low_offsite"]+=int(off and s["r"]<=64);cnt["adequate_offsite"]+=int(off and s["r"]>64)
        cnt["already_at_source"]+=int(s["at_source"] and len(seen)==2)
        ask=[dec[i,a]["seek"] for a in sorted(B)];z=dec[i,3]["estimate"]
        for a in B:
            d=dec[i,a];check((d["bpin"],d["epin"])==(zero["bpin"],zero["epin"]) and d["eligible"]==ok and d["state"]==s and d["rep"]==int(ask[a]) and
                              not d["draw_here_proposal"] and d["estimate"]==z,"not a common blind choice")
        cert=bool(z["route"] and z["source"] and s["r"]>=z["upper"]+1 and
                  128-s["step"]>=z["steps_hi"]+1 and z["q_lo"]>z["upper"]+1)
        check(not ask[0] and (not ask[1] or off and 0<s["r"]<128) and ask[2]==(ask[1] and s["r"]<=64) and
              ask[3]==(ask[2] and cert) and ask[4]==ask[3] and dec[i,3]["reason"]==dec[i,4]["reason"],"threshold/certification mismatch")
        item={"owner":i,"prefix":m["prefix_reason"],"natural_cut":{"eligible":ok,"at_source":s["at_source"],"step":s["step"],"cost":s["cost"],"R":s["r"],"xy":[s["x"],s["y"]]},"probe":probes[i],"estimate":z,"strategies":[],"physical":[]}
        eligible_sc=[]
        for a in (0,1,2):
            k=i,a
            if k not in keys:continue
            one=saves[1,i,a];three=saves[3,i,a];four=saves[4,i,a];r=maint[k];n=end[k];mm=r["life"];nn=n["life"]
            check(one["state"]==s and one["bpin"]==zero["bpin"] and one["epin"]==zero["epin"] and
                  one["life"]["used"] and declare[k]["base_body"]==zero["bpin"] and declare[k]["base_evidence"]==zero["epin"] and
                  declare[k]["base_life"]==zero["lpin"] and one["life"]["seek"]==(a>0),"fork not at same natural cut")
            ret=actions[i,a,"RETURN"];dr=actions[i,a,"DRAW"];prb=actions[i,a,"PROBE"]
            check(not (a==0 and (dr or ret)) and (not dr or a==1 and len(dr)==1 and (not ret or
                  (ret[-1][1]["phase"],ret[-1][1]["seq"])<(dr[0][0]["phase"],dr[0][0]["seq"]))),"C0 moved/duplicate or nonfinal draw")
            ss=r["state"];chain(ret+dr,s,ss,zero["bpin"],three["bpin"]);chain(prb,ss,n["state"],three["bpin"],four["bpin"])
            q=sum(t["q"] for _,t in dr);draws=sum(t["accepted"] for _,t in dr)
            rs=sum(t["accepted"] for _,t in ret);rc=sum(t["cost"] for _,t in ret)
            net=ss["r"]-s["r"];stage3_cost+=rc
            check(mm["used"] and mm["finished"] and not r["target_disclosed"] and r["actual_net_from_cut"]==net==q-rc-draws and
                  (mm["return_steps"],mm["return_cost"],mm["q"])==(rs,rc,q) and mm["drew"]==bool(draws) and
                  (not mm["reached"] or off and rs>0 and ss["at_source"]) and
                  mm["probe_target"]==0 and ss==three["state"] and mm==three["life"],"unsupported maintenance endpoint/net")
            if draws:check(mm["reached"] and mm["seek_reason"]=="RECOVERED" and ss["at_source"] and q>1 and dr[-1][1]["accepted"],"unearned recovery")
            t=wake[k];check(t["seq"]<reveal["seq"] and all(t[f] for f in ("open_refused","no_motor","same_body","same_life","same_evidence")) and
                           (t["bpin"],t["lpin"],t["epin"])==tuple(three[f] for f in ("bpin","lpin","epin")),"paid wake or second grant")
            check(n["object"]==probes[i] and n["grants"]==int(ok) and (k in grant)==ok and n["state"]==four["state"] and nn==four["life"] and nn["probe_done"] and nn["probe_target"]==(probes[i] if ok else 0),"probe and frozen target mismatch")
            if ok:check(grant[k]["state"]==ss and grant[k]["seen"] and grant[k]["object"]==probes[i] and grant[k]["local_return_goal_ended"],"task given to wrong state")
            else:check(not prb and n["status"]=="PREFIX_INELIGIBLE","ineligible silently received a task")
            if n["success"]:check(bool(prb) and prb[-1][1]["accepted"] and prb[-1][1]["action"]==3 and
                                  prb[-1][1]["pick"]==probes[i]==n["state"]["hand"] and n["status"]=="TARGET_IN_HAND","not an actual paid pickup")
            if a==1 and mm["reached"] and (not z["route"] or not (z["lower"]<=rc<=z["upper"] and z["steps_lo"]<=rs<=z["steps_hi"] and
                                                  (not draws or z["q_lo"]<=q<=z["q_hi"]))):violations.append({"owner":i,"reason":"reached_actual_outside_certificate","steps":rs,"cost":rc,"q":q})
            if a==1 and ask[3] and not(draws and net>0):violations.append({"owner":i,"reason":"certified_SEEK_without_positive_completion","net":net})
            for c,t in ret:
                if a==1 and t["accepted"] and not t["state"]["at_source"] and not t["state"]["terminal"] and t["state"]["r"]>0:
                    firsts.append((t["phase"],t["seq"],i,a,c,t));break
            eligible_sc.append(a)
            item["physical"].append({"scenario":a,"source_goal":mm["seek_reason"],"return_steps":rs,"return_charge":rc,"reached":mm["reached"],
                                     "gross_q":q,"net_from_cut":net,"beyond_cut_steps":n["state"]["step"]-s["step"],"beyond_cut_charge":n["state"]["cost"]-s["cost"],
                                     "later_status":n["status"],"true_pick":n["success"],"final_R":n["state"]["r"]})
        wet=(i,1);dry=(i,2);stay=(i,0);local=False;win=False;loss=False
        if wet in keys:
            # Independent paid physical routes, not projected or relabelled. Byte equality includes authority guard and native actor map.
            wr=actions[i,1,"RETURN"];rr=actions[i,2,"RETURN"]
            check(trace(wr)==trace(rr) and
                  all(c["state"]==d["state"] and c["view"]==d["view"] and r["state"]==s1["state"] and r["view"]==s1["view"] for (c,r),(d,s1) in zip(wr,rr)),"C2 did not physically follow the exact same return")
            dr=actions[i,1,"DRAW"];d3=saves[3,i,2];w3=saves[3,i,1]
            if dr:
                c0=dr[0][0];check(c0["before_pin"]==d3["bpin"] and c0["state"]==d3["state"] and c0["view"]==d3["view"] and c0["state"]["at_source"],"C2 different at DRAW boundary")
                if dr[0][1]["accepted"]:
                    check(w3["state"]["step"]==d3["state"]["step"]+1 and pose(w3["state"])==pose(d3["state"]) and
                          face(w3)==face(d3),"paid DRAW changed actual probe geometry")
                    local=specific(actions[i,1,"PROBE"],actions[i,2,"PROBE"],end[wet],end[dry])
            else:check(d3["bpin"]==w3["bpin"] and d3["state"]==w3["state"],"matched no-DRAW return diverged")
            win=bool(end[wet]["success"] and not end[stay]["success"])
            loss=bool(end[stay]["success"] and not end[wet]["success"])
        item["local_resource_effect"]=local;item["total_vs_stay"]={"win":win,"loss":loss}
        cnt["conditional_C_successes"]+=int(local);cnt["C1_vs_C0_win"]+=int(win);cnt["C1_vs_C0_loss"]+=int(loss)
        for a in sorted(B):
            d=dec[i,a];k=i,d["rep"];ms=maint[k];f1=end[k];yes=ask[a];l=ms["life"];n=ms["actual_net_from_cut"]
            received=l["drew"];pick=bool(f1["success"]);basepick=end[stay]["success"]
            cnts={"own_seeks":int(yes),"actual_arrivals":int(yes and l["reached"]),"draws":int(received),
                  "positive_net":int(received and n>0),"zero_net_draw":int(received and n==0),"negative_net_draw":int(received and n<0),
                  "ineffective_returns":int(yes and not(received and n>0)),"stranded":int(yes and l["seek_reason"] in ("STRANDED","RESOURCE","BLOCKED")),
                  "unnecessary_supply":int(received and basepick),"stock_used":l["q"],"return_charge":l["return_cost"],"return_steps":l["return_steps"],
                  "maintenance_charge":ms["state"]["cost"]-s["cost"],"maintenance_steps":ms["state"]["step"]-s["step"],
                  "net_from_cut":n,"true_pick":int(pick),"conditional_C":int(yes and local),
                  "total_win_vs_C0":int(pick and not basepick),"total_loss_vs_C0":int(not pick and basepick),
                  "physical_suffix_fee":f1["state"]["cost"]-s["cost"],"physical_suffix_steps":f1["state"]["step"]-s["step"]}
            agg[a].update(cnts)
            item["strategies"].append({"arm":a,"rep":k[1],"reason":d["reason"],"seek":yes,"phase_after":l["seek_reason"],"net":n,"own_history_bytes":d["policy_bytes"],"picked":pick})
        zrep.append(item)
    check(controls["PAID_RETURN",]["actual_cohort_fee"]==stage3_cost,"focused return cost control")
    if mkey:
        check(bool(firsts),"no actual in-flight action");ph,seq,i,a,c,t=min(firsts,key=lambda f:f[:2]);id_,ar=mkey
        ms=mid[0];re=resumed[0];m=saves[2,id_,ar]
        check((i,a)==mkey==(re["owner"],re["arm"]) and ph==2 and ms["seq"]==seq+1 and m["state"]==ms["state"]==t["state"]==re["state"] and
              m["lpin"]==re["life_pin"] and m["bpin"]==t["after_pin"] and ms["life"]["return_steps"]>=1 and ms["life"]["used"] and
              not ms["state"]["at_source"] and not ms["life"]["finished"] and re["no_reissue"] and re["old_pid_reaped"],"not first actual active debit fresh resume")
        # The next native pursuit action (or honest stop) starts after actual fresh open; no restored state credited as a paid action.
        suffix=[c for c,r in actions[i,a,"RETURN"]+actions[i,a,"DRAW"] if c["phase"]==3]
        if suffix:check(suffix[0]["before_pin"]==m["bpin"] and suffix[0]["state"]==m["state"] and suffix[0]["seq"]>re["seq"],"reissued/fake paused return")
        D=bool(suffix) # if there is no genuine next operation describe saved vs resumed action separately
    else:
        check(not firsts,"no fresh checkpoint for natural in-flight charge");D=False
    A=cnt["eligible"]>=16 and cnt["offsite"]>=12 and cnt["low_offsite"]>=4 and cnt["adequate_offsite"]>=4
    bpass=[a for a in (2,3) if agg[a]["own_seeks"]>=3 and agg[a]["draws"]>=3 and agg[a]["positive_net"]>=2 and (a!=3 or not violations)]
    all_rep_C=cnt["conditional_C_successes"]>=2
    coherent=[a for a in bpass if agg[a]["conditional_C"]>=2]
    C=bool(coherent)
    strategic=[a for a in coherent if agg[a]["total_win_vs_C0"]>agg[a]["total_loss_vs_C0"]]
    # Retention is owner-level (not a population average concealing different lost individuals).
    # Retain B2's later successes and observed reserve-specific rescues; demand actual reduction in ineffective returns or avoidable supply.
    retained=all(not it["strategies"][2]["picked"] or it["strategies"][3]["picked"] for it in zrep)
    keep_rescues=all(not (it["local_resource_effect"] and it["strategies"][2]["seek"]) or it["strategies"][3]["seek"] for it in zrep)
    reduces=agg[3]["ineffective_returns"]<agg[2]["ineffective_returns"] or agg[3]["unnecessary_supply"]<agg[2]["unnecessary_supply"]
    simpler=not(A and 3 in bpass and C and D and not violations and retained and keep_rescues and reduces)
    summary={"stage":"GNLE19","provisional_until_independent_raw_audits":True,
      "classification":"INSUFFICIENT_OFFSOURCE_MAINTENANCE_SOURCE" if not A else "NO_BOUNDED_AUTONOMOUS_PURSUIT_GATE" if not bpass else
      "LOCAL_EFFECT_NOT_MATCHED_TO_GATE_B_POLICY" if all_rep_C and not C else "NO_MATCHED_RESOURCE_SPECIFIC_PICK_GATE" if not C else "NO_VERIFIED_ACTIVE_RESTART" if not D else
       "LOCAL_RESOURCE_RECOVERY_ONLY" if not strategic else "BOUNDED_PURSUIT_AND_PAIRED_PROBE_ADVANTAGE",
      "A":{"met":A,"owners":24,**{k:cnt[k] for k in ("eligible","offsite","low_offsite","adequate_offsite","already_at_source")}},
      "B":{"assessable":A,"met":bool(A and bpass),"strategies_meeting_numeric_gate":bpass},
      "C":{"assessable":bool(A and bpass),"met":bool(A and bpass and C),"all_reps_descriptive_C1_over_matched_C2":cnt["conditional_C_successes"],"all_reps_numeric_threshold_only":all_rep_C,
           "separately_total_C1_over_stay":cnt["C1_vs_C0_win"],"separately_total_stay_over_C1":cnt["C1_vs_C0_loss"],
           "distinct_rescued_owners":[it["owner"] for it in zrep if it["local_resource_effect"]],
           "per_B2_B3_local_count":[agg[a]["conditional_C"] for a in (2,3)], "same_strategy_B_and_C":coherent, "same_strategy_net_total_probe_advantage":strategic},
      "D":{"status":"VERIFIED" if D else "UNVERIFIED","actual_mid":mkey,"fresh_PIDs":[pid[i] for i in range(1,5)]},
      "E":{"comparison":"PREFER_SIMPLE_B2" if simpler else "BOUNDED_B3_CANDIDATE_FOR_PRIMARY_REVIEW","retains_B2_pick_owners":retained,
           "retains_B2_local_rescues":keep_rescues,"has_actual_waste_reduction":reduces,"certificate_violations":violations,
           "history_only_bytes":[dec[1,a]["policy_bytes"] for a in sorted(B)],"common_life_evidence_wire_bytes":[saves[0,1,-1]["life_bytes"],saves[0,1,-1]["e_bytes"]],
           "common_added_resident_bytes":saves[0,1,-1]["decision_ram"],"all_B_summaries":[dict(a) for a in agg],
           "B3_bound_work_on_all_cuts_once":{"neighbor_tests":sum(x["estimate"]["work"] for x in zrep),"distance_array_slots_scanned":sum(x["estimate"]["scans"] for x in zrep)}},
      "physical_unique_including_controls":dict(tally),"seven_controls":[controls[k] for k in sorted(controls)],"owners":zrep}
    print(json.dumps(summary,sort_keys=True,indent=2))

if __name__=="__main__":
    check(len(sys.argv)==2,"SCORE.py NATIVE_RAW")
    main(Path(sys.argv[1]))

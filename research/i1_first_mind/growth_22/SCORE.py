#!/usr/bin/env python3
"""Receipt-only GNLE20 evaluator. Never loads actors or produces a world."""
import collections as co
import json,struct,sys
from pathlib import Path
def ck(v,s):
    if not v:raise ValueError(s)
def one(v,s):
    ck(len(v)==1,s);return v[0]
def key(rows,*fields):
    d={}
    for r in rows:
        k=tuple(r[f] for f in fields);ck(k not in d,"duplicate "+str(k));d[k]=r
    return d
def fnv(data):
    h=14695981039346656037
    for b in data:h=((h^b)*1099511628211)&0xffffffffffffffff
    return h
def good(s):
    return 0<=s["r"]<=128 and 0<=s["s"]<=64 and s["cost"]==s["d"]>=0 and s["r"]+s["s"]+s["d"]==192 and 0<=s["step"]<=128 and 0<=s["draws"]<=2
def pose(s):return tuple(s[k] for k in ("x","y","dir","hand"))
def rows(f):
    return [list(map(int,l.split("\t"))) for l in f.read_text().splitlines()]
def chain(acts,s,t,h=None,k=None):
    for c,r in acts:
        ck(c["state"]==s and (h is None or c["before_pin"]==h),"physical ancestral discontinuity");s=r["state"];h=r["after_pin"]
    ck(s==t and (h is None or k is None or h==k),"physical endpoint differs")
def wire(folder,r):
    i,a,s=(r[x] for x in ("owner","arm","stage"));w=(folder/f"joint{s}-{a+1}-{i}.bin").read_bytes()
    sizes=struct.unpack_from("<8Q",w,8)
    ck(w[:8]==b"GN20JNT\x01" and sizes[:4]==(i,220000+i,s,a+1) and tuple(r[k] for k in ("body_bytes","life_bytes","e_bytes","we_bytes"))==sizes[4:]
       and 80+sum(sizes[4:])==len(w)==r["bytes"]<=16384 and r["new_ram"]<=1024 and sizes[5]+sizes[7]<=1024,"joint bytes/budget")
    parts=[];at=72
    for n in sizes[4:]:parts.append(w[at:at+n]);at+=n
    b,l,e,z=parts
    ck(b[:4]==b"GBO8" and b[24]==r["guard"] and fnv(b[26:-8])==r["physical_pin"] and struct.unpack_from("<IQQ",b,4)==(1,i,220000+i),"body wire owner")
    for q,magic in ((l,b"GSL0"),(e,b"PCE1"),(z,b"GWE1")):
        ck(q[:4]==magic and struct.unpack_from("<BQQ",q,4)==(1,i,220000+i),"foreign evidence")
    for p in [w]+parts:ck(fnv(p[:-8])==int.from_bytes(p[-8:],"little"),"wire checksum")
    ck(tuple(r[k] for k in ("wire","bpin","lpin","epin","wepin"))==tuple(fnv(p) for p in [w]+parts),"joint raw hash")
    ck((e[21],e[22])==(z[21],z[22])==(r["state"]["step"],r["state"]["cost"]) and (not r["state"]["at_source"] or e[23]==r["state"]["s"]),"own observations cut")
    return parts
def index(p):return (p[1]+12)*25+p[0]+12
def position(i):return [i%25-12,i//25-12]
def main(out):
    phs={};by=co.defaultdict(list);pid={}
    ck(sum(p.stat().st_size for p in out.iterdir() if p.is_file())<=64*1024**2,"raw bytes")
    for p,cap in enumerate((12,8,16,18),1):
        f=out/f"p{p}.jsonl";ck(f.stat().st_size<=cap*1024**2,"phase raw cap")
        phs[p]=[json.loads(x) for x in f.read_text().splitlines()];pid[p]=one(list({x["pid"] for x in phs[p]}),"one PID")
        for i,r in enumerate(phs[p],1):
            ck(r["phase"]==p and r["seq"]==i,"row order");by[p,r["type"]].append(r)
        n=one(by[p,"end"],"one end");ck(list(map(int,(out/f"p{p}.done").read_text().split("\t")))==[pid[p],n["actions"],n["charge"]] and n["own_max"]<=65536,"phase markers")
        ck(sorted((r["old_phase"],r["old"],r["reaped"]) for r in by[p,"predecessor"])==[(j,pid[j],1) for j in range(1,p)],"predecessor not reaped")
    ck(len(set(pid.values()))==4,"fresh process")
    ids=set(range(1,25))
    pub={r[0]:r[1:] for r in rows(out/"public.tsv")};ranks={r[0]:r[1:] for r in rows(out/"ranks.tsv")}
    jobs={w:{r[0]:r[1:] for r in rows(out/f"W{w}.tsv")} for w in (1,2)}
    ass={w:{r[0]:r[1:] for r in rows(out/f"strategies{w}.tsv")} for w in (1,2)}
    ck(set(pub)==set(ranks)==ids and len({r[0] for r in pub.values()})==24 and all(set(j)==ids for j in [*jobs.values(),*ass.values()]),"full 24-cohort input")
    decisions=key(by[1,"decision"]+by[3,"decision"],"window","owner","arm")
    ck(set(decisions)=={(w,i,a) for w in (1,2) for i in ids for a in range(5)},"full decision seal")
    for w,p,t in ((1,1,"first_sealed"),(2,3,"second_sealed")):
        seal=one(by[p,t],"one global decision seal");ck(seal["decisions"]==120 and all(d["seq"]<seal["seq"] and not d["external_active"] and not d["future_task_visible"] for d in by[p,"decision"]),"early maintenance")
        if w==2:ck(all(d["seq"]>seal["seq"] for d in by[p,"commit"] if d["work"]=="M2"),"second windows began before global seal")
    ss=one(by[3,"second_windows_ended"],"second windows seal");reveal=one(by[4,"W2_revealed"],"W2 reveal")
    ck(ss["W2_grants"]==0 and all(not (r.get("work")==2 and r["type"]=="work_grant") and r["type"]!="W2_revealed" for p in (1,2,3) for r in phs[p]),"W2 leaked")
    b=key(by[1,"birth"],"owner");cut=key(by[1,"cut"],"owner")
    allsave=key(sum((by[p,"save"] for p in phs),[]),"stage","owner","arm")
    saved={k:wire(out,r) for k,r in allsave.items()}
    for op in sum((by[p,"reopen"] for p in phs),[]):
        old=allsave[op["stage"],op["owner"],op["arm"]];ck(all(op[f]==old[f] for f in ("wire","bpin","lpin","epin","wepin","physical_pin","state","life","scene","view","guard")),"fresh reopen mutated")
    for r in by[4,"reopen"]:ck(r["seq"]<reveal["seq"],"reveal before all actual reopens")
    reps={w:{(i,a) for i in ids for a in ass[w][i]} for w in (1,2)}
    ck(set(allsave)=={(0,i,-1) for i in ids}|{(s,i,a) for s in (1,2) for i,a in reps[1]}|{(s,i,a) for s in (3,4,5) for i,a in reps[2]},"missing branch originals")
    pe=key(by[2,"work_end"]+by[3,"work_end"]+by[4,"work_end"],"work","owner","arm")
    gr=key(by[2,"work_grant"]+by[3,"work_grant"]+by[4,"work_grant"],"work","owner","arm")
    me=key(by[2,"maintenance_end"]+by[3,"maintenance_end"],"window","owner","arm")
    work_images=key(sum((by[p,"work_wire"] for p in phs),[]),"work","owner","arm")
    ck(set(work_images)==set(gr),"missing work controller original")
    for k,r in work_images.items():
        data=(out/r["file"]).read_bytes()
        ck(data[:4]==b"GWK1" and len(data)==r["bytes"]==46 and fnv(data)==r["pin"] and fnv(data[:-8])==int.from_bytes(data[-8:],"little"),"settled work wire evidence")
    expected={(w,i,a) for w in (1,2) for i,a in reps[w]}
    ck(set(pe)==set(me)==expected,"all physical work & maintenance rep ends")
    acts=co.defaultdict(list);account=co.Counter()
    for ph in phs:
        cs=by[ph,"commit"];rr=by[ph,"receipt"];ck(len(cs)==len(rr),"receipt pair count")
        for c,r in zip(cs,rr):
            i,a,act,w=(c[k] for k in ("owner","arm","action","work"));x,y=c["state"],r["state"];q=r["q"];fee=r["cost"]
            ck(c["seq"]+1==r["seq"] and (i,a,act,w)==tuple(r[k] for k in ("owner","arm","action","work")) and good(x) and good(y),"receipt binding/conservation")
            ck((ph==1 and a==-1 and w=="W0" and act in (0,1,2)) or (ph in (2,3) and (i,a) in reps[1] and w in ("M1","W1") and act in ((0,1,2,6) if w=="M1" else (0,1,2,3,4))) or
               (ph==3 and (i,a) in reps[2] and w=="M2" and act in (0,1,2,6)) or (ph==4 and (i,a) in reps[2] and w=="W2" and act in (0,1,2,3,4)),"unauthorized act")
            if r["accepted"]:
                ck(r["code"]=="PAID" and y["step"]==x["step"]+1 and 0<fee<=6 and y["cost"]==x["cost"]+fee and y["r"]==x["r"]-fee+q and y["s"]==x["s"]-q,"native payment")
                if act==6:ck(x["at_source"] and not x["hand"] and fee==1 and q==min(32,x["s"],129-x["r"])>1 and pose(x)==pose(y) and y["draws"]==x["draws"]+1,"illegal supply")
                else:ck(q==0 and y["draws"]==x["draws"],"unknown resource")
            else:
                expected_guard=1 if r["code"]=="RESOURCE" else 2 if r["code"]=="ILLEGAL" and act==6 and not x["terminal"] else c["guard_before"]
                ck(not fee and not q and x==y and c["physical_before"]==r["physical_after"] and c["view"]==r["view"] and r["code"]!="PAID" and
                   r["guard_after"]==expected_guard and (expected_guard!=c["guard_before"] or c["before_pin"]==r["after_pin"]),"denial physically moved")
            acts[i,a,w].append((c,r))
        aa=sum(x["accepted"] for x in rr);cc=sum(x["cost"] for x in rr)
        ck((aa,cc,len(rr))==(by[ph,"end"][0]["actions"],by[ph,"end"][0]["charge"],int((out/f"p{ph}-attempts.tsv").read_text())),"actual action count")
        account.update(paid=aa,charge=cc,attempts=len(rr))
    ck(account["paid"]<=account["attempts"]<=18432,"total activity cap")
    counters=[co.Counter() for _ in range(5)];summary=[];ct=co.Counter();violations=[]
    for i in sorted(ids):
        birth=b[i,];c=cut[i,];orig=allsave[0,i,-1];st=c["state"]
        ck(pub[i]==[birth[k] for k in ("seed","ref","swap")] and (birth["state"]["r"],birth["state"]["s"],birth["state"]["step"])==(128,64,0),"actual blank owner")
        chain(acts[i,-1,"W0"],birth["state"],st,k=orig["bpin"])
        seen={j+1 for j,v in enumerate(birth["scene"]["seen"]) if v}
        for x,y in acts[i,-1,"W0"]:
            ck(len(seen)<2,"W0 artificial paid filler");seen.update(int(v) for v in y["view"]["cells"][2::4] if v in "12")
        complete=len(seen)==2 and st["step"]>0
        ck(complete==c["life"]["eligible"] and c["life"]["prefix_steps"]==st["step"] and c["life"]["prefix_cost"]==st["cost"],"W0 eligibility")
        # Reconstruct actual sorted common own-map destination list from frozen evidence, no hidden world.
        _,_,ev,we=saved[0,i,-1];stations=struct.unpack_from("<2H",we,23);blocked={312,*stations,*map(index,c["scene"]["objects"])}
        terrain=ev[27:-8]
        candidates=[k for k in range(625) if k not in blocked and ((terrain[k//2]>>(4*(k%2)))&15)>=2]
        eligible=complete and len(candidates)>=2
        if eligible:
            rank=ranks[i];d1=candidates.pop(rank[1]%len(candidates));d2=candidates[rank[2]%len(candidates)]
            a=1+rank[0]%2
            ck(jobs[1][i]==[a]+position(d1) and jobs[2][i]==[3-a]+position(d2),"not prospective common destination rank")
        else:ck(jobs[1][i]==jobs[2][i]==[0,0,0],"ineligible substituted work")
        ck(c["pair"]==eligible,"pair eligibility")
        ct["W0_complete"]+=int(complete);ct["pair"]+=int(eligible)
        report={"owner":i,"W0_complete":complete,"pair":eligible,"tasks":[jobs[1][i],jobs[2][i]],"arms":[]}
        for w in (1,2):
            for a in set(ass[w][i]):
                old=allsave[1 if w==1 else 3,i,a];pre=old["state"];parent=orig if w==1 else allsave[2,i,a//2]
                ck(all(old[k]==parent[k] for k in ("bpin","lpin","epin","wepin","state")),"branch shared state altered")
                ma=me[w,i,a];wep=pe[w,i,a];msa=ma["state"];fin=wep["state"];finalsave=allsave[2 if w==1 else 5,i,a]
                m=acts[i,a,"M"+str(w)];q=acts[i,a,"W"+str(w)]
                chain(m,pre,msa,old["bpin"]);chain(q,msa,fin,None,finalsave["bpin"])
                ck(good(fin) and fin==finalsave["state"] and ma["future_task_visible"]==False and wep["target"]==jobs[w][i][0] and wep["dest"]==jobs[w][i][1:],"physical job mismatch")
                dr=[(x,y) for x,y in m if y["accepted"] and x["action"]==6]
                ck(len(dr)<=1 and ma["draws"]==len(dr) and ma["q"]==sum(y["q"] for _,y in dr) and ma["cost"]==msa["cost"]-pre["cost"] and ma["steps"]==msa["step"]-pre["step"] and ma["net"]==msa["r"]-pre["r"]==ma["q"]-ma["cost"],"window net")
                if dr:ck(ma["kind"]==("LOCAL_DRAW" if pre["at_source"] else "SEEK_DRAW") and (pre["at_source"] and len(m)==1 or not pre["at_source"] and len(m)>1),"local return miscredit")
                if w==2:ck(allsave[4,i,a]["state"]==msa,"W2 snapshot did not preserve end")
                if wep["granted"]:
                    g=gr[w,i,a];ck(g["state"]==msa and g["target"]==jobs[w][i][0] and g["dest"]==jobs[w][i][1:],"wrong frozen task")
                else:ck(not q and (w,i,a) not in gr,"unsupported grant")
                if wep["success"]:
                    drops=[(x,y) for x,y in q if y["drop"]==wep["target"] and y["accepted"]];picks=[(x,y) for x,y in q if y["pick"]==wep["target"] and y["accepted"]]
                    ck(len(picks)==len(drops)==1 and q[-1]==drops[0] and fin["hand"]==0 and finalsave["scene"]["objects"][wep["target"]-1]==wep["dest"],"not actual legal relocation")
                if wep["reason"]=="RESOURCE":ck(q and not q[-1][1]["accepted"] and q[-1][1]["code"]=="RESOURCE","false resource failure")
                if fin["hand"] and not wep["success"]:
                    ck(not any(y["accepted"] and y["drop"] for _,y in q),"held failure discarded native object")
        for a in range(5):
            r1=ass[1][i][a];r2=ass[2][i][a];d1=decisions[1,i,a];d2=decisions[2,i,a];m1=me[1,i,r1];m2=me[2,i,r2];w1=pe[1,i,r1];w2=pe[2,i,r2]
            ck((d1["rule"],d2["rule"])==([0,3,2,3,0][a],[0,0,2,3,3][a]) and r1==int(d1["affirmative"]) and r2==2*r1+int(d2["affirmative"]) and d2["old_rep"]==r1,"unproved arm mapping")
            for w,d,pre in ((1,d1,orig),(2,d2,allsave[2,i,r1])):
                ck(all(d[k]==pre[k] for k in ("state","bpin","lpin","epin","wepin")),"decision on a different joint")
                if d["rule"]==0:ck(not d["affirmative"],"B0/stay sought")
                if d["affirmative"]:
                    s=d["state"];z=d["estimate"];ck(d["eligible"] and s["r"]<=64 and s["r"]>=1 and not s["hand"] and d["seek"]!=d["local"] and d["local"]==s["at_source"],"threshold/local eligibility")
                    if d["rule"]==3 and d["seek"]:ck(z["route"] and z["source"] and s["r"]>=1+z["upper"] and 128-s["step"]>=1+z["steps_hi"] and z["q_lo"]>z["upper"]+1,"uncertified B3")
            for w,d,m in ((1,d1,m1),(2,d2,m2)):
                if d["rule"]==3 and d["affirmative"] and (m["q"]<=0 or m["net"]<=0):violations.append([i,a,w,"conservative_nonpositive_completion"])
            ctr=counters[a];both=w1["success"] and w2["success"];q1=m1["q"];q2=m2["q"]
            ctr.update(W1_success=int(w1["success"]),W2_success=int(w2["success"]),both=int(both),window2_record=int(m2["opened"]),
                       window2_after_success=int(m2["opened"] and w1["success"]),window2_after_real_W1_grant=int(m2["opened"] and w1["granted"]),window2_executable=int(m2["opened"] and d2["eligible"]),window2_low=int(m2["opened"] and d2["state"]["r"]<=64),window2_low_after_W1_grant=int(m2["opened"] and w1["granted"] and d2["state"]["r"]<=64),
                       window2_low_after_success=int(m2["opened"] and d2["state"]["r"]<=64 and w1["success"]),
                       after_success_seek_draw_positive=int(w1["success"] and m2["kind"]=="SEEK_DRAW" and m2["net"]>0),
                       after_success_positive_any=int(w1["success"] and q2>0 and m2["net"]>0),first_maint_then_new_window=int(q1>0 and w1["success"] and m2["opened"]),
                       two_draws_same_life=int(q1>0 and q2>0),W1_resource=int(w1["reason"]=="RESOURCE"),W2_resource=int(w2["reason"]=="RESOURCE"),
                       stock_used=q1+q2,M1_charge=m1["cost"],M2_charge=m2["cost"],M1_steps=m1["steps"],M2_steps=m2["steps"],
                       net_maintenance=m1["net"]+m2["net"],stranded=int(w1["reason"] in ("RESOURCE","WRONG_HAND") or w2["reason"] in ("RESOURCE","WRONG_HAND")),
                       final_R=w2["state"]["r"],full_charge=w2["state"]["cost"],local_draws=int(m1["kind"]=="LOCAL_DRAW")+int(m2["kind"]=="LOCAL_DRAW"),
                       seek_draws=int(m1["kind"]=="SEEK_DRAW")+int(m2["kind"]=="SEEK_DRAW"))
            report["arms"].append({"arm":a,"first_rep":r1,"second_rep":r2,"W1":w1,"W2":w2,"M1":m1,"M2":m2,"both":both})
        a0,a1,_,a3,_=report["arms"]
        ck(a1["first_rep"]==a3["first_rep"] and ass[1][i][0]==ass[1][i][4],"B1/B3 not exact first causal state")
        c3=(a3["W1"]["success"] and a1["W1"]["success"] and a1["W2"]["reason"]=="RESOURCE" and a3["W2"]["success"] and a3["M2"]["q"]>0 and a3["M2"]["net"]>0)
        ct["C"]+=int(c3);ct["D_gain"]+=int(a3["both"] and not a0["both"]);ct["D_loss"]+=int(a0["both"] and not a3["both"]);report["C_real"]=c3
        summary.append(report)
    # Exact stage2 checkpoint from first actual qualifying B3 W1 in process order.
    mid=one(by[2,"process_cut"],"mid cursor");mk=(mid["mid_owner"],mid["mid_rep"])
    ck(tuple(map(int,(out/"cursor.tsv").read_text().split("\t")))==mk,"cursor mismatch")
    eligible_mids=[(r["phase"],r["seq"],r["owner"],r["arm"]) for r in pe.values() if r["work"]==1 and r["success"] and r["arm"]==ass[1][r["owner"]][3]]
    if mk!=(0,0):
        c=one(by[2,"first_B3_work_cut"],"first real cut");r=one(by[3,"resume_B3"],"fresh B3")
        s=allsave[(2,)+mk];ck(min(eligible_mids)[2:]==mk==(c["owner"],c["arm"])==(r["owner"],r["arm"]) and r["no_reissue"] and r["lpin"]==s["lpin"] and
           c["state"]==r["state"]==s["state"] and c["life"]==r["life"]==s["life"] and s["life"]["windows"]==1 and s["life"]["work_records"][0]["completed"],"not first real complete W1 resume")
        E=True
    else:ck(not eligible_mids and not by[3,"resume_B3"],"missing actual planned reopen");E=False
    # Seven focused controls, actual cohort where available, not fabricated evidence.
    control={}
    control["unfinished_no_new_window"]=bool(one(by[1,"unfinished_control"],"W0 control")["pass"] and all(x["pass"] for p in (2,3,4) for x in by[p,"active_work_control"]))
    control["duplicate_event"]=all(x["pass"] for p in (2,3,4) for x in by[p,"duplicate_work_control"]) and any(by[p,"duplicate_work_control"] for p in (2,3,4))
    control["same_window_no_repeat_draw"]=all(x["pass"] for p in (2,3) for x in by[p,"window_wake"])
    control["depleted_stock_persists"]=all(allsave[2,i,a//2]["state"]["s"]==allsave[3,i,a]["state"]["s"] and allsave[5,i,a]["state"]["s"]<=allsave[3,i,a]["state"]["s"] for i,a in reps[2])
    control["unused_opportunity_not_banked"]=all(m["q"]<=32 and (m["seek"] or m["q"]==0) for m in me.values())
    control["repeated_wake_inert"]=len(by[4,"final_wake"])==len(reps[2]) and all(r["pass"] for r in by[4,"final_wake"])
    held=[w for w in pe.values() if not w["success"] and w["state"]["hand"]]
    control["held_failure_no_forced_drop"]=bool(held) and all((w["work"]==2 or all(allsave[5,w["owner"],a]["state"]["hand"]==w["state"]["hand"] for i,a in reps[2] if i==w["owner"] and a//2==w["arm"])) for w in held)
    ck(all(control[k] for k in ("unfinished_no_new_window","same_window_no_repeat_draw","depleted_stock_persists","unused_opportunity_not_banked","repeated_wake_inert")),"control failed")
    A3=counters[3];A=ct["W0_complete"]>=16 and ct["pair"]>=12 and A3["window2_after_real_W1_grant"]>=8 and A3["window2_low_after_W1_grant"]>=4
    B=A and A3["window2_after_success"]>=4 and A3["after_success_positive_any"]>=2 and A3["first_maint_then_new_window"]>=1 and not violations
    Cn=ct["C"]>=2;Dn=ct["D_gain"]>=3 and ct["D_loss"]<=1;C=A and B and Cn;D=A and B and C and Dn
    simpler="B3_CANDIDATE" if B and C and D and E else "NO_B3_EFFICACY_CLAIM"
    if counters[2]["both"]==A3["both"] and counters[2]["full_charge"]<=A3["full_charge"]:simpler="PREFER_SIMPLER_B2"
    if all(counters[a]["both"]<counters[0]["both"] for a in (1,2,3,4)):simpler="PREFER_B0_NO_ACTIVE_ADVANTAGE"
    result={"stage":"GNLE20","provisional_until_independent_raw_audits":True,"classification":"INSUFFICIENT_MULTIWINDOW_SOURCE" if not A else "NO_SUSTAINED_MAINTENANCE_EFFICACY" if not (B and C and D and E) else "BOUNDED_SUSTAINED_ACTIVITY",
      "A":{"met":A,"W0_complete":ct["W0_complete"],"eligible_pairs":ct["pair"],"B3_window2_record":A3["window2_record"],"B3_low_at_window2":A3["window2_low"],"after_real_W1_grant_windows":A3["window2_after_real_W1_grant"],"after_real_W1_grant_low":A3["window2_low_after_W1_grant"],"executable_windows":A3["window2_executable"],"after_success_windows":A3["window2_after_success"],"after_success_low":A3["window2_low_after_success"]},
      "B":{"assessable":A,"met":B,"after_success_positive":A3["after_success_positive_any"],"after_success_positive_seek_draw":A3["after_success_seek_draw_positive"],"first_maint_success_new_window":A3["first_maint_then_new_window"],"actual_two_draws_same_life":A3["two_draws_same_life"]},
      "C":{"met":C,"assessable":B,"numeric_threshold_only":Cn,"matched_real_B3_B1_rescues":ct["C"],"owners":[r["owner"] for r in summary if r["C_real"]]},
      "D":{"met":D,"numeric_threshold_only":Dn,"B3_gain_vs_B0":ct["D_gain"],"B3_loss_vs_B0":ct["D_loss"],"policy_comparison":simpler},
      "E":{"status":"VERIFIED" if E else "UNVERIFIED","mid":mk,"PIDs":pid},"controls":{k:("PASS" if v else "UNVERIFIED_NO_NATURAL_WITNESS") for k,v in control.items()},
      "actual_nonzero_stock_carried_into_second_window":sum(allsave[3,i,a]["state"]["s"]<64 for i,a in reps[2]), "held_failure_witnesses":len(held), "certificate_violations":violations,"all_arm_totals":[dict(a) for a in counters],"actual_native":dict(account),"owners":summary}
    print(json.dumps(result,sort_keys=True,indent=2))
if __name__=="__main__":
    ck(len(sys.argv)==2,"SCORE.py NATIVE_RAW");main(Path(sys.argv[1]))

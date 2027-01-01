#!/usr/bin/env python3
"""GNLE18 prospective gates; physical receipts only. No rerun/sampling/policy execution."""
import collections, json, struct, sys
from pathlib import Path

def check(b, msg):
    if not b:
        raise ValueError(msg)
def only(xs, name):
    check(len(xs)==1, name)
    return xs[0]
def fnv(data):
    h=14695981039346656037
    for x in data: h=((h^x)*1099511628211)&0xffffffffffffffff
    return h
def validate_wire(out,k,stage,r):
    i,a=k
    data=(out/f"cut{stage}-{i}-{a+1}.bin").read_bytes()
    check(len(data)==r["bytes"]<=16384 and len(data)>=64 and data[:8]==b"GN18CUT\x01","bad saved outer file")
    owner,world,phase,arm,n,m=struct.unpack_from("<6Q",data,8)
    check((owner,world,phase,arm,n,m)==(i,200000+i,stage,a+1,r["body_bytes"],r["mind_bytes"]) and n+m+64==len(data),"bad saved body/mind fold")
    body=data[56:56+n]
    check(len(body)>=42 and body[:4]==b"GBO8" and struct.unpack_from("<IQQ",body,4)==(1,i,200000+i) and body[24]==r["guard"] and fnv(body[26:-8])==r["physical_pin"] and fnv(body[:-8])==struct.unpack_from("<Q",body,len(body)-8)[0],"physical checkpoint/guard binding")
    check(struct.unpack_from("<Q",data,len(data)-8)[0]==fnv(data[:-8]) and
          (r["wire"],r["bpin"],r["mpin"])==(fnv(data),fnv(data[56:56+n]),fnv(data[56+n:-8])),"saved checkpoint bytes not bound")
def main(out):
    rows = {}
    by = collections.defaultdict(list)
    def keyed(event, p, names):
        d = {}
        for r in by[(p,event)]:
            k = tuple(r[n] for n in names)
            check(k not in d,"duplicate "+event)
            d[k]=r
        return d
    for p in (1,2,3):
        f=out/f"p{p}.jsonl"
        check(f.stat().st_size <= (6 if p==2 else 12)*1024**2,"raw phase cap")
        rows[p]=[json.loads(line) for line in f.read_text().splitlines()]
        for i,r in enumerate(rows[p],1):
            check(r['phase']==p and r['seq']==i,"row sequence")
            by[(p,r['type'])].append(r)
    pid=[only(list({r["pid"] for r in rows[p]}),"one real phase pid") for p in (1,2,3)]
    check(len(set(pid))==3,"not three new processes")
    for p in (2,3):
        check(sorted((r['old_phase'],r['old'],r['reaped']) for r in by[p,"predecessor"]) ==
              [(q,pid[q-1],1) for q in range(1,p)],"no reaped predecessor")
    zz=set(range(1,25));aa=set(range(5))
    birth=keyed("birth",1,["owner"]);cut=keyed("cut",1,["owner"])
    dec=keyed("decision",2,["owner","arm"]);maint=keyed("maintained",2,["owner","arm"])
    finish=keyed("probe_end",3,["owner","arm"]);grant=keyed("probe_grant",3,["owner","arm"])
    save1=keyed("save1",1,["owner","arm"]);open1=keyed("reopen1",2,["owner","arm"])
    save2=keyed("save2",2,["owner","arm"]);open2=keyed("reopen2",3,["owner","arm"])
    check(set(birth)==set(cut)=={(i,) for i in zz} and set(dec)=={(i,a) for i in zz for a in aa},"missing formal owners/choices")
    check(len({r["seed"] for r in birth.values()})==24,"seed duplicated")
    sealed=only(by[2,"all_sealed"],"one decision seal")
    check(len(dec)==sealed["count"]==120 and sealed["probes_read"]==0 and
          all(not d["external_work"] and d["seq"]<sealed["seq"] and d["sealed_mind"]["used"] for d in dec.values()) and
          all(r["seq"]>sealed["seq"] for r in by[2,"commit"]),"probe or maintenance before sealing")
    reveal=only(by[3,"all_reopened_probe_revealed"],"one prospective probe reveal")
    check(not any(r["type"]=="probe_grant" for p in (1,2) for r in rows[p]) and
          all(r["seq"]>reveal["seq"] for r in list(grant.values())+list(finish.values())),"premature work grant")
    check(set(save1)==set(open1)=={(i,-1) for i in zz} and set(maint)==set(save2)==set(open2)==set(finish),"physical cohorts differ")
    targets={int(f[0]):int(f[1]) for f in (s.split('\t') for s in (out/"revealed.tsv").read_text().splitlines())}
    check(set(targets)==zz and list(targets.values()).count(1)==12 and list(targets.values()).count(2)==12,"balanced probe")
    for group in (birth.values(),cut.values(),maint.values(),finish.values()):
        for r in group: check(valid(r["state"]),"state not conserved")
    crit=("world","wire","bpin","mpin","guard","physical_pin","state","mind","scene","view")
    for x,y in ((save1,open1),(save2,open2)):
        for k in x:
            check(all(x[k][v]==y[k][v] for v in crit),"fresh physical/memory reopen mismatch")
            check(0<x[k]["bytes"]<=16384 and x[k]["mind_ram"]<=1024 and x[k]["mind_bytes"]<=1024,"memory cap")
    final=keyed("final_save",3,["owner","arm"])
    check(set(final)==set(finish) and all(final[k]["state"]==finish[k]["state"] and final[k]["mind"]==finish[k]["mind"] and final[k]["seq"]>finish[k]["seq"] for k in finish),"lost or changed terminal checkpoint")
    for stage,images in ((1,save1),(2,save2),(3,final)):
        for k,r in images.items():validate_wire(out,k,stage,r)
    check(all(r["seq"]<reveal["seq"] for r in open2.values()),"probe before post-maintenance reopen")
    wakes=keyed("recovery_wake",3,["owner","arm"])
    check(set(wakes)==set(open2) and all(not x["new_work"] and x["paid"]==0 and x["seq"]<reveal["seq"] for x in wakes.values()),"reopened window not closed")
    actions=collections.defaultdict(list)
    for ph,work in ((1,"EXCURSION"),(2,"IDLE_WINDOW"),(3,"PROBE")):
        cmds=by[ph,"commit"]; receipts=by[ph,"receipt"]
        check(len(cmds)==len(receipts),"unpaired native row")
        for c,r in zip(cmds,receipts):
            i,a,act=c['owner'],c['arm'],c['action']
            check(i in zz and c['seq']+1==r['seq'] and (i,a,act,work)==(r['owner'],r['arm'],r['action'],r['work']) and c['work']==work,"receipt binding")
            x,y=c['state'],r['state'];ok=r['accepted'];fee=r['cost'];q=r['q']
            check(valid(x) and valid(y) and c['view']['remaining']==128-x['step'] and r['view']['remaining']==128-y['step'],"clock/conservation")
            if ok:
                check(r['code']=="PAID" and fee>0 and y['step']==1+x['step'] and y['d']-x['d']==fee,"paid tick/fee")
                if act==6:
                    check(ph==2 and x['at_source'] and x['hand']==0 and not x['terminal'] and x['r']>=1 and
                          q==min(32,x['s'],128-x['r']+1) and q>1 and fee==1 and y['draws']==x['draws']+1 and
                          y['s']==x['s']-q and y['r']==x['r']-1+q and pose(x)==pose(y),"invalid transfer")
                else:
                    check(ph!=2 and 0<=act<=4 and q==0 and y['draws']==x['draws'] and y['s']==x['s'] and y['r']==x['r']-fee,"ordinary subsidy/double debit")
            else:
                expect=1 if r['code']=="RESOURCE" else (2 if r['code']=="ILLEGAL" and act==6 and not x['terminal'] else c['guard_before'])
                check(fee==q==0 and x==y and c['physical_before']==r['physical_after'] and c['view']==r['view'] and r['guard_after']==expect and r["code"]!="PAID","refusal changed physical bytes or lost guard")
                if expect==c["guard_before"]:check(c["before_pin"]==r["after_pin"],"unchanged refusal guard changed full binding")
            group=actions[(ph,i,a)];check(not group or (group[-1][1]["accepted"] and group[-1][1]["state"]==x and group[-1][1]["after_pin"]==c["before_pin"]),"activity discontinuity/retry after refusal")
            group.append((c,r))
    ctrl=by[3,"control"];expected=set("FULL_NO_NET AWAY_SOURCE DEPLETED_SOURCE NO_DRAW_FEE UNAFFORDABLE_ORDINARY STALE_REPEAT FORGED_CONSERVATION INERT_READS REOPEN_NO_GAIN".split())
    check(len(ctrl)==9 and {r["name"] for r in ctrl}==expected and all(r["pass"] and r["fixture"] for r in ctrl),"engineering controls missing/failed")
    required_files={f"control-{c}-{s}.bin" for c,items in (("UNAFFORDABLE_ORDINARY",("guarded","guarded-reopened-after-block")),("FORGED_CONSERVATION",("genuine","forged-sum","forged-phantom","forged-spent")),("REOPEN_NO_GAIN",("paid-draw","paid-draw-reopened"))) for s in items}
    check(len(by[3,"control_image"])==8 and {r["file"] for r in by[3,"control_image"]}==required_files,"missing or duplicate canonical boundary originals")
    for c in ctrl:
        tr=[r for r in by[3,"control_receipt"] if r["name"]==c["name"]]
        for im in by[3,"control_image"]:
            if im["name"]==c["name"]:
                data=(out/im["file"]).read_bytes();check(len(data)==im["bytes"] and fnv(data)==im["pin"],"engineering original changed")
        check(sum(t["cost"] for t in tr)==c["cost"] and sum(t["accepted"] for t in tr)==c["paid"] and isinstance(c["evidence"],dict),"fixture evidence/totals")
        for j,t in enumerate(tr,1):
            x,y=t["before"],t["after"]
            check(t["ordinal"]==j and t["fixture"] and valid(x) and valid(y),"fixture conservation/ordinal")
            if t["accepted"]:
                check(t["code"]=="PAID" and y["step"]==x["step"]+1 and y["d"]-x["d"]==t["cost"]>0,"fixture real payment")
            else:check(x==y and t["physical_before"]==t["physical_after"] and t["cost"]==t["q"]==0 and t["code"]!="PAID","fixture denial mutated physical bytes")
    tally=collections.Counter()
    for p in (1,2,3):
        n=sum(r["accepted"] for r in by[p,"receipt"]);e=sum(r["cost"] for r in by[p,"receipt"])
        if p==3:n+=sum(r["paid"] for r in ctrl);e+=sum(r["cost"] for r in ctrl)
        end=only(by[p,"end"],"end marker");check((end["actions"],end["charge"])==(n,e) and end["own_max"]<=65536,"official+control activity totals")
        tally["paid"]+=n;tally["fee"]+=e
    check(tally["paid"]<=16384,"aggregate act cap")
    def physical(i,a):
        r=dec[i,a];k=(i,r["rep"])
        check(r["state"]==cut[i,]["state"] and r["base_mind"]==cut[i,]["mind"] and k in maint and
              dec[k]["rep"]==k[1] and dec[k]["draw"]==r["draw"] and dec[k]["need"]==r["need"] and dec[k]["mind_sealed"]==r["mind_sealed"],"unproved representative merge")
        return k
    report=[];aggregates=[collections.Counter() for _ in range(5)]
    for i in sorted(zz):
        b=birth[i,];c=cut[i,];st=c["state"];m=c["mind"];ok=c["returned"];pr=actions[1,i,-1]
        check(b["state"]["r"]==128 and b["state"]["s"]==64 and b["state"]["cost"]==b["state"]["step"]==0 and b["law"]==(i-1)%4 and b["world"]==200000+i,"blank birth")
        check((not pr or (pr[0][0]["state"]==b["state"] and pr[-1][1]["state"]==st)) and
              c["external_ended"] and not m["used"] and m["complete"]==ok and m["prefix_steps"]==st["step"] and m["prefix_cost"]==st["d"] and st["r"]==128-st["d"] and st["draws"]==0,"false prefix ledger")
        if ok:check(st["at_source"] and m["e"]==st["d"]>0 and c["scene"]["seen"]==[1,1] and any(not r["state"]["at_source"] for _,r in pr),"not a genuine returned trip")
        else:check(m["e"]==-1,"manufactured E_last")
        entry={"owner":i,"prefix":c["status"],"returned":ok,"cut_R":st["r"],"E_last":m["e"],"cut_step":st["step"],"locally_drawable":c["drawable"],"probe":targets[i],"arms":[]}
        base=physical(i,0)
        check(not dec[i,0]["draw"] and dec[i,4]["draw"]==dec[i,3]["draw"] and dec[i,4]["rep"]==dec[i,3]["rep"],"B0/B4")
        for a in range(5):
            k=physical(i,a);k0=k[1];f=finish[k];r=dec[i,a];u=maint[k];fx=f["state"]
            qacts=actions[2,i,k0];pp=actions[3,i,k0];delta=sum(t["q"] for _,t in qacts);actual=sum(t["accepted"] for _,t in qacts)
            check(r["draw"]==u["planned_draw"] and len(qacts)==int(r["draw"]) and actual==int(u["accepted_draw"]),"maintenance projection")
            check((not qacts and u["state"]==st) or (qacts and qacts[0][0]["state"]==st and qacts[-1][1]["state"]==u["state"]),"maintenance branch ancestry")
            check(f["object"]==targets[i] and f["grants"]==int(ok) and bool(k in grant)==ok and
                  (not pp and fx==u["state"] or pp and pp[0][0]["state"]==u["state"] and pp[-1][1]["state"]==fx),"probe branch ancestry")
            if ok:
                check(grant[k]["state"]==u["state"] and grant[k]["own_seen"] and grant[k]["object"]==targets[i],"unauthorized neutral grant")
                intended=(False,st["r"]<128,st["r"]<=64,st["r"]<m["e"],st["r"]<m["e"])[a]
                check(r["draw"]==bool(c["drawable"] and intended),"threshold drift")
            else:check(f["status"]=="PREFIX_INELIGIBLE" and not pp,"nonreturn silently rescued")
            if f["success"]:check(ok and bool(pp) and f["status"]=="PICKED" and pp[-1][1]["accepted"] and pp[-1][1]["action"]==3 and pp[-1][1]["pick"]==fx["hand"]==targets[i],"false physical completion")
            rescued=bool(ok and actual and specific(actions[3,i,base[1]],pp,finish[base],f))
            unnecessary=bool(ok and actual and finish[base]["success"])
            feasible_quiet=bool(ok and not r["draw"] and not qacts and r["need"]=="QUIESCENT" and finish[base]["success"] and f["success"])
            item={"arm":a,"executed_rep":k0,"need":r["need"],"decision_draw":r["draw"],"paid_draws":actual,"stock_used":delta,"outcome":f["status"],"picked":f["success"],"reserve_specific_save":rescued,"unnecessary_draw":unnecessary,"sufficient_zero":feasible_quiet,"physical_suffix_steps":fx["step"]-st["step"],"physical_suffix_fee":fx["d"]-st["d"],"final_R":fx["r"]}
            entry["arms"].append(item)
            s=aggregates[a];s.update({"picked":int(f["success"]),"reserve_saves":int(rescued),"unnecessary":int(unnecessary),"draws":actual,"source":delta,"extra_maintenance_steps":actual,"extra_maintenance_fee":sum(t["cost"] for _,t in qacts),"sufficient_quiescent_zero":int(feasible_quiet),"suffix_steps":item["physical_suffix_steps"],"suffix_fee":item["physical_suffix_fee"]})
        entry["physical_contrast"]=any(x["reserve_specific_save"] for x in entry["arms"]);report.append(entry)
    first=only(by[2,"maint_end"],"first actual draw")
    identified=[k for k,v in maint.items() if v["first"]]
    golden=(first["first_draw_owner"],first["first_draw_arm"])
    if not identified:check(golden==(0,-1) and not any(v["accepted_draw"] for v in maint.values()),"missing first DRAW")
    else:check(identified==[golden] and min((v['seq'],k) for k,v in maint.items() if v['accepted_draw'])[1]==golden and open2[golden]["state"]["draws"]==1 and pid[2]!=pid[1],"first actual DRAW not re-opened")
    ret=sum(x["returned"] for x in report);drawable=sum(x["returned"] and x["locally_drawable"] for x in report);safe=aggregates[0]["picked"];saves=sum(x["physical_contrast"] for x in report)
    A=ret>=16 and drawable>=4 and safe>=4 and saves>=3
    B=A and aggregates[3]["reserve_saves"]>=3 and aggregates[3]["sufficient_quiescent_zero"]>=4
    C=bool(identified)
    # Partial ordering only; no weighted score, adaptive tie breaker or post-hoc threshold.
    def better_or_tied(x,y):
        return all(x[k]>=y[k] for k in ("picked","reserve_saves")) and all(x[k]<=y[k] for k in ("unnecessary","source","draws","suffix_steps","suffix_fee"))
    b2=aggregates[2];b3=aggregates[3]
    verdict=("INSUFFICIENT_MAINTENANCE_CONTRAST" if not A else
             "NO_B3_MAINTENANCE_GATE" if not B else
             "INCOMPLETE_RESTART_GATE" if not C else
             "PREFER_SIMPLE_B2" if better_or_tied(b2,b3) else "REPORT_DIFFERENCES_NO_COMPLEXITY_CLAIM")
    obj={"stage":"GNLE18","provisional_until_raw_audits":True,"classification":verdict,
      "A":{"met":A,"returned":ret,"drawable":drawable,"no_draw_true_success":safe,"distinct_reserve_specific_contrasts":saves},
      "B":{"assessable":A,"met":B,"B3_true_saves":b3["reserve_saves"],"B3_sufficient_zero":b3["sufficient_quiescent_zero"]},
      "C":{"all_joint_checkpoints_exact":True,"first_real_draw_reopened":C,"first":list(golden) if C else None,"phase_pids":pid,"nine_controls":len(ctrl)},
      "D":{"assessable":A and B and C,"B4_same_information_merge":True,"B2_B3_equality_boundary_owners":[e["owner"] for e in report if e["returned"] and e["cut_R"]==64],"new_history_for_choice_bytes":[0,0,0,1,1],"actual_common_mind_wire_bytes":sorted({r["mind_bytes"] for r in save1.values()}),"actual_common_mind_ram_bytes":sorted({r["mind_ram"] for r in save1.values()}),"logical_arm_totals":[dict(s) for s in aggregates]},
      "unique_executed_paid_including_controls":dict(tally),"controls":ctrl,"cohort":report}
    print(json.dumps(obj,sort_keys=True,indent=2))
def valid(s):
    return (0<=s["r"]<=128 and 0<=s["s"]<=64 and 0<=s["d"]==s["cost"] and s["r"]+s["s"]+s["d"]==192 and 0<=s["step"]<=128 and s["draws"]>=0)
def pose(x):return tuple(x[k] for k in ("x","y","dir","hand"))
def face(c):
    return {k:v for k,v in c["view"].items() if k!="remaining"}
def specific(n,d,ne,de):
    """Real physical alternative only. All matched prior movement and the denial have equal actor pose/view (excluding the charged native tick); the matching action really paid and succeeded with the replenished reserve, then picked."""
    if ne["success"] or ne["status"]!="RESOURCE" or not de["success"] or not n or len(d)<len(n):return False
    for j,((x,r),(y,s)) in enumerate(zip(n,d)):
        if x["action"]!=y["action"] or pose(x["state"])!=pose(y["state"]) or face(x)!=face(y) or not s["accepted"]:return False
        if j+1<len(n):
            if not r["accepted"] or any(r[k]!=s[k] for k in ("cost","moved","pick","drop")) or pose(r["state"])!=pose(s["state"]):return False
        else:
            return (not r["accepted"] and r["code"]=="RESOURCE" and s["cost"]>x["state"]["r"] and y["state"]["r"]>=s["cost"]
                    and not x["state"]["terminal"] and x["view"]["remaining"]>=len(d)-j and ne["object"]==de["object"])
    return False
if __name__=="__main__":
    check(len(sys.argv)==2,"SCORE.py NATIVE_RAW")
    main(Path(sys.argv[1]))

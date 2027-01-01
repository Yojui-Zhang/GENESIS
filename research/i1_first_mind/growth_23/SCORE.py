#!/usr/bin/env python3
"""GNLE21: immutable originals and actual receipts, no model execution."""
import collections as co
import json,struct,sys
from pathlib import Path
def ck(v,s):
    if not v:raise ValueError(s)
def one(x,s):
    ck(len(x)==1,s);return x[0]
def key(rows,*fields):
    d={}
    for r in rows:
        k=tuple(r[f] for f in fields);ck(k not in d,"duplicate event "+str(k));d[k]=r
    return d
def fnv(data):
    h=14695981039346656037
    for b in data:h=((h^b)*1099511628211)&0xffffffffffffffff
    return h
def checksum(x):
    ck(fnv(x[:-8])==int.from_bytes(x[-8:],"little"),"component checksum")
def good(s):
    return 0<=s["r"]<=128 and 0<=s["s"]<=64 and s["d"]==s["cost"]>=0 and s["r"]+s["s"]+s["d"]==192 and 0<=s["step"]<=128 and 0<=s["draws"]<=1
def pose(s):return tuple(s[k] for k in ("x","y","dir","hand"))
def chain(aa,x,y,pin=None,end=None):
    for c,r in aa:
        ck(c["state"]==x and (pin is None or c["before_pin"]==pin),"discontinuous paid history");x=r["state"];pin=r["after_pin"]
    ck(x==y and (pin is None or end is None or pin==end),"wrong physical endpoint")
def lines(f):return [list(map(int,l.split("\t"))) for l in f.read_text().splitlines()]
def unpackparts(data,at,n):
    z=[]
    for _ in range(n):
        size=struct.unpack_from("<I",data,at)[0];at+=4
        ck(size>0 and at+size<=len(data)-8,"component length");z.append(data[at:at+size]);at+=size
    return z,at
def wire(folder,r):
    i,a,s=(r[k] for k in ("owner","arm","stage"));w=(folder/f"joint{s}-{a+1}-{i}.bin").read_bytes()
    sizes=struct.unpack_from("<6Q",w,8);nb,ng=sizes[4:]
    ck(w[:8]==b"GMGLIFE1" and sizes[:4]==(i,230000+i,s,a+1) and 64+nb+ng==len(w)==r["bytes"]<=16384 and r["integration_ram"]<=2048,"joint")
    paid=w[56:56+nb];g=w[56+nb:-8]
    for q,magic in ((paid,b"GPB1"),(g,b"GGD1")):
        ck(q[:4]==magic and struct.unpack_from("<BQQ",q,4)==(1,i,230000+i),"private owner mismatch")
    parts,_=unpackparts(paid,21,3);b,e,we=parts
    ck(b[:4]==b"GBO8" and struct.unpack_from("<IQQ",b,4)==(1,i,230000+i) and b[24]==r["guard"] and fnv(b[26:-8])==r["physical_pin"],"single native body")
    ck(e[:4]==b"PCE1" and we[:4]==b"GWE1" and tuple(g[21:24])==(r["state"]["step"],r["state"]["cost"],r["state"]["r"]),"own observation state")
    # Original private component offsets; optional candidate pair/last no-effect only change two explicit spans.
    pairat=53;haspair=g[pairat];ck(haspair in (0,1),"pair flag");at=pairat+1+4*haspair
    namedat=at;at+=13 # started,picked,dropped,why,object,u32 name,auth,point2,cursor
    has_no=g[at];ck(has_no in (0,1),"last ineffective flag");at+=1+4*has_no
    mm,end=unpackparts(g,at,3);h,sk,pl=mm;ck(end+8==len(g),"private tail")
    for z in (w,paid,g,b,e,we,h,sk,pl):checksum(z)
    ck(tuple(r[k] for k in ("wire","paid_pin","guide_pin","bpin","epin","wepin","hand_pin","skill_pin","place_pin"))==
       tuple(fnv(z) for z in (w,paid,g,b,e,we,h,sk,pl)),"snapshot raw mismatch")
    return {"body":b,"paid":paid,"g":g,"e":e,"we":we,"hand":h,"skill":sk,"places":pl,"pair":g[pairat+1:pairat+1+4*haspair],"named":g[namedat:namedat+13]}
def main(out):
    ck(sum(f.stat().st_size for f in out.iterdir() if f.is_file())<=64*1024**2,"raw cap")
    by=co.defaultdict(list);pid={}
    for p,cap in enumerate((16,12,24),1):
        f=out/f"p{p}.jsonl";ck(f.stat().st_size<=cap*1024**2,"phase raw budget")
        rr=[json.loads(x) for x in f.read_text().splitlines()];pid[p]=one(list({x["pid"] for x in rr}),"phase PID")
        for i,r in enumerate(rr,1):
            ck(r["phase"]==p and r["seq"]==i,"raw order");by[p,r["type"]].append(r)
        en=one(by[p,"end"],"phase end");ck(list(map(int,(out/f"p{p}.done").read_text().split("\t")))==[pid[p],en["actions"],en["charge"]] and en["own_max"]<=65536,"phase end marker")
        ck(sorted((r["old_phase"],r["old"],r["reaped"]) for r in by[p,"predecessor"])==[(j,pid[j],1) for j in range(1,p)],"old process not reaped")
    ck(len(set(pid.values()))==3,"fresh PIDs")
    ids=set(range(1,17));pub={r[0]:r[1:] for r in lines(out/"public.tsv")};ranks={r[0]:r[1:] for r in lines(out/"ranks.tsv")};later={r[0]:r[1:] for r in lines(out/"LATER.tsv")};assign={r[0]:r[1] for r in lines(out/"strategies.tsv")}
    ts=lines(out/"TEACHER_PACKET.tsv");nn=lines(out/"NAMES.tsv")
    ck(set(pub)==set(ranks)==set(later)==set(assign)==ids and len({r[0] for r in pub.values()})==16,"cohort")
    ck([r[:2] for r in ts]==[r[:2] for r in nn] and len(nn)<=32 and len({r[2] for r in nn})==len(nn) and all(6<r[2]<=0xffffffff for r in nn),"actual teacher batch")
    sites={(r[0],r[1]):r[2:] for r in ts};names={(r[0],r[1]):r[2] for r in nn};ok={r[0] for r in ts}
    ck(set(sites)=={(i,j) for i in ok for j in (1,2)} and ts==sorted(ts,key=lambda r:(ranks[r[0]][9],r[0],r[1])) and set(i for i in ids if assign[i]>=0)==ok,"eligibility/teacher order")
    save=key(sum((by[p,"save"] for p in (1,2,3)),[]),"stage","owner","arm")
    parts={k:wire(out,r) for k,r in save.items()}
    reps={(i,a) for i in ok for a in range(assign[i]+1)}
    ck(set(save)=={(1,i,-1) for i in ids}|{(2,i,-1) for i in ok}|{(p,i,a) for p in (3,4) for i,a in reps},"missing stable originals")
    reopen=sum((by[p,"reopen"] for p in (2,3)),[])
    for r in reopen:
        st=save[r["stage"],r["owner"],r["arm"]]
        ck(all(st[k]==r[k] for k in ("wire","paid_pin","guide_pin","bpin","epin","wepin","hand_pin","skill_pin","place_pin","state","mind","scene","view","physical_pin","guard")),"fresh reopen changed bytes")
    ck({(r["owner"],r["arm"]) for r in by[2,"reopen"]}=={(i,-1) for i in ok} and {(r["owner"],r["arm"]) for r in by[3,"reopen"]}==reps,"missing reopens")
    seal=one(by[2,"all_name_and_needs_sealed"],"all names/choices");reveal=one(by[3,"formal_reveal"],"formal task reveal")
    ck(all(r["seq"]<seal["seq"] for r in by[2,"teach"]+by[2,"decision"]) and all(r["seq"]>seal["seq"] for r in by[2,"commit"]) and
       all(r["seq"]<reveal["seq"] for r in by[3,"reopen"]) and all(r["seq"]>reveal["seq"] for r in by[3,"named_request"]),"premature task/maintenance")
    acts=co.defaultdict(list);tally=co.Counter();resource_denials=0
    for p in (1,2,3):
        cc=by[p,"commit"];rr=by[p,"receipt"];ck(len(cc)==len(rr),"commit pair count")
        for c,r in zip(cc,rr):
            i,a,w,act=(c[k] for k in ("owner","arm","work","action"));x,y=c["state"],r["state"];q=r["q"];fee=r["cost"]
            ck(c["seq"]+1==r["seq"] and (i,a,w,act)==tuple(r[k] for k in ("owner","arm","work","action")) and good(x) and good(y),"receipt identity/conservation")
            ck((p==1 and a==-1 and w in ("W0","GUIDE") and act in ((0,1,2) if w=="W0" else (0,1,2,3,4))) or
               (p==2 and (i,a) in reps and a==1 and w=="MAINTENANCE" and act in (0,1,2,6)) or
               (p==3 and (i,a) in reps and w=="NAMED" and act in (0,1,2,3,4)),"unauthorized phase action")
            if r["accepted"]:
                ck(r["code"]=="PAID" and 0<fee<=6 and y["step"]==x["step"]+1 and y["cost"]==x["cost"]+fee and y["r"]==x["r"]-fee+q and y["s"]==x["s"]-q,"unpaid native effect")
                if act==6:ck(x["at_source"] and not x["hand"] and fee==1 and q==min(32,x["s"],129-x["r"])>1 and pose(x)==pose(y) and y["draws"]==x["draws"]+1,"illegal resource")
                else:ck(not q and y["draws"]==x["draws"],"unknown supply")
            else:
                g=1 if r["code"]=="RESOURCE" else 2 if r["code"]=="ILLEGAL" and act==6 and not x["terminal"] else c["guard_before"]
                ck(not q and not fee and x==y and c["physical_before"]==r["physical_after"] and c["view"]==r["view"] and r["guard_after"]==g,"unpaid action changed body")
                resource_denials+=int(r["code"]=="RESOURCE" and act in (3,4))
            acts[i,a,w].append((c,r))
        n=sum(r["accepted"] for r in rr);f=sum(r["cost"] for r in rr);end=by[p,"end"][0]
        ck((n,f,len(rr))==(end["actions"],end["charge"],int((out/f"p{p}-attempts.tsv").read_text())),"native aggregate")
        tally.update(paid=n,charge=f,attempts=len(rr))
    ck(tally["paid"]<=tally["attempts"]<=12288,"cohort activity cap")
    birth=key(by[1,"birth"],"owner");scout=key(by[1,"first_quiet"],"owner");guide=key(by[1,"guide_end"],"owner")
    teacher=key(by[2,"teach"],"owner","slot");dec=key(by[2,"decision"],"owner")
    maintain=key(by[2,"maintenance_end"],"owner","arm");req=key(by[3,"named_request"],"owner","arm");done=key(by[3,"named_end"],"owner","arm");direct=key(by[3,"C2_direct"],"owner","arm")
    ck(set(maintain)==set(req)==set(done)==set(direct)==reps and set(teacher)==set(sites),"all actual outcomes")
    count=co.Counter();result=[];counters=[co.Counter(),co.Counter()];violations=[]
    for i in sorted(ids):
        b=birth[i,];c=scout[i,];g=guide[i,];raw=save[1,i,-1];p1=parts[1,i,-1];first=ranks[i][0]
        ck(pub[i]==[b[k] for k in ("seed","ref","swap")] and later[i]==[3-first,ranks[i][8]] and good(b["state"]) and (b["state"]["r"],b["state"]["s"],b["state"]["step"])==(128,64,0),"blank/frozen input")
        w0=acts[i,-1,"W0"];gg=acts[i,-1,"GUIDE"];chain(w0,b["state"],c["state"]);chain(gg,c["state"],g["state"],w0[-1][1]["after_pin"] if w0 else None,raw["bpin"])
        seen={j+1 for j,v in enumerate(b["scene"]["seen"]) if v}
        for x,y in w0:
            ck(len(seen)<2,"forced extra exploration");seen.update(int(v) for v in y["view"]["cells"][2::4] if v in "12")
        explored=len(seen)==2 and c["state"]["step"]>0 and (not w0 or w0[-1][1]["accepted"])
        ck(c["eligible"]==explored and c["no_draw"] and c["state"]["draws"]==0 and g["state"]==raw["state"] and g["name_eligible"]==(i in ok),"W0/guide cut")
        picks=[r for _,r in gg if r["accepted"] and r["pick"]];drops=[r for _,r in gg if r["accepted"] and r["drop"]]
        neg=sum(r["accepted"] and c["action"] in (3,4) and not r["pick"] and not r["drop"] for c,r in gg)
        count["paid_hand_no_effects"]+=neg
        if g["success"]:ck(explored and len(picks)==len(drops)==1 and picks[0]["pick"]==drops[0]["drop"]==first and not g["state"]["hand"] and g["scene"]["objects"][first-1]==g["first_dest"],"not actual first delivery")
        count["W0_and_guide_complete"]+=int(g["success"] and explored)
        item={"owner":i,"W0":explored,"guide":g["success"],"skill_ready":g["skill_ready"],"guide_reason":g["mind"]["guide_reason"],"paid_hand_no_effects":neg,"named":i in ok,"arms":[]}
        if i not in ok:result.append(item);continue
        p2=parts[2,i,-1];s2=save[2,i,-1];d=dec[i,]
        ck(g["skill_ready"] and raw["mind"]["guided"] and g["mind"]["nodes"]>0 and g["mind"]["hand_count"]>0 and p1["paid"]==p2["paid"] and
           p1["hand"]==p2["hand"] and p1["skill"]==p2["skill"] and p1["places"]!=p2["places"] and raw["state"]==s2["state"] and
           s2["mind"]["place_count"]==2,"naming changed skill/body or retained no skill")
        ck(len(p1["pair"])==4 and [[p1["pair"][j]-12,p1["pair"][j+1]-12] for j in (0,2)]==[sites[i,1],sites[i,2]],"teacher public points not actual private pair")
        # Both actual public points were in own prior local floor, not occupied/station/source.
        terrain=p1["e"][27:-8];station=struct.unpack_from("<2H",p1["we"],23)
        def ix(x):return (x[1]+12)*25+x[0]+12
        floor=lambda k:0<=k<625 and ((terrain[k//2]>>(4*(k%2)))&15)>=2
        def nbr(k):
            for q in (k-25,k+25):
                if 0<=q<625:yield q
            if k%25>0:yield k-1
            if k%25<24:yield k+1
        reached={ix(g["scene"]["local"])};front=list(reached)
        while front:
            k=front.pop()
            for q in nbr(k):
                if floor(q) and q not in reached:reached.add(q);front.append(q)
        blocked={ix(v) for v in g["scene"]["objects"]}|set(station)
        pool=[k for k in range(625) if floor(k) and k not in blocked and any(q in reached for q in nbr(k))]
        ck(len(pool)>=2,"not actual legal common candidate pair")
        first_site=pool.pop(ranks[i][6]%len(pool));second_site=pool[ranks[i][7]%len(pool)]
        ck([ix(sites[i,1]),ix(sites[i,2])]==[first_site,second_site],"prospective name site rank drift")
        for j in (1,2):
            v=sites[i,j];k=ix(v);ck(v not in g["scene"]["objects"] and k not in station and (terrain[k//2]>>(4*(k%2))&15)>=2,"teacher hidden or illegal destination")
            tr=teacher[i,j];ck(tr["point"]==v and tr["symbol"]==names[i,j] and tr["state"]==raw["state"] and tr["skill_pin"]==raw["skill_pin"],"actual name not taught")
        count["private_skill_and_names"]+=1
        ck(d["state"]==s2["state"] and not d["future_task_visible"] and d["C2_equal_readonly"] and d["C0_stay"] and assign[i]==int(d["affirmative"]),"unsealed branch decision")
        if d["affirmative"]:
            z=d["estimate"];s=d["state"];ck(s["r"]<=64 and s["r"]>=1 and d["seek"]!=d["local"] and d["local"]==s["at_source"],"maintenance threshold or local miscredit")
            if d["seek"]:ck(z["route"] and z["source"] and s["r"]>=z["upper"]+1 and 128-s["step"]>=z["steps_hi"]+1 and z["q_lo"]>z["upper"]+1,"not certified conservative")
        for a in range(assign[i]+1):
            k=(i,a);p3=parts[3,i,a];p4=parts[4,i,a];s3=save[3,i,a];s4=save[4,i,a];m=maintain[k];r=req[k];f=done[k]
            for q in (p3,p4):ck(p2["hand"]==q["hand"] and p2["skill"]==q["skill"] and p2["places"]==q["places"],"maint/work rewrote frozen acquired skill/name")
            ma=acts[i,a,"MAINTENANCE"];work=acts[i,a,"NAMED"]
            chain(ma,s2["state"],s3["state"],s2["bpin"],s3["bpin"]);chain(work,s3["state"],s4["state"],s3["bpin"],s4["bpin"])
            ck(m["state"]==s3["state"] and f["state"]==s4["state"] and m["repeat_blocked"] and m["q"]==s2["state"]["s"]-s3["state"]["s"] and m["cost"]==s3["state"]["cost"]-s2["state"]["cost"] and m["net"]==s3["state"]["r"]-s2["state"]["r"]==m["q"]-m["cost"],"maintenance net")
            draws=sum(y["accepted"] and x["action"]==6 for x,y in ma)
            ck(draws<=1 and (not m["q"] or draws==1 and m["kind"]==("LOCAL_DRAW" if s2["state"]["at_source"] else "SEEK_DRAW")),"physical pursuit/draw")
            if a==1 and (not m["q"] or m["net"]<=0):violations.append(i)
            tar,slot=later[i];sym=names[i,slot];expect=sites[i,slot]
            ck((r["target"],r["symbol"],f["target"],f["symbol"])==(tar,sym,tar,sym) and r["C2_lookup_equal"] and direct[k]["paid"]==0 and f["expected"]==expect and r["state"]==s3["state"] and f["granted"]==r["granted"],"symbol-only task/actual teacher mismatch")
            if f["success"]:
                ck(r["granted"] and len([y for _,y in work if y["accepted"] and y["pick"]==tar])==1 and len([y for _,y in work if y["accepted"] and y["drop"]==tar])==1 and
                   not f["state"]["hand"] and f["scene"]["objects"][tar-1]==expect and f["scene"]["objects"][first-1]==g["first_dest"],"false named delivery or changed first actual placement")
            if not r["granted"]:ck(not work,"ungranted actual work")
            item["arms"].append({"arm":a,"maintenance":m,"named":f,"C2":direct[k]})
        c0=item["arms"][0];c1=item["arms"][assign[i]]
        for a,z in enumerate((c0,c1)):
            m=z["maintenance"];f=z["named"];counters[a].update(named_delivery=int(f["success"]),draw=int(m["q"]>0),positive=int(m["q"]>0 and m["net"]>0),maintenance_then_delivery=int(m["q"]>0 and f["success"]),draw_then_delivery_positive=int(m["q"]>0 and m["net"]>0 and f["success"]),
             local=int(m["kind"]=="LOCAL_DRAW"),seek_draw=int(m["kind"]=="SEEK_DRAW"),stock=m["q"],maintenance_fee=m["cost"],final_R=f["state"]["r"],total_cost=f["state"]["cost"],named_grants=int(f["granted"]))
        count["C1_own_maintenance"]+=assign[i];count["C1_vs_C0_gain"]+=int(c1["named"]["success"] and not c0["named"]["success"]);count["C1_vs_C0_loss"]+=int(c0["named"]["success"] and not c1["named"]["success"])
        result.append(item)
    control_rows=sum((by[p,"control"] for p in (1,2,3)),[]);ck(all(r["pass"] for r in control_rows),"failed boundary control")
    cn={r["name"] for r in control_rows}
    ctrl={"skill_valid_fresh":bool(ok),"insufficient_no_free_hand":resource_denials>0,
          "unknown_name_zero_action":"UNKNOWN_NAME_ZERO_ACTION" in cn,"no_work_from_actual_maintenance":"NO_WORK_FROM_ACTIVE_MAINTENANCE" in cn,
          "no_repeat_draw_window":"REOPEN_NO_REPEAT" in cn,"completed_work_no_repeat":"NO_REPEATED_WORK_OR_WAKE" in cn,
          "new_event_absent_quiet":"REOPEN_NO_REPEAT" in cn,"wrong_owner_bad_body":"WRONG_IDENTITY" in cn}
    A=count["W0_and_guide_complete"]>=12;B=A and count["private_skill_and_names"]>=12
    Cn=count["C1_own_maintenance"]>=3 and counters[1]["positive"]>=2 and counters[1]["maintenance_then_delivery"]>=2
    C=B and Cn and not violations;Dn=max(x["named_delivery"] for x in counters)>=8;D=B and Dn
    output={"stage":"GNLE21","provisional_until_raw_audits":True,"classification":"INTEGRATED_GUIDE_SOURCE_INSUFFICIENT" if not A else "INTEGRATED_PRIVATE_SKILL_NAMES_INSUFFICIENT" if not B else
       "INTEGRATED_MAINTENANCE_EXPOSURE_INSUFFICIENT" if not C else "BOUNDED_INTEGRATED_GUIDED_LIFE" if D else "INSUFFICIENT_NAMED_DELIVERY",
       "A":{"met":A,"W0_and_guide_complete":count["W0_and_guide_complete"],"hand_paid_no_effects":count["paid_hand_no_effects"]},
       "B":{"met":B,"private_skill_names":count["private_skill_and_names"],"fresh_PIDs":pid},
       "C":{"met":C,"numeric_threshold_only":Cn,"actual_C1_need":count["C1_own_maintenance"],"positive_net":counters[1]["positive"],"maintenance_then_delivery":counters[1]["maintenance_then_delivery"],"positive_then_delivery":counters[1]["draw_then_delivery_positive"],"certificate_failures":violations},
       "D":{"met":D,"numeric_threshold_only":Dn,"C0_named":counters[0]["named_delivery"],"C1_named":counters[1]["named_delivery"],"C1_gain":count["C1_vs_C0_gain"],"C1_loss":count["C1_vs_C0_loss"],"C2_readonly":True},
       "E":{"controls":{k:("PASS" if v else "UNVERIFIED_NO_NATURAL_WITNESS") for k,v in ctrl.items()},"actual_hand_denials":resource_denials},
       "all_arm_totals":[dict(x) for x in counters],"actual_native":dict(tally),"owners":result}
    print(json.dumps(output,sort_keys=True,indent=2))
if __name__=="__main__":
    ck(len(sys.argv)==2,"SCORE.py NATIVE_RAW");main(Path(sys.argv[1]))

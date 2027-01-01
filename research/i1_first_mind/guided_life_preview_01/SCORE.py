#!/usr/bin/env python3
"""Raw-only smoke adjudication. Never imports or runs the product or simulation."""
import json,hashlib,collections as co,sys,struct
from pathlib import Path
def ck(v,s):
    if not v:raise ValueError(s)
def one(rr,s):
    ck(len(rr)==1,s);return rr[0]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def st(s):
    return {k:v for k,v in s.items() if k not in ("pid","paused")}
def rr_state(x):
    return (x["step"],x["r"],x["s"],x["d"],x["hand"])
def pre_state(x):
    return (x["pre_step"],x["pre_r"],x["pre_s"],x["pre_d"],x["pre_hand"])
def physical(a):
    t,r,s,d,h=a;return 0<=t<=128 and 0<=r<=128 and 0<=s<=64 and d>=0 and r+s+d==192 and 0<=h<=2
def fnv(b):
    h=14695981039346656037
    for x in b:h=((h^x)*1099511628211)&0xffffffffffffffff
    return h
def sumok(x):ck(len(x)>=8 and fnv(x[:-8])==int.from_bytes(x[-8:],"little"),"saved checksum")
def blobs(x,p,n):
    out=[]
    for _ in range(n):
        z=struct.unpack_from("<I",x,p)[0];p+=4;ck(z>0 and p+z<=len(x)-8,"nested blob");out.append(x[p:p+z]);p+=z
    return out,p
def decode(p,s,expected_seed):
    z=p.read_bytes();sumok(z);ck(z[:5]==b"GLP1\x01","product save version")
    owner,world,seed=struct.unpack_from("<QQQ",z,5)
    ck((owner,world,seed)==(s["owner"],s["world"],expected_seed) and z[29]==(s["mode"]=="auto"),"actual persisted birth identity/mode")
    ck(tuple(struct.unpack_from("<4I",z,33))==(s["attempts"],s["resource_denials"],s["blocked_denials"],s["other_denials"]),"persisted actual telemetry")
    reasons=("NOT_MADE","MODE_OFF","QUIESCENT_SUFFICIENT_RESERVE","LIFE_EXHAUSTED","HAND_OCCUPIED","UNRESOLVED_HAND_OCCUPIED","STRANDED","UNRESOLVED_NO_KNOWN_SOURCE","NO_POSITIVE_LOCAL_DRAW","UNRESOLVED_RETURN_OR_NET_BOUNDS","LOCAL_DRAW_CERTIFIED_POSITIVE_NET","ALREADY_AT_SOURCE","UNRESOLVED_NO_KNOWN_ROUTE","UNRESOLVED_NO_COST_OR_STOCK_BOUNDS","SEEK_CERTIFIED_POSITIVE_NET","LIFE_BUDGET_INSUFFICIENT","STRANDED_COST_LOWER_BOUND","SOURCE_DEPLETED","QUIESCENT_NONPOSITIVE_NET")
    reason=z[49];bounds=struct.unpack_from("<8i",z,50)
    ck(reason<len(reasons) and reasons[reason]==s["decision_reason"] and (bounds[0],bounds[1],bounds[4],bounds[5])==(s["decision_lower"],s["decision_upper"],s["decision_q_lo"],s["decision_q_hi"]) and all(q in (0,1) for q in z[82:85]),"durable actual decision evidence")
    if reason in (0,1):ck(bounds==(-1,)*8 and z[82:85]==b"\x00\x00\x00","idle/off fabricated bounds")
    pos=85;names=[]
    for _ in range(3):
        n=z[pos];pos+=1;ck(n<=48,"label bounds");names.append(z[pos:pos+n].decode("utf-8"));pos+=n
    ck(names[0]==s["name"] and sum(bool(x) for x in names[1:])==s["taught"],"persisted name state")
    (paid,g),end=blobs(z,pos,2);ck(end+8==len(z) and paid[:4]==b"GPB1" and g[:4]==b"GGD1","single actual integrated paid body")
    for q in (paid,g):ck(struct.unpack_from("<BQQ",q,4)==(1,owner,world),"nested owner mismatch")
    (body,e,we),_=blobs(paid,21,3)
    ck(body[:4]==b"GBO8" and e[:4]==b"PCE1" and we[:4]==b"GWE1" and tuple(g[21:24])==(s["step"],s["d"],s["r"]),"actual saved state continuity")
    pos=54+4*g[53]+13;pos+=1+4*g[pos]
    (h,sk,pl),tail=blobs(g,pos,3);ck(tail+8==len(g) and h[:4]==b"GL15" and sk[:4]==b"GS16" and pl[:4]==b"PL17","prior learned sections")
    for q in (paid,g,body,e,we,h,sk,pl):sumok(q)
    ck(tuple(fnv(q) for q in (paid,h,sk,pl))==tuple(s[k] for k in ("body_pin","hand_pin","skill_pin","place_pin")),"public snapshot fingerprints not actual originals")
    return dict(owner=owner,world=world,names=names,phase=z[30],private_bytes=len(g))
def main(root):
    ck(sum(x.stat().st_size for x in root.rglob("*") if x.is_file())<=64*1024**2,"raw cap")
    by=co.defaultdict(list);ordered=[]
    for phase in ("A","B"):
        p=root/f"smoke-{phase}.jsonl";rows=[json.loads(x) for x in p.read_text().splitlines()]
        for i,r in enumerate(rows,1):ck(r["seq"]==i,"raw order");r["_phase"]=phase;by[r["type"]].append(r);ordered.append(r)
    roster=json.loads((root/"ROSTER.json").read_text());final=json.loads((root/"FINAL_ROSTER.json").read_text());packet=json.loads((root/"OPERATOR_PACKET.json").read_text());operator=json.loads((root/"OPERATOR.json").read_text())
    ids=set(range(1,9));maps={int(z[0]):(int(z[1]),z[2],int(z[3])) for z in (x.split("\t") for x in (root/"MAPS.tsv").read_text().splitlines())}
    ck(set(maps)==ids and len({z[0] for z in maps.values()})==8 and {x["owner"] for x in roster}=={x["owner"] for x in final}==ids and all(maps[i][1]==("auto" if i<=6 else "off") and maps[i][2]==1+(i+1)%2 for i in ids),"fixed eight smoke owners")
    eligible={x["owner"] for x in roster if x["eligible"]};ck([x["owner"] for x in packet]==[x["owner"] for x in operator]==sorted(eligible),"one independent operator exact coverage")
    chosen={x["owner"]:x for x in operator};names=set()
    for t,x in zip(packet,operator):
        i=t["owner"];ck(t["other_object"]==3-maps[i][2] and [p["slot"] for p in t["sites"]]==[1,2] and len({(p["x"],p["y"]) for p in t["sites"]})==2,"actual site pair packet")
        ck(len(x["names"])==2 and [n["slot"] for n in x["names"]]==[1,2] and x["work"]=={"object":t["other_object"],"name":x["names"][0]["name"]},"future fixed slot1 operator")
        for v in x["names"]:ck(v["name"] not in names and 2<=len(v["name"])<=16 and all(0x3400<=ord(c)<=0x9fff for c in v["name"]),"names invalid");names.add(v["name"])
    starts={r["tag"]:r for r in by["process_start"]};exits={r["tag"]:r for r in by["process_exit"]}
    ck(len(starts)==len(by["process_start"])==len(exits)==len(by["process_exit"]) and set(starts)==set(exits) and len({r["pid"] for r in starts.values()})==len(starts)
       and len({r["elf_sha256"] for r in starts.values()})==1 and all(x["rc"]==0 and starts[t]["pid"]==x["pid"] for t,x in exits.items()),"single ELF genuine process exits")
    comm={(r["tag"],r["ordinal"]):r for r in by["command"]};reply={(r["tag"],r["ordinal"]):r for r in by["reply"]}
    ck(set(comm)==set(reply) and len(comm)==len(by["command"])==len(by["reply"]),"normal CLI command/reply coverage")
    acts=co.defaultdict(list);states=co.defaultdict(list);results=co.defaultdict(list);machine_events=co.defaultdict(list)
    for r in ordered:
        if r["type"]!="reply":continue
        k=(r["tag"],r["ordinal"]);c=comm[k];ck(c["command"]==r["command"] and c["pid"]==r["pid"]==starts[r["tag"]]["pid"],"unaligned real command")
        ev=r["events"];res=[x for x in ev if x.get("type")=="result"];ck(len(res)==1 or (r["command"]=="exit" and not res),"response boundary")
        if res:ck(isinstance(res[0]["ok"],bool),"result value");results[r["owner"]].append((r,res[0]))
        machine_events[r["tag"]].extend(ev)
        for e in ev:
            if e.get("type")=="state":
                ck(physical(rr_state(e)) and e["cost"]==e["d"] and e["remaining"]==128-e["step"] and e["private_bytes"]<=65536 and e["extra_bytes"]<=2048 and e["mode"]==maps[r["owner"]][1],"public state ledger/owner budget")
                states[r["owner"]].append((r,e))
            if e.get("type")=="receipt":acts[r["owner"]].append((r,e))
    # Captured structured receipt/event stream must derive from literal CLI stdout.
    for tag,x in starts.items():
        inp=(root/(tag+".stdin")).read_text().splitlines()
        ck(inp==[comm[tag,k]["command"] for k in range(1,len(inp)+1)],"command log not actual stdin")
        raw=[json.loads(l[1:]) for l in (root/(tag+".stdout")).read_text().splitlines() if l.startswith("@")]
        for typ in ("receipt","state","maintenance","binding","place","result"):
            ck([e for e in raw if e.get("type")==typ]==[e for e in machine_events[tag] if e.get("type")==typ],"literal stdout event loss "+tag+" "+typ)
    saved={r["path"]:r for r in by["saved"]}
    for r in saved.values():
        p=root/r["path"];a=root/r["identity_path"]
        ck(p.stat().st_size==r["size"]<=16384 and sha(p)==r["sha256"] and sha(a)==r["identity_sha256"],"normal save raw drift")
    def pair(k1,k2):
        return (root/k1).read_bytes()==(root/k2).read_bytes() and (root/k1).with_suffix(".gid").read_bytes()==(root/k2).with_suffix(".gid").read_bytes()
    all_stable=True;tot=co.Counter();natives={};summ=[];identities=[]
    for i in sorted(ids):
        n=f"Owner{i:02d}";raw=acts[i];rr=[r for _,r in raw]
        ck(rr and pre_state(rr[0])==(0,128,64,0,0),"not paid blank life")
        prev=pre_state(rr[0]);ncount=co.Counter()
        owner=rr[0]["owner"];world=rr[0]["world"];identities.extend((owner,world))
        for command,r in raw:
            p=pre_state(r);q=rr_state(r);fee=r["fee"];gross=r["q"];act=r["action"];code=r["code"]
            ck(p==prev and physical(p) and physical(q) and r["owner"]==owner and r["world"]==world,"paid chain/identity")
            if r["accepted"]:
                ck(code=="PAID" and 1<=fee<=6 and q[0]==p[0]+1 and q[1]==p[1]-fee+gross and q[2]==p[2]-gross and q[3]==p[3]+fee,"paid transaction")
                if act==6:
                    ck(maps[i][1]=="auto" and fee==1 and gross==min(32,p[2],129-p[1])>1 and not p[4] and not q[4],"invalid bounded DRAW")
                else:ck(0<=act<=4 and not gross,"unknown paid action/subsidy")
                if r["pick"]:ck(act==3 and p[4]==0 and r["pick"]==q[4] and r["pre_front"]==q[4],"false pick receipt")
                if r["drop"]:ck(act==4 and p[4]==r["drop"] and q[4]==0 and r["front"]==r["drop"],"false drop receipt")
                ncount["paid"]+=1;ncount["charge"]+=fee;ncount["draws"]+=int(act==6);ncount["withdraw"]+=gross
            else:
                ck(code!="PAID" and not fee and not gross and p==q and not r["moved"] and not r["pick"] and not r["drop"] and r["pre_front"]==r["front"] and r["pre_fx"]==r["fx"] and r["pre_fy"]==r["fy"],"denial physically advanced")
                ncount["resource_denials"]+=int(code=="RESOURCE");ncount["blocked_denials"]+=int(code=="BLOCKED");ncount["other_denials"]+=int(code not in ("RESOURCE","BLOCKED"))
            ncount["attempts"]+=1;prev=q
        ck(ncount["draws"]<=1 and (maps[i][1]=="auto" or ncount["draws"]==0),"duplicate/disabled DRAW")
        ck(all(s["owner"]==owner and s["world"]==world for _,s in states[i]),"restore identity drift")
        g=one([x for x in by["guide_cut"] if x["owner"]==i],"guide cut");stg=g["state"]
        r0=one([x for x in roster if x["owner"]==i],"guide roster");rf=one([x for x in final if x["owner"]==i],"final roster")
        if stg["guided"]:
            real=[r for c,r in raw if c["command"]==f"guide {maps[i][2]}"]
            ck(len([r for r in real if r["accepted"] and r["pick"]==maps[i][2]])==1 and len([r for r in real if r["accepted"] and r["drop"]==maps[i][2]])==1 and stg["hand"]==0 and stg["guide_object"]==maps[i][2] and stg["nodes"]>0 and stg["hand_records"]>0,"actual guide learned by genuine relocation")
        if g["saved"]:
            ro=one([r for r in by["guide_reopen"] if r["owner"]==i],"guide reopen")
            ck(st(ro["state"])==st(g["state"]) and ro["state"]["paused"] and pair(ro["guide_path"],ro["reopen_path"]),"guide actual save/reopen");decode(root/ro["guide_path"],g["state"],maps[i][0])
        else:all_stable=False
        full=False;positive=False;after=None
        if i in eligible:
            nk=one([r for r in by["named_cut"] if r["owner"]==i],"names cut");named=nk["state"]
            # Commands and actual bindings reflect only the independent operator declaration.
            te=[(c,r) for c,r in results[i] if c["command"].startswith("teach ")]
            ck([c["command"] for c,_ in te] in (["teach P1 "+chosen[i]["names"][0]["name"]],["teach P1 "+chosen[i]["names"][0]["name"],"teach P2 "+chosen[i]["names"][1]["name"]]),"name changes")
            if rf.get("naming_ended"):
                ck(nk["first_teach"] and nk["second_teach"] and named["taught"]==2 and all(r["ok"] for _,r in te),"names not actually learned")
                ro=one([r for r in by["named_reopen"] if r["owner"]==i],"named reopen")
                ck(ro["state"]["paused"] and st(ro["state"])==st(named) and pair(ro["named_path"],ro["reopen_path"]),"named life exact fresh state");dec=decode(root/ro["named_path"],named,maps[i][0]);ck(dec["names"][1:]==[v["name"] for v in chosen[i]["names"]],"actual persisted operator names")
                ck(named["hand_pin"]==stg["hand_pin"] and named["skill_pin"]==stg["skill_pin"] and named["window_finished"] and not named["job_issued"],"maintenance rewrote guide or future task entered early")
                # Any resource transfer derives from true receipts in the second-name command; no later work grant.
                draws=[r for c,r in raw if r["accepted"] and r["action"]==6]
                ck(named["window_q"]==sum(r["q"] for r in draws) and named["window_net"]==named["window_q"]-named["window_cost"] and named["r"]==stg["r"]+named["window_net"],"actual post-name maintenance net")
                positive=bool(named["window_q"]>0 and named["window_net"]>0)
                if positive:ck(maps[i][1]=="auto" and named["window_requested"],"external/off maintenance")
                task_rows=[r for r in by["formal_task_reveal"] if r["owner"]==i]
                after=one([r for r in by["final"] if r["owner"]==i],"actual final")
                fs=after["state"]
                ck(fs["hand_pin"]==named["hand_pin"] and fs["skill_pin"]==named["skill_pin"] and fs["place_pin"]==named["place_pin"],"later work rewrote named skill")
                if fs["work_success"]:
                    tr=one(task_rows,"one actual formal task")
                    ck((tr["object"],tr["name"])==(chosen[i]["work"]["object"],chosen[i]["work"]["name"]) and fs["job_issued"] and not fs["hand"],"false named success")
                    real=[r for c,r in raw if c["command"]=="work "+str(tr["object"])+" "+tr["name"]]
                    p=one([r for r in real if r["accepted"] and r["pick"]==tr["object"]],"one actual learned pick")
                    d=one([r for r in real if r["accepted"] and r["drop"]==tr["object"]],"one actual learned drop")
                    point=one([x for x in packet if x["owner"]==i],"actual named site")["sites"][0]
                    ck((d["fx"],d["fy"])==(point["x"],point["y"]) and d["hand"]==0 and d["front"]==tr["object"],"actual target location wrong")
                    full=True
                if after["saved"]:
                    re=one([r for r in by["final_reopen"] if r["owner"]==i],"final inspect reopen")
                    ck(re["state"]["paused"] and st(re["state"])==st(fs) and pair(f"final-{n}.gmg",re["path"]),"final actual state reopen");decode(root/f"final-{n}.gmg",fs,maps[i][0])
                else:all_stable=False
                ck((fs["attempts"],fs["resource_denials"],fs["blocked_denials"])==(ncount["attempts"],ncount["resource_denials"],ncount["blocked_denials"]),"actual RESOURCE/BLOCKED telemetry")
            else:all_stable=False
        ck(full==bool(rf["final_success"]),"final roster not real full chain")
        tot.update(ncount);natives[i]=dict(ncount)
        summ.append(dict(owner=i,mode=maps[i][1],guide=bool(stg["guided"]),names=bool(rf.get("naming_ended")),full_success=full,positive_maintenance=positive,maint_then_success=positive and full,guide_stranded=bool(stg["stranded"]),final_stranded=bool(after and after["state"]["stranded"]),final_work_failed=bool(after and after["state"]["job_issued"] and not after["state"]["work_success"]),actual_counts=dict(ncount)))
    ck(len(set(identities))==16 and all(identities),"eight unique native owner/world pairs");idle=by["idle"];idle_ok=False
    if idle:
        x=one(idle,"one prospective idle measurement")
        ck(x["seconds"]>=3 and x["ticks_before"]["ticks_hz"]==x["ticks_after"]["ticks_hz"]>0 and x["ticks_before"]["starttime"]==x["ticks_after"]["starttime"] and x["delta_ticks"]==x["ticks_after"]["ticks"]-x["ticks_before"]["ticks"]>=0 and x["save_before"]==x["save_after"] and pair("idle-before.bin","idle-after.bin") and st(x["before"])==st(x["after"]) and not x["before"]["paused"] and not x["before"]["stranded"] and x["before"]["remaining"]>0 and x["before"]["r"]>0,"real actionable idle state drift")
        idle_ok=x["delta_ticks"]<=1
    identity=by["identity_control"];identity_ok={r["kind"] for r in identity if r["pass_"]}=={"wrong","corrupt"}
    if identity_ok:
        for k in ("wrong","corrupt"):
            z=one([x for x in by["reply"] if x["tag"]=="negative-"+k and x["command"].startswith("open ")],"actual ordinary invalid open")
            q=one([e for e in z["events"] if e.get("type")=="result"],"ordinary rejection")
            ck(not q["ok"] and not any(e.get("type")=="receipt" for e in z["events"]),"invalid open gained native work")
    unknown=bool(by["unknown_name_control"] and all(r["pass_"] and st(r["before"])==st(r["after"]) for r in by["unknown_name_control"]))
    if unknown:
        q=one([x for x in by["reply"] if x["command"].endswith(" 未命名驗證點")],"actual unknown command")
        ck(not one([e for e in q["events"] if e.get("type")=="result"],"unknown response")["ok"] and not any(e.get("type")=="receipt" for e in q["events"]),"unknown name gained action")
    duplicate=bool(by["duplicate_resume_control"] and all(r["pass_"] for r in by["duplicate_resume_control"]))
    failures=[r for r in summ if r["guide_stranded"] or r["final_stranded"] or r["final_work_failed"]]
    natural_failure_verified=bool(failures) and all_stable
    full=sum(x["full_success"] for x in summ);auto=sum(x["full_success"] and x["mode"]=="auto" for x in summ);off=full-auto
    benefit=sum(x["maint_then_success"] and x["mode"]=="auto" for x in summ)
    hard=full>=3 and auto>=1 and off>=1 and benefit>=1 and all_stable and identity_ok and unknown and duplicate and idle_ok and bool(by["repeat_completed_control"])
    output={"stage":"GUIDED_LIFE_PREVIEW_01","provisional_until_independent_audits":True,"hard_gate_pass":hard,"full_success":full,"auto_full_success":auto,"off_full_success":off,"auto_positive_then_success":benefit,
        "stable_saves_exact":all_stable,"identity_and_corrupt_refused":identity_ok,"unknown_name_refused":unknown,"duplicate_resume_inert":duplicate,"completed_work_repeat_refused":bool(by["repeat_completed_control"]),
        "idle":{"met":idle_ok,"measurement":idle[0] if idle else None,"not_power_measurement":True},
        "natural_failed_preview_restored":natural_failure_verified,"natural_failures":[x["owner"] for x in failures],"historical_fallback_needed":not bool(failures),"actual_counts":dict(tot),"per_owner":summ,"tested_elf_sha256":one(list({x["elf_sha256"] for x in starts.values()}),"one exact ELF")}
    print(json.dumps(output,ensure_ascii=False,sort_keys=True,indent=2))
if __name__=="__main__":
    ck(len(sys.argv)==2,"SCORE.py RAW");main(Path(sys.argv[1]))

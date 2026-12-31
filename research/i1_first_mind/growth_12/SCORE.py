#!/usr/bin/env python3
"""Read-only, frozen GNLE10 evaluation of the one prospective batch. No simulator, teacher, or redraw."""
import hashlib
import json
import signal
import struct
import sys
from collections import Counter
from pathlib import Path

H = 128
LAWS = (((1,3,6),(6,2,4)),((5,1,3),(2,6,3)),((3,6,1),(3,1,6)),((2,2,5),(5,1,1)))
DIRECTION = ((0,-1),(1,0),(0,1),(-1,0))
CHECK_MASKS = ((33,22),(18,9),(10,1),(1,34))
STALE_MASK = (1 << 64)-1

def need(ok, message):
    if not ok:
        raise ValueError(message)

def where(rows, typ, **want):
    return [r for r in rows if r["type"] == typ and all(r.get(k)==v for k,v in want.items())]

def one(rows, typ, **want):
    r=where(rows,typ,**want)
    need(len(r)==1, f"exactly one {typ} {want}, found {len(r)}")
    return r[0]

def stripped(row, *keys):
    return {k:v for k,v in row.items() if k not in keys}

def readrows(path, cap):
    need(0 < path.stat().st_size <= cap, "missing or oversized log: "+path.name)
    with path.open("rb") as src:
        out=[]
        for l in src:
            need(len(l)<=16384 and l.endswith(b"\n"), "incomplete/oversized row in "+path.name)
            out.append(json.loads(l))
    need(out and out[0]["type"]=="process" and out[-1]["type"]=="process_end","incomplete process "+path.name)
    return out

def fnv(b):
    x=14695981039346656037
    for c in b:
        x=((x^c)*1099511628211)&STALE_MASK
    return x

def cellstr(s):
    need(len(s)%4==0,"bad cells")
    return [tuple(-1 if c=="-" else int(c) for c in s[j:j+4]) for j in range(0,len(s),4)]

def public_hash(ob):
    c=cellstr(ob["cell"])
    need(len(c)==25, "public 5x5")
    nums=[0x384C4250,1]+[v for col in c for v in col[:3]]+[col[3] for col in c]
    nums.extend(ob[k] for k in ("dir","initial","hand","remaining","ref"))
    return str(fnv(struct.pack("<"+"i"*len(nums),*nums)))

def dist(a,b):
    return abs(a[0]-b[0])+abs(a[1]-b[1])

def proposals(s):
    if s["seen"]!=[1,1,1] or s["ref"] not in (1,2) or s["dir"] not in range(4):
        return [0]*6
    a,b=s['o']; axis=((1,0),(0,1),(-1,0),(0,-1))[s["dir"]]
    da,db=dist(a,s["s"]),dist(b,s["s"])
    def lat(p):return sum((x-y)*t for x,y,t in zip(p,s["body"],axis))
    la,lb=lat(a),lat(b)
    def pair(i,j):return [1,2] if i<j else ([2,1] if j<i else [0,0])
    return pair(da,db)+[1,2]+pair(la,lb)

def direct(s,mask,nconfirm,live):
    v=proposals(s); bits=[sum(1<<i for i in range(6) if mask&(1<<i) and v[i]==j) for j in (0,1,2)]
    none,a,b=bits
    pick=(1 if a else 2) if live and nconfirm and v[0] and not none and bool(a)!=bool(b) else 0
    return dict(mask=mask,confirmed=nconfirm,id1=a,id2=b,undefined=none,expected=pick)

def historical(pre):
    masks={}; confirms={}; words={}; used=set(); proof=[]
    for o in range(1,5):
        src=where(pre,"historical_source",owner=o)
        need([r["index"] for r in src]==list(range(4)),f"owner{o} source order")
        for j,r in enumerate(src):
            k=j%2; slot=(o,k); mask=masks.get(slot,63); n=confirms.get(slot,0)
            need((r["phase"],r["word"],r["native_owner"])==(1+j//2,k,o) and r["symbol"]==words.setdefault(slot,r["symbol"]),"foreign history")
            need(r["teach_line"] not in used and r["cue_line"]<r["reply_line"]<r["teach_line"] and not r["new_actions"] and not r["new_teacher_charges"],"history order or double charge")
            used.add(r["teach_line"])
            need((r["fork_line"]==0 if j<2 else r["cue_line"]<r["fork_line"]<r["reply_line"]),"branch lineage")
            v=proposals(r["scene"])
            physical=(r["receipt_action"]==3 and r["receipt_charge"]==1 and r["front_before"] in (1,2)
                      and r["front_before"]==r["actual"]==r["hand_after"] and r["front_after"]==r["hand_before"]==0)
            ok=physical and r["point"] in (1,2) and r["point"]==r["actual"] and v[0]!=0
            need(bool(r["matched"])==physical and bool(r["confirmed"])==ok, "historical receipt disagreement")
            # Eliminate only a definite contradictory proposal; an undefined one survives.
            after=(sum(1<<i for i,p in enumerate(v) if mask&(1<<i) and p in (0,r["point"])) if ok else mask)
            need((r["before_mask"],r["after_mask"])==(mask,after),"historical witness/real-action reconstruction differs")
            if ok:
                need(r["reply_line"]<r["commit_line"]<r["receipt_line"]<r["teach_line"],"historical commitment order")
            else:
                need(slot==(1,1) and j==1 and r["scene"]["seen"]==[1,1,1] and not v[0] and
                     r["actual"]==r["point"]==r["commit_line"]==r["receipt_line"]==0,"genuine historical tie lost")
            masks[slot]=after;confirms[slot]=n+int(ok)
        for k in range(2):
            slot=(o,k);r=one(pre,"reconstructed",owner=o,word=k)
            need((words[slot],masks[slot],confirms[slot])==(r["symbol"],r["mask"],r["confirmed"]) and
                 masks[slot]==CHECK_MASKS[o-1][k] and r["source_records"]==4 and 0<r["lineage_bytes"]<=1024,"wrong source consumer")
            proof.append([o,k,masks[slot],confirms[slot]])
    need(len(where(pre,"historical_source"))==16 and len(where(pre,"reconstructed"))==8 and sum(confirms.values())==15,
         "historical cohort cardinality")
    return masks,confirms,words,proof

def same_state_blob(path,base,arm,stage,kind,entry):
    b=(path/(f"{base}-{arm}-{stage}.{kind}")).read_bytes()
    # Exact bytes are retained, not solely the recorder's fingerprint.
    need(0<len(b)<=16384 and len(b)==entry[kind+"_bytes"] and str(fnv(b))==entry[kind+"_fp"],"component mismatch "+base+" "+kind)
    return b

def stream(rows,i,arm):
    ev=[e for e in rows if e["type"] in ("commit","receipt") and e["case"]==i and e["arm"]==arm]
    need(len(ev)%2==0 and all(e["type"]==("commit" if k%2==0 else "receipt") for k,e in enumerate(ev)),"unpaired native commits")
    return list(zip(ev[::2],ev[1::2]))

def ledger(seq,i,arm,layout,start_tick,start_cost,pos,heading,start_view,target,final):
    o=layout["owner"];w=layout["world"];tick=start_tick;fee=start_cost;view=start_view;pick=0
    x,y=pos;d=heading;history=[]
    for idx,(c,r) in enumerate(seq):
        need(r["accepted"]==r["native_accepted"]==1 and
             (c["owner"],c["world"],c["step"],c["action"])==(r["owner"],r["world"],r["step"],r["action"]) and
             (o,w,tick,fee,target)==(c["owner"],c["world"],c["step"],c["prior_cost"],c["target"]),
             f"{i} {arm} commitment/cost discontinuity")
        b=c["before"];a=r["after"];action=c["action"]
        need(view is None or view==b,"action did not consume current actual view")
        need(b["remaining"]==H-tick and a["remaining"]==b["remaining"]-1 and tick<H and b["ref"]==a["ref"]==layout["ref"]
             and b["initial"]==a["initial"]==layout["dir"] and d==b["dir"] and
             c["public_hash"]==public_hash(b) and r["after_hash"]==public_hash(a),"incorrect view chronology")
        need(action in (0,1,2,3,5) and (arm!="prefix" or (target==0 and action!=3)), "illegal scout/operation")
        src=cellstr(b["cell"]);dst=cellstr(a["cell"]);front=src[17]
        moved=int(action==0 and front[0]==0)
        if moved:
            dx,dy=DIRECTION[d];x+=dx;y+=dy
            need(front[3]==dst[12][3] and front[3] in (0,1,2),"physical terrain entry")
        d=(d+{1:-1,2:1}.get(action,0))%4
        need(d==a["dir"] and moved==r["moved"],"physical motion")
        newcost=LAWS[o-1][int(b["hand"]!=0)][front[3]] if moved else 1
        fee+=newcost;tick+=1
        got=(front[2] if action==3 and b["hand"]==0 and front[0]==0 else 0)
        need((r["cost"],r["total"])==(newcost,fee) and r["picked"]==got and bool(r["transfer"])==bool(got)
             and a["hand"]==(got or b["hand"]) and (not got or dst[17][2]==0),"unsubstantiated cost or transfer")
        if action==3:
            need(idx==len(seq)-1 and got==target and got in (1,2),"not actual first Pick")
            pick=got
        goal=layout["eval_goal"] or 1 # native neutral placeholder only, never semantic truth on a tie.
        goal_hit=bool(got and got==goal)
        need(bool(r["native_success"])==goal_hit and bool(r["native_terminal"])==(goal_hit or action==5 or tick==H)
             and bool(r["halted"])==(bool(got) or action==5 or tick==H),"native/public termination mismatch")
        if r["halted"]:need(idx+1==len(seq),"action after halt")
        view=a
        history.extend((stripped(c,"arm"),stripped(r,"arm")))
    need([x,y]==final["pos"] and d==final["native_dir"] and (tick,fee)==(final["step"],final["expense"]) and
         final["step"]==final["native_clock"]==H-final["ob"]["remaining"] and final["native_hand"]==final["ob"]["hand"] and
         (view is None or view==final["ob"]),"end-state not produced by recorded sequence")
    return dict(steps=tick-start_tick,expense=fee-start_cost,picked=pick,history=history)

def joint_artifact(blob,layout,cut,masks,confirms,body,world):
    o,k=layout["owner"],layout["word"]
    need(181<len(blob)<=16384 and blob[:9]==b"GMGROUND1" and
         struct.unpack_from("<IQQ",blob,9)==(1,o,layout["world"]) and
         struct.unpack_from("<Q",blob,len(blob)-8)[0]==fnv(blob[:-8]), "joint header/transport")
    need(list(blob[29:33])==[masks[o,0],masks[o,1],confirms[o,0],confirms[o,1]],"joint retained candidates do not follow true evidence")
    fp,word,choice,ref,steps,expense,halted,pending=struct.unpack_from("<QQiBiiBB",blob,33)
    need((str(fp),str(word),choice,ref,steps,expense,bool(halted),pending)==
         (cut["meaning_fp"],cut["token"],-1,layout["ref"],cut["step"],cut["expense"],bool(cut["finished"]),0),
         "joint not a bound, settled, predecision request")
    ob=cut["ob"];c=cellstr(ob["cell"])
    legal=bytes(v for w,t,b,z in c for v in (w+1,t,b,z+1))+bytes(ob[x] for x in ("dir","initial","hand","remaining","ref"))
    need(blob[64:169]==legal,"joint physical view")
    np,nl,nb=struct.unpack_from("<III",blob,169)
    need(np==len(world) and 0<nl<=1024 and nb==len(body) and len(blob)==181+np+nl+nb+8,"ordered joint slot sizes")
    life=blob[181+np:181+np+nl]
    need(blob[181:181+np]==world and blob[181+np+nl:-8]==body and str(fnv(life))==cut["lineage_fp"],
         "joint does not contain exact committed state")
    return life

def run(path):
    pre=readrows(path/"prepare.jsonl",8<<20)
    pid=int((path/"producer.pid").read_text())
    need(one(pre,"process")["pid"]==one(pre,"process_end")["pid"]==pid and pid>1,"producer identity")
    masks,confirms,words,lineage_summary=historical(pre)
    layout_rows=where(pre,"layout")
    need([r["case"] for r in layout_rows]==list(range(16)) and len(set(r["seed"] for r in layout_rows))==16,"missing or repeated prospective case")
    pids=[];lifeblob={};summ=[];nmem=multi=disagree=wrong=0;affected=set();roles={};largest_own=largest_joint=0
    fees=Counter();actual=Counter();outcomes=Counter()
    src=pre[-1]
    for i,layout in enumerate(layout_rows):
        o,k=i//4+1,i%4//2;w=120001+i;base=f"case-{i:02d}";tag=f"{i:02d}"
        need((layout["owner"],layout["word"],layout["world"],layout["token"])==(o,k,w,words[o,k]) and
             layout["valid"] and layout["minsteps"][0] in range(1,H+1) and layout["minsteps"][1] in range(1,H+1)
             and layout["ref"] in (1,2) and layout["perm"] in (0,1) and roles.setdefault(o,layout["a_near"])==layout["a_near"],
             "prospective physical source")
        tiles=cellstr(layout["tiles"]);n=layout["n"]
        need(len(tiles)==n*n and [tiles[y*n+x][2] for x,y in layout["objects"]]==[1,2] and
             tiles[layout["station"][1]*n+layout["station"][0]][1]==layout["ref"],"absolute physical marker")
        distances=[dist(layout["station"],p) for p in layout["objects"]]
        near=(1 if distances[0]<distances[1] else 2)
        truth=0 if distances[0]==distances[1] else (near if (k==0)==bool(layout["a_near"]) else 3-near)
        need(layout["dist"]==distances and layout["eval_goal"]==truth and bool(layout["tie"])==(truth==0),"physical reference truth")
        rr=readrows(path/f"resume-{tag}.jsonl",1<<20);rp=one(rr,"process");re=one(rr,"process_end")
        need(rp["case"]==re["case"]==i and rp["role"]==re["role"]=="fresh_resume" and rp["pid"]==re["pid"]!=pid and
             rp["pid"] not in pids and rp["prior_pid"]==pid and rp["prior_process_absent"] and re["cut_unmodified"] and
             re["new_teachers"]==0 and all(e.get("case",i)==i for e in rr),"new PID not independently reopened")
        pids.append(rp["pid"])
        saved=one(pre,"saved",case=i)
        raw=(path/(base+".ggr")).read_bytes()
        need(saved["pid"]==pid and (saved["owner"],saved["world"],saved["bytes"],saved["before_decision"])==(o,w,len(raw),1)
             and str(fnv(raw))==saved["checksum"],"wrong original cut")
        largest_joint=max(largest_joint,len(raw))
        byarm={};lcomp={};states={};directs={};pays={}
        for arm,rs in (("C0",pre),("C1",rr),("C2",rr)):
            cut=one(rs,"state",case=i,arm=arm,stage="cut")
            end=one(rs,"state",case=i,arm=arm,stage="end")
            dec=one(rs,"decision",case=i,arm=arm);j=one(rs,"judge",case=i,arm=arm)
            need(rs.index(cut)<rs.index(dec)<rs.index(j)<rs.index(end) and (arm!="C0" or rs.index(cut)<rs.index(saved)<rs.index(dec)),
                 "interpretation performed before cut or native save")
            for st in (cut,end):
                need((st["owner"],st["world"],st["token"])==(o,w,words[o,k]) and st["paused"] and not st["pending"] and
                     0<st["own_bytes"]<=65536 and 0<=st["step"]<=H and st["step"]<=st["expense"]<=6*st["step"] and
                     st["scene"]["body"]==[a-b for a,b in zip(st["pos"],layout["start"])] and
                     st["scene"]["dir"]==st["native_dir"]==st["ob"]["dir"],"individual identity/body/physical cap")
                need(st["scene"]["ref"]==layout["ref"] and st["ob"]["ref"]==layout["ref"],"wrong reference for sight")
                for ok,p,q in zip(st["scene"]["seen"],st["scene"]["o"]+[st["scene"]["s"]],layout["objects"]+[layout["station"]]):
                    if ok:need(p==[a-b for a,b in zip(q,layout["start"])],"a retained public landmark moved")
                largest_own=max(largest_own,st["own_bytes"])
            need(not cut["decided"] and cut["choice"]==-1 and end["decided"] and end["finished"] and
                 (dec["owner"],dec["world"],dec["token"],dec["prepaid_step"],dec["prepaid_cost"],dec["scene"],dec["mask"])==
                 (o,w,cut["token"],cut["step"],cut["expense"],cut["scene"],cut["mask"]) and
                 bool(dec["live"])==(not cut["finished"] and cut["ob"]["remaining"]>0) and
                 (cut["ready"] or not dec["live"]) and cut["ready"]==all(cut["scene"]["seen"]),
                 "not a stable legal predecision cut")
            mask,cn=(63,0) if arm=="C2" else (masks[o,k],confirms[o,k])
            dj=direct(cut["scene"],mask,cn,dec["live"])
            need(stripped(j,"type","arm","case")==dj and dec["choice"]==end["choice"]==dj["expected"] and
                 cut["mask"]==end["mask"]==mask and cut["confirmed"]==end["confirmed"]==cn,"same-information elimination")
            need(cut["records"]==cut["mrecords"]==end["records"]==end["mrecords"]==(0 if arm=="C2" else 4) and
                 cut["lineage_fp"]==end["lineage_fp"] and cut["meaning_fp"]==end["meaning_fp"] and
                 (arm!="C2" or (cut["lineage_fp"]=="0" and dec["choice"]==0)),"teacher/history contamination")
            bodies={}
            for stage,st in (("cut",cut),("end",end)):
                for kind in ("body","world"):
                    bodies[stage,kind]=same_state_blob(path,base,arm,stage,kind,st)
            states[arm]=(cut,end);byarm[arm]=(dec,j);lcomp[arm]=bodies;directs[arm]=dj
            suffix=stream(rs,i,arm)
            if suffix:need(rs.index(j)<rs.index(suffix[0][0])<rs.index(suffix[-1][1])<rs.index(end),"action preceded own decision")
            paid=ledger(suffix,i,arm,layout,cut["step"],cut["expense"],cut["pos"],cut["native_dir"],cut["ob"],dec["choice"],end)
            if dec["choice"]==0:need(paid["steps"]==paid["expense"]==paid["picked"]==0,"charged or acted on UNKNOWN")
            pays[arm]=paid;actual[arm]+=paid["steps"];fees[arm]+=paid["expense"]
        c,e=states["C0"];a,b=states["C1"];blank,_=states["C2"]
        need(stripped(c,"arm")==stripped(a,"arm") and stripped(e,"arm")==stripped(b,"arm") and
             all(stripped(x,"arm")==stripped(y,"arm") for x,y in zip(byarm["C0"],byarm["C1"])) and
             lcomp["C0"]==lcomp["C1"] and pays["C0"]==pays["C1"],"C0/C1 complete state/decision/receipt differs")
        for key in "owner world token step expense paused pending decided choice finished ready scene ob pos native_clock native_hand native_dir body_bytes world_bytes body_fp world_fp".split():
            need(c[key]==blank[key],f"C2 changed physical context or prepaid cost: {key}")
        need(all(lcomp["C2"]["cut",key]==lcomp["C0"]["cut",key] for key in ("body","world")),"C2 not same physical cut")
        life=joint_artifact(raw,layout,c,masks,confirms,lcomp["C0"]["cut","body"],lcomp["C0"]["cut","world"])
        need(lifeblob.setdefault(o,life)==life,"one owner's historical lineage changed across fresh worlds")
        pref=stream(pre,i,"prefix")
        if pref:need(pre.index(pref[-1][1])<pre.index(c),"prepaid scout receipt not prior to cut")
        prepay=ledger(pref,i,"prefix",layout,0,0,layout["start"],layout["dir"],None,0,c)
        need(prepay["picked"]==0,"teacher or target in scouting")
        actual["prefix"]+=prepay["steps"];fees["prefix"]+=prepay["expense"]
        need(re["new_actions"]==pays["C1"]["steps"]+pays["C2"]["steps"] and
             re["new_expense"]==pays["C1"]["expense"]+pays["C2"]["expense"],"resume double charge")
        dec=byarm["C1"][0];chosen=dec["choice"];picked=pays["C1"]["picked"];v=directs["C1"]
        correct=truth!=0 and chosen==picked==truth
        memory=correct and byarm["C2"][0]["choice"]==0
        split=bool(dec["live"] and c["ready"] and proposals(c["scene"])[0] and v["id1"] and v["id2"] and not chosen)
        plural=bool(memory and bin(v["mask"]).count("1")>1 and not v["undefined"] and bool(v["id1"])!=bool(v["id2"]))
        nmem+=int(memory);multi+=int(plural);disagree+=int(split)
        bad=bool(chosen and (truth!=chosen or (picked and picked!=chosen)))
        wrong+=int(bad)
        if memory:affected.add(o)
        reason=("incomplete_or_exhausted" if not dec["live"] or not c["ready"] else "natural_distance_tie" if not truth else
                "certain_wrong" if bad else "useful_multi_consensus" if plural else "useful_singleton" if memory else
                "genuine_definite_disagreement" if split else "other_unknown" if not chosen else "selected_without_transfer")
        outcomes[reason]+=1
        summ.append(dict(case=i,owner=o,word=k,truth=truth,choice=chosen,actual_first_pick=picked,C2=byarm["C2"][0]["choice"],
             causal_comparator=v,classification=reason,joint_bytes=len(raw),joint_sha256=hashlib.sha256(raw).hexdigest(),
             actual_steps=dict(prefix=prepay["steps"],**{z:pays[z]["steps"] for z in pays}),
             actual_cost=dict(prefix=prepay["expense"],**{z:pays[z]["expense"] for z in pays}),
             attributable_cost={z:prepay["expense"]+pays[z]["expense"] for z in pays}))
    need(len(set(pids))==16 and len(set(lifeblob.values()))==4 and len(lifeblob)==4,"some owner or fresh process reused")
    need(src["new_actions"]==actual["prefix"]+actual["C0"] and src["new_expense"]==fees["prefix"]+fees["C0"] and src["new_teachers"]==0,
         "producer double-charge/teacher")
    need(sum(actual.values())<=8192 and sum(actual.values())==len(where(pre,"receipt"))+sum(actual[a] for a in ("C1","C2")),
         "not the sum of newly observed physical actions")
    ctl=where(pre,"control")
    need(Counter(x["name"] for x in ctl)==Counter(["foreign_owner","foreign_world","inconsistent_evidence_mask","pending_save","truncated","interrupted_write"]),
         "not the six specified control families")
    for x in ctl:
        if x["name"]!="interrupted_write":need(x["rejected"]==1,"missing actual rejection")
    interruption=one(ctl,"control",name="interrupted_write")
    ca=(path/"case-00.ggr").read_bytes();cb=(path/"case-01.ggr").read_bytes()
    need(ca!=cb and (path/"control-interrupt.ggr").read_bytes()==ca and
         (path/"control-interrupt.ggr.new").read_bytes()==cb[:len(cb)//2] and
         interruption["original_equal"]==interruption["fresh_open"]==interruption["partial_prefix_exact"]==1 and
         interruption["partial_bytes"]==len(cb)//2 and interruption["actual_stop"]==signal.SIGSTOP and
         interruption["actual_exit_signal"]==signal.SIGKILL and interruption["child_pid"] not in set(pids+[pid]),
         "interrupted staging did not preserve old distinct valid original")
    tc=(path/"control-truncated.ggr").read_bytes();ic=(path/"control-inconsistent.ggr").read_bytes()
    need(tc==ca[:-1] and len(ic)==len(ca) and ic[:29]==ca[:29] and ic[29]==(ca[29]^1) and ic[30:-8]==ca[30:-8] and
         struct.unpack("<Q",ic[-8:])[0]==fnv(ic[:-8]),"malformed control did not isolate saved-evidence consistency")
    ptest=one(pre,"control",name="pending_save");index=pre.index(ptest)
    need(index>0 and pre[index-1]["type"]=="commit" and pre[index+1]["type"]=="receipt" and
         pre[index-1]["step"]==pre[index+1]["step"] and pre[index-1]["arm"]=="prefix","pending control did not occur on a real unpaid intent")
    rawbytes=sum(p.stat().st_size for p in path.rglob("*") if p.is_file())
    need(rawbytes<=48*1024*1024,"native originals exceed raw cap")
    good=nmem>=4 and len(affected)>=2 and multi>=1 and disagree>=1 and wrong==0
    status=("PERSISTENCE_PASS / FUNCTIONAL_IMPACT_FAIL_CERTAIN_WRONG" if wrong else
            "PERSISTENCE_PASS / FUNCTIONAL_IMPACT_PASS" if good else "PERSISTENCE_PASS / FUNCTIONAL_IMPACT_UNVERIFIED")
    return dict(status=status,
        known_limit="A finite synthetic physical task. No claim of open-ended semantics, lifelong identity, general teaching, consciousness, or continuity with a prior GNLE09 physical world.",
        real_reconstructed_owners=4,source_words=8,historical_actual_confirmations=15,historical_opportunities=16,source_checks=lineage_summary,
        historical_teaching_charged_now=0,new_teachers=0,prospective_cases=16,identity_world_history_prepaid_exact=16,continuous_vs_fresh_exact=16,
        producer_pid=pid,fresh_process_pids=pids,unique_new_PIDs=16,memory_correct_C2_unknown=nmem,affected_owners=sorted(affected),
        useful_multi_hypothesis_consensus=multi,genuine_disagreement_refused=disagree,certain_wrong=wrong,verified_negative_controls=6,
        verified_cross_owner_contamination=0,verified_double_charge=0,paid_new_actions=dict(actual),paid_new_cost=dict(fees),
        paid_new_actions_total=sum(actual.values()),max_own_bytes=largest_own,max_joint_bytes=largest_joint,native_raw_bytes=rawbytes,
        classifications=dict(outcomes),cases=summ)

if __name__=="__main__":
    try:
        need(len(sys.argv)==2,"usage: SCORE.py RUN_DIR")
        print(json.dumps(run(Path(sys.argv[1])),sort_keys=True,separators=(",",":")))
    except (OSError,RuntimeError,ValueError,KeyError,IndexError,TypeError,struct.error) as exc:
        print(json.dumps({"status":"RAW_EVIDENCE_INCOMPLETE_OR_DISAGREES","detail":str(exc)},sort_keys=True))
        sys.exit(2)

#!/usr/bin/env python3
"""Frozen, read-only GNLE11 adjudication from actual archive; no native code or teacher."""
import hashlib,itertools,json,sys
from collections import Counter,defaultdict
from pathlib import Path
def need(test,why):
    if not test: raise ValueError(why)
def fnv(b):
    h=14695981039346656037
    for c in b:h=((h^c)*1099511628211)&((1<<64)-1)
    return str(h)
def fields(o):
    a=[(-1 if c=="-" else int(c)) for c in o["cells"]]
    need(len(a)==100,"public receipt cell shape")
    return [a[i:i+4] for i in range(0,100,4)]
def oh(o):
    c=fields(o);v=[0x384c4250,1]+[k for a in c for k in a[:3]]+[a[3] for a in c]+[o[k] for k in ("dir","initial","hand","remaining","ref")]
    return fnv(b"".join((i&0xffffffff).to_bytes(4,"little") for i in v))
def md(a,b):return abs(a[0]-b[0])+abs(a[1]-b[1])
def rank(a,b,far):return 0 if a==b else (1 if (a>b)==far else 2)
def refs(s):
    if not all(s["seen"]):return [0]*6
    p,q=s["objects"];station=s["station"];body=s["body"]
    def proj(x):return (x[0]-body[0],x[1]-body[1],body[0]-x[0],body[1]-x[1])[s["heading"]]
    return [rank(md(p,station),md(q,station),0),rank(md(p,station),md(q,station),1),1,2,rank(proj(p),proj(q),0),rank(proj(p),proj(q),1)]
def fit(es):
    mask=63;ct=0
    for e in es:
        h=refs(e["scene"]);ok=bool(e["received"] and e["point"] in (1,2) and e["point"]==e["actual"] and e["pick_attempted"] and h[0])
        need(ok==bool(e["confirmed"]),"geometric/receipt admission");need(mask==e["before"],"evidence prefix")
        if ok:
            ct+=1
            for i,p in enumerate(h):
                if p and p!=e["point"]:mask&=~(1<<i)
        need(mask==e["after"],"independent evidence elimination")
    return mask,ct
def consensus(s,mask,n):
    h=refs(s);t={p for i,p in enumerate(h) if mask&(1<<i)}
    return next(iter(t)) if h[0] and n and len(t)==1 and 0 not in t else 0
def shortcuts(s,initial,room):
    # Native birth-goal and original hidden birth positions are conservative evaluator-only
    # diagnostics, not observations guaranteed available to an agent. No choices are made here.
    p,q=s["objects"];body=s["body"];axis=int(room["axis"]=="y");cut=room["fence"]
    def home(t):v=t[axis];return 0 if v==cut else (1 if (v<cut)==(cut>0) else -1)
    def side_match(sign):
        p1,p2=(home(t)==sign for t in (p,q));return (1 if p1 else 2) if p1!=p2 else 0
    d={"fixed_id_1":1,"fixed_id_2":2,"native_origin_away_id":room["away_id"],"native_origin_home_id":room["home_id"],
       "native_current_home_region":side_match(1),"native_current_away_region":side_match(-1),
       "body_left":refs(s)[4],"body_right":refs(s)[5]}
    if not all(s["seen"]):return {k:0 for k in d}
    for axis0,i in [("x",0),("y",1)]:
        d["world_"+axis0+"_low"]=rank(p[i],q[i],False);d["world_"+axis0+"_high"]=rank(p[i],q[i],True)
    for label,pt in (("birth_origin",[0,0]),("current_body",body),
                     ("native_birth_site_1",initial["native_objs"][0]),("native_birth_site_2",initial["native_objs"][1])):
        a,b=md(p,pt),md(q,pt)
        d[label+"_near"]=rank(a,b,False);d[label+"_far"]=rank(a,b,True)
    return d
def one(rows,kind,**fields0):
    out=[r for r in rows if r["type"]==kind and all(r.get(k)==v for k,v in fields0.items())]
    need(len(out)==1,f"{kind} {fields0} expected one, observed {len(out)}");return out[0]
def select(rows,kind,**fields0):return [r for r in rows if r["type"]==kind and all(r.get(k)==v for k,v in fields0.items())]
def main():
    base=Path(sys.argv[1]);maps={}
    for line in (Path(__file__).resolve().parent/"MAPS.tsv").read_text().splitlines():
        i,seed,ref,perm,word,near,d1,d2=map(int,line.split("\t"));maps[i]=(seed,ref,perm,word,near,d1,d2)
    need(set(maps)==set(range(1,17)) and sum(m[4] for m in maps.values())==8,"fixed cohort")
    rows=[];pids={};teacher_count=0;total_wait=0;actual=0;fees=0
    for phase in (1,2,3):
        phase_rows=[json.loads(s) for s in (base/f"p{phase}.jsonl").read_text().splitlines()]
        need(all(r["phase"]==phase and r["seq"]==i+1 for i,r in enumerate(phase_rows)),"raw row order")
        pids[phase]=one(phase_rows,"process")["pid"];need(all(r["pid"]==pids[phase] for r in phase_rows),"PID")
        end=one(phase_rows,"end");paid=select(phase_rows,"receipt")
        need(len(paid)==end["actions"] and sum(r["charge"] for r in paid)==end["charge"],"actual cost denominator")
        actual+=len(paid);fees+=end["charge"];total_wait+=end["wait_ns"]
        need(0<=end["wait_ns"]<=300000000000 and 0<=end["own_max"]<=65536,"phase caps")
        if phase!=1:
            for j in range(1,phase):need(one(phase_rows,"predecessor",old_phase=j)["old"]==pids[j],"fresh PID/reaped predecessor")
        if phase==3:need(not paid and not select(phase_rows,"request") and end["wait_ns"]==0,"L7 passive only")
        if phase in (1,2):
            pub=(base/f"teacher{phase}.public.tsv").read_text().splitlines()
            req=[r for r in select(phase_rows,"request") if r["public_id"]>0];need(len(pub)==len(req)<=16,"actual public budget")
            answers=(base/f"teacher{phase}.reply.tsv").read_text().splitlines() if pub else []
            need(len(pub)==len(answers),"no missing or replacement replies");teacher_count+=len(answers)
            for j,(line,answer,r) in enumerate(zip(pub,answers,req)):
                o=r["owner"];s=r["scene"];v=maps[o];qid=1+j+16*(phase-1)
                need(r["public_id"]==qid and all(s["seen"]) and refs(s)[0],"illegal teacher input")
                expected=[qid,v[3],"near" if v[4] else "far",s["ref"],*s["station"],*s["objects"][0],*s["objects"][1]]
                need(line=="\t".join(map(str,expected)),"extra/missing public teacher field")
                q=one(phase_rows,"accepted_teaching_input",public_id=qid)
                need(answer==str(qid)+"\t"+str(q["point"]) and q["received"] and q["point"] in (0,1,2),"response differs from archive")
            wait=one(phase_rows,"teacher_wait");need(wait["issued"]==len(pub) and wait["wait_ns"]==end["wait_ns"],"batch wait accounting")
        rows+=phase_rows
    need(len(set(pids.values()))==3 and actual<=12288 and total_wait<=600000000000 and teacher_count<=32,"aggregate caps")
    # Three-stage raw trace: no step counted twice across actual prefixes/suffixes.
    cs=select(rows,"commit");ns=select(rows,"native_commit");rs=select(rows,"receipt")
    def key(r):return (r["owner"],r["arm"],r["step"])
    cm={key(r):r for r in cs};nm={key(r):r for r in ns};rm={key(r):r for r in rs}
    need(len(cm)==len(cs)==len(nm)==len(ns)==len(rm)==len(rs)==actual and set(cm)==set(nm)==set(rm),"duplicate/missing action")
    laws=[((1,3,6),(6,2,4)),((5,1,3),(2,6,3)),((3,6,1),(3,1,6)),((2,2,5),(5,1,1))]
    streams=defaultdict(list)
    for idx,r in rm.items():
        c,n=cm[idx],nm[idx];b,e=c["before"],r["after"];a=r["action"];bf=fields(b)[17];af=fields(e)[17]
        need(c["phase"]==n["phase"]==r["phase"] and c["seq"]<n["seq"]<r["seq"],"operation preceded commitment")
        need(c["target"]==r["target"] and a==n["action"]==c["action"] and oh(b)==c["pubhash"],"public/native commit/action")
        need(c["world"]==r["world"]==130000+r["owner"] and c["cost_pre"]+r["charge"]==r["total"] and 0<=r["step"]<128 and e["remaining"]==b["remaining"]-1==127-r["step"],"native time/cost")
        moved=a==0 and bf[0]==0;pick=bf[2] if a==3 and not b["hand"] and bf[0]==0 else 0
        drop=b["hand"] if a==4 and bf[0]==0 and not bf[2] else 0
        charge=laws[(r["owner"]-1)%4][bool(b["hand"])][bf[3]] if moved else 1
        need(bool(r["moved"])==moved and r["picked"]==pick and r["dropped"]==drop and e["hand"]==(pick or (0 if drop else b["hand"])) and r["charge"]==charge,"paid own transfer/movement law")
        need(not pick or af[2]==0,"picked object not removed from grid");need(not drop or (not af[1] and af[2]==drop),"not neutral drop")
        need(e["initial"]==b["initial"] and e["ref"]==b["ref"] and e["dir"]==(b["dir"]+(a==2)-(a==1))%4,"heading/reference")
        streams[r["owner"],r["arm"]].append((c,r))
    for stream in streams.values():
        for (c0,r0),(c1,r1) in zip(stream,stream[1:]):
            need(not r0["halted"] and r1["step"]==r0["step"]+1 and c1["before"]==r0["after"] and c1["cost_pre"]==r0["total"],"stream replay/physical discontinuity")
    for s in select(rows,"save")+select(rows,"reopen"):
        blob=(base/f"life-{s['owner']}-{s['tag']}.life").read_bytes()
        need(len(blob)==s["bytes"]<=16384 and fnv(blob)==s["fp"],"joint file differs")
    controls=select(rows,"control");known_controls={"pending_save","illegal_drop_no_transfer","held_duplicate_pick","witnessed_old_position_invalidated","foreign_teacher","replayed_teacher","record_vs_saved_candidate"}
    seen_control={r["name"] for r in controls};need(len(seen_control)==len(controls) and seen_control<=known_controls and all(r["ok"] for r in controls),"duplicate/failed control")
    missing_control=sorted(known_controls-seen_control);by=[];A=[];B=[];shrink=[];twomoves=[];C=[];D=[];wrong=[]
    for o,v in maps.items():
        cr=[r for r in rows if r.get("owner")==o];b=one(cr,"state",stage="birth");birth=one(cr,"knowledge",stage="birth");reg=one(cr,"birth_region")
        need(b["step"]==b["cost"]==birth["records"]==birth["confirmed"]==0 and birth["mask"]==63 and b["native_target"]==reg["away_id"]==3-reg["home_id"],"actual empty birth and region")
        es=select(cr,"lesson");moves=select(cr,"relocation");needs=select(cr,"request");pre=select(cr,"predecision")
        need(1<=len(es)==len(moves)==len(needs)<=2 and [e["index"] for e in es]==list(range(len(es))),"lifetime opportunity count")
        need(pre[0]["choice"]==0 and pre[0]["prefix"]==0 and pre[0]["mask"]==63,"original pre-instruction judgment")
        for j,(e,m,q,d) in enumerate(zip(es,moves,needs,pre)):
            s=e["scene"];need(q["word"]==str(v[3]) and q["world"]==130000+o and s==q["scene"]==d["scene"] and q["step"]==d["step"] and q["seq"]>d["seq"],"decision/teacher cut")
            need(d["choice"]==consensus(s,*fit(es[:j])) and d["mask"]==fit(es[:j])[0],"own actual decision at evidence prefix")
            if e["pick_attempted"]:
                rr=rm[(o,"life",e["pick_step"])];cc=cm[(o,"life",e["pick_step"])]
                need(rr["mode"]=="teaching" and rr["picked"]==e["actual"] and rr["action"]==3 and cc["pubhash"]==e["pick_pre"] and oh(rr["after"])==e["pick_post"],"retained first paid own transfer")
            if m["changed"]:
                need(m["id"]==m["actual"]==e["actual"]!=0 and m["start_step"]==e["end_step"] and m["end_step"]>m["start_step"] and m["end_cost"]>m["start_cost"] and m["origin"]==e["scene"]["objects"][m["id"]-1] and m["site"]!=m["origin"] and m["scene"]["objects"][m["id"]-1]==m["site"],"witnessed changed neutral drop")
                pp=one(cr,"placement_plan",index=j);pool=pp["eligible"];need(pool and m["site"]==pp["chosen"]==pool[v[5+j]%len(pool)] and pool==sorted(pool,key=lambda p:(p[1],p[0])),"one neutral selector")
                drops=[rr for _,rr in streams[o,"life"] if m["start_step"]<=rr["step"]<m["end_step"] and rr["action"]==4]
                need(len(drops)==1 and drops[0]["dropped"]==m["id"],"not one real selected Drop")
        mask,n=fit(es);state2=one(cr,"state",stage="L2_end");a=bool(es[0]["confirmed"] and moves[0]["changed"] and all(state2["scene"]["seen"]) and not state2["done"] and not state2["obs"]["hand"])
        zero=one(cr,"save",tag="L2" if a else "L2-stop");report={"owner":o,"first_confirmed":bool(es[0]["confirmed"]),"first_relocated":bool(moves[0]["changed"]),"continued_after_reopen":a,"B":False,"C":False,"D":False}
        if not a:
            need(len(es)==1 and not select(cr,"reopen") and not select(cr,"frozen_choices"),"unauthorized retry after stopped first opportunity");by.append(report);continue
        A.append(o);r2=one(cr,"reopen",phase=2,tag="L2");s2=one(cr,"state",stage="L2_reopen")
        need(len(es)==2 and all(r2[k]==zero[k] for k in ("fp","step","cost","bytes")) and all(s2[k]==state2[k] for k in ("scene","obs","world_fp","actor_fp","native_objs")) and r2["seq"]<needs[1]["seq"] and pids[1]!=pids[2],"actual fresh restart before second legal opportunity")
        second=bool(es[1]["confirmed"]);report["second_confirmed"]=second;report["B"]=second;report["second_relocated"]=bool(moves[1]["changed"])
        if second:
            B.append(o)
            if es[1]["after"]!=es[1]["before"] and not (es[1]["after"]&~es[1]["before"]):shrink.append(o)
            if moves[1]["changed"]:twomoves.append(o)
        final=one(cr,"lifetime_verified");need(final["records"]==2 and final["confirmed"]==n and final["mask"]==mask and not final["new_actions"] and not final["new_teacher"],"acquired records not retained on final reopen")
        last=one(cr,"state",stage="L5_end");qualified=second and moves[1]["changed"] and all(last["scene"]["seen"]) and not last["done"] and not last["obs"]["hand"]
        tag="final" if qualified else "final-stop";saved=one(cr,"save",tag=tag);opened=one(cr,"reopen",tag=tag)
        need(saved["pid"]!=opened["pid"] and all(saved[k]==opened[k] for k in ("fp","bytes","stage_live","step","cost")),"wrong final fresh archive")
        if not qualified:
            need(final["stage_live"]==6 and not select(cr,"frozen_choices"),"withdrawal after unqualified second placement");by.append(report);continue
        need(final["stage_live"]==7,"missing L7");cut=one(cr,"state",stage="L6_cut");s=cut["scene"];df=one(cr,"frozen_choices");ss=select(cr,"suffix_result");frozen=one(cr,"save",tag="cut")
        need(all(s["seen"]) and cut["native_objs"]==s["objects"] and cut["native_station"][v[1]-1]==s["station"] and cut["scene"]==last["scene"],"final true native geometry")
        first_es=[e for e in es if e["confirmed"]][:1];first=consensus(s,*fit(first_es)) if first_es else 0
        target=refs(s)[int(not v[4])];latest=next((e["point"] for e in reversed(es) if e["received"] and e["point"]),0);full=consensus(s,mask,n)
        expected=[0,first,latest if refs(s)[0] else 0,full]
        need(df["choices"]==expected and df["direct"]==full and df["direct_mask"]==mask and df["direct_confirmed"]==n and frozen["step"]==cut["step"]==df["step"] and frozen["cost"]==cut["cost"]==df["cost"],"incorrect or unfair contemporaneous comparator")
        need([k["arm"] for k in ss]==["B0","B1","B2","B34"] and df["seq"]<min(t["seq"] for t in ss),"branches were not precommitted")
        need(one(cr,"predecision",stage_live=6)["choice"]==full,"not own withdrawn decision")
        for arm in ss:
            ar=arm["arm"];bb=one(cr,"suffix_commit",arm=ar);stream=streams[o,ar];need(all(bb[k]==cut[k] for k in ("step","cost","world_fp","actor_fp")) and bb["choice"]==arm["choice"] and bb["seq"]<arm["seq"],"not same physical cut")
            need(len(stream)==arm["own_suffix_steps"] and sum(rr["charge"] for _,rr in stream)==arm["own_suffix_charge"] and arm["end_step"]==cut["step"]+len(stream) and arm["end_cost"]==cut["cost"]+arm["own_suffix_charge"],"copied outcome or unbilled suffix")
            if stream:need(stream[0][0]["before"]==cut["obs"] and stream[0][0]["step"]==cut["step"] and stream[0][0]["cost_pre"]==cut["cost"] and all(z["target"]==arm["choice"] for z,_ in stream),"branch origin/intent")
            picks=[rr for _,rr in stream if rr["action"]==3];need(len(picks)<=1 and arm["actual"]==(picks[0]["picked"] if picks else 0) and (arm["choice"] or not stream),"suffix result not actual")
        correct=target!=0 and ss[-1]["actual"]==target and full==target
        if n==2 and full and ((target and full!=target) or not target or (ss[-1]["actual"] and ss[-1]["actual"]!=target)):wrong.append(o)
        changed=bool(n==2 and first!=target and correct);report.update({"C":changed,"withdrawal_truth":target,"choices":expected,"first_pick_B34":ss[-1]["actual"]})
        if changed:C.append(o)
        ds=[(e["scene"],e["point"]) for e in es if e["confirmed"]]+[(s,target)]
        views=[]; remembered_site=None
        for s0,truth in ds:
            policy=shortcuts(s0,b,reg)
            if remembered_site is None:
                policy["most_recent_demonstrated_site_near"]=policy["most_recent_demonstrated_site_far"]=0
            else:
                a1,a2=(md(q,remembered_site) for q in s0["objects"])
                policy["most_recent_demonstrated_site_near"]=rank(a1,a2,False);policy["most_recent_demonstrated_site_far"]=rank(a1,a2,True)
            views.append((policy,truth))
            if truth:remembered_site=s0["objects"][truth-1]
        possible=sorted(k for k in views[-1][0] if not any(truth and v0[k] and v0[k]!=truth for v0,truth in views))
        opposite=n==2 and es[0]["point"]!=es[1]["point"];true_h=int(not v[4]);truthful=all(e["point"]==refs(e["scene"])[true_h] for e in es if e["confirmed"]);wrong_latest_choice=bool(target and latest and target!=latest and ss[2]["choice"]==latest);wrong_latest_pick=bool(wrong_latest_choice and ss[2]["actual"]==latest);separated=bool(opposite and truthful and (mask&(1<<true_h)) and correct and wrong_latest_pick and not possible)
        report.update({"opposite":opposite,"both_demonstrations_match_public_convention":truthful,"latest_choice_wrong":wrong_latest_choice,"latest_pick_actually_wrong":wrong_latest_pick,"shortcut_still_compatible":possible,"D":separated})
        if separated:D.append(o)
        by.append(report)
    glob=not missing_control
    summary={"cohort":16,"counts":{"first_fresh_reopen":len(A),"second_confirmed":len(B),"strict_mask_shrink":len(shrink),"retained_first_and_second_relocated":len(twomoves),"contribution_over_first":len(C),"opposite_transfer_excluding_named_shortcuts":len(D)},
      "gates":{"A":"PASS" if glob and len(A)>=12 else "NOT_PASS","B":"PASS" if glob and len(B)>=8 and len(shrink)>=4 and len(twomoves)>=4 else "NOT_PASS",
               "C":"PASS" if glob and len(C)>=3 and not wrong else "NOT_PASS","D":"PASS" if glob and len(D)>=2 else "INSUFFICIENT_RELATIONAL_DISCRIMINATION" if len(D)<2 else "NOT_PASS_CONTROLS"},
      "controls_not_exercised":missing_control,"wrong_certain_complete_evidence":wrong,"members":{"A":A,"B":B,"mask_shrink":shrink,"second_move":twomoves,"C":C,"D":D},
      "teacher_replies":teacher_count,"actual_native_steps":actual,"actual_native_charge":fees,"teacher_wait_ns":total_wait,
      "distinct_phase_pids":pids,"individuals":by,"limit":"finite within-world supervised Carry association; same-information analytic rule may tie; not language, subjective experience, or long-term open-world learning"}
    print(json.dumps(summary,sort_keys=True,ensure_ascii=False,indent=2))
if __name__=="__main__":main()

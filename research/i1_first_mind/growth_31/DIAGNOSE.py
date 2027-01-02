#!/usr/bin/env python3
"""GNLE29-A v10.19. One read-only diagnostic of exact prior GNLE28B raw.
No scorer oracle, native/actor execution, simulation, seed, new physics, or
hidden map in own L/U and NO_ROUTE analysis. Evaluator custody is separate.
"""
import collections
import copy
import hashlib
import heapq
import io
import json
import posixpath
import sys
import tarfile
from pathlib import Path
EXPECTED_SHA="97469f7b670586261bbdcae42a1f6f2cad3d1558697d01467a2fdda9c5ce7015"
PH={"p1":1,"p2":2,"p3":3,"p4":4}
V=((0,-1),(1,0),(0,1),(-1,0))
FEE=(1,3,6)
K=12
checks=collections.Counter();errors=[]
def ck(ok,k,ctx=None):
    checks[k]+=1
    if not ok:
        checks["DISCREPANCIES"]+=1
        if len(errors)<50:errors.append([k,ctx])
def require(ok,msg):
    if not ok:raise ValueError(msg)
def t(z):return PH[z["phase"]],z["seq"]
def mk(z,a=None,ref=None,**kw):
    if z is None:return None
    out=dict(phase=z["phase"],seq=z["seq"],pid=z["pid"])
    if a is not None:out["actor"]="AB"[a]
    if ref is not None:out["own_ref"]=ref
    out.update(kw);return out
def hmk(h,**kw):return mk(h["row"],h["actor"],h["meta"]["ref"],own_kind=h["kind"],**kw) if h else None
def add(p,q):return (p[0]+q[0],p[1]+q[1])
def sub(p,q):return (p[0]-q[0],p[1]-q[1])
def at(o,i):
    h=o["dir"];f,r=i//5-2,i%5-2;d,right=V[h],V[(h+1)%4]
    return o["local"][0]+f*d[0]+r*right[0],o["local"][1]+f*d[1]+r*right[1]
def see(o,token):return [at(o,i) for i,c in enumerate(o["cells"]) if c[0]==0 and c[2]==token]
def visible(o,p):return next((c for i,c in enumerate(o["cells"]) if c[0]>=0 and at(o,i)==tuple(p)),None)
def peers(o):return {at(o,i) for i,c in enumerate(o["cells"]) if c[0]==0 and c[4]==1}
def ib(p):return all(-K<=z<=K for z in p)
def pjson(p):return list(p) if p is not None else None
def world_cell(w,p):return w["cells"][p[1]*w["n"]+p[0]]
def actual_ground(w,token):
    return next(([i%w["n"],i//w["n"]] for i,c in enumerate(w["cells"]) if c[2]==token),None)
def resource(w,a):
    b=w["bodies"][a];return dict(R=b["reserve"],step=b["step"],hand=b["hand"],stopped=b["stopped"],refused=b["refused"],world_paid=w["paid"],world_D=w["dissipated"],world_S=w["stock"])
def read_archive(path):
    data=path.read_bytes();sha=hashlib.sha256(data).hexdigest();require(sha==EXPECTED_SHA,"exact prior GNLE28B archive SHA mismatch")
    allowed={f"native/p{i}.{s}" for i in (1,2,3,4) for s in ("jsonl","done")};files={}
    with tarfile.open(fileobj=io.BytesIO(data),mode="r:gz") as ar:
        seen=set()
        for m in ar.getmembers():
            n=posixpath.normpath(m.name);require(n not in seen and n!=".." and not n.startswith("../") and not n.startswith("/"),"archive path/duplicate");seen.add(n)
            if not m.isfile():
                require(m.isdir(),"archive special member")
                continue
            if n in allowed:
                require(m.size<64*1024*1024,"native member exceeds cap")
                f=ar.extractfile(m);require(f is not None,"missing actual native member");files[n]=f.read();require(len(files[n])==m.size,"native member size")
    require(set(files)==allowed,"exact eight native original journal/exit members required")
    phases=[];pids=[];info=[]
    for i in (1,2,3,4):
        n=f"native/p{i}";rs=[json.loads(s) for s in files[n+".jsonl"].decode("utf-8").splitlines() if s]
        require(bool(rs),"empty native phase");pid=rs[0]["pid"];pids.append(pid)
        ck(all(z["phase"]==f"p{i}" and z["seq"]==j and z["pid"]==pid for j,z in enumerate(rs,1)),"actual_contiguous_phase",i)
        attempts=sum(z["type"]=="settle" and z.get("receipt") is not None for z in rs)
        ck(list(map(int,files[n+".done"].decode("ascii").split()))==[pid,len(rs),attempts] and rs[-1]["type"]=="end" and rs[-1]["attempts"]==attempts,"actual_process_exit_marker",i)
        ck([(z["old_phase"],z["old_pid"],z["exited"]) for z in rs if z["type"]=="predecessor"]==[(f"p{k+1}",pids[k],True) for k in range(i-1)],"actual_predecessor_exit_chain",i)
        phases.append(rs);info.append(dict(phase=f"p{i}",pid=pid,rows=len(rs),attempts_all_raw=attempts,sha256=hashlib.sha256(files[n+".jsonl"]).hexdigest()))
    ck(len(set(pids))==4,"four_actual_pids")
    return phases,dict(archive_sha256=sha,archive_bytes=len(data),members_read=sorted(files),phase_records=info)
def make_branch(w,schedule,meta,h=None):
    return {"world":w,"schedule":schedule,"meta":list(meta),"h":[list(x) for x in h] if h is not None else [[],[]],"ops":[],"choices":[[],[]],"messages":[[],[]],"grants":[[],[]],"events":[[],[]],"ends":[],"pending":None,"reopens":[]}
def append_hist(b,a,z,o,meta,kind,receipt=None,pre=None,w=None,schedule=None):
    h=b["h"][a]
    ck(meta["ref"]==len(h)+1==meta["observations"],"actual_own_history_ordinal",[z["id"],z["arm"],a,t(z)])
    h.append(dict(actor=a,row=z,time=t(z),view=o,meta=meta,kind=kind,receipt=receipt,pre=pre,world=w if w is not None else b["world"],schedule=schedule if schedule is not None else b["schedule"]))
def track(b,a,z,meta,kind,view=None):
    b["events"][a].append(dict(row=z,time=t(z),meta=meta,kind=kind,view=view,world=b["world"],schedule=b["schedule"]))
def reconstruct(phases):
    specs={};branches={};saved={}
    for rs in phases:
        for z in rs:
            i=z["id"];arm=z["arm"];ty=z["type"]
            if i not in range(1,9) or arm not in ("FIRST","C0","C1","C2","C1A","C1B"):
                continue
            key=(i,arm)
            if ty=="birth":
                w=z["world"];specs[i]=dict(id=i,world=w["world"],owners=[a["owner"] for a in w["bodies"]],objects=w["objects"],base=z["base"],rotation=z["rotation"],start_actor=z["start_actor"])
                b=make_branch(w,z["schedule"],z["minds"]);branches[key]=b
                for a in (0,1):append_hist(b,a,z,z["views"][a],z["minds"][a],"birth")
                continue
            if ty=="reopen":
                old,oldhist=saved[i,z["label"]]
                ck(all(z[x]==old[x] for x in ("joint_pin","world_pin","schedule_pin","contact_pin","world","schedule","minds","contact")),"actual_same_original_joint_reopen",[i,arm,z["label"]])
                if key in branches:
                    b=branches[key]
                    ck(b["pending"] is None and b["meta"]==z["minds"] and [len(h) for h in b["h"]]==[len(h) for h in oldhist],"existing_branch_actual_resume_no_replay",[i,arm])
                    b["world"],b["schedule"]=z["world"],z["schedule"]
                else:
                    b=make_branch(z["world"],z["schedule"],z["minds"],oldhist);branches[key]=b
                b["reopens"].append(z)
                continue
            if ty=="no_natural_unverified_resume":
                continue
            require(key in branches,"formal event before actual birth/reopen")
            b=branches[key];m=b["meta"]
            if ty=="typed_grant":
                a=z["actor"];ck(z["before"]==m[a] and z["before"]["ref"]==z["after"]["ref"],"typed_goal_not_new_own_observation",[i,arm,t(z)])
                b["grants"][a].append(z);m[a]=z["after"];track(b,a,z,m[a],"grant")
            elif ty=="observe":
                a=z["actor"];o=z["observation"];ck(z["memory_before"]==m[a],"actual_own_observation_before",[i,arm,t(z)])
                if z["changed"]:append_hist(b,a,z,o,z["memory_after"],"explicit_changed_observe")
                else:ck(z["memory_after"]==z["memory_before"],"idempotent_own_read",[i,arm,t(z)])
                m[a]=z["memory_after"];track(b,a,z,m[a],"observe",o)
            elif ty=="choice":
                a=z["actor"];ck(z["memory_before"]==m[a] and z["memory_after"]["ref"]==m[a]["ref"],"own_decision_no_fabricated_observation",[i,arm,t(z)])
                b["choices"][a].append(z);m[a]=z["memory_after"];track(b,a,z,m[a],"choice",z["observation"])
            elif ty=="message":
                a=z["actor"];ck(z["private_before"]==m[a] and z["private_before"]["ref"]==z["private_after"]["ref"] and z["world"]==b["world"],"message_no_own_sight_or_physical_time",[i,arm,t(z)])
                b["messages"][a].append(z);m[a]=z["private_after"];track(b,a,z,m[a],"message",z["actor_packets"][a])
            elif ty=="wake":
                b["schedule"]=z["after"]
            elif ty in ("opportunity","signal_opportunity"):
                require(b["pending"] is None,"pending actual operation duplicate")
                ck(z["world_before"]==b["world"] and z["schedule_before"]==b["schedule"],"actual_atomic_pre_cut",[i,arm,t(z)])
                b["pending"]=z
            elif ty in ("settle","signal_settle"):
                c=b["pending"];require(c is not None,"actual settlement before opportunity");a=z["actor"];sig=ty=="signal_settle"
                ck(c["seq"]+1==z["seq"] and c["phase"]==z["phase"] and c["actor"]==a,"adjacent_actual_settlement",[i,arm,t(z)])
                r=z.get("receipt");pre=c["world_before"]["bodies"][a];post=z["world_after"]["bodies"][a];paid=post["step"]-pre["step"];fee=pre["reserve"]-post["reserve"]
                ck(paid in (0,1) and 0<=fee<=6 and (paid==1 or fee==0),"actual_paid_delta",[i,arm,t(z)])
                ck(z["world_after"]["stock"]+z["world_after"]["dissipated"]+sum(x["reserve"] for x in z["world_after"]["bodies"])==192,"native_conservation",i)
                if sig:
                    ck(paid==fee==0 and c["world_before"]==z["world_after"] and z["minds"]==m,"signal_not_physical_or_own_observation",[i,arm,t(z)])
                else:
                    ck(c["peer_memory_pin"]==z["peer_memory_pin"]==m[1-a]["pin"],"no_peer_private_update",[i,arm,t(z)])
                    if z["private_updated"]:
                        ck(r is not None and (paid==1 or r["code"]=="RESOURCE"),"own_actual_receipt_scope",[i,arm,t(z)])
                        append_hist(b,a,z,r["next"],z["own_memory"],"paid" if paid else "resource_guard",r,c["own_view"],z["world_after"],z["schedule_after"])
                    else:ck(paid==0 and z["own_memory"]["ref"]==m[a]["ref"],"no_unpaid_row_as_sight",[i,arm,t(z)])
                    m[a]=z["own_memory"];track(b,a,z,m[a],"settle",z["own_view"])
                b["ops"].append(dict(time=t(z),row=z,before=c,actor=a,paid=paid,fee=fee,signal=sig))
                b["world"],b["schedule"],b["pending"]=z["world_after"],z["schedule_after"],None
            elif ty=="stage_end":
                ck(b["pending"] is None and z["minds"]==m and z["world"]==b["world"],"actual_terminal_stage_state",[i,arm])
                b["ends"].append(z)
            elif ty=="save":
                ck(z["world"]==b["world"] and z["minds"]==m,"actual_original_snapshot",[i,arm,z["label"]])
                saved[i,z["label"]]=(z,[list(h) for h in b["h"]])
    ck(set(specs)==set(range(1,9)),"all_original_eight_formal_worlds")
    for i in specs:
        for a in ("C0","C1","C2"):
            b=branches[i,a];ck(b["pending"] is None and (i,a+"-final") in saved and all(len(h)==b["meta"][j]["ref"] for j,h in enumerate(b["h"])),"closed_actual_main_branch_and_own_refs",[i,a])
    return specs,branches,saved
def lookup(h,ref):return h[ref-1] if 1<=ref<=len(h) else None
def actual_budget(meta,h,through=None):
    """Actual search segment starts at own job search_start reference, not target grant.
    Strictly after start, capped at search_end/end_ref/current. Paid=no-effect counts.
    """
    ref=meta["ref"] if through is None else through
    j=meta["jobs"][1] if meta["job_count"]>=2 else None
    if j is None:return dict(search_latched=False,physical_paid=0,ask=0,units=0,B_left=None)
    start,end=j["refs"][6],j["refs"][7] or j["refs"][3] or ref
    n=sum(x["kind"]=="paid" for x in h[start:min(ref,end)]) if start else 0
    ask=int(meta["communication"]["ask_accepted"])
    ck(n==meta["search_paid"] and n+ask==meta["search_units"] and n+ask<=12,"exact_actual_search_units_from_own_paid_rows",ref)
    return dict(search_latched=bool(start),search_start_ref=start,physical_paid=n,ask=ask,units=n+ask,B_left=12-n-ask if start else None)
def own_map(h,ref):
    m={}
    for e in h[:ref]:
        o=e["view"]
        for i,c in enumerate(o["cells"]):
            if c[0]<0:continue
            p=at(o,i);old=m.get(p);new=(c[0],c[1],c[3])
            if old is not None:ck(old==new,"static_geometry_from_own_observations_only",p)
            m[p]=new
    return m
def map_summary(m):
    return dict(known_cells=len(m),known_floor=sum(c[0]==0 for c in m.values()),known_walls=sum(c[0]==1 for c in m.values()),unknown_cells=625-len(m))
def route_math(m,o,q,mode,fee_first=False,ignore_peer_target=False,viewpoints=None):
    """Mathematical shortest orientation graph only, no actor policy, no actual moves,
    no hidden layout. Optimistic unknown-open for relaxed bound; own known
    floor for static upper witness. Target fixed conditional; peer current only.
    """
    start=(tuple(o["local"]),o["dir"]);q=tuple(q);peer=peers(o) if mode=="KNOWN" else set()
    def allowed(p):
        if not ib(p) or p in peer:return False
        c=m.get(p)
        return (c is None or c[0]==0) if mode=="RELAXED" else (c is not None and c[0]==0)
    def adj(p,d):
        return add(p,V[d])==q
    if not allowed(start[0]):return None
    if viewpoints is None:
        terminal=lambda p,d:adj(p,d)
        extra=1
    else:
        terminal=lambda p,d:p in viewpoints
        extra=0
    def rank(n,f):return (f,n) if fee_first else (n,f)
    best={start:(0,0)};todo=[(0,0,start[0][0],start[0][1],start[1])]
    while todo:
        x0,y0,x,y,d=heapq.heappop(todo);p=(x,y);state=(p,d);n,f=best[state]
        if rank(n,f)!=(x0,y0):continue
        if terminal(p,d):
            return dict(steps=n+extra,fee=f+extra,posture=list(p),heading=d,terminal_pick=extra==1)
        moves=[(p,(d+3)%4,1),(p,(d+1)%4,1)]
        nxt=add(p,V[d])
        if allowed(nxt):
            c=m.get(nxt);cost=FEE[c[2]] if c is not None and 0<=c[2]<=2 else 1
            moves.append((nxt,d,cost))
        for v,h,cost in moves:
            ns=(v,h);cand=(n+1,f+cost)
            if ns not in best or rank(*cand)<rank(*best[ns]):
                best[ns]=cand;r=rank(*cand);heapq.heappush(todo,(r[0],r[1],v[0],v[1],h))
    return None
def bound_at_sight(h,e,q,token):
    o=e["view"];meta=e["meta"];r=meta["ref"];m=own_map(h,r);budget=actual_budget(meta,h)
    ck(o["hand"]==0,"first ground target confirmation empty hand",r)
    L=route_math(m,o,q,"RELAXED");Lfee=route_math(m,o,q,"RELAXED",fee_first=True)
    U=route_math(m,o,q,"KNOWN");Ufee=route_math(m,o,q,"KNOWN",fee_first=True)
    B=budget["B_left"];ls=L["steps"] if L else None;us=U["steps"] if U else None
    short=bool(B is not None and ls is not None and B<ls)
    geom=bool(B is not None and us is not None and us<=B)
    world_left=128-e["world"]["paid"];body_left=128-o["step"];opp_left=512-e["schedule"]["opportunities"]
    physical=bool(geom and U["fee"]<=o["reserve"] and us<=world_left and us<=body_left and us<=opp_left)
    peer_at_target=tuple(q) in peers(o)
    if B is None:classification="UNLATCHED_SEARCH_BUDGET_NOT_BINDING"
    elif short:classification="B_LT_L_CONDITIONAL_STATIONARY_TARGET_INSUFFICIENT"
    elif not geom:classification="UNKNOWN_NO_STATIC_OWN_KNOWN_CANDIDATE_WITHIN_B"
    else:classification="U_LE_B_STATIC_OWN_KNOWN_CANDIDATE_NOT_GUARANTEED"
    return dict(**budget,**map_summary(m),L=ls,L_shortest_step_fee=L["fee"] if L else None,L_fee_lower_any_relaxed_path=Lfee["fee"] if Lfee else None,
                U=us,U_same_witness_fee=U["fee"] if U else None,U_witness_terminal_posture=U["posture"] if U else None,U_witness_terminal_heading=U["heading"] if U else None,
                U_min_fee_static_any_path=Ufee["fee"] if Ufee else None,
                current_visible_peer_cells=[list(p) for p in sorted(peers(o))],peer_currently_occupies_q=peer_at_target,
                physical_U_allows_native_Pick_at_peer_q=True,policy_wait_at_peer_target=peer_at_target,
                budget_shortage_at_first_sight=short,known_static_U_le_B=geom,known_static_witness_affordable=physical,
                known_static_policy_conservative_candidate=physical and not peer_at_target,
                reserve_lower_bound_shortage=bool(Lfee and Lfee["fee"]>o["reserve"]),
                actual_own_R=o["reserve"],own_body_paid_remaining=body_left,evaluator_world_paid_remaining=world_left,evaluator_schedule_opportunities_remaining=opp_left,
                current_front_q=at(o,17)==tuple(q),current_front_is_visible_token=bool(o["cells"][17][0]==0 and o["cells"][17][2]==token),
                immediate_native_pick_physical_preconditions=bool(at(o,17)==tuple(q) and o["cells"][17][0]==0 and o["cells"][17][2]==meta["job_object"] and not o["hand"] and o["reserve"]>=1 and body_left>0 and world_left>0 and opp_left>0 and not o["stopped"] and not o["refused"]),
                classification=classification,interpretation="Stationary actual own-seen q; optimistic unknown/min-fee lower bound; U is a frozen own-known-floor orientation witness with current peer stance/traversal block, not actual reachability or future success.")
def hop_map(m,start,peer):
    start=tuple(start);d={start:0};q=collections.deque([start])
    while q:
        p=q.popleft()
        for v in V:
            z=add(p,v)
            if z not in d and z not in peer and z in m and m[z][0]==0:d[z]=d[p]+1;q.append(z)
    return d
def possible_sight(m,p,q):
    if p==q:return True
    ax,ay=abs(q[0]-p[0]),abs(q[1]-p[1])
    if max(ax,ay)>2 or not ib(q):return False
    x,y=p;sx=(q[0]>x)-(q[0]<x);sy=(q[1]>y)-(q[1]<y);i=j=0
    wall=lambda p:not ib(p) or (p in m and m[p][0]==1)
    while i<ax or j<ay:
        c=(2*i+1)*ay-(2*j+1)*ax
        if not c:
            if wall((x+sx,y)) or wall((x,y+sy)):return False
            x+=sx;y+=sy;i+=1;j+=1
        elif c<0:x+=sx;i+=1
        else:y+=sy;j+=1
        if (i<ax or j<ay) and wall((x,y)):return False
    return True
def no_route_at(h,z):
    meta=z["memory_before"];o=z["observation"];ref=meta["ref"];q=tuple(meta["communication"]["clue"]["candidate"])
    m=own_map(h,ref);budget=actual_budget(meta,h);B=budget["B_left"];start=tuple(o["local"]);peer=peers(o);d=hop_map(m,start,peer);without=hop_map(m,start,set())
    possible={p for p,c in m.items() if c[0]==0 and p!=start and possible_sight(m,p,q)}
    reachable={p:x for p,x in d.items() if x>0 and p in possible}
    nopeer={p:x for p,x in without.items() if x>0 and p in possible}
    eligible={p:x for p,x in reachable.items() if B is not None and x<=B and x<=o["reserve"]}
    unknown_frontier={add(p,v) for p in d for v in V if ib(add(p,v)) and add(p,v) not in m}
    reasons=[]
    qc=m.get(q)
    if not ib(q):reasons.append("CANDIDATE_OUTSIDE_OWN_DOMAIN")
    elif qc and (qc[0]==1 or qc[1]):reasons.append("CANDIDATE_ACTUAL_OWN_KNOWN_WALL_OR_STATION")
    else:
        if not possible:reasons.append("NO_OWN_KNOWN_POSSIBLE_VIEWPOINT_GEOMETRY")
        elif not reachable:
            if nopeer:reasons.append("CURRENT_VISIBLE_PEER_EXCLUDES_ALL_OWN_KNOWN_VIEWPOINT_ROUTES")
            else:reasons.append("NO_REACHABLE_OWN_KNOWN_COMPONENT_VIEWPOINT")
        else:
            mn=min(reachable.values())
            if B is not None and mn>B:reasons.append("LEGACY_HOP_DISTANCE_EXCEEDS_REMAINING_SEARCH")
            if mn>o["reserve"]:reasons.append("LEGACY_HOP_DISTANCE_EXCEEDS_ACTUAL_RESERVE")
            if eligible:reasons.append("UNKNOWN_SOURCE_NO_ROUTE_DESPITE_STATIC_HOP_CANDIDATE")
    T=route_math(m,o,q,"KNOWN",viewpoints=set(reachable)) if reachable else None
    return dict(transition=mk(z,z["actor"],ref,reason=z["reason"],next_action=z["action"]),own_view=o,
                candidate_unverified_only=list(q),**budget,actual_own_R=o["reserve"],**map_summary(m),current_visible_peer_cells=[list(p) for p in sorted(peer)],
                candidate_static_fact=list(qc) if qc else None,own_known_geometry_possible_viewpoints=len(possible),
                reachable_known_viewpoints_current_peer=len(reachable),reachable_without_current_peer=len(nopeer),
                min_legacy_hops=min(reachable.values()) if reachable else None,min_legacy_hops_without_peer=min(nopeer.values()) if nopeer else None,
                legacy_source_hop_candidates_within_B_and_R=len(eligible),known_component_unknown_frontier=len(unknown_frontier),
                known_viewpoint_static_orientation_steps=T["steps"] if T else None,known_viewpoint_static_same_path_fee=T["fee"] if T else None,
                reasons=reasons or ["UNKNOWN"],explanation="Actual clue-step NO_ROUTE guard uses own-known floor reachability/hops and optimistic known-wall sight geometry. No actor knowledge of hidden q, no proof physical unreachability, no future route/outcome simulation.")
def final_result(branch,actor,token):
    m=branch["meta"][actor]
    if m["job_count"]<2:return "NO_GRANTED_FIND",False,None
    j=m["jobs"][1];x=lookup(branch["h"][actor],j["refs"][5])
    acquired=bool(j["kind"]=="FIND" and j["result"]=="COMPLETE" and x and x["kind"]=="paid" and x["receipt"]["picked_id"]==token and x["receipt"]["request"]["action"]==3 and x["view"]["hand"]==token)
    if j["result"]=="COMPLETE":ck(acquired,"actual_complete_own_pick_ref",token)
    return j["result"],acquired,x if acquired else None
def motion(op,token=None):
    z=op["row"];c=op["before"];r=z.get("receipt");a=op["actor"]
    if op["signal"]:return dict(event=mk(z,a),signal=True,reason=c["reason"],paid=0,fee=0)
    front=c["own_view"]["cells"][17]
    return dict(event=mk(z,a,z["own_memory"]["ref"]),reason=c["reason"],action=c["request"]["action"] if c["request"] else None,
                accepted=bool(r and r["accepted"]),code=r["code"] if r else "WAIT",paid=op["paid"],fee=op["fee"],moved=bool(r and r["moved"]),picked_id=r["picked_id"] if r else 0,dropped_id=r["dropped_id"] if r else 0,
                local_before=c["own_view"]["local"],local_after=z["own_view"]["local"],dir_before=c["own_view"]["dir"],dir_after=z["own_view"]["dir"],own_front_before=front,
                current_visible_peer_before=[list(p) for p in sorted(peers(c["own_view"]))],
                own_target_visible_before=[list(p) for p in see(c["own_view"],token)] if token else [],
                search_units_before=c["own_memory"]["search_units"],search_units_after=z["own_memory"]["search_units"])
def diagnose(i,a,s,b,first):
    token=s["objects"][1-a];h=b["h"][a];fin=b["meta"][a];result,acquired,pick=final_result(b,a,token)
    grant=next((z for z in b["grants"][a] if z["job"]==2 and z["granted"] and z["object"]==token),None)
    asks=[z for z in b["messages"][a] if z["operation"]=="ASK" and z["receipt"]["accepted"]]
    recvs=[z for z in b["messages"][a] if z["operation"]=="TAKE_RESPONSE" and z["receipt"]["accepted"] and z["receipt"]["packet"]["kind"]=="REPORT_PLACEMENT"]
    ck(len(asks)<=1 and len(recvs)<=1,"actual_one_ask_report_direction",[i,a])
    ask=asks[0] if asks else None;recv=recvs[0] if recvs else None
    ask_info=None
    if ask:
        pre=ask["private_before"];post=ask["private_after"];p=ask["receipt"]["packet"]
        ck(post["search_units"]==pre["search_units"]+1 and post["search_paid"]==pre["search_paid"] and post["ref"]==pre["ref"],"accepted_ASK_exact_one_unit_no_own_tick",[i,a])
        ask_info=dict(event=mk(ask,a,pre["ref"]),request_id=ask["request_id"],contact=p["contact"],token=p["token"],before=actual_budget(pre,h),after=actual_budget(post,h),own_view=ask["actor_packets"][a],actual_own_R=ask["actor_packets"][a]["reserve"])
    candidate=None;receive_info=None;confirm=None;direct=None
    if grant:
        initial=lookup(h,grant["after"]["ref"]);candidates=[]
        if initial and see(initial["view"],token):candidates.append(initial)
        candidates.extend(e for e in h if e["time"]>t(grant) and e["kind"]!="resource_guard" and see(e["view"],token))
        direct=candidates[0] if candidates else None
    if recv:
        rb=recv["private_before"];ra=recv["private_after"];co=ra["communication"];candidate=tuple(co["clue"]["candidate"]);rr=co["receive_ref"];pkt=recv["receipt"]["packet"]
        ck(co["clue"]["state"]=="UNVERIFIED_CLUE" and rr==rb["ref"]==ra["ref"] and candidate==add(co["receive_anchor"],(pkt["dx"],pkt["dy"])),"actual_report_unverified_not_own_sight",[i,a])
        sender=1-a
        report=next((z for z in b["messages"][sender] if z["operation"]=="RESPOND" and z["receipt"]["accepted"] and z["receipt"]["packet"]==pkt and t(z)<t(recv)),None)
        ck(report is not None,"actual_sender_report_matches_delivered_packet",[i,a])
        receive_info=dict(event=mk(recv,a,rr),sender_report=mk(report,sender,report["private_after"]["ref"],own_report_effect_ref=report["private_after"]["communication"]["report_evidence"]) if report else None,packet=pkt,own_visible_peer_anchor=co["receive_anchor"],unverified_candidate=list(candidate),budget=actual_budget(ra,h),own_view=recv["actor_packets"][a])
        sights=[e for e in h if e["time"]>t(recv) and e["meta"]["ref"]>rr and e["kind"]!="resource_guard" and candidate in see(e["view"],token)]
        confirm=sights[0] if sights else None
        if confirm and fin["communication"]["clue"]["state"]=="VERIFIED":
            ck(confirm["meta"]["communication"]["clue"]["state"]=="VERIFIED" and confirm["meta"]["communication"]["clue"]["ref"]==confirm["meta"]["ref"],"first_actual_later_visible_q_verified_own_ref",[i,a])
        elif fin["communication"]["clue"]["state"]=="VERIFIED":
            ck(False,"missing_actual_later_q_confirmation",[i,a])
    verified=bool(confirm is not None and confirm["meta"]["communication"]["clue"]["state"]=="VERIFIED")
    bound=bound_at_sight(h,confirm,candidate,token) if verified else None
    direct_basis=direct;direct_basis_label="ACTUAL_OWN_HISTORY_ROW"
    if grant and direct and direct["time"]<=t(grant):
        gc=next((x for x in b["events"][a] if x["kind"]=="grant" and t(x["row"])==t(grant)),None)
        ck(gc is not None,"actual_initial_direct_grant_context",[i,a])
        if gc is not None and direct["meta"]["ref"]==grant["after"]["ref"]:
            direct_basis=dict(direct,meta=grant["after"],world=gc["world"],schedule=gc["schedule"]);direct_basis_label="ALREADY_OWN_VISIBLE_AT_GRANT_ACTUAL_GRANT_AFTER_META_NO_NEW_OBSERVATION"
        else:direct_basis=None;direct_basis_label="UNKNOWN_GRANT_CONTEXT"
    direct_math=bound_at_sight(h,direct_basis,see(direct_basis["view"],token)[0],token) if direct_basis and direct_basis["view"]["hand"]==0 else None
    cut=confirm["time"] if verified else t(recv) if recv else t(grant) if grant else (0,0)
    own_after=[x for x in b["ops"] if x["actor"]==a and x["time"]>cut and not x["signal"]]
    # Actual later target contradiction and peer conflict from recipient's own
    # projection only; separately report peer receipts from evaluator timeline.
    changes=[];blocks=[];approach=[]
    if verified:
        for e in h:
            if e["time"]<=confirm["time"] or (pick and e["time"]>=pick["time"]):continue
            o=e["view"];cell=visible(o,candidate);sight=see(o,token)
            if (cell is not None and cell[0]==0 and cell[2]!=token) or any(p!=candidate for p in sight):
                changes.append(hmk(e,candidate_cell=cell,actual_target_sight=[list(p) for p in sight]))
        for op in own_after:
            c=op["before"];z=op["row"];o=c["own_view"];reason=c["reason"];req=c["request"]
            direct_block=(reason=="WAIT_OCCUPIED" and (candidate in peers(o) or o["cells"][17][4])) or (req is not None and req["action"]==0 and op["paid"] and not z["receipt"]["moved"] and o["cells"][17][0]==0 and o["cells"][17][4])
            # A no-route WAIT may be a current peer-only connectivity block
            # when the same own known static floor graph without that peer
            # restores a stance. This is diagnostic, not a guaranteed outcome.
            peer_route=False
            if reason=="WAIT_NO_KNOWN_ROUTE" and peers(o):
                om=own_map(h,c["own_memory"]["ref"])
                bp=hop_map(om,tuple(o["local"]),peers(o));np=hop_map(om,tuple(o["local"]),set())
                stances={sub(candidate,d) for d in V}
                peer_route=not any(p in bp for p in stances) and any(p in np for p in stances)
            if direct_block or peer_route:blocks.append(dict(**motion(op,token),actual_direct_peer_block=bool(direct_block),own_known_peer_exclusion_only=peer_route))
            if op["paid"] and req and req["action"] in (0,1,2) and reason in ("SEEK_OWN_OBSERVATION","UNVERIFIED_CLUE_VERIFY"):approach.append(motion(op,token))
    no_route=None
    if fin["communication"]["clue"]["state"]=="NO_ROUTE":
        nr=next((z for z in b["choices"][a] if z["memory_before"]["communication"]["clue"]["state"]=="UNVERIFIED_CLUE" and z["memory_after"]["communication"]["clue"]["state"]=="NO_ROUTE"),None)
        ck(nr is not None,"actual_no_route_transition",[i,a])
        if nr:no_route=no_route_at(h,nr)
    labels=[];main="NOT_VERIFIED"
    if verified:
        if acquired:main="VERIFIED_AND_ACQUIRED"
        else:
            if bound["B_left"]==0 and result=="SEARCH_LIMIT":labels.append("VERIFIED_AT_BUDGET_LIMIT")
            if approach and result=="SEARCH_LIMIT":labels.append("VERIFIED_THEN_APPROACH_INCOMPLETE")
            if blocks:labels.append("VERIFIED_BUT_PEER_BLOCKED")
            if changes:labels.append("VERIFIED_THEN_TARGET_CHANGED")
            if result in ("RESOURCE","NO_RESERVE","STOPPED","SAFE_REFUSAL","REFUSED","UNKNOWN") or result=="ACTIVE" and (b["schedule"]["quiescent"] or b["schedule"]["cap_reached"] or b["world"]["paid"]>=128):labels.append("OTHER_EVIDENCED_FAILURE")
            # Report concurrent evidence; avoid pretending a sole cause.
            order=("VERIFIED_THEN_TARGET_CHANGED","VERIFIED_AT_BUDGET_LIMIT","VERIFIED_BUT_PEER_BLOCKED","VERIFIED_THEN_APPROACH_INCOMPLETE","OTHER_EVIDENCED_FAILURE")
            main=next((x for x in order if x in labels),"UNKNOWN")
    last_choice=next((z for z in reversed(b["choices"][a]) if z["memory_before"]["job_count"]>=2),None)
    last_own=h[-1]["view"];last_memory=fin["beliefs"][1-a]
    final_body=b["world"]["bodies"][a];fbody=first["world"]["bodies"][a]
    return dict(id=i,actor="AB"[a],opaque_token=token,FIND_grant=mk(grant,a,grant["after"]["ref"],object_ref=grant["after"]["jobs"][1]["refs"][0]) if grant else None,
        ASK=ask_info,REPORT_receive=receive_info,first_actual_own_target_sight_anywhere=hmk(direct,own_ground_points=[list(x) for x in see(direct["view"],token)] if direct else []),
        first_actual_post_report_q_confirmation=hmk(confirm,own_actual_q=list(candidate),verified=verified) if confirm else None,
        first_confirmation_view=confirm["view"] if confirm else None,first_confirmation_actual_own_budget_and_static_bounds=bound,first_actual_ground_sight_static_bounds_anywhere=direct_math,direct_sight_bound_basis=direct_basis_label,already_direct_target_visible_at_FIND_grant=bool(grant and direct and direct["time"]<=t(grant)),
        actual_clue_state=fin["communication"]["clue"]["state"],VERIFIED=verified,actual_result=result,actual_acquired=acquired,actual_owned_pick=hmk(pick),
        primary_reason=main,concurrent_evidence_categories=labels,budget_shortage_at_first_sight=bool(bound and bound["budget_shortage_at_first_sight"]),
        actual_later_peer_blocks=blocks,actual_later_own_target_changes=changes,actual_paid_approaches=approach,
        subsequent_actual_paid_steps=sum(x["paid"] for x in own_after),subsequent_actual_fee=sum(x["fee"] for x in own_after),subsequent_actual_waits=sum(x["before"].get("request") is None for x in own_after),
        subsequent_actual_native_or_wait=[motion(x,token) for x in own_after],NO_ROUTE_diagnostic=no_route,
        last_actual_choice=mk(last_choice,a,last_choice["memory_after"]["ref"],reason=last_choice["reason"],action=last_choice["action"],own_target=last_choice["target"] if last_choice["has_target"] else None,search_units=last_choice["memory_after"]["search_units"]) if last_choice else None,
        final_own_view=last_own,final_own_belief=last_memory,final_own_visible_target=[list(p) for p in see(last_own,token)],
        final_own_job=fin["jobs"][1],final_clue=fin["communication"]["clue"],final_search=actual_budget(fin,h),final_actual_own_resources=resource(b["world"],a),
        evaluator_only_actual_final_custody={"ground":actual_ground(b["world"],token),"held_by_role":[ "AB"[j] for j,x in enumerate(b["world"]["bodies"]) if x["hand"]==token],"not_exposed_as_actor_knowledge":True},
        actual_second_stage_paid=final_body["step"]-fbody["step"],actual_second_stage_fee=fbody["reserve"]-final_body["reserve"],actual_signals=b["schedule"]["actors"][a]["signals"]-first["schedule"]["actors"][a]["signals"],actual_waits=b["schedule"]["actors"][a]["waits"]-first["schedule"]["actors"][a]["waits"],
        final_actual_schedule_quiescent=b["schedule"]["quiescent"])
def compare_pair(i,a,token,normal,alt,cut,normal_diag):
    # Two actual after-content paths from one legitimate archived cut. Only
    # immediate matched action difference is direct evidence; later peer
    # actions/custody evolution are separate confounds, never all-difference attribution.
    report=next((z for z in normal["messages"][a] if z["operation"]=="TAKE_RESPONSE" and z["receipt"]["accepted"] and z["receipt"]["packet"]["kind"]=="REPORT_PLACEMENT"),None)
    unknown=next((z for z in alt["messages"][a] if z["operation"]=="TAKE_RESPONSE" and z["receipt"]["accepted"] and z["receipt"]["packet"]["kind"]=="UNKNOWN"),None)
    require(report and unknown,"actual pair missing actual delivered content")
    equal=all(report[k]==unknown[k] for k in ("private_before","actor_packets","actual_legal_packets","world_pin","schedule")) and report["private_after"]["search_units"]==unknown["private_after"]["search_units"] and report["receipt"]["packet"]["token"]==unknown["receipt"]["packet"]["token"] and report["receipt"]["packet"]["contact"]==unknown["receipt"]["packet"]["contact"]
    ck(equal,"actual_equal_content_pair_receiver_pre_delivery_cut",[i,a])
    n=[x for x in normal["ops"] if x["actor"]==a and x["time"]>t(report) and not x["signal"] and x["paid"]]
    c=[x for x in alt["ops"] if x["actor"]==a and x["time"]>t(unknown) and not x["signal"] and x["paid"]]
    diff=None
    for j,(x,y) in enumerate(zip(n,c),1):
        if x["before"]["request"]["action"]!=y["before"]["request"]["action"]:
            same=x["before"]["own_view"]==y["before"]["own_view"] and x["before"]["world_before"]==y["before"]["world_before"]
            pre_q=not see(x["before"]["own_view"],token) and not see(y["before"]["own_view"],token) and x["before"]["own_memory"]["communication"]["clue"]["state"]=="UNVERIFIED_CLUE"
            diff=dict(paid_ordinal_after_delivery=j,normal=motion(x,token),UNKNOWN=motion(y,token),same_actual_pre_action_own_view_and_world=same,before_own_q=pre_q,normal_time=x["time"],alternate_time=y["time"])
            break
    acqN=normal_diag["actual_acquired"];ar,acqA,ap=final_result(alt,a,token)
    def peer_path(b,delivery,after=None):
        return [motion(x,token) for x in b["ops"] if x["actor"]==1-a and x["paid"] and x["time"]>t(delivery) and (after is None or x["time"]>after)]
    beforeN=[motion(x,token) for x in normal["ops"] if diff and x["actor"]==1-a and x["paid"] and t(report)<x["time"]<tuple(diff["normal_time"])]
    beforeA=[motion(x,token) for x in alt["ops"] if diff and x["actor"]==1-a and x["paid"] and t(unknown)<x["time"]<tuple(diff["alternate_time"])]
    afterN=peer_path(normal,report,tuple(diff["normal_time"]) if diff else None);afterA=peer_path(alt,unknown,tuple(diff["alternate_time"]) if diff else None)
    def signature(xs):return [(x['action'],x['moved'],x['local_after'],x['picked_id'],x['dropped_id']) for x in xs]
    pre_peer_difference=signature(beforeN)!=signature(beforeA);post_peer_difference=signature(afterN)!=signature(afterA)
    return dict(id=i,actor="AB"[a],same_actual_precontent_joint_pin=cut["joint_pin"],equal_actual_receiver_pre_delivery_and_cost=equal,normal_REPORT=mk(report,a,report["private_before"]["ref"]),actual_UNKNOWN=mk(unknown,a,unknown["private_before"]["ref"]),
                first_actual_differing_paid_choice=diff,immediate_same_cut_before_q_difference=bool(equal and diff and diff["paid_ordinal_after_delivery"]==1 and diff["same_actual_pre_action_own_view_and_world"] and diff["before_own_q"] and not pre_peer_difference),
                normal_C2_actual_acquired=acqN,local_UNKNOWN_actual_acquired=acqA,local_UNKNOWN_final_result=ar,local_UNKNOWN_actual_pick=hmk(ap),positive=bool(acqN and not acqA and diff and equal),reverse_loss=bool(acqA and not acqN),
                peer_paid_before_first_difference_normal=beforeN,peer_paid_before_first_difference_UNKNOWN=beforeA,peer_intervening_difference_before_first_action=pre_peer_difference,
                subsequent_peer_paid_normal=afterN,subsequent_peer_paid_UNKNOWN=afterA,subsequent_actual_peer_activity_differs=post_peer_difference,
                actual_final_normal_R=normal["world"]["bodies"][a]["reserve"],actual_final_UNKNOWN_R=alt["world"]["bodies"][a]["reserve"],
                limitation="Same-cut direct action divergence can be grounded; later peer trajectory/custody differences are preserved, not all endpoint differences attributed to content.")
def count_ids(items):return [[x["id"],x["actor"]] for x in items]
def main(path):
    phases,prov=read_archive(path);specs,branches,saved=reconstruct(phases)
    directions=[];pairs=[];main_counts={a:collections.Counter() for a in ("C0","C1","C2")};gains0=[];losses0=[];retained0=[];ties0=[];gains1=[];losses1=[]
    for i in sorted(specs):
        s=specs[i];first=saved[i,"first"][0]
        for a in (0,1):
            token=s["objects"][1-a];b=branches[i,"C2"];d=diagnose(i,a,s,b,first)
            results={}
            for arm in ("C0","C1","C2"):
                bb=branches[i,arm];r,ok,h=final_result(bb,a,token);f=bb["world"]["bodies"][a];initial=first["world"]["bodies"][a]
                results[arm]=dict(result=r,acquired=ok,own_actual_pick=hmk(h),second_paid=f["step"]-initial["step"],second_fee=initial["reserve"]-f["reserve"],final_R=f["reserve"],own_search_units=bb["meta"][a]["search_units"],own_signals=bb["schedule"]["actors"][a]["signals"]-first["schedule"]["actors"][a]["signals"],own_waits=bb["schedule"]["actors"][a]["waits"]-first["schedule"]["actors"][a]["waits"])
                main_counts[arm]["denominator"]+=1;main_counts[arm]["acquired"]+=ok
                for k in ("second_paid","second_fee","own_signals","own_waits"):main_counts[arm][k]+=results[arm][k]
            x,y,z=(results[k]["acquired"] for k in ("C0","C1","C2"))
            dest=gains0 if z and not x else losses0 if x and not z else retained0 if x and z else ties0
            dest.append([i,"AB"[a]])
            if z and not y:gains1.append([i,"AB"[a]])
            if y and not z:losses1.append([i,"AB"[a]])
            d["formal_main_outcomes"]=results;d["formal_comparison_causal_limit"]="Different full branch trajectories/signals/peer actions; success differences are observed, not wholly attributed to content."
            directions.append(d)
            alt="C1A" if a==0 else "C1B";label="pair-A" if a==0 else "pair-B"
            if (i,alt) in branches:
                ck((i,label) in saved,"actual_local_pair_original_cut_exists",[i,a])
                pairs.append(compare_pair(i,a,token,b,branches[i,alt],saved[i,label][0],d))
    ck(len(directions)==16 and all(x["denominator"]==16 for x in main_counts.values()),"all_original_formal_direction_denominators")
    verified=[x for x in directions if x["VERIFIED"]];vf=[x for x in verified if not x["actual_acquired"]]
    va=[x for x in verified if x["actual_acquired"]];nr=[x for x in directions if x["actual_clue_state"]=="NO_ROUTE"]
    shortage=[x for x in vf if x["budget_shortage_at_first_sight"]]
    knownU=[x for x in vf if x["first_confirmation_actual_own_budget_and_static_bounds"]["known_static_U_le_B"]]
    affordable=[x for x in knownU if x["first_confirmation_actual_own_budget_and_static_bounds"]["known_static_witness_affordable"]]
    peerwait=[x for x in vf if x["actual_later_peer_blocks"]];peerrepeat=[x for x in vf if len(x["actual_later_peer_blocks"])>=2]
    targetchanges=[x for x in vf if x["actual_later_own_target_changes"]]
    reasons=collections.Counter(x["primary_reason"] for x in directions)
    no_route_reasons=collections.Counter(r for x in nr if x["NO_ROUTE_diagnostic"] for r in x["NO_ROUTE_diagnostic"]["reasons"])
    review=[]
    if len(shortage)>=4:review.append("REVIEW_ACTION_RESPONSIBILITY_AND_FAIR_COST_NOT_AUTOMATIC_BUDGET_CHANGE")
    if len(knownU)>=3:review.append("REVIEW_APPROACH_PLANNER_OR_STOP_RULES_STATIC_CANDIDATES_NOT_GUARANTEED")
    if peerrepeat:review.append("ACTUAL_REPEATED_PEER_BLOCKS_REVIEW_COORDINATION_AS_EVIDENCE")
    if nr and sum(any(q in x["NO_ROUTE_diagnostic"]["reasons"] for q in ("NO_OWN_KNOWN_POSSIBLE_VIEWPOINT_GEOMETRY","NO_REACHABLE_OWN_KNOWN_COMPONENT_VIEWPOINT")) for x in nr if x["NO_ROUTE_diagnostic"])>len(nr)/2:review.append("MAINLY_MISSING_KNOWN_OBSERVATION_PATH_REVIEW_CLUE_NAVIGATION")
    if not review:review.append("DISPERSED_OR_UNKNOWN_CLOSE_DIAGNOSTIC_NO_NEW_CAP_OR_RUN")
    report=dict(schema="GNLE29A-v10.19-raw-communication-action-integration",archive=prov,formal_worlds=8,formal_directions=16,
        original_main={a:dict(x) for a,x in main_counts.items()},actual_C2_clue_states=dict(collections.Counter(x["actual_clue_state"] for x in directions)),
        verified_acquired=count_ids(va),verified_failed=count_ids(vf),verified_failure_B_lt_L=count_ids(shortage),verified_failure_U_le_B_static=count_ids(knownU),verified_failure_affordable_static=count_ids(affordable),verified_failure_actual_peer_blocks=count_ids(peerwait),verified_failure_repeated_peer_blocks=count_ids(peerrepeat),verified_failure_later_target_changes=count_ids(targetchanges),
        primary_reason_counts=dict(reasons),actual_NO_ROUTE_directions=count_ids(nr),NO_ROUTE_evidence_reasons=dict(no_route_reasons),
        C2_vs_C0={"gains":gains0,"losses":losses0,"retained_success":retained0,"retained_failure":ties0},C2_vs_C1={"gains":gains1,"losses":losses1},
        actual_local_pairs=len(pairs),actual_local_pair_positive=[[x["id"],x["actor"]] for x in pairs if x["positive"]],actual_local_pair_reverse_loss=[[x["id"],x["actor"]] for x in pairs if x["reverse_loss"]],pairs=pairs,
        proposed_next_primary_review_evidence=review,preview_source_eligibility="READ_ONLY_SOURCE_DIAGNOSTIC_FIELDS_ELIGIBLE_AS_CONCEPT_ONLY_NO_UI_PRODUCT_OR_NEW_RUNTIME_AUTHORITY",
        integrity=checks["DISCREPANCIES"]==0,diagnostic_assertions=sum(v for k,v in checks.items() if k!="DISCREPANCIES"),discrepancies=checks["DISCREPANCIES"],errors=errors,
        limitations=["All sixteen existing directions only; prior frozen results not regraded or rerun.","L/U are static own-observed orientation graph bounds conditional stationary q, existing search segment and current peer snapshot; no simulated action, future route, or rescue.","U excludes current peer as stance/traversal; native Pick at a peer-occupied target is not physically impossible, policy may wait separately.","NO_ROUTE diagnosis uses actual own known map, optimistic known-wall visibility and old hop checks; no hidden layout or physical unreachability claim.","Main C0/C1/C2 trajectories have interleaved peer effects. Local equal-cut first divergence may support content influence; later outcomes are not wholly attributed to the report.","Evaluator-only custody/global cap kept separate from actor knowledge. No altered resource cap, new policy, teacher/model, UI, product, or native activity."],directions=directions)
    out=json.dumps(report,sort_keys=True,ensure_ascii=False,separators=(",",":"))
    require(len(out.encode("utf-8"))<=3*1024*1024,"diagnostic stdout exceeds3MiB")
    print(out)
if __name__=="__main__":
    if len(sys.argv)!=2:
        raise SystemExit("usage: python3 -B DIAGNOSE.py GNLE28B_RAW.tar.gz")
    main(Path(sys.argv[1]))


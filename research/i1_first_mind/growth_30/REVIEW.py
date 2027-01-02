#!/usr/bin/env python3
"""GNLE28-A v10.17 source admission, one read-only parse of the sealed GNLE27 RAW archive.
No native import/build/runtime, no messages, no actor-policy evaluation, no route
simulation, no seed/sample, and no reading SCORE.py/stdout or hidden file library.
Evaluator-only world coordinates verify actual provenance; never actor knowledge.
"""
import hashlib
import io
import json
import posixpath
import struct
import sys
import tarfile
from collections import Counter
from pathlib import Path

EXPECTED_SHA = "9fb348c50a9a03888c059a470e36246e27465a2cf985c145c50620da1dd81e47"
MAX_STDOUT = 3 * 1024 * 1024
PH = {"p1": 1, "p2": 2, "p3": 3}
V = ((0, -1), (1, 0), (0, 1), (-1, 0))
COUNTS = Counter()
ERRORS = []

def ck(ok, key, context=None):
    COUNTS[key] += 1
    if not ok:
        COUNTS["DISCREPANCIES"] += 1
        if len(ERRORS) < 48:
            ERRORS.append([key, context])

def require(ok, message):
    if not ok:
        raise ValueError(message)

def fnv(b):
    h = 14695981039346656037
    for x in b:
        h = ((h ^ x) * 1099511628211) & ((1 << 64) - 1)
    return h

def digest(o):
    b = struct.pack("<IQQiiQiiBBii", 0x314F3653, o["owner"], o["world"],
                    o["dir"], o["initial_dir"], o["hand"], o["step"], o["reserve"],
                    o["stopped"], o["refused"], *o["local"])
    return fnv(b + b"".join(struct.pack("<iiQii", *c) for c in o["cells"]))

def t(z):
    return PH[z["phase"]], z["seq"]

def marker(z, actor=None, ref=None, **other):
    m = {"phase": z["phase"], "seq": z["seq"], "pid": z["pid"]}
    if actor is not None:
        m["actor"] = "AB"[actor]
    if ref is not None:
        m["own_ref"] = ref
    m.update(other)
    return m

def evmark(e, **other):
    if e is None:
        return None
    return marker(e["row"], e["actor"], e["meta"]["ref"], own_kind=e["kind"], **other)

def plus(a, b):
    return a[0] + b[0], a[1] + b[1]

def minus(a, b):
    return a[0] - b[0], a[1] - b[1]

def at(pos, direction, f, r):
    d, right = V[direction], V[(direction + 1) % 4]
    return pos[0] + f * d[0] + r * right[0], pos[1] + f * d[1] + r * right[1]

def local_cell_point(o, i):
    return at(o["local"], o["dir"], i // 5 - 2, i % 5 - 2)

def local_visible_cell(o, p):
    p = tuple(p)
    return next((c for i, c in enumerate(o["cells"]) if c[0] >= 0 and local_cell_point(o, i) == p), None)

def seeing(o, token):
    return [local_cell_point(o, i) for i, c in enumerate(o["cells"]) if c[0] == 0 and c[2] == token]

def peer_points(o):
    return [local_cell_point(o, i) for i, c in enumerate(o["cells"]) if c[0] == 0 and c[4] == 1]

def inside(p, n):
    return 0 <= p[0] < n and 0 <= p[1] < n

def wcell(w, p):
    n = w["n"]
    return w["cells"][p[1] * n + p[0]] if inside(p, n) else [-1, 0, 0, -1, 0]

def los(w, p, q):
    # Independent evaluator-only check of the existing GNLE27/GNW rule.
    # Never use this function to invent an actor observation or route.
    if not inside(q, w["n"]):
        return False
    x, y = p
    ax, ay = abs(q[0] - x), abs(q[1] - y)
    sx, sy = (q[0] > x) - (q[0] < x), (q[1] > y) - (q[1] < y)
    i = j = 0
    while i < ax or j < ay:
        c = (2*i+1)*ay - (2*j+1)*ax
        if c == 0:
            if wcell(w, (x+sx, y))[0] != 0 or wcell(w, (x, y+sy))[0] != 0:
                return False
            x += sx; y += sy; i += 1; j += 1
        elif c < 0:
            x += sx; i += 1
        else:
            y += sy; j += 1
        if (i < ax or j < ay) and wcell(w, (x, y))[0] != 0:
            return False
    return True

def project_for_audit(w, actor):
    # Compare with actual recorder-provided legal projection; do not
    # insert this reconstructed packet into the actual actor history.
    b, other = w["bodies"][actor], w["bodies"][1-actor]
    p = b["pos"]
    o = {k: b[k] for k in ("owner", "dir", "initial_dir", "hand", "step", "reserve", "stopped", "refused")}
    o["world"] = w["world"]
    o["local"] = list(minus(p, b["start"]))
    o["cells"] = []
    for f in range(-2, 3):
        for r in range(-2, 3):
            q = at(p, b["dir"], f, r)
            if los(w, p, q):
                c = list(wcell(w, q))
                c[4] = int(tuple(other["pos"]) == q)
                o["cells"].append(c)
            else:
                o["cells"].append([-1, 0, 0, -1, 0])
    o["digest"] = digest(o)
    return o

def read_archive(path):
    data = path.read_bytes()
    sha = hashlib.sha256(data).hexdigest()
    require(sha == EXPECTED_SHA, "archive SHA differs from exact authorized GNLE27 archive")
    allowed = {f"native/p{i}.{s}" for i in (1, 2, 3) for s in ("jsonl", "done")}
    files = {}
    with tarfile.open(fileobj=io.BytesIO(data), mode="r:gz") as ar:
        seen = set()
        for m in ar.getmembers():
            name = posixpath.normpath(m.name)
            require(not name.startswith("/") and name != ".." and not name.startswith("../"), "invalid archive member path")
            require(name not in seen, "duplicate archived member path")
            seen.add(name)
            if not m.isfile():
                require(m.isdir(), "archive contains nonregular/nondirectory member")
                continue
            if name in allowed:
                require(m.size < 64 * 1024 * 1024, "native member too large")
                f = ar.extractfile(m)
                require(f is not None, "missing native member")
                body = f.read()
                require(len(body) == m.size, "truncated original member")
                files[name] = body
    require(set(files) == allowed, "exact required native originals absent")
    phases, pids, info = [], [], []
    for i in (1, 2, 3):
        base = f"native/p{i}"
        rs = [json.loads(s) for s in files[base+".jsonl"].decode("utf-8").splitlines() if s]
        require(bool(rs), "empty native phase")
        pid = rs[0]["pid"]
        pids.append(pid)
        ck(all(z["phase"] == f"p{i}" and z["seq"] == j and z["pid"] == pid for j,z in enumerate(rs,1)), "actual_contiguous_phase_pid", i)
        attempts = sum(z["type"] == "settle" and z.get("receipt") is not None for z in rs)
        ck(list(map(int, files[base+".done"].decode("ascii").split())) == [pid,len(rs),attempts] and rs[-1]["type"]=="end" and rs[-1]["attempts"]==attempts, "actual_process_exit_marker", i)
        ck([(z["old_phase"], z["old_pid"], z["exited"]) for z in rs if z["type"] == "predecessor"] == [(f"p{j+1}",pids[j],True) for j in range(i-1)], "actual_predecessors_exited", i)
        phases.append(rs)
        info.append({"phase": f"p{i}", "pid": pid, "rows": len(rs), "native_attempts_all_arms": attempts,
                     "native_jsonl_sha256": hashlib.sha256(files[base+".jsonl"]).hexdigest()})
    ck(len(set(pids)) == 3, "genuine_three_processes")
    return phases, {"sha256": sha, "bytes":len(data), "phase_records":info, "members_read":sorted(files)}

def invariant(w, spec, where):
    ck(w["world"] == spec["world"] and w["objects"] == spec["objects"] and [b["owner"] for b in w["bodies"]] == spec["owners"], "one_world_two_exact_owner_identities", where)
    ck(w["stock"]==64 and w["paid"]<=128 and w["paid"]==sum(b["step"] for b in w["bodies"]) and w["stock"]+w["dissipated"]+sum(b["reserve"] for b in w["bodies"])==192, "actual_resource_invariant", where)
    for token in spec["objects"]:
        ck(sum(c[2]==token for c in w["cells"])+sum(b["hand"]==token for b in w["bodies"])==1, "unique_object_custody", where)

def append_evidence(life, actor, z, o, meta, kind, receipt=None, pre=None):
    h = life["history"][actor]
    ck(meta["ref"] == len(h)+1 == meta["observations"] and o["owner"]==life["spec"]["owners"][actor] and o["world"]==life["spec"]["world"] and digest(o)==o["digest"], "actual_own_ref_receipt_scope", [z["id"],actor,t(z)])
    h.append({"actor":actor,"row":z,"time":t(z),"view":o,"meta":meta,"kind":kind,"receipt":receipt,"pre":pre})

def track_job(life, actor, z, meta):
    if meta["job_count"] >= 2 and not meta["job_active"] and life["terminal"][actor] is None:
        life["terminal"][actor] = (z,meta)

def pair_views(world, z, after):
    actor = z["actor"]
    own, peer = z["own_view"], z["peer_view"]
    ck(own == project_for_audit(world,actor) and peer==project_for_audit(world,1-actor), "actual_bound_legal_pair_projections", [z["id"],t(z),after])
    return [own,peer] if actor==0 else [peer,own]

def reconstruct(phases):
    lives = {}
    for rs in phases:
        for z in rs:
            i = z["id"]; ty = z["type"]
            if i < 1 or i > 8 or z["arm"] != "C0":
                continue
            if ty=="birth":
                w=z["world"]; s={"id":i,"world":w["world"],"owners":[b["owner"] for b in w["bodies"]],
                                 "objects":w["objects"],"start":[tuple(b["start"]) for b in w["bodies"]],"base":z["base"],"rotation":z["rotation"],"starting_actor":z["start_actor"]}
                require(i not in lives, "duplicate formal original birth")
                life={"spec":s,"birth":z,"world":w,"schedule":z["schedule"],"meta":list(z["minds"]),
                      "history":[[],[]],"grant":[[],[]],"terminal":[None,None],"saved":{},"cuts":[],
                      "pre_cuts":[],"choices":[[],[]],"pending":None,"motions":[[],[]]}
                lives[i]=life
                invariant(w,s,[i,t(z)])
                ck(z["views"]==[project_for_audit(w,0),project_for_audit(w,1)], "actual_initial_pair_projection", i)
                for a in (0,1):
                    append_evidence(life,a,z,z["views"][a],z["minds"][a],"birth")
                continue
            require(i in lives, "event without actual formal birth")
            life=lives[i]; s=life["spec"]; mem=life["meta"]
            if ty=="reopen":
                old=life["saved"].get(z["label"])
                ck(old is not None and all(old[x]==z[x] for x in ("joint_pin","world_pin","schedule_pin","minds","world","schedule")), "exact_fresh_same_original_joint", [i,t(z)])
                ck(z["minds"]==mem, "reopen_no_synthetic_private_observation", [i,t(z)])
                life["world"],life["schedule"]=z["world"],z["schedule"]
            elif ty=="typed_grant":
                a=z["actor"];ck(z["before"]==mem[a] and z["after"]["observations"]==mem[a]["observations"], "external_typed_goal_not_observation", [i,t(z)])
                life["grant"][a].append(z);mem[a]=z["after"];track_job(life,a,z,mem[a])
            elif ty=="wake":
                ck(z["before"]==life["schedule"], "actual_schedule_wake_only", [i,t(z)])
                life["schedule"]=z["after"]
            elif ty=="observe":
                a=z["actor"];o=z["observation"]
                ck(z["memory_before"]==mem[a] and z["schedule"]==life["schedule"] and o==project_for_audit(life["world"],a), "actual_explicit_own_observe", [i,t(z)])
                if z["changed"]:
                    append_evidence(life,a,z,o,z["memory_after"],"explicit_changed_observe")
                else:
                    ck(z["memory_before"]==z["memory_after"], "idempotent_own_observe_no_history_growth", [i,t(z)])
                mem[a]=z["memory_after"];track_job(life,a,z,mem[a])
            elif ty=="choice":
                a=z["actor"];ck(z["memory_before"]==mem[a] and z["memory_after"]["ref"]==mem[a]["ref"], "choice_is_not_new_observation", [i,t(z)])
                life["choices"][a].append(z);mem[a]=z["memory_after"];track_job(life,a,z,mem[a])
            elif ty=="opportunity":
                a=z["actor"];w=z["world_before"]
                ck(life["pending"] is None and w==life["world"] and z["schedule_before"]==life["schedule"] and z["own_memory"]==mem[a] and z["peer_memory_pin"]==mem[1-a]["pin"], "actual_opportunity_bound_no_peer_learning", [i,t(z)])
                pair=pair_views(w,z,False);life["pending"]=z
                life["pre_cuts"].append({"row":z,"time":t(z),"views":pair,"meta":list(mem),"world":w,"schedule":z["schedule_before"],"settled":False})
            elif ty=="settle":
                c=life["pending"]; require(c is not None, "native settle without genuine opportunity")
                a=z["actor"];w=z["world_after"];r=z["receipt"]
                ck(c["seq"]+1==z["seq"] and c["phase"]==z["phase"] and c["actor"]==a and c["peer_memory_pin"]==z["peer_memory_pin"]==mem[1-a]["pin"], "actual_atomic_settle_no_peer_private_update", [i,t(z)])
                invariant(w,s,[i,t(z)])
                before=c["world_before"]["bodies"][a];after=w["bodies"][a]
                actual_paid=after["step"]-before["step"]
                ck(actual_paid in (0,1) and after["reserve"]<=before["reserve"],"actual_own_paid_delta",[i,t(z)])
                if z["private_updated"]:
                    ck(r is not None and (actual_paid==1 and r["accepted"] or r["code"]=="RESOURCE") and r["next"]==z["own_view"], "private_receipt_actual_own_provenance", [i,t(z)])
                    append_evidence(life,a,z,r["next"],z["own_memory"],"paid_receipt" if actual_paid else "resource_receipt",r,c["own_view"])
                else:
                    ck(z["own_memory"]["ref"]==mem[a]["ref"] and actual_paid==0,"no_fictitious_actor_receipt_evidence", [i,t(z)])
                if actual_paid:
                    require(r is not None, "physical paid step without actual receipt")
                    if r["picked_id"] or r["dropped_id"]:
                        life["motions"][a].append({"row":z,"opportunity":c,"time":t(z),"receipt":r,"own_ref":z["own_memory"]["ref"]})
                mem[a]=z["own_memory"];track_job(life,a,z,mem[a])
                pair=pair_views(w,z,True)
                life["world"],life["schedule"],life["pending"]=w,z["schedule_after"],None
                life["cuts"].append({"row":z,"time":t(z),"views":pair,"meta":list(mem),"world":w,"schedule":z["schedule_after"],"settled":True})
            elif ty=="save":
                ck(z["minds"]==mem and z["world"]==life["world"] and z["schedule"]==life["schedule"], "actual_original_settled_checkpoint", [i,t(z)])
                life["saved"][z["label"]]=z
            elif ty=="stage_end":
                ck(life["pending"] is None and z["minds"]==mem and z["world"]==life["world"], "actual_stage_end_no_forged_native_activity", [i,t(z)])
            # natural_contrast rows are merely read as metadata, and C1/control are excluded.
    ck(set(lives)==set(range(1,9)), "all_eight_formal_c0_worlds")
    for i,life in lives.items():
        ck(life["pending"] is None and all(x in life["saved"] for x in ("mid","first","final")), "all_original_c0_settled_sources", i)
        ck(all(len(h)==life["meta"][a]["ref"] for a,h in enumerate(life["history"])), "all_actual_own_observation_refs_retained", i)
    return lives

def contact(cut):
    o0,o1=cut["views"];p0,p1=peer_points(o0),peer_points(o1)
    if len(p0)!=1 or len(p1)!=1:
        return None
    d0,d1=minus(p0[0],o0["local"]),minus(p1[0],o1["local"])
    if d0!=(-d1[0],-d1[1]) or d0==(0,0):
        return None
    return {"peer_at":[p0[0],p1[0]],"relative_offsets":[d0,d1]}

def first_sight(h,token,point=None,after=None,before=None):
    for e in h:
        if after is not None and e["time"]<after:
            continue
        if before is not None and e["time"]>before:
            continue
        seen=seeing(e["view"],token)
        if seen and (point is None or tuple(point) in seen):
            return e
    return None

def evidence_at(h,ref):
    if 1<=ref<=len(h):
        return h[ref-1]
    return None

def later_refutation(sender_history,token,q,drop_time,cut_time):
    # Actor-only own accepted observation evidence; absence/censoring not refutation.
    for e in sender_history:
        if drop_time<e["time"]<=cut_time:
            o=e["view"];c=local_visible_cell(o,q);saw=seeing(o,token)
            if (c is not None and c[0]==0 and c[2]!=token) or any(x!=q for x in saw) or o["hand"]==token:
                return evmark(e, reason="actual_own_placement_refuted")
    return None

def current_refutes(o,token,q):
    c=local_visible_cell(o,q)
    return (c is not None and c[0]==0 and c[2]!=token) or any(x!=q for x in seeing(o,token)) or o["hand"]==token

def own_known_static(h,p,through):
    # Actual own static geometry only; mutable object occupancy is not assumed.
    last=None
    for e in h:
        if e["time"]>through:
            break
        c=local_visible_cell(e["view"],p)
        if c is not None:
            last=(e,c)
    if last is None:
        return {"kind":"UNKNOWN_NOT_OWN_SEEN","ref":0}
    e,c=last
    return {"kind":"KNOWN_WALL" if c[0]==1 else "KNOWN_STATION" if c[1] else "KNOWN_FLOOR","ref":e["meta"]["ref"]}

def directional(life,sender):
    rec=1-sender;s=life["spec"];token=s["objects"][sender]
    hs,hr=life["history"][sender],life["history"][rec]
    final=life["saved"]["final"];fm=final["minds"];j1=fm[sender]["jobs"][0]
    # A true job1 effect, independently linked to the sender's own actual receipts.
    se=first_sight(hs,token);re=first_sight(hr,token)
    pick=evidence_at(hs,j1["refs"][4]);drop=evidence_at(hs,j1["refs"][5])
    pick_s=drop_s=None
    true_pick=bool(pick and pick["kind"]=="paid_receipt" and pick["receipt"]["picked_id"]==token and pick["receipt"]["picked"] and pick["receipt"]["request"]["action"]==3 and not pick["pre"]["hand"] and pick["view"]["hand"]==token and pick["pre"]["cells"][17][0]==0 and pick["pre"]["cells"][17][2]==token)
    true_drop=bool(drop and drop["kind"]=="paid_receipt" and drop["receipt"]["dropped_id"]==token and drop["receipt"]["dropped"] and drop["receipt"]["request"]["action"]==4 and drop["pre"]["hand"]==token and not drop["view"]["hand"] and drop["pre"]["cells"][17][0]==0 and drop["pre"]["cells"][17][2]==0 and drop["view"]["cells"][17][0]==0 and drop["view"]["cells"][17][2]==token)
    if true_pick:
        pick_s=local_cell_point(pick["pre"],17)
    if true_drop:
        drop_s=local_cell_point(drop["view"],17)
    completed=bool(j1["kind"]=="RELOCATE" and j1["result"]=="COMPLETE" and j1["object"]==token and true_pick and true_drop and pick["time"]<drop["time"] and j1["refs"][3]==j1["refs"][5] and tuple(j1["destination"])==drop_s and pick_s!=drop_s)
    if j1["result"]=="COMPLETE":
        ck(completed,"completed_sender_job_actual_owned_pick_drop",[s["id"],sender])
    # Translation by actual birth starts is EVALUATOR ONLY; never actor knowledge.
    p_r = minus(plus(pick_s,s["start"][sender]),s["start"][rec]) if pick_s is not None else None
    q_r = minus(plus(drop_s,s["start"][sender]),s["start"][rec]) if drop_s is not None else None
    prior_p=[e for e in hr if pick and e["time"]<pick["time"] and p_r is not None and p_r in seeing(e["view"],token)]
    prior_p=prior_p[-1] if prior_p else None
    p0=bool(completed and se and prior_p)
    grant=next((z for z in life["grant"][rec] if z["job"]==2 and z["kind"]=="FIND" and z["object"]==token and z["granted"]),None)
    grant_ref=None;grant_basis=None
    if grant:
        gr=grant["after"]["jobs"][1]
        grant_ref=gr["refs"][0];grant_basis=evidence_at(hr,grant_ref)
        ck(grant["phase"]=="p3" and grant["before"]["job_count"]==1 and grant["before"]["job_success"] and gr["object"]==token and grant_basis is not None and bool(seeing(grant_basis["view"],token)), "actually_granted_find_from_own_known_token",[s["id"],rec])
    first_empty=None
    if p_r is not None and pick:
        first_empty=next((e for e in hr if e["time"]>pick["time"] and (c:=local_visible_cell(e["view"],p_r)) is not None and c[0]==0 and not c[2]),None)
    first_q=first_sight(hr,token,q_r,after=drop["time"]) if q_r is not None and drop else None
    first_invalid=next((e for e in hr if first_empty and e["time"]>=first_empty["time"] and e["meta"]["beliefs"][sender]["status"]=="INVALIDATED" and (first_q is None or e["time"]<first_q["time"])),None)
    first_unknown=next((e for e in hr if first_invalid and e["time"]>first_invalid["time"] and e["meta"]["beliefs"][sender]["status"]=="UNKNOWN" and (first_q is None or e["time"]<first_q["time"])),None)
    final_r=fm[rec];result=final_r["jobs"][1]["result"] if final_r["job_count"]>=2 else "NO_GRANTED_FIND"
    end=life["terminal"][rec]
    end_mark=marker(end[0],rec,end[1]["ref"],status=end[1]["jobs"][1]["result"]) if end else marker(final,rec,final_r["ref"],status=result)
    # Active unresolved FIND cuts only. P4 is a physical opportunity, not a
    # private communicated/recognized peer event. Actual peer's lawful packet
    # is *not* appended to that peer's actor history.
    active=0;precontact=[];allcontacts=[];eligible_cuts=[];nested=Counter();limits=Counter()
    first_eligible=None;first_full=None;first_change=None
    for cut in life["cuts"]:
        tt=cut["time"];m=cut["meta"];ms,mr=m[sender],m[rec];vs,vr=cut["views"][sender],cut["views"][rec]
        if not grant or tt<t(grant) or mr["job_count"]!=2 or not mr["job_active"] or mr["job_kind"]!="FIND" or mr["job_object"]!=token:
            continue
        active+=1
        # Do not use an actor's reference ordinal as cross-actor time.
        s_last=evidence_at(hs,ms["ref"]);r_last=evidence_at(hr,mr["ref"])
        ck(s_last is not None and r_last is not None and s_last["time"]<=tt and r_last["time"]<=tt,"private_current_ref_resolved_in_own_timeline",[s["id"],sender,tt])
        cgeom=contact(cut)
        P0=bool(p0 and drop["time"]<=tt)
        P1=True
        knows_q=bool(first_q is not None and first_q["time"]<=tt)
        current_sees=bool(seeing(vr,token)) or vr["hand"]==token
        P2=not knows_q and not current_sees
        contrad=later_refutation(hs,token,drop_s,drop["time"],tt) if completed and drop["time"]<=tt else None
        current_contra=bool(completed and drop["time"]<=tt and current_refutes(vs,token,drop_s))
        j_at=ms["jobs"][0]
        P3=bool(P0 and j_at["kind"]=="RELOCATE" and j_at["result"]=="COMPLETE" and j_at["object"]==token and j_at["refs"][4]==pick["meta"]["ref"] and j_at["refs"][5]==drop["meta"]["ref"] and not contrad and not current_contra)
        live=all(not o["stopped"] and not o["refused"] and o["reserve"]>0 and o["step"]<128 for o in (vs,vr))
        P4=bool(cgeom and live and cut["settled"])
        if P0 and P1:nested["P0_P1"]+=1
        A=bool(P0 and P1 and P2 and P3)
        if A:nested["P0_P3"]+=1
        if A and P4:nested["P0_P4"]+=1
        if first_eligible is None and A:first_eligible=marker(cut["row"],rec,mr["ref"])
        # Geometry feasibility for a future contact-relative report, never an
        # exchanged packet, actual received claim, recognized peer, or own sight.
        delta=candidate=None;anchor_historical_equal=None;known_static=None;visible_candidate=None;candidate_already_target=False
        if cgeom and completed and drop["time"]<=tt:
            delta=minus(drop_s,vs["local"])
            candidate=plus(cgeom["peer_at"][rec],delta)
            anchor_historical_equal=bool(prior_p and plus(cgeom["peer_at"][rec],minus(pick_s,vs["local"]))==p_r)
            known_static=own_known_static(hr,candidate,tt)
            visible_candidate=local_visible_cell(vr,candidate)
            candidate_already_target=bool(visible_candidate is not None and visible_candidate[0]==0 and visible_candidate[2]==token)
            # Evaluator-only translation check of both local poses; no actor
            # anchor proof from same historical token or absolute starts.
            ck(candidate==q_r,"contact_relative_candidate_matches_evaluator_frame",[s["id"],sender,tt])
        own_candidate_contradicted=bool(visible_candidate is not None and (visible_candidate[0]!=0 or visible_candidate[2]!=token))
        P5=bool(P4 and P3 and candidate is not None and all(-12<=x<=12 for x in candidate) and known_static["kind"] not in ("KNOWN_WALL","KNOWN_STATION") and not own_candidate_contradicted)
        search_left=max(0,12-mr["search_paid"]);body_left=max(0,128-vr["step"]);world_left=max(0,128-cut["world"]["paid"]);schedule_left=max(0,512-cut["schedule"]["opportunities"])
        r_obs_left=max(0,32-mr["active_observations"]);r_rows_left=max(0,161-mr["observations"])
        s_obs_left=max(0,32-ms["active_observations"])
        private_match=[False,False]
        private_match[sender]=bool(s_last is not None and s_last["view"]==vs)
        private_match[rec]=bool(r_last is not None and r_last["view"]==vr)
        explicit_access_possible=(private_match[sender] or s_obs_left>0) and (private_match[rec] or r_obs_left>0)
        P6=bool(P1 and live and vr["hand"]==0 and body_left and world_left and schedule_left and search_left and r_rows_left and explicit_access_possible and not cut["schedule"]["quiescent"])
        # Subsequent ORIGINAL activity proves a pre-existing capacity; no
        # simulation and no hypothetical route/action/benefit is produced.
        until=t(end[0]) if end else t(final)
        next_own=next((e for e in hr if tt<e["time"]<=until and e["kind"] in ("paid_receipt","explicit_changed_observe") and (first_q is None or e["time"]<=first_q["time"])),None)
        next_choice=next((z for z in life["choices"][rec] if tt<t(z)<=until and z["memory_before"]["job_kind"]=="FIND" and z["memory_before"]["job_active"]),None)
        prior=mr["beliefs"][sender]
        current_status=prior["status"]
        different_prior=bool(candidate is not None and (tuple(prior["last"])!=candidate or current_status in ("INVALIDATED","UNKNOWN")))
        different_next=bool(next_choice is not None and (not next_choice["has_target"] or tuple(next_choice["target"])!=candidate))
        possible_change=bool(A and P4 and P5 and P6 and different_prior and different_next)
        full=bool(A and P4 and P5 and P6)
        if full:nested["P0_P6"]+=1
        pp=(P0,P1,P2,P3,P4,P5,P6)
        for j,pred in enumerate(pp):
            nested[f'P{j}_individual']+=int(pred)
            nested[f'P0_through_P{j}']+=int(all(pp[:j+1]))
        if possible_change:nested["plausible_changed_choice"]+=1
        if first_full is None and full:first_full=marker(cut["row"],rec,mr["ref"])
        if first_change is None and possible_change:first_change=marker(cut["row"],rec,mr["ref"])
        if not cgeom:
            # No contact can be invented; preserve the eligibility/cap counts.
            limits["no_mutual_contact"]+=1
        elif not live:limits["mutual_but_not_both_live"]+=1
        elif not A:limits["mutual_but_no_complementary_active_eligible_need"]+=1
        elif not P5:limits["eligible_contact_but_no_lawful_reference_candidate"]+=1
        elif not P6:limits["reference_candidate_but_no_remaining_verification_capacity"]+=1
        if A and not cgeom:
            eligible_cuts.append(marker(cut["row"],rec,mr["ref"]))
        if cgeom:
            # Record every actual stable mutual legal-projection contact during
            # this direction's actual unresolved FIND, including failures.
            cm=marker(cut["row"],rec,mr["ref"],sender_own_ref=ms["ref"])
            cm.update({"P":[P0,P1,P2,P3,P4,P5,P6],"A_eligible":A,"full_P0_P6":full,"possible_changed_choice":possible_change,
                "sender_current_own_local":vs["local"],"receiver_current_own_local":vr["local"],
                "mutual_visible_peer_local":cgeom["peer_at"],"reciprocal_offsets":cgeom["relative_offsets"],
                "both_current_private_packets_already_equal":all(private_match),"current_private_match_by_actor":private_match,
                "receiver_belief_status":current_status,"receiver_last_own_ref":prior["last_ref"],"receiver_invalidation_ref":prior["invalid_ref"],
                "receiver_previously_saw_q_own_actual":knows_q,"receiver_currently_can_see_or_holds_target":current_sees,
                "sender_actual_own_drop_ref":drop["meta"]["ref"] if completed else None,
                "sender_later_own_refutation":contrad,"sender_current_legal_projection_refutes":current_contra,
                "hypothetical_report_delta_only":delta,"hypothetical_receiver_local_candidate":candidate,
                "candidate_geometry_own_static_only":known_static,"candidate_current_own_visible_target":candidate_already_target,
                "candidate_current_own_projection_contradicts":own_candidate_contradicted,
                "historical_anchor_equal_under_hypothetical_contact_translation":anchor_historical_equal,
                "strict_historical_common_anchor_actually_established":False,
                "remaining_actual_own_capability":{"receiver_R":vr["reserve"],"receiver_body_paid_remaining":body_left,"evaluator_world_paid_remaining":world_left,"scheduler_opportunities_remaining":schedule_left,"receiver_search_paid_remaining":search_left,"receiver_active_observations_remaining":r_obs_left,"receiver_total_own_rows_remaining":r_rows_left,"sender_active_observations_remaining":s_obs_left,"explicit_current_own_access_possible":explicit_access_possible,"actual_schedule_quiescent":cut["schedule"]["quiescent"]},
                "subsequent_original_own_verification_activity":evmark(next_own),
                "next_actual_unchanged_policy_choice":marker(next_choice,rec,next_choice["memory_before"]["ref"],reason=next_choice["reason"],action=next_choice["action"],own_target=next_choice["target"] if next_choice["has_target"] else None) if next_choice else None,
                "actual_message_exchanged":False,"actual_changed_action_observed":False,"hypothetical_rescue_predicted":False})
            allcontacts.append(cm)
    # Pre-submit legal projections have a potentially outstanding native
    # proposal; count only as descriptive contact geometry, never P4.
    if grant:
        for c in life["pre_cuts"]:
            mr=c["meta"][rec];tt=c["time"]
            if tt>=t(grant) and mr["job_count"]==2 and mr["job_active"] and mr["job_kind"]=="FIND" and mr["job_object"]==token and contact(c):
                precontact.append(marker(c["row"],rec,mr["ref"],native_proposal_present=c["row"]["request"] is not None))
    hist_at_grant=grant_basis["meta"]["ref"] if grant_basis else None
    return {"world_ordinal":s["id"],"world_opaque_id":s["world"],"base":s["base"],"rotation":s["rotation"],"starting_actor":"AB"[s["starting_actor"]],
        "sender":"AB"[sender],"receiver":"AB"[rec],"opaque_token":token,"original_FIND_result":result,
        "sender_first_actual_own_token_sight":evmark(se,own_local_token_point=seeing(se["view"],token)[0] if se else None),
        "sender_actual_paid_pick":evmark(pick,own_local_p=pick_s) if true_pick else None,
        "sender_actual_paid_drop":evmark(drop,own_local_q=drop_s) if true_drop else None,
        "sender_first_relocation_job_result":j1["result"],"sender_true_relocation":completed,
        "receiver_first_actual_own_token_sight":evmark(re,own_local_token_point=seeing(re["view"],token)[0] if re else None),
        "receiver_latest_own_old_p_sight_before_sender_pick":evmark(prior_p,own_local_historical_p=p_r),
        "receiver_FIND_grant":marker(grant,rec,grant["after"]["ref"],bound_own_object_ref=grant_ref,historical_object_evidence_ref=hist_at_grant) if grant else None,
        "receiver_actual_FIND_grant_object_evidence":evmark(grant_basis,own_local_token_sight=seeing(grant_basis["view"],token) if grant_basis else None),
        "receiver_first_actual_visible_empty_old_p":evmark(first_empty,own_local_historical_p=p_r,token_also_visible=bool(seeing(first_empty["view"],token)) if first_empty else False),
        "receiver_first_actual_invalidation_before_q":evmark(first_invalid),
        "receiver_first_distinct_actual_unknown_after_invalidation":evmark(first_unknown),
        "receiver_first_actual_own_q_sight":evmark(first_q,own_local_observed_q=q_r),
        "receiver_actual_end":end_mark,
        "evaluator_only_frame_comparison":{"receiver_frame_old_p":p_r,"receiver_frame_sender_placed_q":q_r,"not_exposed_to_either_actor":True},
        "active_FIND_actual_settled_cuts":active,"nested_cut_counts":dict(nested),"cut_exclusion_counts":dict(limits),
        "A_P0_P3_direction_eligible":bool(nested["P0_P3"]),"B_P0_P4_contact_direction_eligible":bool(nested["P0_P4"]),
        "C_P0_P6_contact_reference_direction_eligible":bool(nested["P0_P6"]),"plausible_changed_choice_direction":bool(nested["plausible_changed_choice"]),
        "first_A_eligible_cut":first_eligible,"first_full_P0_P6_cut":first_full,"first_plausible_changed_choice_cut":first_change,
        "eligible_actual_settled_no_mutual_contact_markers":eligible_cuts,
        "all_actual_settled_mutual_LOS_contact_markers_during_unresolved_FIND":allcontacts,
        "descriptive_pre_submit_mutual_geometry_not_P4":precontact}

def tally(directions,flag):
    d=[x for x in directions if x[flag]]
    return {"directions":len(d),"worlds":len({x["world_ordinal"] for x in d}),
            "sender_A":sum(x["sender"]=="A" for x in d),"sender_B":sum(x["sender"]=="B" for x in d),
            "original_successes":sum(x["original_FIND_result"]=="COMPLETE" for x in d),
            "original_failures":sum(x["original_FIND_result"]!="COMPLETE" for x in d),
            "original_search_limits":sum(x["original_FIND_result"]=="SEARCH_LIMIT" for x in d),
            "ids_role":[[x["world_ordinal"],x["sender"]+"->"+x["receiver"]] for x in d]}

def main(path):
    phases,provenance=read_archive(path)
    lives=reconstruct(phases)
    directions=[directional(lives[i],a) for i in sorted(lives) for a in (0,1)]
    result_counts=Counter(x["original_FIND_result"] for x in directions)
    ck(len(directions)==16,"all_original_sixteen_direction_denominator")
    A=tally(directions,"A_P0_P3_direction_eligible")
    B=tally(directions,"B_P0_P4_contact_direction_eligible")
    C=tally(directions,"C_P0_P6_contact_reference_direction_eligible")
    changed=tally(directions,"plausible_changed_choice_direction")
    contacts=sum(len(x["all_actual_settled_mutual_LOS_contact_markers_during_unresolved_FIND"]) for x in directions)
    mutual_private=sum(c["both_current_private_packets_already_equal"] for x in directions for c in x["all_actual_settled_mutual_LOS_contact_markers_during_unresolved_FIND"])
    valid=COUNTS["DISCREPANCIES"]==0
    gates={"A":valid and A["directions"]>=8 and A["worlds"]>=4 and A["sender_A"]>=1 and A["sender_B"]>=1,
           "B":valid and B["directions"]>=4 and B["worlds"]>=2 and B["original_failures"]>=2,
           "C":valid and changed["directions"]>=3 and changed["original_failures"]>=1,
           "D":"SOURCE_DESIGN_ONLY_NO_IMPLEMENTATION_OR_ACTUAL_MESSAGE_EVIDENCE"}
    report={"schema":"GNLE28A-v10.17-original-GNLE27-raw-admission-1","archive":provenance,
            "original_direction_denominator":len(directions),"original_FIND_results":dict(result_counts),
            "A_counts":A,"B_counts":B,"C_counts":C,"hypothetical_plausibly_changed_choice_counts":changed,
            "actual_settled_mutual_LOS_direction_event_count":contacts,"both_current_private_packets_already_equal_direction_events":mutual_private,
            "gates":gates,"integrity":valid,"assertions":sum(v for k,v in COUNTS.items() if k!="DISCREPANCIES"),"discrepancies":COUNTS["DISCREPANCIES"],"errors":ERRORS,
            "decision":"SOURCE_REFERENCE_FEASIBILITY_ONLY_NO_RUNTIME_ADMISSION" if all(gates[x] for x in ("A","B","C")) else "INSUFFICIENT_OR_INVALID_ACTUAL_GNLE27_CONTACT_EVIDENCE_DEFER",
            "predicate_labels":{"P0":"complementary actual own historical evidence and real relocation","P1":"actual established unresolved FIND","P2":"receiver has no own q sight and no current actual lawful target sight/hold","P3":"actual sender owned completed placement, never subsequently own-refuted","P4":"actual mutual visible legal projections at one live settled W; not delivered peer observation","P5":"conditional common cardinal axes and current anonymous visible-peer anchor; no actual packet or old shared anchor","P6":"actual remaining legal own physical/observation/search capacity; no route or success prediction"},
            "hypothetical_report_only":"Delta = sender own observed Drop local q minus sender current own local pose; receiver candidate = unique reciprocally visible peer-cell receiver local coordinate + Delta. Only signed Delta would be report payload; authority privately binds ephemeral contact, no exposed peer ID/origin/global coordinate. Candidate is an unverified claim requiring new own observation, not truth, share, ownership, or control.",
            "limitations":["Exactly eight existing C0 worlds, sixteen original directions; no C1/control as extra samples.","Recorded simultaneous lawful projections describe actual physical contact opportunities; private peer may not have consumed or recognized that packet.","Pre-submit mutual geometry is descriptive, never P4 settled-contact evidence.","Historical p equality from evaluator/conditional transform is not actually established common anchor.","No message existed or was emitted; no candidate route, policy simulation, changed-action execution, causal effect, or rescue predicted.","No new experiment, source compilation, generated data, model, communication implementation or scientific efficacy."],
            "directions":directions}
    text=json.dumps(report,ensure_ascii=False,sort_keys=True,separators=(",",":"))
    require(len(text.encode("utf-8"))<=MAX_STDOUT,"structured raw admission exceeds frozen output cap")
    print(text)
if __name__=="__main__":
    if len(sys.argv)!=2:
        raise SystemExit("usage: python3 -B REVIEW.py GNLE27_RAW.tar.gz")
    main(Path(sys.argv[1]))


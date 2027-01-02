#!/usr/bin/env python3
"""GNLE23 Stage A. A single bounded, external historical read, no native actions.
Input fixed GNLE22 B formal archive only. All policy proof uses actual SCOUT
receipts only; later GUIDE status is joined after decisions, as external evidence.
No new implementation, task grant, route execution, resampling or hypothetical
successful guide outcome. The optional rejoin is a described known-floor path,
not a native proposal; its final heading and uncertain return heading are charged.
"""
import collections
import hashlib
import io
import json
import pathlib
import sys
import tarfile

ARCHIVE_SHA = "de6a0719056fe40f595bdb66600f37d28b2c4bd833c9090d4db07f305f757b50"
MANIFEST_SHA = "769f721da2f4e167909020121a2506aa332ec570c44c4de38c38580784a9c3fc"
SELECT = {"RAW.sha256": 2<<20, "native/p1.jsonl": 1<<20, "native/prefix.jsonl": 7<<20}
SIZE_LIMIT = 64<<20
OUTPUT_LIMIT = 2<<20
DIR = ((0,-1),(1,0),(0,1),(-1,0))
COORD = tuple((x,y) for y in range(-12,13) for x in range(-12,13))
DOMAIN = set(COORD)
HOME = (0,0)
checks = collections.Counter()

def require(test, tag, detail=None):
    checks[tag] += 1
    if not test:
        raise ValueError(f"{tag}: {detail!r}")

def sha(data):
    return hashlib.sha256(data).hexdigest()

def load_once(path):
    require(path.stat().st_size <= SIZE_LIMIT, "archive_size")
    archive = path.read_bytes()
    require(sha(archive) == ARCHIVE_SHA, "archive_sha")
    selected = {}
    # One tar traversal, only selected members read into memory, never extract.
    with tarfile.open(fileobj=io.BytesIO(archive), mode="r|gz") as tar:
        for member in tar:
            name = member.name.removeprefix("./")
            if name not in SELECT:
                continue
            require(name not in selected and member.isfile() and member.size <= SELECT[name], "member", name)
            file = tar.extractfile(member)
            require(file is not None, "member_read", name)
            selected[name] = file.read()
            require(len(selected[name]) == member.size, "member_size", name)
    require(set(selected) == set(SELECT), "members")
    require(sha(selected["RAW.sha256"]) == MANIFEST_SHA, "manifest_sha")
    manifest = {}
    for line in selected["RAW.sha256"].decode("ascii").splitlines():
        digest,name = line.split("  ",1)
        name = name.removeprefix("./")
        require(len(digest)==64 and name not in manifest, "manifest_entry",name)
        manifest[name] = digest
    provenance = {}
    for name in sorted(SELECT):
        if name == "RAW.sha256":
            continue
        require(name in manifest and sha(selected[name]) == manifest[name], "member_sha", name)
        provenance[name] = {"sha256":manifest[name],"bytes":len(selected[name])}
    return selected,provenance

def lines(data):
    return [json.loads(line) for line in data.splitlines()]

def pos(s):
    return s["x"],s["y"]

def add(q,d):
    return q[0]+DIR[d][0],q[1]+DIR[d][1]

def turns(a,b):
    return min((b-a)%4,(a-b)%4)

def actual_sight(s):
    h = s["dir"]
    require(h in range(4) and len(s["view"])==25 and pos(s) in DOMAIN, "sight_shape")
    x,y = pos(s); f = DIR[h]; r = DIR[(h+1)%4]
    result, objects = {},set()
    for j,cell in enumerate(s["view"]):
        w,station,object_id,surface = cell
        if w == -1:
            continue
        u,v = j//5-2,j%5-2
        q = (x+u*f[0]+v*r[0], y+u*f[1]+v*r[1])
        require(q in DOMAIN and (w==1 or (w==0 and surface in range(3))), "sight_cell", (q,cell))
        result[q] = 1 if w==1 else surface+2
        if object_id:
            require(w==0 and object_id in (1,2), "sight_object",cell)
            objects.add(object_id)
    require(set(result) == {tuple(q) for q in s["visible"]}, "sight_coordinates")
    require(result.get(pos(s),0)>=2, "own_floor")
    return result,objects

def verify_known(s,k):
    require(len(s["known"])==625 and set(s["known"])<=set("01234"), "known_shape")
    actual = {q:int(c) for q,c in zip(COORD,s["known"]) if c!="0"}
    require(actual==k and s["known_n"]==len(k) and s["walls_n"]==sum(c==1 for c in k.values()) and
            s["floors_n"]==sum(c>=2 for c in k.values()), "known_exact")

def verify_status(s,status,objects):
    require(all(s[x]==status[x] for x in ("step","r","s","d","remaining","hand","terminal")) and
            list(pos(s))==status["local"], "cut_metadata")
    require(set(i+1 for i,yes in enumerate(status["seen"]) if yes)==objects, "own_object_evidence")
    require(s["remaining"]==128-s["step"] and s["r"]+s["s"]+s["d"]==192, "native_conservation")

def route(k,start,goal,possible=False):
    """Shortest lexicographic N/E/S/W path in the witnessed floor graph;
    possible graph is a superset only, never an actual executable route."""
    def allowed(q):
        return q in DOMAIN and (k.get(q,0)>=2 or (possible and q not in k))
    if not allowed(start) or not allowed(goal):
        return None
    queued={start}; queue=collections.deque([(start,())])
    while queue:
        at,path=queue.popleft()
        if at==goal:
            return path
        for d in range(4):
            q=add(at,d)
            if allowed(q) and q not in queued:
                queued.add(q);queue.append((q,path+(d,)))
    return None

def path_cost(k,fees,start,heading,path,final_heading=None):
    q=start; h=heading; lo=hi=steps=rot=0
    for d in path:
        q=add(q,d); t=turns(h,d);h=d;c=k[q]
        require(c>=2,"route_known_floor")
        a=fees.get(c,1); b=fees.get(c,6)
        lo+=t+a;hi+=t+b;rot+=t;steps+=t+1
    if final_heading is not None:
        t=turns(h,final_heading);lo+=t;hi+=t;rot+=t;steps+=t;h=final_heading
    return {"cost":[lo,hi],"steps":steps,"turns":rot,"arrival_heading":h,"endpoint":list(q)}

def return_certificate(s,k,fees):
    """Old GNLE19 estimate(): same path in both information graphs is exact
    under further observation; otherwise preserve adaptive-route uncertainty.
    First move on current known route; at most two turns per subsequent hop;
    the known shortest distance strictly decreases after a successful move.
    The old possible graph searches only as far as start, so a node beyond that
    fringe uses Manhattan lower bound, as in the original source."""
    a=pos(s);h=s["dir"]; path=route(k,a,HOME)
    if path is None:
        return None
    fixed = path_cost(k,fees,a,h,path)
    opt = route(k,a,HOME,True)
    require(opt is not None and len(opt)<=len(path),"possible_route_superset")
    exact = path==opt
    if exact:
        lo,hi=fixed["cost"];tl=th=fixed["steps"]
        arrival=[fixed["arrival_heading"]]
    else:
        d=path[0];v=add(a,d);t=turns(h,d);n=len(path)
        suffix=route(k,v,HOME,True)
        need_left=abs(v[0])+abs(v[1])
        if suffix is not None and len(suffix)<=len(opt):
            need_left=len(suffix)
        lo_all=min(fees.get(c,1) for c in (2,3,4))
        hi_all=max(fees.get(c,6) for c in (2,3,4))
        lo=t+fees.get(k[v],1)+need_left*lo_all
        hi=t+fees.get(k[v],6)+(n-1)*(2+hi_all)
        tl=t+1+need_left;th=t+1+3*(n-1)
        arrival=list(range(4))
    require(0<=lo<=hi and 0<=tl<=th,"return_certificate")
    return {"certificate":"GNLE19_ADAPTIVE_FROM_OWN_MAP","cost":[lo,hi],
            "steps":[tl,th],"known_hops":len(path),"possible_hops":len(opt),
            "same_canonical_path":exact,"known_path":list(path),
            "known_path_turns":fixed["turns"],"known_path_steps":fixed["steps"],
            "known_path_cost":fixed["cost"],"possible_arrival_headings":arrival}

def rejoin_certificate(s,k,fees,ret):
    """Conditional known-floor route HOME -> same original position AND
    heading. No new executor assumed. Charge worst admissible return heading."""
    path=route(k,HOME,pos(s))
    if path is None:
        return None
    costs=[path_cost(k,fees,HOME,h,path,s["dir"]) for h in ret["possible_arrival_headings"]]
    require(all(x["endpoint"]==list(pos(s)) and x["arrival_heading"]==s["dir"] for x in costs),
            "rejoin_endpoint")
    return {"certificate":"CONDITIONAL_FIXED_KNOWN_ROUTE_REJOIN",
            "known_path":list(path),"hops":len(path),"cost":[min(x["cost"][0] for x in costs),
                                                            max(x["cost"][1] for x in costs)],
            "steps":[min(x["steps"] for x in costs),max(x["steps"] for x in costs)],
            "turns":[min(x["turns"] for x in costs),max(x["turns"] for x in costs)],
            "restored_pose":[*pos(s),s["dir"]]}

def evaluate(s,k,fees,stock,legal,why):
    """No access to actual GUIDE status/outcome in this function."""
    out={"lawful_pre_guide":legal,"pre_guide_reason":why,
         "source_known":stock is not None,"last_observed_source_stock":stock,
         "known_return_route":False,"return_draw_definitely_affordable":False,
         "draw_local_positive_certified":False,"return_candidate":False,
         "one_way_positive_certified":False,"old_certificate_positive":False,
         "one_way_positive_and_guide_min2":False,"roundtrip_positive_certified":False,
         "roundtrip_positive_and_guide_min2":False,"return":None,"q":None,"delta_R":None,
         "delta_R_old_separate":None,"rejoin":None,"delta_R_roundtrip":None,
         "delta_R_roundtrip_old_separate":None,
         "one_way_status":"INELIGIBLE" if not legal else "UNKNOWN_SOURCE","roundtrip_status":"NOT_EVALUATED"}
    def decisions():
        go=out["one_way_positive_certified"]
        return {"B0":"WAIT_LATE","B1":"EARLY" if go else "WAIT_LATE",
                "B2_B3_MERGED":"EARLY" if out["old_certificate_positive"] and s["r"]<=64 else "WAIT_LATE",
                "old_certificate_no_threshold_sensitivity":"EARLY" if out["old_certificate_positive"] else "WAIT_LATE"}
    if not legal or stock is None:
        out["policies"]=decisions();return out
    ret=return_certificate(s,k,fees);out["return"]=ret
    if ret is None:
        out["one_way_status"]="UNKNOWN_KNOWN_RETURN_ROUTE";out["policies"]=decisions();return out
    out["known_return_route"]=True
    lo,hi=ret["cost"];tl,th=ret["steps"];R=s["r"];T=s["remaining"]
    # Native Draw pays one unit BEFORE transfer. q = min(32,S,128-(R-C-1)).
    # The stock is the last actual BIRTH-contact stock, conserved because
    # this is a single life and the actual SCOUT scope admits no DRAW.
    qlo=min(32,stock,129-R+lo);qhi=min(32,stock,129-R+hi)
    require(0<=qlo<=qhi<=32,"draw_range")
    # Correlated net q(C)-C-1 is nonincreasing in C, with endpoints
    # min(31-C,S-1-C,128-R). Old GNLE19 uses independent q_lo and C_hi
    # sufficient but weaker; retain that exact rule for B2/B3.
    delta=[qhi-hi-1,qlo-lo-1]
    independent=[qlo-hi-1,qhi-lo-1]
    require(delta==[min(31-hi,stock-1-hi,128-R),min(31-lo,stock-1-lo,128-R)] and
            independent[0]<=delta[0]<=delta[1]<=independent[1],"correlated_net")
    pay=(R>=hi+1 and T>=th+1)
    can_draw=qlo>1
    pos_cert=pay and can_draw and delta[0]>0
    old_cert=pay and can_draw and independent[0]>0
    out.update(q=[qlo,qhi],delta_R=delta,delta_R_old_separate=independent,
               return_draw_definitely_affordable=pay,draw_local_positive_certified=can_draw,
               return_candidate=pay and can_draw,one_way_positive_certified=pos_cert,
               old_certificate_positive=old_cert,
               one_way_min_remaining_after= T-th-1,
               one_way_positive_and_guide_min2=pos_cert and T>=th+1+2)
    if R<lo+1 or T<tl+1:reason="INFEASIBLE_RETURN_OR_DRAW_LOWER_BOUND"
    elif qhi<=1:reason="NO_LEGAL_POSITIVE_LOCAL_DRAW"
    elif not pay:reason="UNKNOWN_RETURN_AFFORDABILITY"
    elif delta[0]>0 and can_draw:reason="CERTIFIED_POSITIVE_ONE_WAY"
    elif delta[1]<=0:reason="CERTIFIED_NONPOSITIVE_ONE_WAY"
    else:reason="UNKNOWN_POSITIVE_NET"
    out["one_way_status"]=reason
    rejoin=rejoin_certificate(s,k,fees,ret);out["rejoin"]=rejoin
    if rejoin:
        rl,rh=rejoin["cost"];stl,sth=rejoin["steps"];rt=[delta[0]-rh,delta[1]-rl]
        out["delta_R_roundtrip"]=rt
        out["delta_R_roundtrip_old_separate"]=[independent[0]-rh,independent[1]-rl]
        # Even a positive remaining net is insufficient without the actual
        # ability to pay the intermediate return/DRAW and complete the clock.
        rpay=pay and can_draw and R+delta[0]>=rh and T>=th+1+sth
        out["roundtrip_definitely_affordable"]=rpay
        out["roundtrip_positive_certified"]=rpay and rt[0]>0
        out["roundtrip_min_remaining_after"]=T-th-1-sth
        out["roundtrip_positive_and_guide_min2"]=rpay and rt[0]>0 and T>=th+1+sth+2
        if not pay or not can_draw:reason="NO_CERTIFIED_RETURN_AND_DRAW"
        elif T<tl+1+stl or R+delta[1]<rl:reason="INFEASIBLE_REJOIN_LOWER_BOUND"
        elif not rpay:reason="UNKNOWN_REJOIN_AFFORDABILITY"
        elif rt[0]>0:reason="CERTIFIED_POSITIVE_CONDITIONAL_REJOIN"
        elif rt[1]<=0:reason="CERTIFIED_NONPOSITIVE_CONDITIONAL_REJOIN"
        else:reason="UNKNOWN_ROUNDTRIP_NET"
        out["roundtrip_status"]=reason
    out["policies"]=decisions();return out

def audit_scout(i, rows, birth, end):
    require(rows and rows[0]["type"]=="init" and rows[0]["seq"]==0,"prefix_init",i)
    first=rows[0];s=first["post"]
    require(first["owner"]==i and first["world"]==250000+i,"prefix_identity",i)
    k,objects=actual_sight(s)
    verify_known(s,k);verify_status(s,birth["state"],objects)
    require(pos(s)==HOME and s["step"]==0 and s["r"]==128 and s["s"]==64 and s["d"]==0 and not s["hand"],
            "source_birth",i)
    stock=s["s"];fees={};refused=False;guide_receipts=0;scout_receipts=0;in_guide=False
    for ix,r in enumerate(rows[1:],1):
        require(r["type"]=="receipt" and r["owner"]==i and r["world"]==250000+i and
                r["seq"]==ix and r["pre_seq"]==ix-1,"prefix_order",(i,ix))
        phase=r["context"]
        require(phase in ("SCOUT","GUIDE"),"prefix_context",(i,ix))
        if phase=="GUIDE":
            # External receipt count only. Do not read later action details or
            # hidden values into the policy. No post-failure rewind.
            in_guide=True;guide_receipts+=1;continue
        require(not in_guide and not refused and r["action"] in (0,1,2),"scout_scope",(i,ix))
        require(r["pre"]==s and r["q"]==0 and not r["pick"] and not r["drop"],"scout_receipt",(i,ix))
        a=r["post"];actual=r["accepted"];fee=r["fee"];moved=r["moved"];action=r["action"]
        require(actual in (0,1) and not s["terminal"] and not s["hand"] and not a["hand"] and
                a["s"]==stock and a["r"]==s["r"]-fee and a["d"]==s["d"]+fee and
                a["step"]==s["step"]+actual and a["remaining"]==128-a["step"] and
                a["r"]+a["s"]+a["d"]==192,"scout_payment",(i,ix))
        view,seen_objects=actual_sight(a)
        require(all(k.get(q,c)==c for q,c in view.items()),"scout_map_conflict",(i,ix))
        delta={q:c for q,c in view.items() if q not in k}
        require({tuple(x[:2]):x[2] for x in r["new"]}==delta and r["new_n"]==len(delta),"scout_novelty",(i,ix))
        if actual:
            require(r["code"]=="PAID" and 1<=fee<=6,"scout_paid",(i,ix))
            if action==0:
                require(moved and pos(a)==add(pos(s),s["dir"]) and a["dir"]==s["dir"],"scout_forward",(i,ix))
                c=view[pos(a)]
                require(c in (2,3,4) and fees.get(c,fee)==fee,"own_unladen_fee",(i,ix))
                fees[c]=fee
            else:
                require(not moved and not delta and fee==1 and pos(a)==pos(s) and
                        a["dir"]==(s["dir"]+(-1 if action==1 else 1))%4,"scout_turn",(i,ix))
        else:
            require(not moved and not delta and fee==0 and r["code"]!="PAID" and pos(a)==pos(s) and
                    a["dir"]==s["dir"] and a["view"]==s["view"],"scout_refused",(i,ix))
            refused=True
        k.update(view);objects.update(seen_objects);verify_known(a,k);s=a;scout_receipts+=1
    verify_status(s,end["state"],objects);st=end["state"]
    require(st["attempts"]==scout_receipts and bool(st["blocked"])==refused and
            not st["guided"] and not st["window_opened"] and not st["window_finished"] and
            not st["job_issued"] and not st["places"] and not st["survey_used"],"scout_ungranted",i)
    explored=end["result"]=="EXPLORED"
    expected=s["step"]>0 and objects=={1,2} and not s["hand"] and not refused and not s["terminal"]
    require(explored==expected and st["stage"]==("EXPLORED" if explored else "FAILED"),"scout_formal_end",i)
    legal=explored and s["r"]>0 and s["remaining"]>0 and not st["paused"]
    if not explored:why="SCOUT_NOT_COMPLETED"
    elif s["r"]<=0:why="RESOURCE_EXHAUSTED_AT_CUT"
    elif not legal:why="BODY_NOT_AVAILABLE"
    else:why="LAWFUL_ACTUAL_PRE_GUIDE"
    proof=evaluate(s,k,fees,stock,legal,why)
    return {"id":i,"world":250000+i,"scout_result":end["result"],"scout_receipts":scout_receipts,
            "scout_refused":refused,"cut":{"R":s["r"],"S_recorded_external":s["s"],"D":s["d"],
               "step":s["step"],"remaining":s["remaining"],"empty_hand":not s["hand"],
               "pose":[*pos(s),s["dir"]],"known_cells":len(k),"own_observed_both":objects=={1,2},
               "known_tariffs":{str(c-2):fees[c] for c in sorted(fees)}},
            "proof":proof},guide_receipts

def main(argv):
    if len(argv)!=3:
        raise SystemExit("ANALYZE.py ARCHIVE NEW_OUTPUT_JSON")
    archive_path,output_path=map(pathlib.Path,argv[1:])
    require(not output_path.exists(),"new_output_only")
    data,provenance=load_once(archive_path)
    prefix=collections.defaultdict(list)
    for z in lines(data["native/prefix.jsonl"]):
        prefix[z["owner"]].append(z)
    required={"birth","explore_end","guide_end"}
    summary={t:{} for t in required}
    prev_seq=0;pid=None
    for z in lines(data["native/p1.jsonl"]):
        require(z["phase"]==1 and z["seq"]==prev_seq+1,"metadata_order")
        prev_seq=z["seq"]
        if pid is None:pid=z["pid"]
        require(z["pid"]==pid,"metadata_pid")
        if z["type"] in required:
            t=z["type"];i=z["id"]
            require(i not in summary[t] and z["arm"]==-1,"metadata_unique",(i,t))
            summary[t][i]=z
    ids=set(range(1,25))
    require(set(prefix)==ids and all(set(v)==ids for v in summary.values()),"formal_24")
    records=[]
    for i in sorted(ids):
        birth,end,guide=(summary[t][i] for t in ("birth","explore_end","guide_end"))
        require(birth["seq"]<end["seq"]<guide["seq"],"metadata_phase_order",i)
        row,n=audit_scout(i,prefix[i],birth,end)
        # Join only external outcome, after frozen evidence/decision.
        completed=guide["result"]=="GUIDED"
        require(not completed or n>0,"actual_guide_completion_receipts",i)
        if completed:outcome="ACTUAL_GUIDE_SUCCESS"
        elif row["scout_result"]!="EXPLORED":outcome="NO_GUIDE_AFTER_SCOUT_FAILURE"
        elif n>0:outcome="ACTUAL_GUIDE_FAILURE"
        else:outcome="NO_NATIVE_GUIDE_ATTEMPT_UNKNOWN"
        row["external_later_guide"]={"result":guide["result"],"actual_receipts":n,
              "classification":outcome,"actual_guided":completed,"qualified_later_pair":guide["qualified"],
              "not_used_by_policy":True}
        records.append(row)
    def pick(test):return [z["id"] for z in records if test(z,z["proof"])]
    groups={
        "lawful_pre_guide":pick(lambda z,p:p["lawful_pre_guide"]),
        "known_source_empty_legal_return":pick(lambda z,p:p["return_candidate"]),
        "known_route_even_if_affordability_unknown":pick(lambda z,p:p["known_return_route"]),
        "definite_return_draw_fee_and_clock":pick(lambda z,p:p["return_draw_definitely_affordable"]),
        "conservative_one_way_positive":pick(lambda z,p:p["one_way_positive_certified"]),
        "conservative_conditional_roundtrip_positive":pick(lambda z,p:p["roundtrip_positive_certified"]),
        "old_certificate_positive_no_threshold":pick(lambda z,p:p["old_certificate_positive"]),
        "one_way_positive_with_min2_guide_steps":pick(lambda z,p:p["one_way_positive_and_guide_min2"]),
        "roundtrip_positive_with_min2_guide_steps":pick(lambda z,p:p["roundtrip_positive_and_guide_min2"]),
        "actual_guide_fail_with_pre_opportunity":pick(lambda z,p:p["one_way_positive_certified"] and
             z["external_later_guide"]["classification"]=="ACTUAL_GUIDE_FAILURE"),
        "actual_guide_success_with_pre_opportunity":pick(lambda z,p:p["one_way_positive_certified"] and
             z["external_later_guide"]["classification"]=="ACTUAL_GUIDE_SUCCESS"),
        "strategy_distinct_any":pick(lambda z,p:len({p["policies"][t] for t in ("B0","B1","B2_B3_MERGED")})>=2),
        "B1_vs_B2_B3":pick(lambda z,p:p["policies"]["B1"]!=p["policies"]["B2_B3_MERGED"]),
        "threshold_effect_only":pick(lambda z,p:p["policies"]["old_certificate_no_threshold_sensitivity"]!=p["policies"]["B2_B3_MERGED"]),
        "correlation_effect_only":pick(lambda z,p:p["policies"]["old_certificate_no_threshold_sensitivity"]!=p["policies"]["B1"]),
        "scout_not_completed":pick(lambda z,p:z["scout_result"]!="EXPLORED"),
        "scout_completed_but_no_viable_cut":pick(lambda z,p:z["scout_result"]=="EXPLORED" and not p["lawful_pre_guide"])}
    minima={"lawful_pre_guide":16,"known_source_empty_legal_return":8,
            "conservative_one_way_positive":4,"actual_guide_fail_with_pre_opportunity":2,
            "actual_guide_success_with_pre_opportunity":2,"strategy_distinct_any":3}
    gates={k:{"actual":len(groups[k]),"minimum":v,"pass":len(groups[k])>=v} for k,v in minima.items()}
    all_met=all(v["pass"] for v in gates.values())
    result={"schema":"GNLE23_STAGE_A_1","archive_sha256":ARCHIVE_SHA,"manifest_sha256":MANIFEST_SHA,
        "selected_members":provenance,"records_total":len(records),"groups":groups,"gates":gates,
        "all_numeric_gates_met":all_met,"stage_b":"HOLD_REVIEW_REQUIRED",
        "read_only_scope":{"archive":1,"native":0,"new_world":0,"new_seed":0,"teacher":0,
                            "hypothetical_success":0,"hidden_geometry":0,"rollback":0,"extra_resource":0},
        "policy_note":"B2/B3 structurally merged: existing R<=64 AND unchanged old q_lo>cost_hi+1 certificate. B1 removes threshold and uses correlated conservative net q(cost_hi)-cost_hi-1; old without threshold is sensitivity only. B0 remains late. At least two remaining guide motor steps is necessary but not sufficient; reported separately. Roundtrip is a conditional known-floor path with final heading, not an executed/certified native rejoin. Need actual native trial for impact.",
        "check_counts":dict(checks),"records":records}
    payload=(json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode("utf-8")
    require(len(payload)<=OUTPUT_LIMIT,"output_cap")
    with output_path.open("xb") as f:f.write(payload)
    print(json.dumps({"gates":gates,"all_numeric_gates_met":all_met,
        "roundtrip_positive":len(groups["conservative_conditional_roundtrip_positive"]),
        "B1_vs_old":len(groups["B1_vs_B2_B3"]),
        "threshold_effect":len(groups["threshold_effect_only"]),
        "correlation_effect":len(groups["correlation_effect_only"]),
        "checks":sum(checks.values()),"output_bytes":len(payload),"sha256":sha(payload)},separators=(",",":")))

if __name__=="__main__":
    main(sys.argv)

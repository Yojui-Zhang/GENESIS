#!/usr/bin/env python3
"""GNLE22 A2 raw-only physical/geometry admission audit; no policy or new activity."""
import collections as co
import functools as ft
import hashlib,json,sys
from pathlib import Path
def ck(x,s):
    if not x:raise ValueError(s)
def one(x,s):
    ck(len(x)==1,s);return x[0]
D=((0,-1),(1,0),(0,1),(-1,0))
def idx(x,y):return (y+12)*25+x+12 if -12<=x<=12 and -12<=y<=12 else -1
def xy(i):return i%25-12,i//25-12
def near(i,h):
    x,y=xy(i);dx,dy=D[h];return idx(x+dx,y+dy)
def cell(k,x,y):
    j=idx(x,y);return "0" if j<0 else k[j]
def turned(a,b):
    d=(b-a)%4;return 1 if d==3 else d
def ray(k,x,y,qx,qy):
    sx=(qx>x)-(qx<x);sy=(qy>y)-(qy<y)
    ax=abs(qx-x);ay=abs(qy-y);nx=0;ny=0;wall=False;unknown=False
    def update(x,y):
        c=cell(k,x,y);return c=="1",c=="0"
    while nx<ax or ny<ay:
        cmp=(2*nx+1)*ay-(2*ny+1)*ax
        if cmp==0:
            a,b=update(x+sx,y);c,d=update(x,y+sy);wall|=a or c;unknown|=b or d;x+=sx;y+=sy;nx+=1;ny+=1
        elif cmp<0:x+=sx;nx+=1
        else:y+=sy;ny+=1
        if nx<ax or ny<ay:
            a,b=update(x,y);wall|=a;unknown|=b
    return wall,unknown
@ft.lru_cache(maxsize=4096)
def forecast(k,i):
    if i<0 or k[i]<"2":return (0,0,0,0,0,0,0)
    q=[xy(j) for j,c in enumerate(k) if c!="0"]
    xmin=min(x for x,_ in q);xmax=max(x for x,_ in q);ymin=min(y for _,y in q);ymax=max(y for _,y in q)
    x,y=xy(i);l=u=b=z=d=n=0
    for dx in range(-2,3):
        for dy in range(-2,3):
            qx,qy=x+dx,y+dy;j=idx(qx,qy)
            if j<0 or k[j]!="0":continue
            n+=1;block,unknown=ray(k,x,y,qx,qy)
            if block:b+=1;continue
            u+=1;z+=int(unknown)
            domain=not (xmin<=qx<=xmax and ymin<=qy<=ymax);d+=int(domain);l+=int(not unknown and not domain)
    return (1,l,u,b,z,d,n)
def geometry(st,record,fees):
    k=st["known"];i=idx(st["x"],st["y"]);h=st["dir"];holding=st["hand"]!=0;g=record
    ck(i>=0 and k[i]>="2","geometry current known floor")
    if st["terminal"] or st["remaining"]<=0:
        ck(g["forward"]==[0]*7 and not g["candidates"] and not any(g[t] for t in ("adjacent_legal","frontier_count","ambiguous_count","potential_difference","strict_dominance","unresolved")),"terminal hypothetical candidate")
        return [],(0,0,0)
    # Real current own map only, lexicographic cardinal BFS, separate turn costs.
    route={i:(0,0,0,0,h)};q=co.deque([i])
    while q:
        j=q.popleft();n,t,lo,hi,heading=route[j]
        for h2 in range(4):
            v=near(j,h2)
            if v<0 or v in route or k[v]<"2":continue
            c=int(k[v])-2;r=turned(heading,h2)
            fee0=0 if holding else fees.get(c,0)
            route[v]=(n+1,t+r,lo+r+(fee0 or 1),hi+r+(fee0 or 6),h2);q.append(v)
    nxt=near(i,h);ck(g["forward"]==list(forecast(k,nxt)),"precomputed immediate Forward geometry differs from own mask")
    candidates=[]
    for j,p in sorted(route.items()):
        if j==i:continue
        f=forecast(k,j);n,t,lo,hi,_=p;fr=f[2]>0
        if not fr and n!=1:continue
        possible=n+t<=st["remaining"] and lo<=st["r"];aff=possible and hi<=st["r"];x,y=xy(j)
        candidates.append([x,y,n,t,n+t,lo,hi,int(possible),int(aff),int(fr),*f])
    ck(g["candidates"]==candidates,"own-only candidate route/geometry mismatch")
    legal=[c for c in candidates if c[8] and c[9] and c[10] and c[12]>0]
    ck(g["adjacent_legal"]==sum(c[8] and c[2]==1 for c in candidates) and g["frontier_count"]==len(legal) and g["ambiguous_count"]==sum(c[12]>c[11] for c in legal),"geometry aggregate")
    strict=unresolved=tie=0;difference=False
    for a,m in enumerate(legal):
        for n in legal[a+1:]:
            l,u=m[11],m[12];ll,uu=n[11],n[12]
            difference|=(l,u)!=(ll,uu)
            if l>uu or ll>u:strict+=1
            elif l<u or ll<uu:unresolved+=1
            else:tie+=1
    ck(g["potential_difference"]==difference and g["strict_dominance"]==bool(strict) and g["unresolved"]==bool(unresolved),"declared comparisons")
    if "possible_frontier_unknown" in g:ck(g["possible_frontier_unknown"]==sum(c[7] and not c[8] and c[9] for c in candidates),"unknown-cost frontier count")
    if "possible_adjacent_unknown" in g:ck(g["possible_adjacent_unknown"]==sum(c[7] and not c[8] and c[2]==1 for c in candidates),"unknown-cost adjacent count")
    return legal,(strict,unresolved,tie)
def view(st):
    k=st["known"];ck(len(k)==625 and set(k)<=set("01234"),"known map alphabet")
    ck(len(st["view"])==25 and 0<=st["dir"]<=3 and 0<=st["hand"]<=2 and 0<=st["step"]<=128 and st["remaining"]==128-st["step"] and 0<=st["r"]<=128 and st["s"]==64 and st["d"]>=0 and st["r"]+st["d"]==128,"public view/ledger")
    ck(st["view"][12][0]==0 and idx(st["x"],st["y"])>=0,"actual body")
    h=st["dir"];f=D[h];rt=D[(h+1)%4];vis={}
    for i,c in enumerate(st["view"]):
        wall,station,obj,surface=c
        ck(wall in (-1,0,1) and 0<=station<=2 and 0<=obj<=2 and (wall==0 and 0<=surface<=2 or wall!=0 and not station and not obj and surface==-1),"local cell code")
        if wall<0:continue
        u=i//5-2;v=i%5-2;x=st["x"]+u*f[0]+v*rt[0];y=st["y"]+u*f[1]+v*rt[1];j=idx(x,y)
        ck(j>=0 and j not in vis,"visible coordinate duplicate/outside own frame")
        a="1" if wall else str(2+surface);ck(k[j]==a and not ray(k,st["x"],st["y"],x,y)[0],"visible public wall/LOS contradiction")
        vis[j]=a
    ck(st["visible"]==[list(xy(i)) for i in sorted(vis)] and st["known_n"]==sum(c!="0" for c in k) and st["walls_n"]==k.count("1") and st["floors_n"]==sum(c>="2" for c in k),"own map tally")
    return vis
def owner_state(st,cut):
    ck(all(st[k]==cut[k] for k in ("r","s","d","step","remaining","x","y","dir","hand","terminal")),"owner endpoint differs from native settled cut")
    ck(st["private_bytes"]<=65536 and not st["window_opened"] and st["window_q"]==0 and not st["job_issued"] and not st["places"],"unexpected scope/owner limit")
def fnv(b):
    h=14695981039346656037
    for v in b:h=((h^v)*1099511628211)&0xffffffffffffffff
    return h
def main(root):
    count=co.Counter();tot=co.Counter();all_mag=set();condition=set();results=[]
    seeds={};raw=(root/"public.tsv").read_text().splitlines()
    for j,l in enumerate(raw,1):
        a,b,c=map(int,l.split("\t"));ck(a==j and b>0 and c==1+(j+1)%2,"public input");seeds[a]=(b,c)
    ck(len(seeds)==16 and len({v[0] for v in seeds.values()})==16,"16 unique blind input rows")
    owns=[json.loads(l) for l in (root/"owners.jsonl").read_text().splitlines()]
    ck(all(r["seq"]==i for i,r in enumerate(owns,1)) and len({r["pid"] for r in owns})==1,"owner run sequence")
    aggregate=one([o for o in owns if o["type"]=="aggregate"],"one aggregate");os=co.defaultdict(list)
    for x in owns:
        if x["type"]!="aggregate":os[x["owner"]].append(x)
    group=co.defaultdict(list)
    last=0
    for line in (root/"actions.jsonl").read_text().splitlines():
        r=json.loads(line);i=r["owner"];ck(i>=last and i in seeds and r["world"]==240000+i,"raw owner/world")
        last=i;group[i].append(r)
    ck(set(group)==set(os)==set(seeds),"all independent owners retained")
    for i in sorted(seeds):
        own=os[i];rs=group[i]
        ck([r["type"] for r in own]==["birth","explore_end","guide_end","end"] and own[0]["seed"]==seeds[i][0] and own[0]["first_object"]==seeds[i][1] and all(o["world"]==240000+i and o["id"]==i for o in own),"owner phase or prospective target")
        init=rs[0];s=init["post"];ck(init["type"]=="init" and init["seq"]==0 and (s["step"],s["r"],s["s"],s["d"],s["hand"],s["x"],s["y"])==(0,128,64,0,0,0,0) and not s["terminal"],"true blank native cut")
        vis=view(s);ck(s["known"]=="".join(vis.get(j,"0") for j in range(625)),"birth visibility must initialize only")
        owner_state(own[0]["state"],s);fee_mem={};loaded_fees={};prev=init
        coff=co.Counter();actual_mag=set();actual_cond=set();owner_legal=False;owner_diff=False;guide_granted=False;scout_end=s
        geometry(s,init["geometry"],fee_mem);count["births"]+=1
        picks=[];drops=[];last_guide=None
        for j,r in enumerate(rs[1:],1):
            ck(r["type"]=="receipt" and r["seq"]==j and r["pre_seq"]==j-1 and r["pre"]==prev["post"],"real pre/post continuity")
            a=r["pre"];b=r["post"];act=r["action"];accept=r["accepted"];moved=r["moved"]
            legal,pairs=geometry(a,prev["geometry"],fee_mem)
            owner_legal|=len(legal)>=2;owner_diff|=bool(prev["geometry"]["potential_difference"])
            coff["strict_candidate_pairs"]+=pairs[0];coff["unresolved_candidate_pairs"]+=pairs[1];coff["exact_equal_candidate_pairs"]+=pairs[2]
            coff["possible_not_guaranteed_frontiers"]+=sum(c[7] and not c[8] and c[9] for c in prev["geometry"]["candidates"])
            ck(r["context"] in ("SCOUT","GUIDE") and act in (0,1,2,3,4) and not r["q"] and not a["terminal"],"out of scope physics")
            if r["context"]=="SCOUT":
                ck(not guide_granted and act<=2,"extra scout after guide");scout_end=b
            else:guide_granted=True;last_guide=r
            v0=view(a);v1=view(b)
            expected={p:t for p,t in v1.items() if a["known"][p]=="0"}
            ck(all(b["known"][p]==(a["known"][p] if a["known"][p]!="0" else v1.get(p,"0")) for p in range(625)),"own map not exact pre union actual post")
            ck(r["new"]==[[*xy(p),int(t)] for p,t in sorted(expected.items())] and r["new_n"]==len(expected),"duplicate/fabricated novelty")
            N=len(expected)
            if accept:
                ck(r["code"]=="PAID" and 1<=r["fee"]<=6 and b["step"]==a["step"]+1 and b["d"]==a["d"]+r["fee"] and b["r"]==a["r"]-r["fee"] and b["s"]==a["s"],"native debit")
                front=a["view"][17];f=D[a["dir"]]
                ck(moved==(act==0 and front[0]==0) and b["dir"]==(a["dir"]+(1 if act==2 else -1 if act==1 else 0))%4 and (b["x"],b["y"])==(a["x"]+f[0]*moved,a["y"]+f[1]*moved),"actual motor pose")
                pick=front[2] if act==3 and front[0]==0 and not a["hand"] else 0
                drop=a["hand"] if act==4 and front[0]==0 and not front[2] and a["hand"] else 0
                ck(r["pick"]==pick and r["drop"]==drop and b["hand"]==(pick if pick else 0 if drop else a["hand"]),"real hand effect")
                if pick:picks.append((pick,j))
                if drop:drops.append((drop,j))
                if moved:
                    ck(front[3]==b["view"][12][3],"actual terrain fee contact")
                    hist=loaded_fees if a["hand"] else fee_mem;c=front[3]
                    ck(c not in hist or hist[c]==r["fee"],"inconsistent observed paid terrain law")
                    hist[c]=r["fee"]
                    coff["successful_forward"]+=1;bound=prev["geometry"]["forward"]
                    if bound[0]:
                        L,U=bound[1:3];ck(L<=N<=U,"actual novelty outside pre-fixed valid interval")
                        coff["valid_forward_bounds"]+=1
                        if U>L:
                            coff["uncertain_forward"]+=1;coff["N_gt_L"]+=int(N>L);coff["N_lt_U"]+=int(N<U);coff["N_interior"]+=int(L<N<U)
                    else:coff["unknown_forward_bounds"]+=1
                    if N:
                        actual_mag.add(N)
                        actual_cond.add((N,bound[4]>0,bound[5]>0))
                        coff["novel_moves"]+=1;coff["new_coordinates"]+=N
                        coff["new_walls"]+=sum(t=="1" for t in expected.values());coff["new_floors"]+=sum(t>="2" for t in expected.values())
                else:
                    ck(r["fee"]==1 and not N and v0==v1,"non-motion added novelty or non-entry fee")
                    if act==0:coff["paid_forward_no_move"]+=1
                coff["paid"]+=1;coff["fee"]+=r["fee"]
            else:
                ck(not r["fee"] and not moved and not r["pick"] and not r["drop"] and a==b and not N and r["code"]!="PAID" and j==len(rs)-1,"denial changed or retried native state")
                coff["RESOURCE"]+=int(r["code"]=="RESOURCE");coff["BLOCKED"]+=int(r["code"]=="BLOCKED");coff["other_denials"]+=int(r["code"] not in ("RESOURCE","BLOCKED"))
            geometry(b,r["geometry"],fee_mem)
            coff["receipts"]+=1;prev=r
        owner_state(own[1]["state"],scout_end);owner_state(own[2]["state"],prev["post"]);owner_state(own[3]["state"],prev["post"])
        ck((own[3]["paid"],own[3]["fee"],own[3]["receipts"])==(coff["paid"],coff["fee"],coff["receipts"]) and own[3]["state"]["attempts"]==coff["receipts"],"owner true receipt totals")
        ck(own[3]["state"]["resource_denials"]==coff["RESOURCE"] and own[3]["state"]["blocked_denials"]==coff["BLOCKED"] and own[3]["state"]["other_denials"]==coff["other_denials"],"actual receipt classifications")
        if own[1]["result"]!="EXPLORED":ck(not guide_granted and own[2]["result"]=="EXPLORATION_NOT_ADMITTED","guide after failed exploration")
        if own[2]["result"]=="GUIDED":
            target=seeds[i][1]
            ck(guide_granted and len(picks)==len(drops)==1 and picks[0][0]==drops[0][0]==target and drops[0][1]==len(rs)-1 and own[3]["state"]["guided"] and not prev["post"]["hand"],"not actual initial learned transport")
            count["guided"]+=1
        # Preserve original old private codec evidence. No hidden world bytes.
        h=(root/f"owner-{i}-hand.bin").read_bytes();sk=(root/f"owner-{i}-skill.bin").read_bytes();pl=(root/f"owner-{i}-places.bin").read_bytes()
        for z,magic in ((h,b"GL15"),(sk,b"GS16"),(pl,b"PL17")):
            ck(z[:4]==magic and fnv(z[:-8])==int.from_bytes(z[-8:],"little") and int.from_bytes(z[5:13],"little")==i and int.from_bytes(z[13:21],"little")==240000+i,"prior historic owner/codec")
        ck(h[22]==own[3]["state"]["hand_records"] and sk[22]==own[3]["state"]["skill_steps"] and pl[21]==0,"no unexpected name/skill history count")
        count["complete_novel_owners"]+=int(coff["novel_moves"]>0);count["legal_two_candidate_owners"]+=int(owner_legal)
        count["uncertain_owners"]+=int(coff["uncertain_forward"]>0);count["candidate_difference_owners"]+=int(owner_diff)
        all_mag.update(actual_mag);condition.update(actual_cond);tot.update(coff)
        results.append({"owner":i,"guide":own[2]["result"],"actual":dict(coff),"positive_increment_magnitudes":sorted(actual_mag),"legal_two_candidates":owner_legal,"candidate_difference":owner_diff,"end":own[3]["state"]})
    ck((aggregate["paid"],aggregate["fee"],aggregate["receipts"],aggregate["guided"])==(tot["paid"],tot["fee"],tot["receipts"],count["guided"]) and aggregate["owners"]==16,"whole cohort accounting")
    A=count["births"]==16 and count["complete_novel_owners"]>=8 and len(all_mag)>=2 and tot["successful_forward"]>=80 and count["legal_two_candidate_owners"]>=6
    B=count["uncertain_owners"]>=4 and tot["uncertain_forward"]>=24 and tot["N_gt_L"]>=6 and tot["N_lt_U"]>=6 and count["candidate_difference_owners"]>=4
    report={"stage":"GNLE22_A2","source_evidence_only":True,"provisional_until_independent_raw_audits":True,"A":{"met":A,"births":count["births"],"complete_novel_owners":count["complete_novel_owners"],"different_actual_increment_magnitudes":sorted(all_mag),"distinct_conditions_N_blocker_domain":sorted(condition),"successful_forward":tot["successful_forward"],"legal_two_candidates":count["legal_two_candidate_owners"],"integrity_violations":0},
      "B":{"met":B,"uncertain_owners":count["uncertain_owners"],"uncertain_forward":tot["uncertain_forward"],"N_gt_L":tot["N_gt_L"],"N_lt_U":tot["N_lt_U"],"N_interior":tot["N_interior"],"candidate_difference_owners":count["candidate_difference_owners"],"bound_violations":0,
      "strict_candidate_pairs":tot["strict_candidate_pairs"],"unresolved_candidate_pairs":tot["unresolved_candidate_pairs"],"exact_equal_pairs":tot["exact_equal_candidate_pairs"],"possible_not_guaranteed_frontiers":tot["possible_not_guaranteed_frontiers"]},
      "classification":"A2_ADMISSION_EVIDENCE_PASS_PRIMARY_REVIEW_ONLY" if A and B else "SIMPLE_GEOMETRY_OR_EVIDENCE_INSUFFICIENT" if A else "A2_EVIDENCE_SOURCE_INSUFFICIENT",
      "all_actual":dict(tot),"guided":count["guided"],"owners":results}
    print(json.dumps(report,sort_keys=True,indent=2))
if __name__=="__main__":
    ck(len(sys.argv)==2,"SCORE.py RAW");main(Path(sys.argv[1]))

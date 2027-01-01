#!/usr/bin/env python3
"""LIFE-INTEGRITY-01 raw engineering receipt audit, not a new simulation."""
import collections as co
import hashlib,json,struct,sys
from pathlib import Path
CASES={6:1,14:1,15:1,1:2,2:2}
EXPECTED={6:"a210e300e479bf8c7882a8aafa57264b1c9e375407ca088e6175894fbeabad1b",14:"d3cb9df884de8e5dd44fd15f0aef7a6a8aa9aba9d882c1651a5f765dfccf56c5",15:"7c2d3572e843f5f89150c971c78672fe93acfe19aff7ef5f30da1ef4339d6817",1:"5cd2789572d99fcd443b5e679e190ec9a13159347551649dcb61ded7144f0ef3",2:"4049b4539102755eca2563478fceba40751cdfca60a2c3a67f6317657363acb8"}
def ck(x,msg):
    if not x:raise ValueError(msg)
def one(x,s):
    ck(len(x)==1,s);return x[0]
def key(rr,*f):
    z={}
    for r in rr:
        k=tuple(r[x] for x in f);ck(k not in z,"duplicate event "+str(k));z[k]=r
    return z
def fnv(b):
    h=14695981039346656037
    for x in b:h=((h^x)*1099511628211)&0xffffffffffffffff
    return h
def sumok(b):ck(fnv(b[:-8])==int.from_bytes(b[-8:],"little"),"bad component checksum")
def u32(b,p):return struct.unpack_from("<I",b,p)[0]
def blobs(b,p,n):
    out=[]
    for i in range(n):
        z=u32(b,p);p+=4;ck(z>0 and p+z<=len(b)-8,"blob bound");out.append(b[p:p+z]);p+=z
    return out,p
def body_sections(b):
    ck(b[:4]==b"GBO8","native body codec")
    n=u32(b,26);world=b[30:30+n];m=u32(b,30+n);actor=b[34+n:34+n+m]
    ck(34+n+m+8==len(b),"native sections");sumok(b)
    return world,actor
def nested(x,i,st):
    ck(x[:8]==b"GMGLIFE1" and 64<=len(x)<=16384,"outer life codec")
    owner,world,stage,arm,n,m=struct.unpack_from("<6Q",x,8)
    ck((owner,world,stage,arm)==(i,230000+i,st,0) and n+m+64==len(x),"joint identity")
    paid=x[56:56+n];g=x[56+n:-8];ck(paid[:4]==b"GPB1" and g[:4]==b"GGD1","body/private codec")
    for z in (paid,g):ck(struct.unpack_from("<BQQ",z,4)==(1,i,230000+i),"nested identity")
    (b,e,we),_=blobs(paid,21,3)
    wb,ab=body_sections(b)
    pairflag=g[53];ck(pairflag in (0,1),"pair flag");p=54+4*pairflag+13
    ck(g[p] in (0,1),"ineffect flag");p+=1+4*g[p]
    (h,s,pl),end=blobs(g,p,3)
    ck(end+8==len(g) and h[:4]==b"GL15" and s[:4]==b"GS16" and pl[:4]==b"PL17","old private codecs")
    for z in (x,paid,g,b,e,we,h,s,pl):sumok(z)
    return dict(paid=paid,g=g,b=b,e=e,we=we,h=h,s=s,pl=pl,world=wb,actor=ab)
def skill_history(sk):
    n=sk[22];ck(0<=n<=128,"private skill count")
    rr=[(sk[26+4*j]&15,sk[26+4*j]>>4,sk[27+4*j]&3) for j in range(n)]
    ck(all(0<=code<=4 and 1<=fee<=6 and 0<=held<=2 for code,fee,held in rr),"bad actual skill history")
    return n,rr
def conserve(s):
    return 0<=s["r"]<=128 and 0<=s["s"]<=64 and s["d"]==s["cost"]>=0 and s["r"]+s["s"]+s["d"]==192 and 0<=s["step"]<=128 and s["draws"]==0
def main(out):
    by=co.defaultdict(list);pid={};tally=co.Counter()
    ck(sum(f.stat().st_size for f in out.iterdir() if f.is_file())<=24*1024**2,"new raw cap")
    for p in (0,1,2):
        rr=[json.loads(x) for x in (out/f"p{p}.jsonl").read_text().splitlines()];pid[p]=one(list({x["pid"] for x in rr}),"one PID")
        for j,r in enumerate(rr,1):
            ck(r["phase"]==p and r["seq"]==j,"raw order");by[p,r["type"]].append(r)
        pred=sorted((r["old_phase"],r["old"],r["reaped"]) for r in by[p,"predecessor"]);ck(pred==[(j,pid[j],1) for j in range(p)],"old process not reaped")
        end=one(by[p,"end"],"phase end")
        rs=by[p,"fixture_receipt"];paid=sum(r["accepted"] for r in rs);fee=sum(r["fee"] for r in rs)
        ck((end["actions"],end["charge"])==(paid,fee) and list(map(int,(out/f"p{p}.done").read_text().split("\t")))==[pid[p],paid,fee] and int((out/f"p{p}-attempts.tsv").read_text())==len(rs) and end["own_max"]<=65536,"phase marker/cost/budget")
        tally.update(paid=paid,fee=fee,attempts=len(rs))
    ck(len(set(pid.values()))==3,"true process exit/reopen")
    for r in sum((by[p,"image"] for p in (0,1,2)),[]):
        x=(out/r["file"]).read_bytes();ck(len(x)==r["size"]<=16384 and fnv(x)==r["pin"],"original image hash mismatch")
    baseline=key(by[0,"old_restore"],"owner");cand=key(by[1,"candidate"],"owner");fresh=key(by[2,"fresh"],"owner")
    expect={(i,) for i in CASES}
    ck(set(baseline)==set(cand)==set(fresh)==expect,"must keep all five original lives")
    results=[];parts={}
    for i,st in CASES.items():
        nam=f"joint{st}-0-{i}.bin";orig=(out/("original-"+nam)).read_bytes();a=(out/("candidate-"+nam)).read_bytes();b=(out/("reopened-"+nam)).read_bytes()
        ck(orig==a==b and hashlib.sha256(orig).hexdigest()==EXPECTED[i],"original exact known archived SHA")
        z=nested(orig,i,st);parts[i]=z;x=baseline[i,];y=cand[i,];r=fresh[i,]
        ck(x["accepted"]==(st==2) and (st==2 or bool(x["diagnostic"])) and y["paused"]==r["paused"]==(st==1) and y["status"]==r["status"] and
            all(x[k]==y[k]==r[k] for k in ("state","view","physical_pin","body_pin","guide_pin","joint_pin")) and conserve(x["state"]),"old/candidate/fresh result or physical continuity")
        ck(y["private_bytes"]<=65536 and y["added_bytes"]<=512 and r["private_bytes"]<=65536 and r["added_bytes"]<=512,"additional state cap")
        for f,pin in (("h","hand"),("s","skill"),("pl","places")):
            q=(out/f"history-{i}-{pin}.bin").read_bytes();ck(q==z[f] and fnv(q)==r[("place" if pin=="places" else pin)+"_pin"]==y[("place" if pin=="places" else pin)+"_pin"],"historical evidence changed")
        n,rr=skill_history(z["s"]);s=x["state"]
        ck(z["actor"][53]==s["hand"] and z["b"][24]==r["guard"] and fnv(z["world"]+z["actor"])!=0,"native actor hand/guard")
        if st==1:
            ck(r["guard"]==1 and r["no_work_grant"] and r["nodes"]==r["place_count"]==0 and z["g"][47]==0 and z["g"][48]==6 and z["s"][21]==z["h"][21]==0 and
               n==r["skill_count"]==s["step"] and sum(fee for _,fee,_ in rr)==s["cost"] and rr[-1][2]==s["hand"] and len([k for k,f,h in rr if k in (3,4)])==r["hand_count"]==z["h"][22],
               "partial history/held/paid time falsely promoted")
            ck(s["hand"]=={6:2,14:1,15:0}[i],"wrong original stranded body")
        else:ck(r["guard"]==0 and r["nodes"]>0 and r["place_count"]==2 and z["h"][21]==z["s"][21]==1,"completed compatibility");
        results.append({"owner":i,"old_restore":x["accepted"],"old_diagnostic":x["diagnostic"],"new_status":r["status"],"fresh_byte_exact":True,"state":s,"paid_history":n,"hand_history":r["hand_count"],"private_bytes":r["private_bytes"],"added_bytes":r["added_bytes"]})
    challenges=key(by[1,"tamper"],"kind")
    ck(set(challenges)=={("FALSE_COMPLETED_PARTIAL",),("WORLD_HELD_CONTRADICTION",)} and all(r["rejected"] and r["rehashed"] and r["diagnostic"] for r in challenges.values()),"two semantic attacks")
    t0=(out/"tamper-false-completion.bin").read_bytes();z=nested(t0,6,1);q=parts[6]
    ck(z["paid"]==q["paid"] and z["g"][47:49]==bytes([1,2]) and z["h"][21]==z["s"][21]==1 and q["g"][47:49]==bytes([0,6]) and z["h"][22]==q["h"][22] and z["s"][22]==q["s"][22],"false completion challenge was not semantic")
    t1=(out/"tamper-inconsistent-held.bin").read_bytes();z=nested(t1,14,1);q=parts[14]
    ck(z["g"]==q["g"] and z["world"]==q["world"] and z["actor"][53]==0 and q["actor"][53]!=0 and z["actor"][:53]==q["actor"][:53] and z["actor"][54:]==q["actor"][54:],"held/world challenge not exact")
    controls=[]
    for k in (1,2):
        path=lambda n:out/f"fixture-{k}-{n}.bin"
        rr=[r for r in by[1,"fixture_receipt"] if r["fixture"]==k];qq=one([r for r in by[2,"fixture_receipt"] if r["fixture"]==k],"one fresh blocked attempt")
        pre=rr[:-1];d=rr[-1];ck(pre and all(r["label"]=="PREFIX" and r["accepted"] and r["code"]=="PAID" and 1<=r["fee"]<=6 and r["after"]["r"]==r["before"]["r"]-r["fee"] and r["after"]["step"]==r["before"]["step"]+1 and r["after"]["cost"]==r["before"]["cost"]+r["fee"] for r in pre),"genuine prefix")
        ck(len(pre)==(58 if k==1 else 68) and sum(r["fee"] for r in pre)==128 and pre[0]["before"]["r"]==128 and pre[-1]["after"]["r"]==0 and pre[-1]["after"]["step"]<128,"lawful paid resource exhaustion")
        for a,b in zip(rr,rr[1:]):ck(a["after"]==b["before"] and a["pin_after"]==b["pin_before"],"fixture receipt chain")
        ck(all(conserve(r["before"]) and conserve(r["after"]) for r in rr+[qq]),"fixture conservation")
        s=d["before"];front=d["view_before"]["cells"][68:72]
        ck((s["hand"],s["dir"],front[0:3])==((0,0,"001") if k==1 else (1,3,"000")) and d["action"]==(3 if k==1 else 4),"actual legal Pick/Drop at reserve0")
        for r,c in ((d,"RESOURCE"),(qq,"BLOCKED")):ck(not r["accepted"] and r["code"]==c and not r["fee"] and not r["q"] and r["before"]==r["after"] and r["view_before"]==r["view_after"] and r["physical_before"]==r["physical_after"],"hand denial physically changed")
        ck(d["guard_before"]==0 and d["guard_after"]==qq["guard_before"]==qq["guard_after"]==1,"durable guard")
        b0=path("pre").read_bytes();b1=path("guarded").read_bytes();b2=path("reopened").read_bytes()
        ck(b0[:24]==b1[:24] and b0[26:-8]==b1[26:-8] and b1==b2 and b1[24]==1 and b1[25]==d["action"] and (fnv(b0),fnv(b1))==(d["pin_before"],d["pin_after"]) and fnv(b2)==qq["pin_before"]==qq["pin_after"],"only refusal guard and checksum may change")
        for sfx in ("evidence","stations","hand","skill"):
            files=[path(p+"-"+sfx).read_bytes() for p in ("pre","guarded","reopened")]
            ck(files[0]==files[1]==files[2],"refusal became false learning");sumok(files[0])
        sk=path("pre-skill").read_bytes();h=path("pre-hand").read_bytes();n,history=skill_history(sk)
        ck(sk[21]==h[21]==0 and n==len(pre) and [r[:2] for r in history]==[(r["action"],r["fee"]) for r in pre] and h[22]==(0 if k==1 else 1),"actual paid skill receipt stream differs")
        controls.append({"fixture":k,"physical_action":"Pick" if k==1 else "Drop","actual_paid_prefix":len(pre),"charge":128,"first":"RESOURCE","fresh":"BLOCKED","held":s["hand"],"received_no_learning":True})
    output={"engineering_only":True,"GNLE21_natural_hand_denial_gate":"UNVERIFIED_UNCHANGED","incomplete_life_state_continuity":"PASS","resource_bound_hand_transaction_engineering":"PASS","old_rejected_partial":3,"fresh_paused_exact":3,"strict_completed_controls":2,"semantic_tamper_rejected":2,"fixtures":controls,"actual_native":dict(tally),"phase_pids":pid,"original_lives":results}
    print(json.dumps(output,sort_keys=True,indent=2))
if __name__=="__main__":
    ck(len(sys.argv)==2,"SCORE.py RAW");main(Path(sys.argv[1]))
